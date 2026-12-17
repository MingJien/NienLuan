"""Real authorization and publication-state acceptance tests (temporary databases)."""
import io
from hashlib import sha256

from sqlalchemy import delete, func, select

from core.models import CheckSource, Document, DocumentFile, User
from test_auth import environment, Browser, PASSWORD  # Shared fixture enables authentication explicitly.
from test_jobs import wait_for


def upload(browser, collection, *, visibility='private', name='paper.txt', text='alpha beta gamma delta epsilon zeta'):
    return browser.post('/api/documents', data={'collection_id': collection['id'], 'visibility': visibility,
                         'files': (io.BytesIO(text.encode()), name)})


def approve(admin, document, collection):
    return admin.post('/api/admin/documents/'+document['id']+'/review', json={
        'revision': document['revision'], 'decision': 'approve', 'collection_id': collection['id'], 'note': 'Đã xem nội dung'})


def test_management_lists_every_upload_and_filters_by_actual_uploader(environment):
    app,admin,alice,bob=environment
    own=admin.collection('Admin riêng');private=alice.collection('Cá nhân An')
    first=upload(admin,own).json['added'][0];second=upload(alice,private).json['added'][0]
    listing=admin.get('/api/admin/documents').json
    assert listing['total']==2 and listing['counts']=={'admin':1,'user':1,'pending':0}
    assert admin.get('/api/admin/documents?uploader_role=admin').json['items'][0]['id']==first['id']
    assert admin.get('/api/admin/documents?uploader_role=user&q=alice').json['items'][0]['id']==second['id']
    assert admin.get('/api/admin/documents?uploader_id='+second['uploader_id']).json['total']==1
    detail=admin.get('/api/admin/documents/'+second['id'])
    assert detail.status_code==200 and detail.json['content'].startswith('alpha')
    assert detail.json['uploader_username']=='alice' and detail.json['visibility']=='private'
    # Expanded administrator rights apply through the explicit management API.
    assert admin.get('/api/documents/'+second['id']).status_code==404
    for user in (alice,bob):
        assert user.get('/api/admin/documents').status_code==403
        assert user.get('/api/admin/documents/'+second['id']).status_code==403
        assert user.get('/api/admin/documents/'+second['id']+'/download').status_code==403


def test_public_upload_is_hidden_until_admin_approves_then_available_as_source(environment):
    app,admin,alice,bob=environment
    private=alice.collection();shared=admin.collection('Nguồn được duyệt',True)
    document=upload(alice,private,visibility='public').json['added'][0]
    assert document['publication_status']=='pending' and document['uploader_role']=='user'
    assert bob.get('/api/documents').json['total']==0
    assert bob.get('/api/documents/'+document['id']).status_code==404
    assert bob.get('/api/documents/'+document['id']+'/download').status_code==404
    assert bob.check(source_ids='["'+document['id']+'"]').status_code==422
    assert bob.get('/api/collections').json['items'][0]['document_count']==0
    assert alice.post('/api/admin/documents/'+document['id']+'/review',json={}).status_code==403
    published=approve(admin,document,shared)
    assert published.status_code==200,published.json
    assert published.json['publication_status']=='approved' and published.json['reviewed_by']
    assert bob.get('/api/documents?view=shared').json['total']==1
    assert bob.get('/api/documents?collection_id='+shared['id']).json['total']==1
    assert bob.get('/api/documents/'+document['id']).json['collection_name']==shared['name']
    assert bob.get('/api/collections').json['items'][0]['document_count']==1
    result=bob.check(source_collection_id=shared['id'])
    assert result.status_code==201 and result.json['similarity']==100
    assert bob.patch('/api/documents/'+document['id'],json={'title':'bad'}).status_code==403
    assert bob.delete('/api/documents/'+document['id']).status_code==403


def test_admin_public_uploads_are_published_without_self_review(environment):
    app,admin,alice,bob=environment
    shared=admin.collection('Kho chung',True)
    document=upload(admin,shared,visibility='public').json['added'][0]
    assert document['uploader_role']=='admin' and document['publication_status']=='approved'
    assert document['published_collection_id']==shared['id']
    assert admin.get('/api/documents?collection_id='+shared['id']).json['total']==1
    assert admin.get('/api/admin/documents').json['counts']['pending']==0
    assert alice.get('/api/documents?view=shared').json['total']==1


def test_admin_publishes_own_private_document_but_user_documents_still_need_review(environment):
    _,admin,alice,bob=environment
    personal=admin.collection('Admin private')
    document=upload(admin,personal).json['added'][0]
    path='/api/documents/'+document['id']
    assert admin.patch(path,json={'visibility':'public'}).status_code==422
    assert admin.get(path).json['visibility']=='private'
    shared=admin.collection('Common A',True);other=admin.collection('Common B',True)
    assert admin.patch(path,json={'visibility':'public'}).status_code==422
    assert admin.patch(path,json={'visibility':'public','public_collection_id':personal['id']}).status_code==422
    published=admin.patch(path,json={'visibility':'public','public_collection_id':shared['id'],'revision':document['revision']})
    assert published.status_code==200,published.json
    assert published.json['publication_status']=='approved' and published.json['collection_id']==personal['id']
    assert published.json['published_collection_id']==shared['id']
    assert published.json['published_collection_name']==shared['name']
    assert bob.get(path).status_code==200
    assert admin.get('/api/admin/documents').json['counts']['pending']==0
    assert admin.get('/api/notifications/unread-count').json['unread_count']==0
    assert admin.get('/api/admin/document-activity?action=published').json['total']==1
    edited=admin.patch('/api/admin/documents/'+document['id'],json={'title':'Direct edit'})
    assert edited.status_code==200 and edited.json['publication_status']=='approved'
    assert edited.json['published_collection_id']==shared['id']
    replaced=admin.post('/api/admin/documents/'+document['id']+'/file',data={
        'revision':str(edited.json['revision']),'file':(io.BytesIO(b'updated admin public document distinct words'),'changed.txt')})
    assert replaced.status_code==200 and replaced.json['publication_status']=='approved'
    copy=upload(admin,admin.collection('Admin copies'),text='updated admin public document distinct words').json['added'][0]
    assert admin.patch('/api/documents/'+copy['id'],json={'visibility':'public','public_collection_id':shared['id']}).status_code==409
    assert admin.get('/api/documents/'+copy['id']).json['visibility']=='private'
    moved=admin.patch(path,json={'visibility':'public','public_collection_id':other['id']})
    assert moved.status_code==200 and moved.json['published_collection_name']==other['name']
    assert admin.patch(path,json={'visibility':'private'}).status_code==200
    assert bob.get(path).status_code==404
    user_doc=upload(alice,alice.collection(),text='user original content for moderation').json['added'][0]
    submitted=alice.patch('/api/documents/'+user_doc['id'],json={'visibility':'public','public_collection_id':shared['id']})
    assert submitted.status_code==200 and submitted.json['publication_status']=='pending'
    assert bob.get('/api/documents/'+user_doc['id']).status_code==404
    managed=admin.patch('/api/admin/documents/'+user_doc['id'],json={'visibility':'public','public_collection_id':shared['id']})
    assert managed.status_code==200 and managed.json['publication_status']=='pending'
    assert approve(admin,managed.json,shared).status_code==200


def test_new_account_sees_shared_file_origin_without_private_library_access(environment):
    app,admin,alice,_=environment
    personal=alice.collection('Kho CV của An');shared=admin.collection('Kho chung',True)
    document=upload(alice,personal,visibility='public',name='cv-public.txt').json['added'][0]
    hidden=upload(alice,personal,name='cv-private.txt',text='private resume hidden from everyone else').json['added'][0]
    assert approve(admin,document,shared).status_code==200
    assert admin.post('/api/admin/users',json={'username':'new_reader','display_name':'Tài khoản mới','password':PASSWORD}).status_code==201
    reader=Browser(app);assert reader.login('new_reader').status_code==200
    listing=reader.get('/api/documents?view=shared').json
    assert listing['total']==1
    item=listing['items'][0]
    assert item['origin_collection_name']==personal['name']
    assert item['uploader_username']=='alice' and item['uploader_name']=='alice'
    assert item['collection_id']==shared['id'] and item['collection_name']==shared['name']
    assert reader.get('/api/documents/'+document['id']).json['origin_collection_name']==personal['name']
    assert reader.get('/api/documents/'+hidden['id']).status_code==404
    assert all(c['id']!=personal['id'] for c in reader.get('/api/collections').json['items'])
    assert reader.get('/api/documents/'+document['id']+'/versions').status_code==404
    result=reader.check(source_collection_id=shared['id'])
    assert result.status_code==201
    reference=reader.get('/api/checks/'+result.json['id']).json['matches'][0]['reference']
    assert reference['origin_collection_name']==personal['name'] and reference['uploader_username']=='alice'
    queued=reader.post('/api/check-jobs',data={'file':(io.BytesIO(b'alpha beta gamma delta epsilon zeta'),'target.txt'),
                                            'min_words':'4','source_collection_id':shared['id']})
    assert queued.status_code==202
    job=wait_for(reader,queued.json['id'])
    assert job['status']=='completed'
    saved=reader.get('/api/checks/'+job['check_id']).json['matches'][0]['reference']
    assert saved['origin_collection_name']==personal['name'] and saved['uploader_username']=='alice'
    assert saved['collection_name']==shared['name'] and saved['is_shared_source']


def test_rejection_requires_reason_and_owner_can_resubmit(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group,visibility='public').json['added'][0]
    url='/api/admin/documents/'+document['id']+'/review'
    assert admin.post(url,json={'revision':document['revision'],'decision':'reject'}).status_code==422
    rejected=admin.post(url,json={'revision':document['revision'],'decision':'reject','note':'Cần bổ sung tác giả'})
    assert rejected.status_code==200 and rejected.json['publication_status']=='rejected'
    assert alice.get('/api/documents/'+document['id']).json['review_note']=='Cần bổ sung tác giả'
    assert bob.get('/api/documents/'+document['id']).status_code==404
    resubmit=alice.patch('/api/documents/'+document['id'],json={'visibility':'public','author':'Tác giả An','revision':rejected.json['revision']})
    assert resubmit.status_code==200 and resubmit.json['publication_status']=='pending'
    assert not resubmit.json['review_note']
    assert alice.patch('/api/documents/'+document['id'],json={'publication_status':'approved'}).status_code==422


def test_updates_revoke_publication_and_stale_review_is_rejected(environment):
    app,admin,alice,bob=environment
    group=alice.collection();shared=admin.collection('Chung',True)
    document=upload(alice,group,visibility='public').json['added'][0]
    edited=admin.patch('/api/admin/documents/'+document['id'],json={'title':'Tên đã sửa','revision':document['revision']})
    assert edited.status_code==200 and edited.json['uploader_username']=='alice'
    assert approve(admin,document,shared).status_code==409
    approved=approve(admin,edited.json,shared)
    assert approved.status_code==200
    historical=bob.check(source_collection_id=shared['id']).json['id']
    changed=alice.patch('/api/documents/'+document['id'],json={'author':'Bổ sung thông tin'})
    assert changed.json['publication_status']=='pending'
    assert bob.get('/api/documents/'+document['id']).status_code==404
    assert bob.get('/api/documents?view=shared').json['total']==0
    # Historical, previously authorized snapshots remain available to their owner.
    detail=bob.get('/api/checks/'+historical).json;mid=detail['matches'][0]['id']
    assert bob.get(f'/api/checks/{historical}/matches/{mid}/source').json['content'].startswith('alpha')


def test_owner_can_retract_publication_to_private(environment):
    app,admin,alice,bob=environment
    group=alice.collection();shared=admin.collection('Chung',True)
    document=upload(alice,group,visibility='public').json['added'][0]
    assert approve(admin,document,shared).status_code==200
    changed=alice.patch('/api/documents/'+document['id'],json={'visibility':'private'})
    assert changed.status_code==200 and changed.json['publication_status']=='private'
    assert changed.json['published_collection_id'] is None
    assert bob.get('/api/documents?collection_id='+shared['id']).json['total']==0
    assert alice.get('/api/documents/'+document['id']).status_code==200
    assert admin.get('/api/admin/documents/'+document['id']).status_code==200


def test_original_download_and_admin_replacement_are_exact_and_keep_uploader(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group).json['added'][0]
    original=b'alpha beta gamma delta epsilon zeta'
    url='/api/admin/documents/'+document['id']
    response=admin.get(url+'/download')
    assert response.status_code==200 and response.data==original
    assert 'attachment' in response.headers['Content-Disposition']
    replacement=b'new document content contains different words for comparison'
    result=admin.post(url+'/file',data={'revision':str(document['revision']),'file':(io.BytesIO(replacement),'new-source.txt')})
    assert result.status_code==200,result.json
    assert result.json['uploader_username']=='alice' and result.json['uploader_role']=='user'
    assert result.json['filename']=='new-source.txt' and result.json['sha256']==sha256(replacement).hexdigest()
    assert admin.get(url+'/download').data==replacement
    assert alice.get('/api/documents/'+document['id']+'/download').data==replacement
    assert bob.get('/api/documents/'+document['id']+'/download').status_code==404
    assert admin.post(url+'/file',data={'revision':str(document['revision']),'file':(io.BytesIO(original),'old.txt')}).status_code==409


def test_corrupt_replacement_and_invalid_batch_do_not_change_stored_files(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group).json['added'][0]
    url='/api/admin/documents/'+document['id']
    assert admin.post(url+'/file',data={'revision':str(document['revision']),'file':(io.BytesIO(b'not-a-docx'),'bad.docx')}).status_code==422
    assert admin.get(url+'/download').data==b'alpha beta gamma delta epsilon zeta'
    bad=alice.post('/api/documents',data={'collection_id':group['id'],'visibility':'untrusted',
                                        'files':(io.BytesIO(b'new data to insert'),'new.txt')})
    assert bad.status_code==422
    assert admin.get('/api/admin/documents').json['total']==1


def test_legacy_text_download_and_restoring_original_from_same_file(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group).json['added'][0]
    _,sessions=app.extensions['dauvet_database']
    with sessions() as db,db.begin():
        db.delete(db.get(DocumentFile,document['id']));db.get(Document,document['id']).original_size=0
    url='/api/admin/documents/'+document['id']
    assert admin.get(url+'/download').status_code==409
    assert admin.get(url+'/download?format=text').data==b'alpha beta gamma delta epsilon zeta'
    restored=upload(alice,group)
    assert restored.status_code==201 and restored.json['added'][0]['id']==document['id']
    assert admin.get(url+'/download').status_code==200
    assert admin.get('/api/admin/documents').json['total']==1


def test_management_delete_cascades_original_but_keeps_check_history(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group).json['added'][0]
    cid=alice.check().json['id']
    assert admin.delete('/api/admin/documents/'+document['id']).status_code==200
    assert alice.get('/api/documents/'+document['id']).status_code==404
    assert alice.get('/api/checks/'+cid).status_code==200
    _,sessions=app.extensions['dauvet_database']
    with sessions() as db:
        assert db.get(DocumentFile,document['id']) is None


def test_uploader_identity_is_server_assigned_and_role_snapshot_is_stable(environment):
    app,admin,alice,bob=environment
    group=alice.collection()
    response=alice.post('/api/documents',data={'collection_id':group['id'],'uploader_id':'forged','uploader_role':'admin',
                       'files':(io.BytesIO(b'alpha beta gamma delta'),'source.txt')})
    document=response.json['added'][0]
    assert document['uploader_role']=='user' and document['uploader_username']=='alice'
    assert admin.patch('/api/admin/documents/'+document['id'],json={'uploader_id':'forged'}).status_code==422
    assert admin.patch('/api/admin/users/'+document['uploader_id'],json={'role':'admin'}).status_code==200
    assert admin.get('/api/admin/documents/'+document['id']).json['uploader_role']=='user'


def test_cannot_publish_private_or_approve_into_private_collection(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group).json['added'][0]
    assert approve(admin,document,group).status_code==409
    pending=alice.patch('/api/documents/'+document['id'],json={'visibility':'public'}).json
    assert approve(admin,pending,group).status_code==422
    assert admin.get('/api/admin/documents?publication_status=made-up').status_code==422


def test_duplicate_publication_does_not_create_duplicates_in_shared_collection(environment):
    app,admin,alice,bob=environment
    shared=admin.collection('Chung',True)
    first=upload(alice,alice.collection(),visibility='public').json['added'][0]
    second=upload(bob,bob.collection(),visibility='public').json['added'][0]
    assert approve(admin,first,shared).status_code==200
    assert approve(admin,second,shared).status_code==409
    assert bob.get('/api/documents?collection_id='+shared['id']).json['total']==1
    assert bob.get('/api/documents/'+second['id']).json['publication_status']=='pending'


def test_legacy_history_without_snapshot_never_reads_new_private_contents(environment):
    app,admin,alice,bob=environment
    shared=admin.collection('Chung',True)
    document=upload(alice,alice.collection(),visibility='public').json['added'][0]
    approved=approve(admin,document,shared).json
    cid=bob.check(source_collection_id=shared['id']).json['id']
    mid=bob.get('/api/checks/'+cid).json['matches'][0]['id']
    _,sessions=app.extensions['dauvet_database']
    with sessions() as db,db.begin():
        db.execute(delete(CheckSource).where(CheckSource.check_id==cid))
    replaced=admin.post('/api/admin/documents/'+document['id']+'/file',data={
        'revision':str(approved['revision']),'file':(io.BytesIO(b'secret new private words not previously published'),'new.txt')})
    assert replaced.status_code==200
    source=bob.get(f'/api/checks/{cid}/matches/{mid}/source').json
    assert source['mode']=='excerpt' and 'secret new private' not in source['content']


def test_management_pagination_and_filters_preserve_complete_listing(environment):
    app,admin,alice,bob=environment
    group=alice.collection()
    _,sessions=app.extensions['dauvet_database']
    uid=alice.get('/api/auth/status').json['user']['id']
    with sessions() as db,db.begin():
        for index in range(23):
            db.add(Document(collection_id=group['id'],uploader_id=uid,uploader_role='user',
                            filename=f'seed-{index}.txt',file_type='TXT',size_bytes=4,sha256=str(index).zfill(64),
                            content='text',word_count=1))
    first=admin.get('/api/admin/documents?page=1&limit=20&uploader_role=user').json
    second=admin.get('/api/admin/documents?page=2&limit=20&uploader_role=user').json
    assert first['total']==second['total']==23
    assert len(first['items'])==20 and len(second['items'])==3
    assert len({d['id'] for d in first['items']+second['items']})==23
