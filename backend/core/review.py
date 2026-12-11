"""Versioned exclusions and human review; the original Check/Match never change."""
from bisect import bisect_left, bisect_right
import json
import re
import unicodedata
from uuid import uuid4
from datetime import timezone

from sqlalchemy import select

from .locations import locate
from .matcher import ComparisonError, merge_ranges, tokenize
from .auth import actor_id
from .models import CheckAnalysis, CheckReview, MatchReview, ReviewRevision, utcnow

STATUSES = {'unreviewed':'Chưa rà soát', 'valid_citation':'Trích dẫn hợp lệ',
            'template':'Nội dung mẫu', 'needs_changes':'Cần chỉnh sửa'}
APPROVED = {'valid_citation', 'template'}
KINDS = {'manual','citation','template','references'}
EMPTY_RULES = {'version':1, 'references':False, 'templates':[]}


def timestamp(value):
    return (value if value.tzinfo else value.replace(tzinfo=timezone.utc)).isoformat()


class ReviewConflict(ComparisonError):
    pass


def validate_rules(value):
    if not isinstance(value, dict) or not isinstance(value.get('references', False), bool):
        raise ComparisonError('Quy tắc loại trừ không hợp lệ.')
    templates = value.get('templates', [])
    if not isinstance(templates, list) or len(templates)>12:
        raise ComparisonError('Tối đa 12 cụm nội dung mẫu.')
    cleaned=[]
    for template in templates:
        if not isinstance(template,str) or '\x00' in template or len(template)>2000:
            raise ComparisonError('Mỗi mẫu cần là văn bản tối đa 2.000 ký tự.')
        template=unicodedata.normalize('NFC',template).strip()
        if not 4<=len(tokenize(template))<=256:
            raise ComparisonError('Mỗi mẫu cần từ 4 đến 256 đơn vị từ để tránh bỏ nội dung quá rộng.')
        if template not in cleaned:cleaned.append(template)
    return {'version':1,'references':value.get('references',False),'templates':cleaned}


def exclusion_options(form):
    try:value=json.loads(form.get('exclusion_rules','{}'))
    except (ValueError,TypeError):raise ComparisonError('exclusion_rules phải là JSON hợp lệ.')
    return validate_rules(value)


def _ascii(value):
    return ''.join(c for c in unicodedata.normalize('NFD',value.casefold()) if unicodedata.category(c)!='Mn').replace('đ','d')


def template_hits(keys, pattern):
    """KMP keeps repeated templates linear in target size."""
    prefix=[0]*len(pattern)
    for index in range(1,len(pattern)):
        previous=prefix[index-1]
        while previous and pattern[index]!=pattern[previous]:previous=prefix[previous-1]
        if pattern[index]==pattern[previous]:previous+=1
        prefix[index]=previous
    matched=0
    for index,key in enumerate(keys):
        while matched and key!=pattern[matched]:matched=prefix[matched-1]
        if key==pattern[matched]:matched+=1
        if matched==len(pattern):
            yield index-len(pattern)+1,index+1
            matched=prefix[matched-1]


def automatic_exclusions(content,rules):
    values=[];notices=[]
    if rules.get('references'):
        headings=[]
        for match in re.finditer(r'[^\n]+',content):
            line=_ascii(match.group()).strip().strip(':')
            line=re.sub(r'^(?:(?:chuong|chapter)\s+)?(?:\d+(?:\.\d+)*|[ivxlcdm]+)[.) :\-]+','',line).strip()
            if line in {'tai lieu tham khao','danh muc tai lieu tham khao','references','bibliography'}:
                headings.append(match)
        if headings:
            heading=headings[-1]
            if heading.start()>=len(content)*.4:
                values.append({'id':str(uuid4()),'start_char':heading.start(),'end_char':len(content),
                               'kind':'references','reason':'Mục tài liệu tham khảo theo tiêu đề nhận diện',
                               'origin':'rule','rule':'references_heading_v1','active':True})
            else:notices.append('Tiêu đề tài liệu tham khảo ở đầu tài liệu: chưa tự loại trừ để tránh nhầm mục lục. Có thể chọn vùng và loại trừ thủ công.')
        else:notices.append('Chưa nhận diện được tiêu đề mục tài liệu tham khảo; không tự loại trừ phần này.')
    tokens=tokenize(content);keys=[token.value for token in tokens]
    for template in rules.get('templates',[]):
        for start,end in template_hits(keys,[token.value for token in tokenize(template)]):
            values.append({'id':str(uuid4()),'start_char':tokens[start].start,'end_char':tokens[end-1].end,
                           'kind':'template','reason':'Nội dung mẫu: '+template[:160],'origin':'rule',
                           'rule':'exact_token_template_v1','active':True})
            if len(values)>1000:raise ComparisonError('Có quá nhiều vùng nội dung mẫu. Hãy chọn mẫu dài và cụ thể hơn.')
    return values,notices


def intersection_size(first,second):
    total=i=j=0
    while i<len(first) and j<len(second):
        left,right=first[i],second[j]
        total+=max(0,min(left[1],right[1])-max(left[0],right[0]))
        if left[1]<=right[1]:i+=1
        else:j+=1
    return total


def metrics(check,matches,exclusions,entries):
    tokens=tokenize(check.content);starts=[token.start for token in tokens];ends=[token.end for token in tokens]
    def span(start,end):return bisect_right(ends,start),bisect_left(starts,end)
    matched=merge_ranges([span(match.start_char,match.end_char) for match in matches])
    matched_count=sum(end-start for start,end in matched)
    compatible=len(tokens)==check.word_count and matched_count==check.covered_words
    removed=merge_ranges([span(item['start_char'],item['end_char']) for item in exclusions if item['active']])
    excluded=sum(end-start for start,end in removed)
    covered_excluded=intersection_size(matched,removed)
    eligible=len(tokens)-excluded
    remaining=merge_ranges([span(match.start_char,match.end_char) for match in matches
                            if entries.get(match.id,{}).get('status','unreviewed') not in APPROVED])
    needs_review=sum(end-start for start,end in remaining)-intersection_size(remaining,removed)
    counts={status:0 for status in STATUSES}
    for match in matches:counts[entries.get(match.id,{}).get('status','unreviewed')]+=1
    return {'compatible':compatible,
            'original':{'words':check.word_count,'covered_words':check.covered_words,'similarity':check.similarity if check.word_count else None},
            'adjusted':{'words':eligible,'covered_words':matched_count-covered_excluded,
                        'similarity':round(100*(matched_count-covered_excluded)/eligible,2) if eligible and compatible else None},
            'remaining':{'words':eligible,'covered_words':needs_review,
                         'similarity':round(100*needs_review/eligible,2) if eligible and compatible else None},
            'excluded_words':excluded,'excluded_covered_words':covered_excluded,'active_exclusions':sum(item['active'] for item in exclusions),
            'status_counts':counts,'reviewed_matches':len(matches)-counts['unreviewed'],'total_matches':len(matches),
            'note':None if compatible else 'Lượt cũ khác phiên bản tách từ hoặc tọa độ; hãy kiểm tra lại để tính tỷ lệ điều chỉnh. Tỷ lệ gốc vẫn được giữ.'}


def read_review(db,check,matches=None,*,include_entries=True):
    matches=check.matches if matches is None else matches
    state=db.get(CheckReview,check.id)
    rows=db.scalars(select(MatchReview).where(MatchReview.check_id==check.id)).all()
    entries={row.match_id:{'status':row.status,'comment':row.comment,'updated_at':timestamp(row.updated_at)} for row in rows}
    exclusions=state.exclusions if state else []
    analysis=db.get(CheckAnalysis,check.id)
    layout=analysis.data.get('target_layout',{}) if analysis else {}
    data={'version':state.version if state else 0,'rules':state.rules if state else dict(EMPTY_RULES),
          'exclusions':[{**item,'location':locate(layout,item['start_char'],item['end_char']),
                         'excerpt':check.content[item['start_char']:item['end_char']][:200]} for item in exclusions],
          'summary':metrics(check,matches,exclusions,entries),'status_labels':STATUSES,
          'notices':state.rules.get('notices',[]) if state else [],
          'updated_at':timestamp(state.updated_at) if state else None}
    if include_entries:data['entries']=entries
    return data


def initialize_review(db,check,rules):
    exclusions,notices=automatic_exclusions(check.content,rules)
    state=CheckReview(check_id=check.id,version=0,rules={**rules,'notices':notices},exclusions=exclusions)
    db.add(state)
    db.add(ReviewRevision(check_id=check.id,version=0,action='created',payload={'rules':rules,'exclusions':exclusions,'actor_id':check.owner_id}))
    return state


def mutate_review(db,check,payload):
    if not isinstance(payload,dict) or type(payload.get('version')) is not int:
        raise ComparisonError('Cần phiên bản rà soát hợp lệ trước khi lưu.')
    state=db.get(CheckReview,check.id)
    current=state.version if state else 0
    if payload['version']!=current:raise ReviewConflict('Dữ liệu đã thay đổi ở tab khác. Tải lại trạng thái trước khi lưu.')
    action=payload.get('action')
    if not isinstance(action,str) or action not in {'rules','add_exclusion','set_exclusion','match'}:raise ComparisonError('Thao tác rà soát không hợp lệ.')
    before=read_review(db,check)
    if action!='match' and not before['summary']['compatible']:
        raise ComparisonError(before['summary']['note'])
    if state is None:
        state=initialize_review(db,check,dict(EMPTY_RULES));db.flush()
    audit={}
    if action=='rules':
        rules=validate_rules(payload.get('rules'))
        ranges,notices=automatic_exclusions(check.content,rules)
        if len(ranges)+sum(item['origin']!='rule' for item in state.exclusions)>1000:
            raise ComparisonError('Tối đa 1.000 vùng loại trừ mỗi kết quả.')
        audit={'old_rules':state.rules,'rules':rules,'previous_rule_ranges':[item for item in state.exclusions if item['origin']=='rule'],'new_rule_ranges':ranges}
        state.rules={**rules,'notices':notices}
        state.exclusions=[item for item in state.exclusions if item['origin']!='rule']+ranges
    elif action=='add_exclusion':
        value=payload.get('exclusion')
        if not isinstance(value,dict):raise ComparisonError('Vùng loại trừ không hợp lệ.')
        start,end=value.get('start_char'),value.get('end_char')
        if type(start) is not int or type(end) is not int or not 0<=start<end<=len(check.content):
            raise ComparisonError('Vị trí loại trừ nằm ngoài tài liệu kiểm tra.')
        reason=value.get('reason');kind=value.get('kind','manual')
        if not isinstance(reason,str) or not reason.strip() or len(reason)>1000 or '\x00' in reason or not isinstance(kind,str) or kind not in KINDS:
            raise ComparisonError('Cần lý do loại trừ từ 1–1.000 ký tự và loại hợp lệ.')
        tokens=tokenize(check.content);starts=[token.start for token in tokens];ends=[token.end for token in tokens]
        left,right=bisect_right(ends,start),bisect_left(starts,end)
        if left>=right:raise ComparisonError('Vùng đã chọn không có từ để loại trừ.')
        if len(state.exclusions)>=1000:raise ComparisonError('Tối đa 1.000 vùng loại trừ mỗi kết quả.')
        item={'id':str(uuid4()),'start_char':tokens[left].start,'end_char':tokens[right-1].end,
              'kind':kind,'reason':reason.strip(),'origin':'manual','active':True}
        state.exclusions=[*state.exclusions,item];audit={'exclusion':item}
    elif action=='set_exclusion':
        if not isinstance(payload.get('active'),bool):raise ComparisonError('Trạng thái loại trừ phải là true/false.')
        values=[dict(item) for item in state.exclusions]
        item=next((item for item in values if item['id']==payload.get('id')),None)
        if item is None:raise ComparisonError('Không tìm thấy vùng loại trừ của kết quả này.')
        audit={'id':item['id'],'old_active':item['active'],'active':payload['active']}
        item['active']=payload['active'];state.exclusions=values
    else:
        match=next((match for match in check.matches if match.id==payload.get('match_id')),None)
        status=payload.get('status');comment=payload.get('comment','')
        if not match or not isinstance(status,str) or status not in STATUSES:raise ComparisonError('Đoạn khớp hoặc trạng thái rà soát không hợp lệ.')
        if not isinstance(comment,str) or len(comment)>1000 or '\x00' in comment:
            raise ComparisonError('Nhận xét tối đa 1.000 ký tự.')
        row=db.get(MatchReview,match.id)
        audit={'match_id':match.id,'source_name':match.source_name,'old':{'status':row.status,'comment':row.comment} if row else {'status':'unreviewed','comment':''},
               'new':{'status':status,'comment':comment.strip()}}
        if row is None:row=MatchReview(match_id=match.id,check_id=check.id);db.add(row)
        row.status=status;row.comment=comment.strip();row.updated_at=utcnow()
    state.version=current+1;state.updated_at=utcnow();db.flush()
    after=read_review(db,check)
    db.add(ReviewRevision(check_id=check.id,version=state.version,action=action,
                          payload={**audit,'actor_id':actor_id() or check.owner_id,'before':before['summary'],'after':after['summary']}))
    return after
