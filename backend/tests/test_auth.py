"""Authentication, object authorization and legacy-data migration acceptance tests."""
import io
from time import monotonic, sleep

import pytest
from sqlalchemy import select
from werkzeug.security import check_password_hash

from core.api import build_app
from core.models import AuthSession, Check, CheckJob, Collection, Document, QualityRun, User

PASSWORD = 'test-only-long-password-2026'


class Browser:
    def __init__(self, app):
        self.client = app.test_client()
        self.csrf = ''

    def login(self, name, password=PASSWORD):
        response = self.client.post('/api/auth/login', json={'username':name,'password':password})
        if response.status_code == 200:
            self.csrf = response.json['csrf_token']
        return response

    def post(self, path, **kwargs):
        return self.client.post(path, headers={'X-CSRF-Token':self.csrf}, **kwargs)

    def patch(self, path, **kwargs):
        return self.client.patch(path, headers={'X-CSRF-Token':self.csrf}, **kwargs)

    def delete(self, path):
        return self.client.delete(path, headers={'X-CSRF-Token':self.csrf})

    def get(self, path):
        return self.client.get(path)

    def collection(self, name='Kho riêng', shared=False):
        result = self.post('/api/collections',json={'name':name,'is_shared':shared})
        assert result.status_code == 201, result.json
        return result.json

    def upload(self, collection, text='alpha beta gamma delta epsilon zeta', name='source.txt'):
        return self.post('/api/documents',data={'collection_id':collection['id'],'files':(io.BytesIO(text.encode()),name)})

    def check(self, **extra):
        return self.post('/api/checks',data={'file':(io.BytesIO(b'alpha beta gamma delta epsilon zeta'),'target.txt'),
                                           'min_words':'4',**extra})


@pytest.fixture
def environment(tmp_path):
    app = build_app({'TESTING':True,'AUTH_ENABLED':True,'DATABASE_URL':'sqlite:///' + (tmp_path/'auth.sqlite').as_posix()})
    admin = Browser(app)
    response = admin.post('/api/auth/setup',json={'username':'admin','display_name':'Quản trị thử','password':PASSWORD})
    assert response.status_code == 200, response.json
    admin.csrf = response.json['csrf_token']
    for name in ('alice','bob'):
        assert admin.post('/api/admin/users',json={'username':name,'display_name':name,'password':PASSWORD}).status_code == 201
    alice,bob = Browser(app),Browser(app)
    assert alice.login('alice').status_code == bob.login('bob').status_code == 200
    yield app,admin,alice,bob
    app.extensions['dauvet_jobs'].shutdown();app.extensions['dauvet_quality'].shutdown()
    engine,sessions = app.extensions['dauvet_database'];sessions.remove();engine.dispose()


def test_local_demo_login_respects_accounts_and_permissions(environment):
    app, admin, *_ = environment
    app.config.update(DEMO_QUICK_LOGIN=True, DEMO_ADMIN_PASSWORD=PASSWORD, DEMO_USER_PASSWORD=PASSWORD)
    users = {}
    for role in ('admin', 'user'):
        response = admin.post('/api/admin/users', json={'username': role + '_demo', 'display_name': role,
                                                       'role': role, 'password': PASSWORD})
        assert response.status_code == 201
        users[role] = response.json
    for role in ('admin', 'user'):
        client = app.test_client()
        accounts = client.get('/api/auth/status').json['quick_login_accounts']
        assert accounts == [{'role': 'admin', 'username': 'admin_demo'}, {'role': 'user', 'username': 'user_demo'}]
        response = client.post('/api/auth/demo-login', json={'role': role, 'username': 'admin'})
        assert response.status_code == 200
        assert response.json['user']['username'] == role + '_demo'
        assert client.get('/api/admin/users').status_code == (200 if role == 'admin' else 403)
        assert client.post('/api/collections', json={'name': 'Missing CSRF'}).status_code == 403
    client = app.test_client()
    assert client.post('/api/auth/demo-login', json={'role': 'owner'}).status_code == 404
    assert client.get('/api/auth/status', environ_overrides={'REMOTE_ADDR': '192.168.1.4'}).json['quick_login_accounts'] == []
    assert client.post('/api/auth/demo-login', json={'role': 'admin'}, environ_overrides={'REMOTE_ADDR': '192.168.1.4'}).status_code == 404
    assert client.post('/api/auth/demo-login', json={'role': 'admin'}, headers={'Origin': 'https://example.com'}).status_code == 403
    app.config['DEMO_QUICK_LOGIN'] = False
    assert client.get('/api/auth/status').json['quick_login_accounts'] == []
    assert client.post('/api/auth/demo-login', json={'role': 'admin'}).status_code == 404
    app.config['DEMO_QUICK_LOGIN'] = True
    assert admin.post('/api/admin/users/' + users['user']['id'] + '/password', json={'new_password': PASSWORD + '-changed'}).status_code == 200
    assert client.post('/api/auth/demo-login', json={'role': 'user'}).status_code == 401
    assert admin.patch('/api/admin/users/' + users['admin']['id'], json={'display_name': 'Admin', 'role': 'user', 'is_active': True}).status_code == 200
    assert client.post('/api/auth/demo-login', json={'role': 'admin'}).status_code == 404
    assert admin.patch('/api/admin/users/' + users['user']['id'], json={'display_name': 'User', 'role': 'user', 'is_active': False}).status_code == 200
    assert client.post('/api/auth/demo-login', json={'role': 'user'}).status_code == 404


@pytest.mark.parametrize('path', ['/api/collections','/api/documents','/api/checks','/api/check-jobs','/api/overview',
                                  '/api/evaluation','/api/evaluation/dataset.json','/api/admin/users',
                                  '/api/checks/unknown/report.pdf','/api/checks/unknown/review/history'])
def test_anonymous_cannot_read_any_personal_or_admin_api(environment,path):
    app,*_ = environment
    assert app.test_client().get(path).status_code == 401
    assert app.test_client().get('/').status_code == 200


def test_passwords_are_hashed_and_bootstrap_cannot_repeat(environment):
    app,admin,alice,bob = environment
    assert admin.post('/api/auth/setup',json={'username':'other','display_name':'Other','password':PASSWORD}).status_code == 409
    _,sessions=app.extensions['dauvet_database']
    with sessions() as db:
        user=db.scalar(select(User).where(User.username=='alice'))
        assert user.password_hash != PASSWORD
        assert user.password_hash.startswith('scrypt:') and check_password_hash(user.password_hash,PASSWORD)
        assert all(row.id != admin.client.get_cookie('dauvet_session',path='/api').value for row in db.scalars(select(AuthSession)))
    cookie=admin.client.get_cookie('dauvet_session',path='/api')
    assert cookie.http_only and cookie.same_site == 'Strict'


def test_private_library_search_counts_and_ids_are_isolated_even_from_admin(environment):
    app,admin,alice,bob=environment
    a,b=alice.collection(),bob.collection()
    assert alice.upload(a).status_code == 201
    document=alice.get('/api/documents').json['items'][0]
    assert alice.get('/api/overview').json['documents'] == 1
    for outsider in (bob,admin):
        assert outsider.get('/api/documents?q=source').json['total'] == 0
        assert outsider.get('/api/overview').json['documents'] == 0
        assert outsider.get('/api/documents/'+document['id']).status_code == 404
        assert outsider.delete('/api/documents/'+document['id']).status_code == 404
        assert outsider.patch('/api/documents/'+document['id'],json={'title':'stolen'}).status_code == 404
        assert outsider.patch('/api/collections/'+a['id'],json={'name':'stolen'}).status_code == 404
        assert outsider.upload(a).status_code == 404
    assert alice.get('/api/documents/'+document['id']).json['content'].startswith('alpha')


def test_forged_source_selection_and_collection_move_cannot_cross_accounts(environment):
    app,admin,alice,bob=environment
    a,b=alice.collection(),bob.collection()
    doc=alice.upload(a).json['added'][0]
    assert bob.check(source_ids='["'+doc['id']+'"]').status_code == 422
    assert bob.check(source_collection_id=a['id']).status_code == 404
    own=bob.upload(b,text='a different source text entirely').json['added'][0]
    assert bob.patch('/api/documents/'+own['id'],json={'collection_id':a['id']}).status_code == 404
    assert bob.get('/api/checks').json['total'] == 0


def test_shared_sources_are_read_only_for_users_and_managed_by_admins(environment):
    app,admin,alice,bob=environment
    assert alice.post('/api/collections',json={'name':'Published','is_shared':True}).status_code == 403
    shared=admin.collection('Nguồn chung',True)
    doc=admin.upload(shared).json['added'][0]
    assert doc['publication_status'] == 'approved'
    assert doc['published_collection_id'] == shared['id']
    for user in (alice,bob):
        listed=user.get('/api/collections').json['items']
        assert any(c['id']==shared['id'] and c['is_shared'] and not c['can_write'] for c in listed)
        assert user.get('/api/documents/'+doc['id']).status_code == 200
        assert user.upload(shared).status_code == 403
        assert user.delete('/api/documents/'+doc['id']).status_code == 403
        assert user.patch('/api/documents/'+doc['id'],json={'title':'bad'}).status_code == 403
        assert user.delete('/api/collections/'+shared['id']).status_code == 403
        result=user.check(source_collection_id=shared['id'])
        assert result.status_code == 201 and result.json['similarity'] == 100
    edited=admin.patch('/api/documents/'+doc['id'],json={'title':'New title'})
    assert edited.status_code == 200
    assert edited.json['publication_status'] == 'approved'
    assert edited.json['published_collection_id'] == shared['id']
    assert bob.get('/api/documents/'+doc['id']).json['title'] == 'New title'
    assert alice.get('/api/checks').json['total'] == bob.get('/api/checks').json['total'] == 1
    assert admin.get('/api/checks').json['total'] == 0


def test_history_report_source_and_review_endpoints_check_owner(environment):
    app,admin,alice,bob=environment
    group=alice.collection();source=alice.upload(group).json['added'][0]
    cid=alice.check().json['id'];result=alice.get('/api/checks/'+cid).json
    mid=result['matches'][0]['id']
    paths=[f'/api/checks/{cid}',f'/api/checks/{cid}/report.pdf',f'/api/checks/{cid}/review',
           f'/api/checks/{cid}/review/history',f'/api/checks/{cid}/matches/{mid}/source']
    for outsider in (admin,bob):
        for path in paths:
            assert outsider.get(path).status_code == 404
        assert outsider.post(f'/api/checks/{cid}/review',json={'version':0,'action':'rules','rules':{}}).status_code == 404
        assert outsider.delete(f'/api/checks/{cid}').status_code == 404
    assert alice.get(f'/api/checks/{cid}/report.pdf').data.startswith(b'%PDF-')
    assert alice.delete('/api/documents/'+source['id']).status_code == 200
    assert alice.get(paths[-1]).json['content'].startswith('alpha')
    assert bob.get(paths[-1]).status_code == 404


def test_job_owner_survives_background_completion_and_blocks_foreign_cancel(environment):
    app,admin,alice,bob=environment
    group=alice.collection();alice.upload(group)
    response=alice.post('/api/check-jobs',data={'file':(io.BytesIO(b'alpha beta gamma delta epsilon zeta'),'job.txt'),'min_words':'4'})
    assert response.status_code == 202,response.json
    jid=response.json['id']
    for outsider in (admin,bob):
        assert outsider.get('/api/check-jobs/'+jid).status_code == 404
        assert outsider.post('/api/check-jobs/'+jid+'/cancel').status_code == 404
        assert outsider.get('/api/check-jobs').json['items'] == []
    deadline=monotonic()+10
    while monotonic()<deadline:
        job=alice.get('/api/check-jobs/'+jid).json
        if job['status'] not in ('queued','running','cancelling'):break
        sleep(.02)
    assert job['status']=='completed',job
    assert alice.get('/api/checks/'+job['check_id']).status_code == 200
    assert bob.get('/api/checks/'+job['check_id']).status_code == 404


def test_quality_run_visibility_and_cancel_are_private(environment):
    app,admin,alice,bob=environment
    _,sessions=app.extensions['dauvet_database']
    with sessions() as db, db.begin():
        aid=db.scalar(select(User.id).where(User.username=='alice'))
        run=QualityRun(owner_id=aid,status='failed',total=56);db.add(run);db.flush();rid=run.id
    assert any(row['id']==rid for row in alice.get('/api/evaluation').json['runs'])
    assert bob.get('/api/evaluation').json['runs'] == []
    for path in (f'/api/evaluation/runs/{rid}',f'/api/evaluation/runs/{rid}/report.json'):
        assert bob.get(path).status_code == 404
    assert bob.post(f'/api/evaluation/runs/{rid}/cancel').status_code == 404


def test_csrf_cross_origin_and_logout_revoke_session(environment):
    app,admin,alice,bob=environment
    assert alice.client.post('/api/collections',json={'name':'No CSRF'}).status_code == 403
    assert alice.client.post('/api/collections',json={'name':'Bad CSRF'},headers={'X-CSRF-Token':'bad'}).status_code == 403
    assert alice.client.post('/api/collections',json={'name':'Cross origin'},headers={'X-CSRF-Token':alice.csrf,'Origin':'https://evil.example'}).status_code == 403
    assert app.test_client().post('/api/auth/login',data={'username':'alice','password':PASSWORD}).status_code == 415
    raw=alice.client.get_cookie('dauvet_session',path='/api').value
    assert alice.post('/api/auth/logout').status_code == 200
    replay=app.test_client();replay.set_cookie('dauvet_session',raw,path='/api')
    assert replay.get('/api/documents').status_code == 401


def test_password_change_revokes_other_sessions_and_requires_current_password(environment):
    app,admin,alice,bob=environment
    second=Browser(app);assert second.login('alice').status_code == 200
    new='new-test-only-password-2026'
    assert alice.post('/api/auth/password',json={'current_password':'wrong','new_password':new}).status_code == 422
    changed=alice.post('/api/auth/password',json={'current_password':PASSWORD,'new_password':new})
    assert changed.status_code == 200;alice.csrf=changed.json['csrf_token']
    assert alice.get('/api/documents').status_code == 200
    assert second.get('/api/documents').status_code == 401
    assert Browser(app).login('alice').status_code == 401
    assert Browser(app).login('alice',new).status_code == 200


def test_admin_user_management_lock_reset_and_privilege_changes(environment):
    app,admin,alice,bob=environment
    assert alice.get('/api/admin/users').status_code == 403
    assert alice.post('/api/admin/users',json={}).status_code == 403
    rows=admin.get('/api/admin/users').json['items'];aid=next(u['id'] for u in rows if u['username']=='alice')
    own=next(u['id'] for u in rows if u['username']=='admin')
    assert admin.patch('/api/admin/users/'+own,json={'is_active':False}).status_code == 422
    assert admin.patch('/api/admin/users/'+own,json={'role':'user'}).status_code == 422
    assert admin.patch('/api/admin/users/'+aid,json={'is_active':False}).status_code == 200
    assert alice.get('/api/documents').status_code == 401
    assert Browser(app).login('alice').status_code == 401
    assert admin.patch('/api/admin/users/'+aid,json={'is_active':True}).status_code == 200
    assert admin.post('/api/admin/users/'+aid+'/password',json={'new_password':'reset-test-password-2026'}).status_code == 200
    assert Browser(app).login('alice','reset-test-password-2026').status_code == 200
    assert admin.patch('/api/admin/users/'+aid,json={'role':'admin'}).status_code == 200
    assert Browser(app).login('alice','reset-test-password-2026').json['user']['role'] == 'admin'


def test_failed_login_is_rate_limited(environment):
    app,*_=environment
    stranger=Browser(app)
    for _ in range(8):
        assert stranger.login('missing','wrong').status_code == 401
    assert stranger.login('missing','wrong').status_code == 429


def test_setup_claims_legacy_data_without_publishing_or_losing_it(tmp_path):
    app=build_app({'TESTING':True,'AUTH_ENABLED':True,'DATABASE_URL':'sqlite:///'+(tmp_path/'legacy.sqlite').as_posix()})
    _,sessions=app.extensions['dauvet_database']
    with sessions() as db, db.begin():
        group=Collection(name='Kho cũ',name_key='kho cũ');db.add(group);db.flush();gid=group.id
        db.add(Document(collection_id=gid,filename='old.txt',file_type='TXT',size_bytes=4,sha256='x'*64,
                        content='alpha beta gamma delta',word_count=4))
        check=Check(filename='old-check.txt',content='alpha beta gamma delta',word_count=4,covered_words=0,
                    similarity=0,source_count=0,match_count=0,options={});db.add(check);db.flush();cid=check.id
    admin=Browser(app)
    result=admin.post('/api/auth/setup',json={'username':'firstadmin','display_name':'Quản trị','password':PASSWORD})
    assert result.status_code == 200;admin.csrf=result.json['csrf_token']
    assert admin.get('/api/documents').json['total'] == 1
    assert admin.get('/api/checks/'+cid).status_code == 200
    assert admin.get('/api/collections').json['items'][0]['is_shared'] is False
    assert admin.post('/api/admin/users',json={'username':'newuser','display_name':'New','password':PASSWORD}).status_code == 201
    newcomer=Browser(app);newcomer.login('newuser')
    assert newcomer.get('/api/documents').json['total'] == 0
    assert newcomer.get('/api/checks/'+cid).status_code == 404
    app.extensions['dauvet_jobs'].shutdown();app.extensions['dauvet_quality'].shutdown();sessions.remove()
    engine=app.extensions['dauvet_database'][0];engine.dispose()
