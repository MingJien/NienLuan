from io import BytesIO
import json
from threading import Event
from time import monotonic, sleep

import pytest
import pymupdf
from sqlalchemy import func, select

from core.api import build_app
from core.models import CheckReview, MatchReview, ReviewRevision, QualityRun
from core.quality import classification, edit_counts, inventory


@pytest.fixture
def app(tmp_path):
    app=build_app({'TESTING':True,'DATABASE_URL':'sqlite:///'+(tmp_path/'reviews.sqlite').as_posix()})
    yield app
    app.extensions['dauvet_jobs'].shutdown();app.extensions['dauvet_quality'].shutdown()
    engine,sessions=app.extensions['dauvet_database'];sessions.remove();engine.dispose()


def upload(client,path,text,**options):
    return client.post(path,data={'file':(BytesIO(text.encode()),'file.txt'),**options},content_type='multipart/form-data')


def prepare(client,target,sources):
    group=client.post('/api/collections',json={'name':'Kho thử'}).json['id']
    identifiers=[]
    for text in sources:
        result=upload(client,'/api/documents',text,collection_id=group)
        identifiers.append(result.json['added'][0]['id'])
    result=upload(client,'/api/checks',target,min_words='4')
    assert result.status_code==201,result.json
    check=client.get('/api/checks/'+result.json['id']).json
    return check,identifiers


def change(client,check_id,version,**payload):
    return client.post('/api/checks/'+check_id+'/review',json={'version':version,**payload})


def test_restore_selected_words_splits_all_overlapping_exclusions_and_preserves_other_words(app):
    with app.test_client() as client:
        text='a b c d e f g h i j'
        check,_=prepare(client,text,[text])
        assert change(client,check['id'],0,action='rules',rules={'templates':['c d e f']}).status_code==200
        assert change(client,check['id'],1,action='add_exclusion',exclusion={'start_char':0,'end_char':len(text)}).status_code==200
        restored=change(client,check['id'],2,action='restore_range',range={'start_char':8,'end_char':9})
        assert restored.status_code==200
        assert restored.json['summary']['excluded_words']==9
        assert restored.json['summary']['adjusted']=={'words':1,'covered_words':1,'similarity':100}
        active=[item for item in restored.json['exclusions'] if item['active']]
        assert {item['origin'] for item in active}=={'rule','manual'}
        assert all(not(item['start_char']<9 and item['end_char']>8) for item in active)
        assert change(client,check['id'],2,action='restore_range',range={'start_char':6,'end_char':11}).status_code==409
        assert change(client,check['id'],3,action='restore_range',range={'start_char':8,'end_char':9}).status_code==422
        partial=change(client,check['id'],3,action='restore_range',range={'start_char':6,'end_char':11})
        assert partial.status_code==200 and partial.json['summary']['excluded_words']==7
        rechecked=change(client,check['id'],4,action='recheck')
        assert rechecked.status_code==200 and rechecked.json['summary']['adjusted']['words']==3
        fetched=client.get('/api/checks/'+check['id']).json
        assert fetched['review']['summary']==rechecked.json['summary']
        assert fetched['similarity']==100
        for region in ({'start_char':-1,'end_char':4},{'start_char':0,'end_char':100},
                       {'start_char':True,'end_char':4},{'start_char':1,'end_char':2}):
            assert change(client,check['id'],5,action='restore_range',range=region).status_code==422


def test_overlapping_sources_and_exclusions_are_counted_once(app):
    with app.test_client() as client:
        check,_=prepare(client,'a b c d e f g h i j',['a b c d e f','e f g h'])
        response=change(client,check['id'],0,action='add_exclusion',exclusion={'start_char':4,'end_char':11,'kind':'citation','reason':'Trích dẫn đã xác nhận'})
        assert response.status_code==200,response.json
        summary=response.json['summary']
        assert summary['original']['similarity']==80
        assert summary['excluded_words']==4 and summary['excluded_covered_words']==4
        assert summary['adjusted']=={'words':6,'covered_words':4,'similarity':66.67}
        # A second overlapping exclusion must not subtract the shared words twice.
        response=change(client,check['id'],1,action='add_exclusion',exclusion={'start_char':8,'end_char':15,'kind':'manual','reason':'Vùng chồng lấn'})
        assert response.json['summary']['excluded_words']==6
        assert response.json['summary']['adjusted']=={'words':4,'covered_words':2,'similarity':50}
        unchanged=client.get('/api/checks/'+check['id']).json
        assert unchanged['similarity']==80 and unchanged['covered_words']==8
        assert len(unchanged['matches'])==2


def test_excluding_nonmatching_words_can_increase_ratio_and_restore(app):
    with app.test_client() as client:
        check,_=prepare(client,'a b c d e f g h i j',['a b c d'])
        result=change(client,check['id'],0,action='add_exclusion',exclusion={'start_char':8,'end_char':19})
        assert result.status_code==200
        assert result.json['exclusions'][0]['kind']=='manual'
        assert result.json['exclusions'][0]['reason']=='Vùng được chọn loại trừ'
        assert result.json['summary']['adjusted']['similarity']==100
        exclusion=result.json['exclusions'][0]
        restored=change(client,check['id'],1,action='set_exclusion',id=exclusion['id'],active=False)
        assert restored.json['summary']['adjusted']['similarity']==40
        assert restored.json['exclusions'][0]['active'] is False
        assert restored.json['version']==2


def test_every_word_excluded_is_not_zero_percent(app):
    with app.test_client() as client:
        check,_=prepare(client,'one two three four',['one two three four'])
        result=change(client,check['id'],0,action='add_exclusion',exclusion={'start_char':0,'end_char':18,'reason':'Toàn bộ là nội dung mẫu'})
        assert result.json['summary']['adjusted']['words']==0
        assert result.json['summary']['adjusted']['similarity'] is None
        assert result.json['summary']['remaining']['similarity'] is None


def test_reviewing_one_source_keeps_overlap_from_other_sources(app):
    with app.test_client() as client:
        check,_=prepare(client,'a b c d e f g h i j',['a b c d e f','e f g h'])
        first=next(m for m in check['matches'] if m['word_count']==6)
        second=next(m for m in check['matches'] if m['word_count']==4)
        result=change(client,check['id'],0,action='match',match_id=first['id'],status='valid_citation',comment='Có dẫn nguồn đúng')
        assert result.json['summary']['remaining']['covered_words']==4
        assert result.json['summary']['remaining']['similarity']==40
        assert result.json['summary']['adjusted']['similarity']==80
        result=change(client,check['id'],1,action='match',match_id=second['id'],status='template',comment='Mẫu chung đã xác nhận')
        assert result.json['summary']['remaining']['covered_words']==0
        assert result.json['summary']['original']['similarity']==80
        # Returning a match to needs_changes must put its coverage back.
        result=change(client,check['id'],2,action='match',match_id=first['id'],status='needs_changes',comment='Cần kiểm tra lại nguồn')
        assert result.json['summary']['remaining']['similarity']==60


def test_review_comments_survive_source_deletion_and_export_pdf(app):
    with app.test_client() as client:
        check,sources=prepare(client,'one two three four five',['one two three four'])
        result=change(client,check['id'],0,action='match',match_id=check['matches'][0]['id'],status='needs_changes',comment='Cần bổ sung nguồn tiếng Việt')
        assert result.status_code==200
        client.delete('/api/documents/'+sources[0])
        saved=client.get('/api/checks/'+check['id']).json
        assert saved['matches'][0]['review']['comment']=='Cần bổ sung nguồn tiếng Việt'
        report=client.get('/api/checks/'+check['id']+'/report.pdf').data
        with pymupdf.open(stream=report,filetype='pdf') as document:
            text=' '.join(page.get_text() for page in document)
        assert 'Cần bổ sung nguồn tiếng Việt' in text
        assert 'Sau loại trừ' in text and 'Còn cần xử lý' in text


def test_stale_tab_cannot_overwrite_another_review(app):
    with app.test_client() as client:
        check,_=prepare(client,'one two three four five',['one two three four'])
        payload={'action':'match','match_id':check['matches'][0]['id'],'status':'needs_changes','comment':'Nhận xét thứ nhất'}
        assert change(client,check['id'],0,**payload).status_code==200
        assert change(client,check['id'],0,**{**payload,'comment':'Ghi đè từ tab cũ'}).status_code==409
        history=client.get('/api/checks/'+check['id']+'/review/history').json
        assert [row['version'] for row in history['items']]==[1,0]
        assert history['items'][0]['payload']['new']['comment']=='Nhận xét thứ nhất'


def test_rules_templates_nfd_and_reference_heading_at_end(app):
    import unicodedata
    target='Nội dung nghiên cứu hoàn toàn mới và chưa từng dùng trong tài liệu khác.\nNội dung tiếp theo cần được phân tích chi tiết.\nMẫu bìa báo cáo niên luận\nTÀI LIỆU THAM KHẢO\nMột hai ba bốn năm sáu'
    with app.test_client() as client:
        check,_=prepare(client,target,['Mẫu bìa báo cáo niên luận','Một hai ba bốn năm sáu'])
        result=change(client,check['id'],0,action='rules',rules={'references':True,'templates':[unicodedata.normalize('NFD','mẫu BÌA báo cáo niên luận')]})
        assert result.status_code==200,result.json
        assert len(result.json['exclusions'])==2
        assert result.json['summary']['adjusted']['covered_words']==0
        assert result.json['rules']['references'] is True
        assert all(item['location']['paragraphs'] for item in result.json['exclusions'])


def test_heading_in_table_of_contents_is_not_auto_excluded(app):
    target='TÀI LIỆU THAM KHẢO\n'+('đây là phần nội dung nghiên cứu không được bỏ qua. '*20)
    with app.test_client() as client:
        check,_=prepare(client,target,['đây là phần nội dung nghiên cứu không được bỏ qua'])
        result=change(client,check['id'],0,action='rules',rules={'references':True,'templates':[]})
        assert result.json['exclusions']==[]
        assert result.json['notices']


def test_precheck_rules_are_saved_with_result(app):
    with app.test_client() as client:
        prepare(client,'one two three four five six',['one two three four'])
        result=upload(client,'/api/checks','one two three four five six',min_words='4',exclusion_rules=json.dumps({'references':False,'templates':['one two three four']}))
        check=client.get('/api/checks/'+result.json['id']).json
        assert check['similarity']==66.67
        assert check['review']['summary']['adjusted']['similarity']==0
        assert len(check['review']['exclusions'])==1


@pytest.mark.parametrize('payload',[{'action':[]},{'action':'match','match_id':'wrong','status':[]},
 {'action':'add_exclusion','exclusion':{'start_char':True,'end_char':5,'reason':'bad'}},
 {'action':'add_exclusion','exclusion':{'start_char':-1,'end_char':5,'reason':'bad'}},
 {'action':'add_exclusion','exclusion':{'start_char':0,'end_char':5,'kind':{},'reason':'bad'}},
 {'action':'rules','rules':{'references':'yes','templates':[]}}, {'action':'rules','rules':{'templates':['one two']}}])
def test_invalid_review_request_is_atomic(app,payload):
    with app.test_client() as client:
        check,_=prepare(client,'one two three four five',['one two three four'])
        assert change(client,check['id'],0,**payload).status_code==422
        assert client.get('/api/checks/'+check['id']+'/review').json['version']==0
        assert client.get('/api/checks/'+check['id']+'/review/history').json['total']==1


def test_unicode_manual_selection_snaps_to_word_and_deletion_cascades(app):
    with app.test_client() as client:
        check,_=prepare(client,'😀 người học đang nghiên cứu tài liệu',['người học đang nghiên cứu'])
        result=change(client,check['id'],0,action='add_exclusion',exclusion={'start_char':3,'end_char':5,'reason':'Chọn một phần từ'})
        assert result.json['exclusions'][0]['start_char']==2
        assert result.json['exclusions'][0]['excerpt']=='người'
        client.delete('/api/checks/'+check['id'])
        _,sessions=app.extensions['dauvet_database']
        for model in (CheckReview,MatchReview,ReviewRevision):
            assert sessions().scalar(select(func.count()).select_from(model))==0


@pytest.mark.parametrize('reference,hypothesis,expected',[
 (['a'],['b'],(1,0,0)),(['a'],['a','b'],(0,1,0)),(['a','b'],['a'],(0,0,1)),
 (['a','b','c'],['a','x','c','d'],(1,1,0)),([],[],(0,0,0))])
def test_wer_edit_alignment(reference,hypothesis,expected):
    result=edit_counts(reference,hypothesis)
    assert (result['substitutions'],result['insertions'],result['deletions'])==expected
    assert result['errors']==sum(expected)


def test_metric_denominators_and_labelled_corpus_inventory():
    assert classification(0,0,3,2)['precision'] is None
    assert classification(0,0,3,2)['recall']==0
    manifest,digest,total=inventory()
    assert total==56 and len(digest)==64
    assert len(manifest['ocr_cases'])==8
    assert sum(case['expected_match'] for case in manifest['image_cases'])==8


def test_quality_runs_use_separate_data_and_can_export(app,monkeypatch):
    import core.quality as quality
    report=json.loads((quality.ROOT/'docs/QUALITY_EVALUATION.json').read_text(encoding='utf-8'))
    monkeypatch.setattr(quality,'evaluate',lambda *_args,**_kwargs:report)
    with app.test_client() as client:
        before=client.get('/api/overview').json
        created=client.post('/api/evaluation/runs').json
        deadline=monotonic()+4
        while monotonic()<deadline:
            value=client.get('/api/evaluation/runs/'+created['id']).json
            if value['status']=='completed':break
            sleep(.01)
        assert value['status']=='completed'
        assert value['summary']['total']==56
        assert client.get('/api/evaluation/runs/'+created['id']+'/report.json').json['report']['dataset_version']==report['dataset_version']
        csv=client.get('/api/evaluation/runs/'+created['id']+'/report.csv')
        assert csv.status_code==200 and csv.data.startswith(b'\xef\xbb\xbf')
        after=client.get('/api/overview').json
        assert after['documents']==before['documents'] and after['checks']==before['checks']


def test_cancel_quality_run_and_reject_second_active_run(app,monkeypatch):
    entered=Event()
    def controlled(cancelled,progress):
        entered.set()
        deadline=monotonic()+5
        while monotonic()<deadline:
            if cancelled():
                from core.matcher import ComparisonCancelled
                raise ComparisonCancelled('cancelled')
            sleep(.01)
        raise RuntimeError('cancel test timed out')
    monkeypatch.setattr('core.quality.evaluate',controlled)
    with app.test_client() as client:
        created=client.post('/api/evaluation/runs').json
        assert entered.wait(2)
        assert client.post('/api/evaluation/runs').status_code==422
        assert client.get('/api/evaluation/runs/'+created['id']+'/report.json').status_code==409
        client.post('/api/evaluation/runs/'+created['id']+'/cancel')
        deadline=monotonic()+3
        while monotonic()<deadline:
            result=client.get('/api/evaluation/runs/'+created['id']).json
            if result['status']=='cancelled':break
            sleep(.01)
        assert result['status']=='cancelled' and result['report'] is None
