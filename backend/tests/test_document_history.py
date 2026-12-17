import io
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from sqlalchemy import func, select

from core.document_history import initialize_versions
from core.models import Document, DocumentAudit, DocumentFile, DocumentVersion, Notification
from test_auth import environment, PASSWORD
from test_document_management import approve, upload


def test_file_versions_keep_original_bytes_and_metadata_edits_do_not_create_files(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group).json['added'][0]
    versions=alice.get('/api/documents/'+document['id']+'/versions').json
    assert versions['total']==1 and versions['current_version']==1
    first=versions['items'][0];assert first['actor_name']=='alice'
    replacement=b'new words in a replacement document version two'
    changed=admin.post('/api/admin/documents/'+document['id']+'/file',data={'revision':str(document['revision']),
                      'file':(io.BytesIO(replacement),'version-two.txt')})
    assert changed.status_code==200 and changed.json['file_version']==2
    listing=alice.get('/api/documents/'+document['id']+'/versions').json
    assert [v['version_no'] for v in listing['items']]==[2,1]
    second=listing['items'][0]
    base='/api/documents/'+document['id']+'/versions/'
    assert alice.get(base+first['id']+'/download').data==b'alpha beta gamma delta epsilon zeta'
    assert alice.get(base+second['id']+'/download').data==replacement
    assert alice.get(base+first['id']).json['content']=='alpha beta gamma delta epsilon zeta'
    assert second['actor_name']=='Quản trị thử'
    assert admin.patch('/api/admin/documents/'+document['id'],json={'title':'Updated title'}).status_code==200
    assert alice.get('/api/documents/'+document['id']+'/versions').json['total']==2


def test_public_readers_cannot_read_private_version_history_or_audit(environment):
    app,admin,alice,bob=environment
    group=alice.collection();shared=admin.collection('Chung',True)
    document=upload(alice,group,visibility='public').json['added'][0]
    assert approve(admin,document,shared).status_code==200
    version=alice.get('/api/documents/'+document['id']+'/versions').json['items'][0]['id']
    assert bob.get('/api/documents/'+document['id']).status_code==200
    for suffix in ('versions','activity','versions/'+version,'versions/'+version+'/download'):
        assert bob.get('/api/documents/'+document['id']+'/'+suffix).status_code==404
        assert bob.get('/api/admin/documents/'+document['id']+'/'+suffix).status_code==403
    assert admin.get('/api/admin/documents/'+document['id']+'/versions/'+version+'/download').status_code==200
    other=upload(alice,group,name='other.txt',text='other unique document').json['added'][0]
    assert alice.get('/api/documents/'+other['id']+'/versions/'+version).status_code==404


def test_admin_notices_owner_decisions_and_read_counts_are_scoped(environment):
    app,admin,alice,bob=environment
    group=alice.collection();shared=admin.collection('Chung',True)
    document=upload(alice,group,visibility='public').json['added'][0]
    assert admin.get('/api/notifications/unread-count').json['unread_count']==1
    notice=admin.get('/api/notifications').json['items'][0]
    assert notice['kind']=='submission' and notice['document_id']==document['id']
    assert bob.get('/api/notifications').json['total']==0
    assert bob.patch('/api/notifications/'+notice['id']+'/read').status_code==404
    assert admin.patch('/api/notifications/'+notice['id']+'/read').status_code==200
    assert admin.get('/api/notifications/unread-count').json['unread_count']==0
    assert approve(admin,document,shared).status_code==200
    result=alice.get('/api/notifications').json
    assert result['unread_count']==1 and result['items'][0]['kind']=='approved'
    assert 'Đã xem nội dung' in result['items'][0]['body']
    assert bob.patch('/api/notifications/'+result['items'][0]['id']+'/read').status_code==404
    assert alice.post('/api/notifications/read-all').status_code==200
    assert alice.get('/api/notifications?unread=1').json['total']==0


def test_reject_resubmit_and_failed_review_do_not_send_false_notifications(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group,visibility='public').json['added'][0]
    base='/api/admin/documents/'+document['id']+'/review'
    assert admin.post(base,json={'revision':document['revision'],'decision':'reject'}).status_code==422
    assert alice.get('/api/notifications').json['total']==0
    rejected=admin.post(base,json={'revision':document['revision'],'decision':'reject','note':'Cần nguồn hợp lệ'})
    assert rejected.status_code==200
    assert 'Cần nguồn hợp lệ' in alice.get('/api/notifications').json['items'][0]['body']
    before=admin.get('/api/notifications').json['total']
    assert alice.patch('/api/documents/'+document['id'],json={'visibility':'public'}).status_code==200
    assert admin.get('/api/notifications').json['total']==before+1
    events=admin.get('/api/admin/document-activity').json['items']
    assert [row['action'] for row in events][:3]==['submitted','rejected','uploaded']


def test_audit_keeps_actor_and_deletion_even_when_versions_are_removed(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group).json['added'][0]
    assert admin.patch('/api/admin/documents/'+document['id'],json={'author':'New author'}).status_code==200
    audit=alice.get('/api/documents/'+document['id']+'/activity').json['items']
    assert audit[0]['actor_username']=='admin' and audit[0]['actor_role']=='admin'
    assert audit[0]['details']['before']['author']=='' and audit[0]['details']['after']['author']=='New author'
    assert admin.delete('/api/admin/documents/'+document['id']).status_code==200
    events=admin.get('/api/admin/document-activity?action=deleted&q=paper').json['items']
    assert len(events)==1 and events[0]['document_id'] is None and events[0]['document_key']==document['id']
    assert events[0]['actor_name']=='Quản trị thử'
    assert bob.get('/api/admin/document-activity').status_code==403
    notices=alice.get('/api/notifications').json['items']
    assert any(n['kind']=='deleted' and n['document_id'] is None for n in notices)
    _,sessions=app.extensions['dauvet_database']
    with sessions() as db:
        assert not db.scalars(select(DocumentVersion).where(DocumentVersion.document_id==document['id'])).all()
        assert db.get(DocumentFile,document['id']) is None
        assert db.scalar(select(func.count()).select_from(DocumentAudit).where(DocumentAudit.document_key==document['id']))==3


def test_user_delete_and_duplicate_upload_do_not_lose_or_duplicate_management_records(environment):
    app,admin,alice,bob=environment
    group=alice.collection();document=upload(alice,group).json['added'][0]
    assert upload(alice,group).json['skipped']
    assert alice.get('/api/documents/'+document['id']+'/activity').json['total']==1
    assert alice.delete('/api/documents/'+document['id']).status_code==200
    result=admin.get('/api/admin/document-activity?action=deleted').json
    assert result['total']==1 and result['items'][0]['actor_username']=='alice'


def test_legacy_baseline_is_idempotent_and_missing_original_is_reported(environment):
    app,admin,alice,bob=environment
    group=alice.collection();engine,sessions=app.extensions['dauvet_database']
    owner=alice.get('/api/auth/status').json['user']['id']
    with sessions() as db,db.begin():
        doc=Document(collection_id=group['id'],uploader_id=owner,uploader_role='user',filename='legacy.txt',
                     file_type='TXT',size_bytes=4,sha256='x'*64,content='old text',word_count=2)
        db.add(doc);db.flush();identifier=doc.id
    initialize_versions(engine);initialize_versions(engine)
    versions=alice.get('/api/documents/'+identifier+'/versions').json
    assert versions['total']==1 and versions['items'][0]['reason']=='legacy_baseline'
    vid=versions['items'][0]['id']
    assert not versions['items'][0]['original_available']
    assert alice.get(f'/api/documents/{identifier}/versions/{vid}/download').status_code==409
    assert alice.get(f'/api/documents/{identifier}/versions/{vid}/download?format=text').data==b'old text'
    assert alice.get('/api/documents/'+identifier+'/activity').json['total']==1


def test_replacing_a_public_file_preserves_old_version_and_notifies_pending(environment):
    app,admin,alice,bob=environment
    group=alice.collection();shared=admin.collection('Chung',True)
    document=upload(alice,group,visibility='public').json['added'][0]
    reviewed=approve(admin,document,shared).json
    replaced=admin.post('/api/admin/documents/'+document['id']+'/file',data={'revision':str(reviewed['revision']),
                        'file':(io.BytesIO(b'new source with original version retained'),'v2.txt')})
    assert replaced.status_code==200 and replaced.json['file_version']==2
    assert replaced.json['publication_status']=='pending'
    assert admin.get('/api/notifications').json['items'][0]['kind']=='submission'
    assert alice.get('/api/notifications').json['items'][0]['kind']=='file_replaced'
    assert alice.get('/api/documents/'+document['id']+'/versions').json['total']==2


def test_demotion_hides_old_admin_submission_notifications(environment):
    app,admin,alice,bob=environment
    users=admin.get('/api/admin/users').json['items'];alice_id=next(u['id'] for u in users if u['username']=='alice')
    assert admin.patch('/api/admin/users/'+alice_id,json={'role':'admin'}).status_code==200
    assert alice.login('alice').status_code==200
    group=bob.collection();upload(bob,group,visibility='public')
    assert alice.get('/api/notifications').json['total']==1
    assert admin.patch('/api/admin/users/'+alice_id,json={'role':'user'}).status_code==200
    assert alice.login('alice').status_code==200
    assert alice.get('/api/notifications').json['total']==0


def test_filtered_xlsx_export_matches_all_pages_and_records_export_actor(environment):
    app,admin,alice,bob=environment
    group=alice.collection();owner=alice.get('/api/auth/status').json['user']['id']
    _,sessions=app.extensions['dauvet_database']
    with sessions() as db,db.begin():
        for index in range(23):
            db.add(Document(collection_id=group['id'],uploader_id=owner,uploader_role='user',filename=f'item-{index}.txt',
                            title='Tài liệu tiếng Việt',file_type='TXT',size_bytes=4,sha256=str(index).zfill(64),content='text',word_count=1))
    private=admin.collection('Admin');upload(admin,private)
    assert admin.get('/api/admin/documents/export.csv').status_code==404
    assert admin.get('/api/health').json['document_management']['export_formats']==['xlsx']
    xlsx=admin.get('/api/admin/documents/export.xlsx?uploader_role=user&page=2&limit=20')
    assert xlsx.status_code==200
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with ZipFile(io.BytesIO(xlsx.data)) as archive:
        sheet=ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
        assert len(sheet.findall('s:sheetData/s:row',ns))==24
        assert all(sheet.find(f'.//s:c[@r="F{row}"]/s:is/s:t',ns).text=='User' for row in range(2,25))
        assert sheet.find('s:autoFilter',ns).attrib['ref']=='A1:P24'
        assert sheet.find('s:sheetViews/s:sheetView/s:pane',ns).attrib['state']=='frozen'
    events=admin.get('/api/admin/document-activity?action=exported').json['items']
    assert len(events)==1 and all(e['actor_username']=='admin' and e['details']['count']==23 and e['details']['format']=='xlsx' for e in events)
    assert bob.get('/api/admin/documents/export.xlsx').status_code==403
    assert alice.get('/api/admin/documents/export.xlsx').status_code==403


def test_spreadsheet_formula_injection_and_empty_export(environment):
    app,admin,alice,bob=environment
    document=upload(alice,alice.collection()).json['added'][0]
    assert alice.patch('/api/documents/'+document['id'],json={'title':'=2+2','author':'@SUM(1)'}).status_code==200
    xlsx=admin.get('/api/admin/documents/export.xlsx')
    ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
    with ZipFile(io.BytesIO(xlsx.data)) as archive:
        sheet=ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
        assert not sheet.findall('.//s:f',ns)
        assert sheet.find('.//s:c[@r="B2"]',ns).attrib['t']=='inlineStr'
        assert sheet.find('.//s:c[@r="B2"]/s:is/s:t',ns).text=='=2+2'
    empty=admin.get('/api/admin/documents/export.xlsx?q=not-a-real-document')
    assert empty.status_code==200
    with ZipFile(io.BytesIO(empty.data)) as archive:
        sheet=ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
        assert len(sheet.findall('s:sheetData/s:row',ns))==1
