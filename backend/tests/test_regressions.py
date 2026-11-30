from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import random
import unicodedata

import pytest

from core.api import build_app
from core.matcher import compare, tokenize, ComparisonError


def source(text, identifier='source'):
    return {'id': identifier, 'filename': identifier + '.txt', 'content': text}


@pytest.mark.parametrize('target_form,source_form', [('NFC', 'NFD'), ('NFD', 'NFC'), ('NFD', 'NFD')])
def test_canonical_unicode_and_original_offsets(target_form, source_form):
    text = 'người học đang nghiên cứu về văn bản tiếng Việt'
    target = '😀 ' + unicodedata.normalize(target_form, text)
    reference = '📚 ' + unicodedata.normalize(source_form, text)
    result = compare(target, [source(reference)], 4)
    assert result['similarity'] == 100
    assert result['word_count'] == 10
    match = result['matches'][0]
    assert target[match['start_char']:match['end_char']] == target[2:]
    assert reference[match['source_start_char']:match['source_end_char']] == reference[2:]


def test_nfc_does_not_fold_compatibility_characters():
    assert tokenize('Ａ')[0].value != tokenize('A')[0].value


def test_token_cache_does_not_share_mutable_lists():
    tokens = tokenize('một hai ba bốn năm sáu')
    tokens.clear()
    assert len(tokenize('một hai ba bốn năm sáu')) == 6


def test_internal_punctuation_is_a_word_separator():
    result = compare('học-tập kiểm_tra nội/dung', [source('học tập kiểm tra nội dung')], 4)
    assert result['similarity'] == 100
    assert result['word_count'] == 6


@pytest.mark.parametrize('file_type', ['DOCX', 'PDF'])
def test_uploaded_document_formats_work_through_comparison(application, file_type):
    from docx import Document
    import fitz
    text = 'alpha beta gamma delta epsilon zeta'
    if file_type == 'DOCX':
        document = Document()
        document.add_paragraph(text)
        buffer = BytesIO()
        document.save(buffer)
        raw = buffer.getvalue()
    else:
        with fitz.open() as document:
            document.new_page().insert_text((50, 60), text)
            raw = document.tobytes()
    with application.test_client() as client:
        result = client.post('/api/documents', data={'file': (BytesIO(raw), 'source.' + file_type.lower()), 'collection_id':application.config['TEST_COLLECTION_ID']},
                             content_type='multipart/form-data')
        assert result.status_code == 201
        assert result.json['added'][0]['file_type'] == file_type
        result = upload(client, '/api/checks', text, min_words='4')
        assert result.status_code == 201
        assert result.json['similarity'] == 100


def test_repetitive_text_no_longer_exhausts_interior_candidate_limit():
    result = compare('a ' * 500, [source('a ' * 500)], 8)
    assert result['covered_words'] == 500
    assert result['similarity'] == 100
    assert result['match_count'] == 985


def test_safety_limit_never_returns_partial_percentage(monkeypatch):
    monkeypatch.setattr('core.matcher.MAX_EXTENSION_STEPS', 5)
    with pytest.raises(ComparisonError):
        compare('a ' * 30, [source('a ' * 30)], 4)


def test_optimized_matches_agree_with_independent_brute_force():
    rng = random.Random(2026)
    for _ in range(150):
        target = [rng.choice('abc') for _ in range(rng.randint(4, 25))]
        reference = [rng.choice('abc') for _ in range(rng.randint(4, 25))]
        minimum = rng.randint(4, 8)
        expected = set()
        for i in range(len(target)):
            for j in range(len(reference)):
                if i and j and target[i-1] == reference[j-1]:
                    continue
                length = 0
                while i+length < len(target) and j+length < len(reference) and target[i+length] == reference[j+length]:
                    length += 1
                if length >= minimum:
                    expected.add((i, i+length, 2*j, 2*(j+length)-1))
        result = compare(' '.join(target), iter([source(' '.join(reference))]), minimum)
        actual = {(m['start_token'], m['end_token'], m['source_start_char'], m['source_end_char']) for m in result['matches']}
        assert actual == expected
        covered = {position for start, end, _, _ in expected for position in range(start, end)}
        assert result['covered_words'] == len(covered)


@pytest.fixture
def application(tmp_path):
    app = build_app({'TESTING': True, 'DATABASE_URL': 'sqlite:///' + (tmp_path / 'app.sqlite').as_posix()})
    with app.test_client() as client:
        app.config['TEST_COLLECTION_ID'] = client.post('/api/collections',json={'name':'Kho test'}).json['id']
    yield app
    app.extensions['dauvet_jobs'].shutdown()
    engine, sessions = app.extensions['dauvet_database']
    sessions.remove()
    engine.dispose()


def upload(client, route, text, name='file.txt', **options):
    if route == '/api/documents':
        options['collection_id'] = client.application.config['TEST_COLLECTION_ID']
    return client.post(route, data={'file': (BytesIO(text.encode('utf-8')), name), **options}, content_type='multipart/form-data')


def test_browser_entry_point_and_static_modules(application):
    with application.test_client() as client:
        assert b'<html lang="vi">' in client.get('/').data
        assert client.get('/js/result.js').status_code == 200
        assert client.get('/assets/styles.css').status_code == 200
        assert client.get('/../.env').status_code == 404


def test_cross_origin_requests_cannot_mutate_library(application):
    with application.test_client() as client:
        result = client.post('/api/documents', data={'file': (BytesIO(b'one two three four'), 'source.txt')},
                             headers={'Origin': 'https://untrusted.test'}, content_type='multipart/form-data')
        assert result.status_code == 403
        assert client.get('/api/documents').json['total'] == 0
        assert client.get('/api/health', headers={'Host': 'untrusted.test'}).status_code == 400


def test_unicode_history_snapshot_and_parameters(application):
    original = 'người học đang nghiên cứu về văn bản tiếng Việt'
    with application.test_client() as client:
        doc = upload(client, '/api/documents', original).json['added'][0]
        result = upload(client, '/api/checks', '😀 ' + unicodedata.normalize('NFD', original), min_words='4')
        assert result.status_code == 201
        identifier = result.json['id']
        check = client.get('/api/checks/' + identifier).json
        assert check['similarity'] == 100
        assert check['options']['normalization'] == 'NFC'
        assert check['options']['corpus_count'] == 1
        assert check['options']['elapsed_ms'] >= 0
        assert client.delete('/api/documents/' + doc['id']).status_code == 200
        archived = client.get('/api/checks/' + identifier).json
        assert archived['matches'][0]['document_id'] is None
        assert archived['matches'][0]['source_excerpt'] == original
        assert client.get('/api/checks/' + identifier + '/report.pdf').data.startswith(b'%PDF-')


def test_concurrent_upload_is_deduplicated(application):
    def add(_):
        with application.test_client() as client:
            result = upload(client, '/api/documents', 'một hai ba bốn năm sáu')
            assert result.status_code == 201
            return len(result.json['added'])
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert sum(pool.map(add, range(8))) == 1
    with application.test_client() as client:
        assert client.get('/api/documents').json['total'] == 1


def test_invalid_batch_is_atomic(application):
    with application.test_client() as client:
        result = client.post('/api/documents', data={'collection_id':application.config['TEST_COLLECTION_ID'], 'files': [
            (BytesIO(b'one two three four'), 'valid.txt'),
            (BytesIO(b'not a document'), 'invalid.docx'),
        ]}, content_type='multipart/form-data')
        assert result.status_code == 422
        assert client.get('/api/documents').json['total'] == 0


def test_comparison_error_does_not_create_history(application, monkeypatch):
    with application.test_client() as client:
        upload(client, '/api/documents', 'a ' * 30)
        monkeypatch.setattr('core.matcher.MAX_MATCHES', 1)
        assert upload(client, '/api/checks', 'a ' * 30).status_code == 422
        assert client.get('/api/checks').json['total'] == 0


def test_existing_history_survives_application_restart(application):
    from core.models import Check
    with application.test_client() as client:
        upload(client, '/api/documents', 'một hai ba bốn năm sáu')
        identifier = upload(client, '/api/checks', 'một hai ba bốn năm sáu', min_words='4').json['id']
    _, sessions = application.extensions['dauvet_database']
    with sessions() as db:
        old = db.get(Check, identifier)
        old.options = {'min_words': 4, 'method': 'exact_word_ngram_union_v1'}
        db.commit()
    restarted = build_app({'TESTING': True, 'DATABASE_URL': application.config['DATABASE_URL']})
    try:
        with restarted.test_client() as client:
            result = client.get('/api/checks/' + identifier)
            assert result.status_code == 200
            assert result.json['similarity'] == 100
            assert result.json['options']['method'] == 'exact_word_ngram_union_v1'
            assert client.get('/api/checks/' + identifier + '/report.pdf').data.startswith(b'%PDF-')
    finally:
        engine, sessions = restarted.extensions['dauvet_database']
        sessions.remove()
        engine.dispose()
