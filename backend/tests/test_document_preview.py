import base64
import io

import pymupdf
from docx import Document as WordDocument
from PIL import Image
from sqlalchemy import func, select

from core.models import Check, CheckJob, Collection, Document, DocumentAudit, DocumentVersion
from test_auth import environment


def send(browser, name, data):
    return browser.post('/api/check-preview', data={'file': (io.BytesIO(data), name)})


def test_preview_requires_login_and_csrf(environment):
    app, _, alice, _ = environment
    assert app.test_client().post('/api/check-preview').status_code == 401
    assert alice.client.post('/api/check-preview').status_code == 403
    assert send(alice, 'sample.txt', b'hello world').status_code == 200


def test_supported_previews_are_bounded_without_saving_or_running_ocr(environment, monkeypatch):
    app, _, alice, _ = environment
    _, sessions = app.extensions['dauvet_database']
    tables = (Check, CheckJob, Collection, Document, DocumentAudit, DocumentVersion)
    def counts():
        with sessions() as db:
            return [db.scalar(select(func.count()).select_from(table)) for table in tables]
    before = counts()
    monkeypatch.setattr('core.extractor.image_text', lambda *_: (_ for _ in ()).throw(AssertionError('Preview must not run OCR')))
    text = '<script>alert(1)</script> Hồ sơ ứng tuyển\nKỹ năng và kinh nghiệm'
    assert send(alice, 'cv.txt', text.encode('utf-16')).json['text'] == text
    long_text = send(alice, 'long.txt', ('văn bản ' * 6000).encode()).json
    assert len(long_text['text']) == 20000 and '20.000' in long_text['note']
    image_buffer = io.BytesIO();Image.new('RGB', (1800, 900), 'white').save(image_buffer, 'PNG')
    image = send(alice, 'cv.png', image_buffer.getvalue()).json
    assert image['kind'] == 'image'
    rendered = Image.open(io.BytesIO(base64.b64decode(image['images'][0]['src'].split(',')[1])))
    assert max(rendered.size) <= 1200
    word = WordDocument();word.add_paragraph('Nội dung CV tiếng Việt');word.add_picture(io.BytesIO(image_buffer.getvalue()))
    table = word.add_table(rows=1, cols=2);table.cell(0,0).text='Kỹ năng';table.cell(0,1).text='Python'
    word_buffer = io.BytesIO();word.save(word_buffer)
    document = send(alice, 'cv.docx', word_buffer.getvalue()).json
    assert 'Nội dung CV' in document['text'] and 'Kỹ năng | Python' in document['text']
    assert len(document['images']) == 1
    with pymupdf.open() as pdf:
        for index in range(4): pdf.new_page().insert_text((40, 60), f'CV page {index+1}')
        response = send(alice, 'cv.pdf', pdf.tobytes())
    assert response.status_code == 200
    preview = response.json
    assert preview['page_count'] == 4 and len(preview['images']) == 3
    assert preview['images'][0]['label'] == 'Trang 1'
    assert '3/4' in preview['note']
    assert counts() == before


def test_invalid_previews_return_errors(environment):
    _, _, alice, _ = environment
    assert alice.post('/api/check-preview').status_code == 422
    for name, data in [('empty.txt', b''), ('bad.pdf', b'not pdf'), ('bad.docx', b'not docx'),
                       ('bad.png', b'not image'), ('script.html', b'<html>'), ('big.txt', b'x' * (6*1024*1024+1))]:
        result = send(alice, name, data)
        assert result.status_code == 422, (name, result.json)
    with pymupdf.open() as pdf:
        pdf.new_page()
        encrypted = pdf.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, owner_pw='owner', user_pw='secret')
    assert send(alice, 'locked.pdf', encrypted).status_code == 422
