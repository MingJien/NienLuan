import io
import unicodedata

from sqlalchemy import delete

from core.models import CheckFile
from test_auth import environment
from test_jobs import wait_for


def test_source_exclusions_align_words_across_punctuation_unicode_and_saved_sources(environment):
    _,_,alice,_=environment
    target='😀 Một hai ba bốn năm sáu bảy tám'
    source_text=unicodedata.normalize('NFD','mở đầu — MỘT,\nhai   ba... bốn; năm sáu bảy tám — kết thúc')
    group=alice.collection()
    document=alice.upload(group,text=source_text).json['added'][0]
    response=alice.post('/api/checks',data={'file':(io.BytesIO(target.encode()),'target.txt'),'min_words':'4'})
    assert response.status_code==201
    result=alice.get('/api/checks/'+response.json['id']).json
    match=result['matches'][0]
    endpoint='/api/checks/'+result['id']+'/matches/'+match['id']+'/source'
    assert alice.get(endpoint).json['exclusions']==[]
    excluded=alice.post('/api/checks/'+result['id']+'/review',json={'version':0,'action':'add_exclusion',
        'exclusion':{'start_char':target.index('Một'),'end_char':target.index('hai')+3}})
    assert excluded.status_code==200
    mapped=alice.get(endpoint).json
    assert len(mapped['exclusions'])==1
    region=mapped['exclusions'][0]
    assert region['start_char']==source_text.index(unicodedata.normalize('NFD','MỘT'))
    assert region['end_char']==source_text.index('hai')+3
    assert mapped['content'][region['start_char']:region['end_char']]==unicodedata.normalize('NFD','MỘT,\nhai')
    assert alice.delete('/api/documents/'+document['id']).status_code==200
    assert alice.get(endpoint).json['exclusions']==mapped['exclusions']
    restored=alice.post('/api/checks/'+result['id']+'/review',json={'version':1,'action':'set_exclusion',
        'id':excluded.json['exclusions'][0]['id'],'active':False})
    assert restored.status_code==200 and alice.get(endpoint).json['exclusions']==[]


def test_recheck_continues_same_result_keeps_exclusions_and_records_rounds(environment):
    _, admin, alice, bob = environment
    group=alice.collection()
    source=alice.upload(group).json['added'][0]
    first=alice.check().json
    identifier=first['id']
    result=alice.get('/api/checks/'+identifier).json
    original_matches=result['matches']
    match=original_matches[0]
    def review(version, **values):
        return alice.post('/api/checks/'+identifier+'/review',json={'version':version,**values})
    excluded=review(0,action='add_exclusion',exclusion={'start_char':0,'end_char':10})
    assert excluded.status_code==200
    exclusion_id=excluded.json['exclusions'][0]['id']
    # Continuing uses the saved comparison even after the library changes.
    assert alice.delete('/api/documents/'+source['id']).status_code==200
    rechecked=review(1,action='recheck')
    assert rechecked.status_code==200
    data=rechecked.json
    assert data['recheck']['round']==1 and data['recheck']['current']
    assert data['summary']['excluded_words']==2
    assert data['summary']['adjusted']=={'words':4,'covered_words':4,'similarity':100}
    assert data['effective_match_words'][match['id']]==4
    assert data['exclusions'][0]['id']==exclusion_id
    assert alice.get('/api/checks').json['total']==1
    fetched=alice.get('/api/checks/'+identifier).json
    assert fetched['matches']==[{**item,'document_id':None} for item in original_matches] and fetched['similarity']==100
    assert fetched['review']['recheck']['round']==1
    assert fetched['review']['recheck']['summary']==data['summary']
    assert review(1,action='recheck').status_code==409
    for other in (admin,bob):
        assert other.post('/api/checks/'+identifier+'/review',json={'version':2,'action':'recheck'}).status_code==404
    restored=review(2,action='set_exclusion',id=exclusion_id,active=False)
    assert restored.status_code==200 and not restored.json['recheck']['current']
    assert restored.json['recheck']['summary']['excluded_words']==2
    second=review(3,action='recheck')
    assert second.status_code==200 and second.json['recheck']['round']==2
    assert second.json['recheck']['summary']['excluded_words']==0
    whole=review(4,action='add_exclusion',exclusion={'start_char':0,'end_char':len(result['content'])})
    assert whole.status_code==200
    empty=review(5,action='recheck').json
    assert empty['recheck']['round']==3
    assert empty['summary']['adjusted']=={'words':0,'covered_words':0,'similarity':None}
    assert empty['effective_match_words'][match['id']]==0
    assert alice.get('/api/checks').json['total']==1
    history=alice.get('/api/checks/'+identifier+'/review/history').json
    assert [item['payload']['round'] for item in history['items'] if item['action']=='recheck']==[3,2,1]


def test_original_target_is_private_exact_and_deleted_with_result(environment):
    app, admin, alice, bob = environment
    original = b'\xef\xbb\xbfalpha beta gamma delta epsilon zeta'
    result = alice.post('/api/checks', data={'file': (io.BytesIO(original), 'target.txt'), 'min_words': '4'})
    assert result.status_code == 201
    identifier = result.json['id']
    assert alice.get('/api/checks/'+identifier).json['original_available']
    download = alice.get('/api/checks/'+identifier+'/file')
    assert download.status_code == 200 and download.data == original
    assert 'attachment' in download.headers['Content-Disposition']
    assert app.test_client().get('/api/checks/'+identifier+'/file').status_code == 401
    for other in (admin, bob):
        assert other.get('/api/checks/'+identifier+'/file').status_code == 404
    assert alice.delete('/api/checks/'+identifier).status_code == 200
    _, sessions = app.extensions['dauvet_database']
    with sessions() as db:
        assert db.get(CheckFile, identifier) is None


def test_second_round_uses_latest_sources_and_preserves_first_result(environment):
    _, _, alice, _ = environment
    group = alice.collection()
    source = alice.upload(group).json['added'][0]
    original = b'alpha beta gamma delta epsilon zeta'
    def run(raw):
        response = alice.post('/api/check-jobs', data={'file': (io.BytesIO(raw), 'target.txt'),
            'min_words': '4', 'source_collection_id': group['id']})
        assert response.status_code == 202
        job = wait_for(alice, response.json['id']);assert job['status'] == 'completed'
        return alice.get('/api/checks/'+job['check_id']).json
    first = run(original)
    assert first['similarity'] == 100 and first['original_available']
    assert alice.delete('/api/documents/'+source['id']).status_code == 200
    downloaded = alice.get('/api/checks/'+first['id']+'/file').data
    assert downloaded == original
    second = run(downloaded)
    assert second['id'] != first['id'] and second['similarity'] == 0
    assert second['content'] == first['content']
    assert alice.get('/api/checks/'+first['id']).json['similarity'] == 100
    assert alice.get('/api/checks').json['total'] == 2


def test_legacy_result_without_original_requires_file_selection(environment):
    app, _, alice, _ = environment
    result = alice.check();assert result.status_code == 201
    _, sessions = app.extensions['dauvet_database']
    with sessions() as db, db.begin():
        db.execute(delete(CheckFile).where(CheckFile.check_id == result.json['id']))
    assert not alice.get('/api/checks/'+result.json['id']).json['original_available']
    assert alice.get('/api/checks/'+result.json['id']+'/file').status_code == 404
