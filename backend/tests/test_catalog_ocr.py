from io import BytesIO
from pathlib import Path
from threading import Event
from time import monotonic, sleep
import json
import sqlite3

import pymupdf
import pytest
from docx import Document as WordDocument
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import func, select

from core.api import build_app
from core.extractor import DocumentError, extract_bytes
from core.matcher import ComparisonCancelled, compare
from core.media import compare_visual, fingerprint
from core.models import Check, JobUpload


TEXT = 'Người học đang nghiên cứu về văn bản tiếng Việt'


@pytest.fixture
def app(tmp_path):
    app = build_app({'TESTING':True, 'DATABASE_URL':'sqlite:///' + (tmp_path/'ocr.sqlite').as_posix()})
    yield app
    app.extensions['dauvet_jobs'].shutdown()
    engine, sessions = app.extensions['dauvet_database']
    sessions.remove();engine.dispose()


def group(client, name='Báo cáo CNTT'):
    response = client.post('/api/collections', json={'name':name,'description':'Mô tả kho thử nghiệm'})
    assert response.status_code == 201, response.json
    return response.json['id']


def post(client, route, data, name='test.txt', **options):
    return client.post(route, data={'file':(BytesIO(data if isinstance(data, bytes) else data.encode()),name),**options},content_type='multipart/form-data')


def wait(client, identifier):
    deadline = monotonic()+20
    while monotonic()<deadline:
        result = client.get('/api/check-jobs/'+identifier).json
        if result['status'] in ('completed','failed','cancelled'):
            return result
        sleep(.02)
    pytest.fail(f'Job did not finish: {result}')


@pytest.fixture
def text_image():
    image = Image.new('RGB',(1600,340),'white')
    font_path = next((p for p in [Path('C:/Windows/Fonts/arial.ttf'), Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf')] if p.exists()), None)
    if font_path is None:
        pytest.fail('A Unicode test font is required')
    draw = ImageDraw.Draw(image)
    draw.text((45,55),TEXT,font=ImageFont.truetype(str(font_path),44),fill='black')
    draw.text((45,140),'Kiểm tra trùng lặp tài liệu nội bộ',font=ImageFont.truetype(str(font_path),44),fill='black')
    buf=BytesIO();image.save(buf,format='PNG')
    return image,buf.getvalue()


def test_upload_requires_explicit_collection(app):
    with app.test_client() as client:
        assert client.get('/api/collections').json['items'] == []
        assert post(client,'/api/documents',TEXT).status_code == 422
        assert post(client,'/api/documents',TEXT,collection_id='missing').status_code == 422
        identifier=group(client)
        assert post(client,'/api/documents',TEXT,collection_id=identifier).status_code == 201
        assert client.delete('/api/collections/'+identifier).status_code == 409


def test_collection_names_are_unique_after_unicode_case_and_spacing(app):
    import unicodedata
    with app.test_client() as client:
        group(client,'Kho Tiếng Việt')
        assert client.post('/api/collections',json={'name':unicodedata.normalize('NFD','  KHO   TIẾNG VIỆT  ')}).status_code == 422
        assert client.post('/api/collections',json={'name':' '}).status_code == 422


def test_metadata_search_move_counts_and_delete_empty_collection(app):
    with app.test_client() as client:
        a,b=group(client,'Kho A'),group(client,'Kho B')
        metadata=[{'title':'Đề cương niên luận','author':'Phạm Minh Chiến','publication_year':2026,'description':'Mô tả đề tài','tags':['niên luận','CNTT','chuyên khảo']}]
        document=post(client,'/api/documents',TEXT,collection_id=a,metadata=json.dumps(metadata)).json['added'][0]
        for term in ['Chiến','niên luận','CNTT','Mô tả','chuyên khảo']:
            assert client.get('/api/documents',query_string={'q':term}).json['total']==1
        updated=client.patch('/api/documents/'+document['id'],json={'collection_id':b,'title':'Bản hoàn chỉnh','author':'Phạm Văn Tú','publication_year':2025,'tags':['bản cuối']})
        assert updated.status_code==200,updated.json
        assert updated.json['collection_name']=='Kho B'
        assert client.get('/api/documents',query_string={'collection_id':a}).json['total']==0
        groups={c['id']:c for c in client.get('/api/collections').json['items']}
        assert groups[a]['document_count']==0 and groups[b]['word_count']==10
        assert client.delete('/api/collections/'+a).status_code==200
        assert client.patch('/api/documents/'+document['id'],json={'collection_id':None}).status_code==422
        assert client.patch('/api/documents/'+document['id'],json={'publication_year':True}).status_code==422
        assert client.patch('/api/documents/'+document['id'],json={'title':'Bad'},headers={'Origin':'https://evil.test'}).status_code==403


def test_same_file_in_separate_collections_and_scope(app):
    with app.test_client() as client:
        a,b=group(client,'Nguồn A'),group(client,'Nguồn B')
        first=post(client,'/api/documents',TEXT,collection_id=a).json['added'][0]
        second=post(client,'/api/documents',TEXT,collection_id=b).json['added'][0]
        assert post(client,'/api/documents',TEXT,collection_id=a).json['skipped']==['test.txt']
        assert client.patch('/api/documents/'+first['id'],json={'collection_id':b}).status_code==422
        result=post(client,'/api/checks',TEXT,min_words=4,source_collection_id=b)
        saved=client.get('/api/checks/'+result.json['id']).json
        assert saved['similarity']==100 and saved['options']['corpus_count']==1
        assert saved['options']['source_selection']=='collection'
        assert saved['matches'][0]['document_id']==second['id']
        job=post(client,'/api/check-jobs',TEXT,min_words=4).json
        completed=wait(client,job['id'])
        assert completed['status']=='completed',completed
        assert client.get('/api/checks/'+completed['check_id']).json['similarity']==100


@pytest.mark.parametrize('metadata',[{},[{'tags':'bad'}],[{'author':45}],[{'publication_year':9999}]])
def test_invalid_metadata_does_not_insert_partial_document(app,metadata):
    with app.test_client() as client:
        identifier=group(client)
        assert post(client,'/api/documents',TEXT,collection_id=identifier,metadata=json.dumps(metadata)).status_code==422
        assert client.get('/api/documents').json['total']==0


def test_real_vietnamese_ocr_from_png_and_scan_pdf(text_image):
    image,raw=text_image
    png=extract_bytes('image.png',raw)
    with pymupdf.open() as doc:
        page=doc.new_page(width=800,height=170)
        page.insert_image(page.rect,stream=raw)
        scan=extract_bytes('scan.pdf',doc.tobytes())
    for extracted in (png,scan):
        assert extracted['extraction']['ocr_units']==1
        assert len(extracted['assets'])==1
        result=compare(TEXT,[{'id':'source','filename':'ocr','content':extracted['content']}],4)
        # Tesseract may join "về văn" into "vềvăn". Preserve its output honestly;
        # the intact five-word passage must remain matchable without inventing spaces.
        assert result['similarity']>=50,extracted['content']
        assert 'Kiểm tra trùng lặp tài liệu nội bộ' in extracted['content']


def test_docx_embedded_image_ocr_and_native_text(text_image):
    _,raw=text_image
    doc=WordDocument();doc.add_paragraph('alpha beta gamma delta')
    doc.add_picture(BytesIO(raw))
    buf=BytesIO();doc.save(buf)
    result=extract_bytes('image.docx',buf.getvalue())
    assert result['content'].count('alpha beta gamma delta')==1
    assert 'nghiên cứu' in result['content']
    assert result['extraction']['image_count']==1


def test_mixed_pdf_keeps_native_text_once_and_recognizes_image(text_image):
    _,raw=text_image
    with pymupdf.open() as doc:
        page=doc.new_page(width=800,height=500)
        page.insert_text((30,40),'alpha beta gamma delta')
        page.insert_image(pymupdf.Rect(0,100,800,270),stream=raw)
        result=extract_bytes('mixed.pdf',doc.tobytes())
    assert result['content'].count('alpha beta gamma delta')==1
    assert 'nghiên cứu' in result['content']
    assert result['extraction']['ocr_units']==1


def test_pdf_with_existing_hidden_ocr_layer_is_not_recognized_twice(text_image):
    from core.ocr import tessdata
    image,_=text_image
    pix=pymupdf.Pixmap(pymupdf.csRGB,image.width,image.height,image.tobytes(),False)
    raw=pix.pdfocr_tobytes(language='vie+eng',tessdata=str(tessdata()))
    with pymupdf.open(stream=raw,filetype='pdf') as doc:
        original=doc[0].get_text('text',sort=True)
    result=extract_bytes('already-ocr.pdf',raw)
    assert result['content']==original
    assert result['extraction']['ocr_units']==0
    assert len(result['assets'])==1


def test_missing_ocr_models_is_actionable_and_never_silent(monkeypatch,text_image,tmp_path):
    monkeypatch.setenv('TESSDATA_PREFIX',str(tmp_path/'missing'))
    with pytest.raises(DocumentError,match='setup_ocr.py'):
        extract_bytes('image.png',text_image[1])


def drawing():
    image=Image.new('RGB',(800,600),'white');draw=ImageDraw.Draw(image)
    draw.rectangle((80,80,410,420),fill='#2372a0')
    draw.ellipse((330,260,700,550),fill='#cb7528')
    draw.line((0,580,780,20),fill='#172833',width=18)
    return image


def test_visual_match_survives_resize_compression_but_rejects_unrelated():
    image=drawing();buffer=BytesIO();image.resize((400,300)).save(buffer,format='JPEG',quality=75)
    altered=Image.open(BytesIO(buffer.getvalue())).convert('RGB')
    unrelated=Image.new('RGB',(800,600),'green')
    targets=[fingerprint(image,'target')]
    result=compare_visual(targets,[{'id':'good','filename':'same.jpg','assets':[fingerprint(altered,'compressed')]},
                                   {'id':'bad','filename':'other.png','assets':[fingerprint(unrelated,'other')]}])
    assert result['matched_count']==1 and result['coverage']==100
    assert [m['source_key'] for m in result['matches']]==['good']
    assert result['matches'][0]['score']>=90


def test_image_only_async_result_and_image_history_survive_source_deletion(app):
    buffer=BytesIO();drawing().save(buffer,format='PNG');raw=buffer.getvalue()
    with app.test_client() as client:
        identifier=group(client)
        source=post(client,'/api/documents',raw,'drawing.png',collection_id=identifier).json['added'][0]
        pending=post(client,'/api/check-jobs',raw,'target.png',min_words=4).json
        result=wait(client,pending['id'])
        assert result['status']=='completed',result
        saved=client.get('/api/checks/'+result['check_id']).json
        assert saved['word_count']==0
        assert saved['visual']['coverage']==100 and saved['visual']['matched_count']==1
        assert saved['matches']==[]
        assert client.delete('/api/documents/'+source['id']).status_code==200
        archived=client.get('/api/checks/'+result['check_id']).json
        assert archived['visual']==saved['visual']
        assert client.get('/api/checks/'+result['check_id']+'/report.pdf').data.startswith(b'%PDF-')


def test_cancel_during_extraction_cleans_uploaded_bytes_and_no_history(app,monkeypatch):
    started,release=Event(),Event()
    def controlled(name,raw,**options):
        started.set()
        while not release.wait(.01):
            if options['is_cancelled']():
                raise ComparisonCancelled('cancelled during OCR')
        raise RuntimeError('gate should be cancelled')
    monkeypatch.setattr('core.jobs.extract_bytes',controlled)
    try:
        with app.test_client() as client:
            identifier=group(client)
            post(client,'/api/documents',TEXT,collection_id=identifier)
            pending=post(client,'/api/check-jobs',TEXT).json
            assert started.wait(3)
            assert client.get('/api/check-jobs/'+pending['id']).json['phase']=='extract'
            client.post('/api/check-jobs/'+pending['id']+'/cancel')
            assert wait(client,pending['id'])['status']=='cancelled'
            _,sessions=app.extensions['dauvet_database']
            assert sessions().scalar(select(func.count()).select_from(JobUpload))==0
            assert sessions().scalar(select(func.count()).select_from(Check))==0
    finally:
        release.set()


def test_old_sqlite_documents_are_migrated_and_upgrade_is_repeatable(tmp_path):
    path=tmp_path/'old.sqlite'
    with sqlite3.connect(path) as db:
        db.execute('CREATE TABLE documents (id VARCHAR(36) PRIMARY KEY, filename VARCHAR(255) NOT NULL, file_type VARCHAR(8) NOT NULL, '
                   'size_bytes INTEGER NOT NULL, sha256 VARCHAR(64) NOT NULL, content TEXT NOT NULL, word_count INTEGER NOT NULL, created_at DATETIME NOT NULL)')
        db.execute("INSERT INTO documents VALUES ('legacy','old.txt','TXT',30,'hash','one two three four',4,CURRENT_TIMESTAMP)")
    for _ in range(2):
        app=build_app({'TESTING':True,'DATABASE_URL':'sqlite:///'+path.as_posix()})
        try:
            with app.test_client() as client:
                document=client.get('/api/documents/legacy').json
                assert document['content']=='one two three four'
                assert document['collection_name']=='Tài liệu trước phân nhóm'
                assert document['title']=='old.txt'
                assert len(client.get('/api/collections').json['items'])==1
        finally:
            app.extensions['dauvet_jobs'].shutdown()
            engine,sessions=app.extensions['dauvet_database'];sessions.remove();engine.dispose()
