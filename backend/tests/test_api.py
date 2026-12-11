"""Flask integration tests; skipped only when Flask is not installed in the test environment."""
import io
import pytest
flask = pytest.importorskip('flask')

from core.api import build_app


@pytest.fixture
def client(tmp_path, monkeypatch):
    dburl = 'sqlite:///' + str(tmp_path / 'integration.sqlite3')
    monkeypatch.setenv('DATABASE_URL', dburl)
    app = build_app({'TESTING': True})
    with app.test_client() as client:
        yield client


def post_file(client,route,name,text,field='file',extra=None):
    form={field:(io.BytesIO(text.encode('utf-8')),name)}
    if route == '/api/documents':
        groups = client.get('/api/collections').json['items']
        form['collection_id'] = groups[0]['id'] if groups else client.post('/api/collections',json={'name':'Kho test'}).json['id']
    if extra: form.update(extra)
    return client.post(route,data=form,content_type='multipart/form-data')


def test_full_workflow_and_history_survives_source_deletion(client):
    s = 'văn bản này có đoạn giống hoàn toàn với nhiều tài liệu nguồn khác nhau'
    ref = post_file(client,'/api/documents','source.txt',s,'files')
    assert ref.status_code==201, ref.get_json()
    doc_id=ref.get_json()['added'][0]['id']
    dupe = post_file(client,'/api/documents','same.txt',s,'files')
    assert len(dupe.get_json()['skipped'])==1
    check=post_file(client,'/api/checks','checked.txt',s,'file',{'min_words':'6'})
    assert check.status_code==201,check.get_json()
    cid=check.get_json()['id']
    output=client.get(f'/api/checks/{cid}').get_json()
    assert output['similarity']==100
    assert output['source_count']==1
    assert output['matches'][0]['source_name']=='source.txt'
    assert client.get(f'/api/checks/{cid}/report.pdf').data[:5]==b'%PDF-'
    assert client.delete(f'/api/documents/{doc_id}').status_code==200
    old=client.get(f'/api/checks/{cid}').get_json()
    assert old['similarity']==100
    assert old['matches'][0]['source_excerpt']
    assert old['sources'][0]['name']=='source.txt'
    assert client.delete(f'/api/checks/{cid}').status_code==200
    assert client.get(f'/api/checks/{cid}').status_code==404


def test_empty_library_and_validation(client):
    check=post_file(client,'/api/checks','checked.txt','tôi kiểm tra văn bản hợp lệ')
    assert check.status_code == 201
    result = client.get('/api/checks/' + check.json['id']).json
    assert result['similarity'] == 0
    assert result['word_count'] == 7
    assert result['matches'] == []
    assert result['options']['corpus_count'] == 0
    assert client.get('/api/health').get_json()['status']=='ok'
    assert client.get('/api/overview').get_json()['documents']==0


@pytest.mark.parametrize('text,word_count', [('văn', 1), ('văn bản', 2)])
def test_short_text_is_accepted_and_compared(client, text, word_count):
    source = post_file(client, '/api/documents', 'source.txt', 'văn bản nguồn hợp lệ', 'files')
    assert source.status_code == 201
    check = post_file(client, '/api/checks', 'checked.txt', text)
    assert check.status_code == 201
    result = client.get('/api/checks/' + check.json['id']).json
    assert result['word_count'] == word_count
    assert result['similarity'] == 0
    assert result['matches'] == []
    assert result['options']['corpus_count'] == 1


def test_text_without_words_is_rejected_even_in_empty_library(client):
    check = post_file(client, '/api/checks', 'punctuation.txt', '...?!')
    assert check.status_code == 422
    assert client.get('/api/checks').json['total'] == 0


def test_cors_restriction(client):
    good=client.get('/api/health',headers={'Origin':'http://127.0.0.1:5173'})
    assert good.headers.get('Access-Control-Allow-Origin')=='http://127.0.0.1:5173'
    bad=client.get('/api/health',headers={'Origin':'https://untrusted.test'})
    assert 'Access-Control-Allow-Origin' not in bad.headers
