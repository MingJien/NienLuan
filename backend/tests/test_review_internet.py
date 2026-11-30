from io import BytesIO
from threading import Event
from time import monotonic, sleep
import socket

import pymupdf
import pytest
from docx import Document as WordDocument
from sqlalchemy import func, select

from core.api import build_app
from core.extractor import extract_bytes
from core.locations import locate, simple_layout
from core.matcher import ComparisonCancelled
from core.models import Check, CheckSource, JobUpload
from core.warnings import warning_for
from core import web_sources as web


TEXT='nguồn tài liệu dùng để kiểm tra đoạn văn bản trùng lặp và đối chiếu chính xác'


@pytest.fixture
def app(tmp_path,monkeypatch):
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY','')
    app=build_app({'TESTING':True,'DATABASE_URL':'sqlite:///'+(tmp_path/'review.sqlite').as_posix()})
    yield app
    app.extensions['dauvet_jobs'].shutdown()
    engine,sessions=app.extensions['dauvet_database'];sessions.remove();engine.dispose()


def post(client,url,content,name='target.txt',**fields):
    return client.post(url,data={'file':(BytesIO(content.encode() if isinstance(content,str) else content),name),**fields},content_type='multipart/form-data')


def source(client,content,name='source.txt',**fields):
    groups=client.get('/api/collections').json['items']
    group=groups[0]['id'] if groups else client.post('/api/collections',json={'name':'Kho kiểm chứng'}).json['id']
    response=post(client,'/api/documents',content,name,collection_id=group,**fields)
    assert response.status_code==201,response.json
    return response.json['added'][0]


def wait(client,identifier):
    deadline=monotonic()+10
    while monotonic()<deadline:
        job=client.get('/api/check-jobs/'+identifier).json
        if job['status'] in ('completed','failed','cancelled'):
            return job
        sleep(.01)
    pytest.fail(f'Job did not finish: {job}')


def test_pdf_page_seven_citation_uses_title_author_and_persisted_location(app):
    import json
    with pymupdf.open() as doc:
        for index in range(7):
            doc.new_page().insert_text((45,65),'alpha beta gamma delta' if index<6 else 'one two three four five six')
        raw=doc.tobytes()
    metadata=[{'title':'Giáo trình kiểm chứng nguồn','author':'Nguyễn Văn A','publication_year':2026}]
    with app.test_client() as client:
        original=source(client,raw,'book.pdf',metadata=json.dumps(metadata))
        job=post(client,'/api/check-jobs','one two three four five six',min_words=4,warning_review=20,warning_high=50).json
        done=wait(client,job['id']);assert done['status']=='completed',done
        check=client.get('/api/checks/'+done['check_id']).json
        reference=check['matches'][0]['reference']
        assert reference['source']['pages']==[7]
        assert reference['source']['paragraphs']==[1]
        assert 'trang 7' in reference['citation'] and 'Nguyễn Văn A' in reference['citation']
        assert reference['title']==metadata[0]['title']
        assert check['warning']['level']=='high' and check['warning']['thresholds']['high']==50
        assert 'layout' not in check['options']['extraction']
        client.delete('/api/documents/'+original['id'])
        snapshot=client.get(f'/api/checks/{done["check_id"]}/matches/{check["matches"][0]["id"]}/source').json
        assert snapshot['deleted'] is True and snapshot['layout']['pages'][-1]['number']==7
        assert client.get('/api/checks/'+done['check_id']).json['matches'][0]['reference']==reference
        report=client.get('/api/checks/'+done['check_id']+'/report.pdf').data
        with pymupdf.open(stream=report,filetype='pdf') as pdf:
            text=' '.join(page.get_text() for page in pdf)
        assert 'trang 7' in text and 'Mức độ cảnh báo' in text


def test_word_references_paragraph_without_inventing_pages(app):
    doc=WordDocument();doc.add_paragraph('alpha beta gamma delta');doc.add_paragraph(TEXT);doc.add_paragraph('omega zeta theta kappa')
    stream=BytesIO();doc.save(stream)
    with app.test_client() as client:
        source(client,stream.getvalue(),'word.docx')
        result=post(client,'/api/checks',TEXT,min_words=4)
        check=client.get('/api/checks/'+result.json['id']).json
        assert check['matches'][0]['reference']['source']['pages']==[]
        assert check['matches'][0]['reference']['source']['paragraphs']==[2]
        assert 'đoạn trích 2' in check['matches'][0]['reference']['citation']


def test_range_across_pdf_pages_and_unicode_offsets():
    text='😀 first block\n\nsecond part'
    layout={'pages':[{'number':6,'start':0,'end':13,'blocks':[{'number':2,'start':2,'end':13}]},
                     {'number':7,'start':15,'end':26,'blocks':[{'number':1,'start':15,'end':26}]}]}
    assert locate(layout,8,24)['label']=='trang 6–7'
    assert locate({},8,24)['label']=='ký tự 9–24'
    assert simple_layout(text)['blocks'][0]['start']==0


@pytest.mark.parametrize('score,expected',[(0,'none'),(14.99,'low'),(15,'review'),(29.99,'review'),(30,'high'),(100,'high')])
def test_warning_boundaries(score,expected):
    assert warning_for(score,100,{})['level']==expected


def test_image_only_review_and_no_word_percentage():
    warning=warning_for(0,0,{'visual_summary':{'matched_count':1}})
    assert warning['level']=='review' and warning['text_level']=='unknown'
    assert warning['image_review'] is True


@pytest.mark.parametrize('review,high',[('0','30'),('30','30'),('50','20'),('15','101'),('bad','30')])
def test_invalid_warning_thresholds_do_not_create_checks(app,review,high):
    with app.test_client() as client:
        source(client,TEXT)
        result=post(client,'/api/check-jobs',TEXT,warning_review=review,warning_high=high)
        assert result.status_code==422
        assert client.get('/api/checks').json['total']==0


@pytest.mark.parametrize('url',['file:///etc/passwd','ftp://public.test/a','http://user:pass@example.com','http://localhost/a','http://a.local/x','https://example.com:8123/a','https://example.com/\nHost:bad'])
def test_reject_unsupported_and_private_url_forms(url):
    with pytest.raises(web.InternetError):web.normalize_url(url)


@pytest.mark.parametrize('addresses',[['127.0.0.1'],['10.1.1.1'],['169.254.169.254'],['::1'],['::ffff:127.0.0.1'],['93.184.216.34','192.168.1.2']])
def test_dns_must_resolve_only_to_public_addresses(monkeypatch,addresses):
    monkeypatch.setattr(socket,'getaddrinfo',lambda *_a,**_k:[(socket.AF_INET,socket.SOCK_STREAM,6,'',(ip,443)) for ip in addresses])
    with pytest.raises(web.InternetError):web.public_addresses('test.example',443)


def test_unicode_url_and_sample_query_limits():
    assert '%E1%BB%8D' in web.normalize_url('https://example.com/học?q=tiếng#page=7')
    text=' '.join('token'+str(index) for index in range(300))
    samples=web.query_samples(text)
    assert len(samples)==3
    assert all(len(query.split())<=18 for query in samples)
    assert all(len(query)<len(text) for query in samples)


def test_public_html_source_has_paragraphs_url_and_no_script(monkeypatch):
    body=f'<html><head><title>Sách trực tuyến</title><meta name="author" content="Tác giả mẫu"></head><body><nav>menu navigation</nav><article><p>{TEXT}</p><p>Đoạn thứ hai để xem nguồn.</p><script>secret javascript</script></article></body></html>'.encode()
    monkeypatch.setattr(web,'_request',lambda *_a,**_k:(body,{'content-type':'text/html; charset=utf-8'},'https://example.org/book'))
    value=web.fetch_source({'url':'https://example.org/book','title':''})
    assert value['reference']['title']=='Sách trực tuyến'
    assert value['reference']['author']=='Tác giả mẫu'
    assert value['reference']['url']=='https://example.org/book'
    assert 'javascript' not in value['content'] and 'navigation' not in value['content']
    assert len(value['extraction']['layout']['blocks'])==2


def test_brave_key_only_used_in_search_request_not_saved(monkeypatch):
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY','unit-test-secret')
    calls=[]
    def fake(url,**kwargs):
        calls.append((url,kwargs));return b'{"web":{"results":[{"url":"https://example.org/book","title":"Book"}]}}',{},url
    monkeypatch.setattr(web,'_request',fake)
    found=web.search_urls(['one two three four'])
    assert found==[{'url':'https://example.org/book','title':'Book'}]
    assert calls[0][1]['headers']['X-Subscription-Token']=='unit-test-secret'
    assert 'unit-test-secret' not in str(web.capability()) and 'unit-test-secret' not in str(found)


def test_redirect_to_private_address_is_rejected_before_connect(monkeypatch):
    calls=[]
    class Response:
        status=302
        def getheaders(self):return [('location','http://127.0.0.1/private')]
    class Connection:
        def __init__(self,*args,**kwargs):calls.append(args[0])
        def request(self,*_a,**_k):pass
        def getresponse(self):return Response()
        def close(self):pass
    monkeypatch.setattr(socket,'getaddrinfo',lambda host,*_a,**_k:[(2,1,6,'',('127.0.0.1' if host=='127.0.0.1' else '93.184.216.34',80))])
    monkeypatch.setattr(web.http.client,'HTTPConnection',Connection)
    with pytest.raises(web.InternetError,match='nội bộ'):web._request('http://example.org/')
    assert calls==['example.org']


def test_cancel_before_network_does_not_resolve_or_connect(monkeypatch):
    monkeypatch.setattr(socket,'getaddrinfo',lambda *_a,**_k:pytest.fail('DNS should not be called'))
    with pytest.raises(ComparisonCancelled):web._request('https://example.org',cancelled=lambda:True)


def online_source():
    return {'id':'00000000-0000-4000-8000-000000000099','filename':'Sách internet [Web]',
            'content':TEXT,'word_count':len(TEXT.split()),'assets':[],
            'reference':{'title':'Sách internet','url':'https://example.org/book','retrieved_at':'2026-11-21T01:00:00Z',
                         'file_type':'WEB','extraction':{'layout':simple_layout(TEXT,'web')}}}


def test_internet_only_job_citations_and_saved_snapshot(app,monkeypatch):
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY','fake-key-no-network')
    def discover(text,**kwargs):
        assert text==TEXT
        return [online_source()],{'enabled':True,'provider':'Brave Search','status':'completed','queries':['short phrase'],
                                 'sources':[{'title':'Sách internet','url':'https://example.org/book','retrieved_at':'2026-11-21T01:00:00Z'}],'errors':[]}
    monkeypatch.setattr('core.jobs.discover',discover)
    with app.test_client() as client:
        created=post(client,'/api/check-jobs',TEXT,min_words=4,internet_enabled='1')
        assert created.status_code==202,created.json
        done=wait(client,created.json['id']);assert done['status']=='completed',done
        saved=client.get('/api/checks/'+done['check_id']).json
        assert saved['similarity']==100 and saved['options']['corpus_count']==1
        assert saved['options']['local_corpus_count']==0
        assert saved['matches'][0]['reference']['url']=='https://example.org/book'
        assert 'fake-key-no-network' not in str(saved)
        match=saved['matches'][0]
        snapshot=client.get(f'/api/checks/{done["check_id"]}/matches/{match["id"]}/source').json
        assert snapshot['mode']=='internet' and snapshot['deleted'] is False
        assert snapshot['content']==TEXT


def test_missing_key_fails_explicitly_and_offline_never_searches(app,monkeypatch):
    monkeypatch.setattr('core.jobs.discover',lambda *_a,**_k:pytest.fail('Network discovery must stay opt-in'))
    with app.test_client() as client:
        source(client,TEXT)
        assert client.get('/api/health').json['internet']['configured'] is False
        assert post(client,'/api/check-jobs',TEXT,internet_enabled='1').status_code==422
        created=post(client,'/api/check-jobs',TEXT,min_words=4).json
        assert wait(client,created['id'])['status']=='completed'


def test_internet_only_empty_selection_does_not_include_entire_library(app,monkeypatch):
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY','fake')
    monkeypatch.setattr('core.jobs.discover',lambda *_a,**_k:([online_source()],{'enabled':True,'status':'completed','sources':[],'errors':[]}))
    with app.test_client() as client:
        source(client,TEXT)
        created=post(client,'/api/check-jobs',TEXT,min_words=4,internet_enabled='1',source_ids='[]')
        assert created.status_code==202,created.json
        completed=wait(client,created.json['id'])
        saved=client.get('/api/checks/'+completed['check_id']).json
        assert saved['options']['local_corpus_count']==0
        assert saved['options']['corpus_count']==1


def test_visual_collision_with_unrelated_ocr_text_is_not_a_match():
    from PIL import Image
    from core.media import compare_visual, fingerprint
    image=Image.new('RGB',(120,120),'white')
    # Deliberately collide the visual descriptors: OCR must reject unrelated content.
    target=fingerprint(image,'target');target.update(deviation=20,ocr_text='the public source discusses biology and human genetics in considerable detail')
    reference={**target,'digest':'different-pixels','ocr_text':'phần mềm quản lý tài liệu hỗ trợ sinh viên học tập công nghệ thông tin'}
    result=compare_visual([target],[{'id':'s','filename':'same-template.png','assets':[reference]}])
    assert result['matched_count']==0 and result['matches']==[]


def test_all_internet_sources_unavailable_does_not_claim_zero_similarity(app,monkeypatch):
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY','fake')
    monkeypatch.setattr('core.jobs.discover',lambda *_a,**_k:([],{'enabled':True,'status':'failed','error':'HTTP 429 từ nhà cung cấp'}))
    with app.test_client() as client:
        created=post(client,'/api/check-jobs',TEXT,internet_enabled='1').json
        done=wait(client,created['id'])
        assert done['status']=='failed' and '429' in done['error']
        assert client.get('/api/checks').json['total']==0


def test_cancel_internet_phase_cleans_temporary_sources(app,monkeypatch):
    monkeypatch.setenv('BRAVE_SEARCH_API_KEY','fake')
    entered=Event()
    def discover(*_args,**kwargs):
        entered.set()
        deadline=monotonic()+8
        while monotonic()<deadline:
            if kwargs['cancelled']():raise ComparisonCancelled('cancelled')
            sleep(.01)
        raise RuntimeError('cancel gate timeout')
    monkeypatch.setattr('core.jobs.discover',discover)
    with app.test_client() as client:
        source(client,TEXT)
        created=post(client,'/api/check-jobs',TEXT,internet_enabled='1').json
        assert entered.wait(3)
        assert client.get('/api/check-jobs/'+created['id']).json['phase']=='internet'
        client.post('/api/check-jobs/'+created['id']+'/cancel')
        assert wait(client,created['id'])['status']=='cancelled'
        _,sessions=app.extensions['dauvet_database']
        assert sessions().scalar(select(func.count()).select_from(CheckSource))==0
        assert sessions().scalar(select(func.count()).select_from(JobUpload))==0
        assert sessions().scalar(select(func.count()).select_from(Check))==0
