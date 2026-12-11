from io import BytesIO
import json
from threading import Event
from time import monotonic, sleep

import pytest
from sqlalchemy import func, select

from core.api import build_app
from core.matcher import ComparisonCancelled
from core.models import CheckJob, CheckSource


@pytest.fixture
def app(tmp_path):
    application = build_app({'TESTING': True, 'DATABASE_URL': 'sqlite:///' + (tmp_path / 'jobs.sqlite').as_posix()})
    yield application
    application.extensions['dauvet_jobs'].shutdown()
    engine, sessions = application.extensions['dauvet_database']
    sessions.remove()
    engine.dispose()


def post(client, url, text, **options):
    return client.post(url, data={'file': (BytesIO(text.encode()), 'target.txt'), **options}, content_type='multipart/form-data')


def seed(client):
    identifiers = []
    groups = client.get('/api/collections').json['items']
    group_id = groups[0]['id'] if groups else client.post('/api/collections',json={'name':'Kho test'}).json['id']
    for name, text in [('a.txt', 'a b c d e f'), ('b.txt', 'e f g h')]:
        result = client.post('/api/documents', data={'file': (BytesIO(text.encode()), name), 'collection_id':group_id}, content_type='multipart/form-data')
        identifiers.append(result.json['added'][0]['id'])
    return identifiers


def wait_for(client, identifier, statuses=('completed', 'cancelled', 'failed')):
    deadline = monotonic() + 8
    while monotonic() < deadline:
        job = client.get('/api/check-jobs/' + identifier).json
        if job['status'] in statuses:
            return job
        sleep(.01)
    pytest.fail(f'Job {identifier} did not reach {statuses}: {job}')


@pytest.fixture
def gate(monkeypatch):
    import core.jobs as jobs
    original = jobs.compare
    started, release = Event(), Event()

    def controlled(*args, **kwargs):
        started.set()
        deadline = monotonic() + 8
        while not release.wait(.01):
            if kwargs['is_cancelled']():
                raise ComparisonCancelled('cancelled')
            if monotonic() > deadline:
                raise RuntimeError('Test gate timed out')
        return original(*args, **kwargs)

    monkeypatch.setattr(jobs, 'compare', controlled)
    yield started, release
    release.set()


def test_sync_entry_point_selects_only_requested_sources(app):
    with app.test_client() as client:
        a, b = seed(client)
        result = post(client, '/api/checks', 'a b c d e f g h i j', min_words='4', source_ids=json.dumps([a]))
        assert result.status_code == 201
        detail = client.get('/api/checks/' + result.json['id']).json
        assert detail['similarity'] == 60
        assert detail['options']['corpus_count'] == 1
        assert detail['options']['total_corpus_count'] == 2
        assert [row['id'] for row in detail['options']['selected_sources']] == [a]
        assert detail['sources'][0]['source_key'] == a


@pytest.mark.parametrize('value', ['[]', '{}', 'not json', '[123]', '["missing"]'])
def test_invalid_source_selection_rejected(app, value):
    with app.test_client() as client:
        seed(client)
        assert post(client, '/api/check-jobs', 'a b c d e f', source_ids=value).status_code == 422
        assert client.get('/api/check-jobs').json['items'] == []


def test_async_progress_and_full_snapshot_survive_source_deletion(app):
    with app.test_client() as client:
        a, b = seed(client)
        submitted = post(client, '/api/check-jobs', 'a b c d e f g h i j', min_words='4', source_ids=json.dumps([a]))
        assert submitted.status_code == 202
        job = wait_for(client, submitted.json['id'])
        assert job['status'] == 'completed', job
        assert job['processed_sources'] == job['total_sources'] == 1
        assert job['progress'] == 100
        assert job['source_selection'] == 'selected'
        assert job['source_word_count'] == 6
        assert 'selected_sources' not in job
        resumed = client.get('/api/check-jobs/' + job['id'] + '?include_sources=1').json
        assert [source['id'] for source in resumed['selected_sources']] == [a]
        check = client.get('/api/checks/' + job['check_id']).json
        assert check['similarity'] == 60
        match = check['matches'][0]
        url = f"/api/checks/{check['id']}/matches/{match['id']}/source"
        assert client.get(url).json['content'] == 'a b c d e f'
        client.delete('/api/documents/' + a)
        archived = client.get(url).json
        assert archived['mode'] == 'snapshot'
        assert archived['content_offset'] == 0
        assert archived['deleted'] is True
        assert archived['content'] == 'a b c d e f'
        assert client.post('/api/check-jobs/' + job['id'] + '/cancel').json['status'] == 'completed'
        assert client.delete('/api/checks/' + check['id']).status_code == 200
        assert client.get('/api/check-jobs/' + job['id']).json['check_id'] is None


@pytest.mark.parametrize('text,word_count', [('a', 1), ('a b', 2)])
def test_async_short_text_returns_zero_with_valid_sources(app, text, word_count):
    with app.test_client() as client:
        seed(client)
        submitted = post(client, '/api/check-jobs', text)
        assert submitted.status_code == 202
        job = wait_for(client, submitted.json['id'])
        assert job['status'] == 'completed', job
        check = client.get('/api/checks/' + job['check_id']).json
        assert check['word_count'] == word_count
        assert check['similarity'] == 0
        assert check['options']['corpus_count'] == 2


def test_async_check_in_empty_collection_completes_with_zero_sources(app):
    with app.test_client() as client:
        seed(client)
        empty = client.post('/api/collections', json={'name': 'Kho rỗng'}).json
        submitted = post(client, '/api/check-jobs', 'a b c d e f', source_collection_id=empty['id'])
        assert submitted.status_code == 202
        job = wait_for(client, submitted.json['id'])
        assert job['status'] == 'completed', job
        assert job['processed_sources'] == job['total_sources'] == 0
        assert job['progress'] == 100
        check = client.get('/api/checks/' + job['check_id']).json
        assert check['similarity'] == 0
        assert check['matches'] == []
        assert check['options']['total_corpus_count'] == 2


def test_default_all_sources_preserves_union_rate(app):
    with app.test_client() as client:
        seed(client)
        submitted = post(client, '/api/check-jobs', 'a b c d e f g h i j', min_words='4')
        job = wait_for(client, submitted.json['id'])
        assert job['status'] == 'completed', job
        assert job['total_sources'] == 2
        assert client.get('/api/checks/' + job['check_id']).json['similarity'] == 80


def test_cancel_running_job_stops_worker_and_discards_partial_result(app, gate):
    started, release = gate
    with app.test_client() as client:
        seed(client)
        submitted = post(client, '/api/check-jobs', 'a b c d e f g h i j', min_words='4').json
        assert started.wait(3)
        response = client.post('/api/check-jobs/' + submitted['id'] + '/cancel')
        assert response.json['status'] == 'cancelling'
        job = wait_for(client, submitted['id'])
        assert job['status'] == 'cancelled'
        assert job['check_id'] is None
        assert client.get('/api/checks').json['total'] == 0
        assert client.post('/api/check-jobs/' + submitted['id'] + '/cancel').json['status'] == 'cancelled'
    with app.extensions['dauvet_jobs'].sessions() as db:
        assert db.scalar(select(func.count()).select_from(CheckSource)) == 0
        assert db.get(CheckJob, submitted['id']).content == ''


def test_queued_job_can_be_cancelled_without_affecting_running_job(app, gate):
    started, release = gate
    with app.test_client() as client:
        seed(client)
        first = post(client, '/api/check-jobs', 'a b c d e f g h i j', min_words='4').json
        assert started.wait(3)
        second = post(client, '/api/check-jobs', 'a b c d e f g h i j', min_words='4').json
        assert second['status'] == 'queued'
        assert client.post('/api/check-jobs/' + second['id'] + '/cancel').json['status'] == 'cancelled'
        release.set()
        assert wait_for(client, first['id'])['status'] == 'completed'
        assert wait_for(client, second['id'])['status'] == 'cancelled'
        assert client.get('/api/checks').json['total'] == 1


def test_deleting_source_during_comparison_keeps_snapshots_and_foreign_keys_valid(app, gate):
    started, release = gate
    with app.test_client() as client:
        a, b = seed(client)
        submitted = post(client, '/api/check-jobs', 'a b c d e f g h i j', min_words='4').json
        assert started.wait(3)
        assert client.delete('/api/documents/' + a).status_code == 200
        release.set()
        job = wait_for(client, submitted['id'])
        assert job['status'] == 'completed', job
        check = client.get('/api/checks/' + job['check_id']).json
        assert check['similarity'] == 80
        deleted = next(match for match in check['matches'] if match['source_key'] == a)
        assert deleted['document_id'] is None


def test_interrupted_job_is_marked_failed_on_restart(app):
    jobs = app.extensions['dauvet_jobs']
    with jobs.sessions.begin() as db:
        job = CheckJob(filename='interrupted.txt', content='a b c d', options={'min_words': 4}, total_sources=1, status='running')
        db.add(job)
        db.flush()
        identifier = job.id
    from core.jobs import CheckJobs
    from threading import RLock
    recovered = CheckJobs(app.extensions['dauvet_database'][0], RLock())
    try:
        assert recovered.get(identifier)['status'] == 'failed'
        with recovered.sessions() as db:
            assert db.get(CheckJob, identifier).content == ''
    finally:
        recovered.shutdown()


def test_queue_limit_rejects_extra_job_and_cleans_up_cancelled_snapshots(app, gate):
    started, release = gate
    with app.test_client() as client:
        seed(client)
        identifiers = []
        for _ in range(4):
            result = post(client, '/api/check-jobs', 'a b c d e f', min_words='4')
            assert result.status_code == 202
            identifiers.append(result.json['id'])
        assert post(client, '/api/check-jobs', 'a b c d e f').status_code == 422
        for identifier in identifiers:
            client.post('/api/check-jobs/' + identifier + '/cancel')
        release.set()
        assert all(wait_for(client, identifier)['status'] == 'cancelled' for identifier in identifiers)
        assert client.get('/api/checks').json['total'] == 0


def test_failure_does_not_save_incomplete_history(app, monkeypatch):
    def fail(*args, **kwargs):
        from core.matcher import ComparisonError
        raise ComparisonError('Test resource limit')
    monkeypatch.setattr('core.jobs.compare', fail)
    with app.test_client() as client:
        seed(client)
        result = post(client, '/api/check-jobs', 'a b c d e f', min_words='4')
        job = wait_for(client, result.json['id'])
        assert job['status'] == 'failed'
        assert job['error'] == 'Test resource limit'
        assert client.get('/api/checks').json['total'] == 0


def test_old_results_fall_back_to_live_source_or_saved_excerpt(app):
    from sqlalchemy import delete
    with app.test_client() as client:
        a, b = seed(client)
        result = post(client, '/api/checks', 'a b c d e f', min_words='4')
        check = client.get('/api/checks/' + result.json['id']).json
        match = next(item for item in check['matches'] if item['source_key'] == a)
        with app.extensions['dauvet_jobs'].sessions.begin() as db:
            db.execute(delete(CheckSource).where(CheckSource.check_id == check['id']))
        url = f"/api/checks/{check['id']}/matches/{match['id']}/source"
        assert client.get(url).json['mode'] == 'library'
        client.delete('/api/documents/' + a)
        old = client.get(url).json
        assert old['mode'] == 'excerpt'
        assert old['content'] == match['source_excerpt']
        assert client.get('/api/checks/wrong/matches/' + match['id'] + '/source').status_code == 404


def test_cancellation_checkpoint_stops_inside_repetitive_extension():
    from core.matcher import compare
    calls = 0
    def cancel():
        nonlocal calls
        calls += 1
        return calls >= 6
    with pytest.raises(ComparisonCancelled):
        compare('a ' * 2000, [{'id':'s', 'filename':'s', 'content':'a ' * 2000}],
                4, is_cancelled=cancel)
    assert calls == 6


def test_cancel_after_computation_before_commit_still_discards_result(app, monkeypatch):
    import core.jobs as jobs
    original = jobs.compare
    computed, release = Event(), Event()

    def pause_before_return(*args, **kwargs):
        result = original(*args, **kwargs)
        computed.set()
        assert release.wait(4)
        return result

    monkeypatch.setattr(jobs, 'compare', pause_before_return)
    try:
        with app.test_client() as client:
            seed(client)
            job = post(client, '/api/check-jobs', 'a b c d e f g h i j', min_words='4').json
            assert computed.wait(4)
            assert client.post('/api/check-jobs/' + job['id'] + '/cancel').json['status'] == 'cancelling'
            release.set()
            assert wait_for(client, job['id'])['status'] == 'cancelled'
            assert client.get('/api/checks').json['total'] == 0
    finally:
        release.set()
