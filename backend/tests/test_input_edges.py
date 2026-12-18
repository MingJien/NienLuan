"""Invalid metadata and extreme pagination must return validation, never server errors."""
import io

import pytest

from core.api import build_app


@pytest.fixture
def edge_client(tmp_path):
    app = build_app({'TESTING': True, 'DATABASE_URL': 'sqlite:///' + (tmp_path / 'edges.sqlite').as_posix()})
    with app.test_client() as client:
        yield client
    app.extensions['dauvet_jobs'].shutdown()
    app.extensions['dauvet_quality'].shutdown()
    engine, sessions = app.extensions['dauvet_database']
    sessions.remove()
    engine.dispose()


@pytest.mark.parametrize('year', ['²', '1' * 5000])
def test_invalid_year_is_validation_error_and_leaves_document_unchanged(edge_client, year):
    collection = edge_client.post('/api/collections', json={'name': 'Metadata'}).json
    document = edge_client.post('/api/documents', data={
        'collection_id': collection['id'], 'files': (io.BytesIO(b'alpha beta gamma delta'), 'source.txt')
    }).json['added'][0]
    response = edge_client.patch('/api/documents/' + document['id'], json={'publication_year': year})
    assert response.status_code == 422
    current = edge_client.get('/api/documents/' + document['id']).json
    assert current['publication_year'] is None
    assert current['revision'] == document['revision']


@pytest.mark.parametrize('path', ['/api/documents', '/api/checks', 'review-history'])
def test_extreme_page_does_not_overflow_database(edge_client, path):
    if path == 'review-history':
        result = edge_client.post('/api/checks', data={
            'file': (io.BytesIO(b'alpha beta gamma delta'), 'target.txt'), 'min_words': '4'
        })
        assert result.status_code == 201
        path = '/api/checks/' + result.json['id'] + '/review/history'
    response = edge_client.get(path, query_string={'page': str(10 ** 100)})
    assert response.status_code == 200
    assert response.json['items'] == []
    assert response.json['page'] <= 100000
