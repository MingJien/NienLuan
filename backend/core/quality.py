"""Reproducible synthetic quality corpus; never uses documents in the user's library."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import platform
import re
from threading import Event
from time import perf_counter
import unicodedata

from docx import Document as WordDocument
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps, __version__ as pillow_version
import pymupdf
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from .extractor import extract_bytes
from .matcher import ComparisonCancelled, ComparisonError, compare, merge_ranges, tokenize
from .media import checkpoint, compare_visual
from .models import QualityRun, utcnow
from .ocr import ENGINE_LOCK, available as ocr_available, tessdata

ROOT=Path(__file__).resolve().parents[2]
GENERATOR_VERSION='quality_generator_v1'


def inventory():
    raw=(ROOT/'samples/quality_manifest.json').read_bytes()
    manifest=json.loads(raw)
    base=(ROOT/'samples/evaluation_cases.json').read_bytes()
    digest=sha256(raw+base+GENERATOR_VERSION.encode()).hexdigest()
    count=len(manifest['text_cases'])*4+len(manifest['ocr_cases'])+len(manifest['image_cases'])
    return manifest,digest,count


def font_path():
    candidates=[Path('C:/Windows/Fonts/arial.ttf'),Path('/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'),
                Path('/System/Library/Fonts/Supplemental/Arial.ttf')]
    result=next((path for path in candidates if path.is_file()),None)
    if result is None:raise ComparisonError('Cần font Unicode Arial hoặc DejaVu Sans để tạo mẫu đánh giá.')
    return result


def render_text(text,font):
    image=Image.new('RGB',(1600,340),'white');draw=ImageDraw.Draw(image)
    for index,line in enumerate(text.split('\n')):
        draw.text((48,48+index*115),line,font=ImageFont.truetype(str(font),46),fill='black')
    return image


def image_bytes(image,format='PNG',**options):
    stream=BytesIO();image.save(stream,format=format,**options);return stream.getvalue()


def diagram():
    image=Image.new('RGB',(800,600),'white');draw=ImageDraw.Draw(image)
    draw.rectangle((80,80,410,420),fill='#2372a0');draw.ellipse((330,260,700,550),fill='#cb7528')
    draw.line((0,580,780,20),fill='#172833',width=18)
    return image


def changed_image(image,kind,font):
    if kind=='exact':return image.copy(),'PNG',{}
    if kind=='resize':return image.resize((400,300)),'PNG',{}
    if kind=='jpeg':return image,'JPEG',{'quality':55}
    if kind=='brightness':return ImageEnhance.Brightness(image).enhance(1.1),'PNG',{}
    if kind=='blur':return image.filter(ImageFilter.GaussianBlur(1.2)),'PNG',{}
    if kind=='rotate':return image.rotate(2,expand=True,fillcolor='white'),'PNG',{}
    if kind=='crop':return image.crop((80,60,720,540)),'PNG',{}
    if kind=='mirror':return ImageOps.mirror(image),'PNG',{}
    if kind in ('white','black'):return Image.new('RGB',image.size,kind),'PNG',{}
    if kind=='different_text':return render_text('Biological systems and human genetics.\nScientific experiments measure cell growth.',font),'PNG',{}
    if kind=='unrelated':
        other=Image.new('RGB',image.size,'#f2d384');draw=ImageDraw.Draw(other)
        draw.polygon([(100,100),(650,80),(400,550)],fill='#91214e');draw.rectangle((50,300,300,500),fill='#568c31')
        return other,'PNG',{}
    raise ComparisonError('Biến thể ảnh trong manifest chưa được hỗ trợ.')


def edit_counts(reference,hypothesis):
    """Levenshtein S/D/I alignment with bounded rows; ties are deterministic."""
    previous=[(index,0,index,0) for index in range(len(hypothesis)+1)]
    for i,left in enumerate(reference,1):
        current=[(i,0,0,i)]
        for j,right in enumerate(hypothesis,1):
            if left==right:current.append(previous[j-1]);continue
            distance,s,ins,d=previous[j-1];sub=(distance+1,s+1,ins,d)
            distance,s,ins,d=current[j-1];insert=(distance+1,s,ins+1,d)
            distance,s,ins,d=previous[j];delete=(distance+1,s,ins,d+1)
            current.append(min((sub,insert,delete),key=lambda value:value[0]))
        previous=current
    distance,sub,insert,delete=previous[-1]
    return {'errors':distance,'substitutions':sub,'insertions':insert,'deletions':delete,
            'reference_units':len(reference),'rate':distance/len(reference) if reference else None}


def text_normalized(value):
    return re.sub(r'\s+',' ',unicodedata.normalize('NFC',value).casefold()).strip()


def classification(tp,fp,fn,tn):
    return {'tp':tp,'fp':fp,'fn':fn,'tn':tn,
            'precision':tp/(tp+fp) if tp+fp else None,'recall':tp/(tp+fn) if tp+fn else None,
            'f1':2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None}


def evaluate(cancelled=None,progress=None):
    manifest,digest,total=inventory();font=font_path()
    cases=[];started=perf_counter()
    def record(value):
        checkpoint(cancelled);cases.append(value)
        if progress:progress(len(cases),total,value['name'])
    samples={row['name']:row for row in json.loads((ROOT/'samples/evaluation_cases.json').read_text(encoding='utf-8'))['cases']}
    tp=fp=fn=tn=0
    for case in manifest['text_cases']:
        row=samples[case['sample_name']]
        target=unicodedata.normalize(row.get('target_normalization','NFC'),row['target'])
        refs=[{'id':str(index),'filename':f'source-{index}.txt','content':text} for index,text in enumerate(row['sources'])]
        for threshold in (4,8,12,24):
            checkpoint(cancelled);tick=perf_counter();result=compare(target,refs,threshold,is_cancelled=cancelled)
            expected={pos for start,end in case['expected_ranges'][str(threshold)] for pos in range(start,end)}
            actual={pos for match in result['matches'] for pos in range(match['start_token'],match['end_token'])}
            values=(len(expected & actual),len(actual-expected),len(expected-actual),result['word_count']-len(expected|actual))
            tp+=values[0];fp+=values[1];fn+=values[2];tn+=values[3]
            record({'id':case['id']+'_'+str(threshold),'name':case['name']+f' · ngưỡng {threshold}',
                    'category':'text','status':'measured','passed':expected==actual,'min_words':threshold,
                    'expected_words':len(expected),'actual_words':len(actual),'metrics':classification(*values),
                    'elapsed_ms':round((perf_counter()-tick)*1000,2)})
    word_totals={'errors':0,'reference_units':0};char_totals={'errors':0,'reference_units':0}
    ocr_errors=0
    for case in manifest['ocr_cases']:
        checkpoint(cancelled);tick=perf_counter();text=manifest['reference_texts'][case['reference_key']]
        image=render_text(text,font);kind=case['fixture'];reference=text;filename=case['id']+'.png'
        if kind=='blur':image=image.filter(ImageFilter.GaussianBlur(1.4))
        if kind=='skew':image=image.rotate(2.5,expand=True,fillcolor='white')
        if kind=='small':image=image.resize((600,128),Image.Resampling.LANCZOS)
        raw=image_bytes(image)
        try:
            if kind in ('pdf','mixed_pdf'):
                with ENGINE_LOCK,pymupdf.open() as doc:
                    page=doc.new_page(width=800,height=300 if kind=='mixed_pdf' else 170)
                    top=100 if kind=='mixed_pdf' else 0
                    if kind=='mixed_pdf':
                        native=manifest['reference_texts']['native_en'];page.insert_text((30,40),native)
                        reference=native+'\n'+text
                    page.insert_image(pymupdf.Rect(0,top,800,top+170),stream=raw)
                    raw=doc.tobytes()
                filename=case['id']+'.pdf'
            elif kind=='docx':
                doc=WordDocument();native=manifest['reference_texts']['native_vi'];doc.add_paragraph(native)
                doc.add_picture(BytesIO(raw));stream=BytesIO();doc.save(stream);raw=stream.getvalue()
                filename=case['id']+'.docx';reference=native+'\n'+text
            value=extract_bytes(filename,raw,is_cancelled=cancelled)
            words=edit_counts([t.value for t in tokenize(reference)],[t.value for t in tokenize(value['content'])])
            chars=edit_counts(text_normalized(reference),text_normalized(value['content']))
            for aggregate,measurement in ((word_totals,words),(char_totals,chars)):
                aggregate['errors']+=measurement['errors'];aggregate['reference_units']+=measurement['reference_units']
            record({'id':case['id'],'name':case['name'],'category':'ocr','status':'measured',
                    'reference_text':reference,'recognized_text':value['content'],'wer':words,'cer':chars,
                    'input_sha256':sha256(raw).hexdigest(),'ocr_units':value['extraction']['ocr_units'],
                    'elapsed_ms':round((perf_counter()-tick)*1000,2)})
        except ComparisonCancelled:raise
        except Exception as error:
            ocr_errors+=1;record({'id':case['id'],'name':case['name'],'category':'ocr','status':'error','error':str(error),
                                 'elapsed_ms':round((perf_counter()-tick)*1000,2)})
    image_tp=image_fp=image_fn=image_tn=0;image_errors=0;sources={}
    for case in manifest['image_cases']:
        checkpoint(cancelled);tick=perf_counter()
        try:
            source_type=case['source']
            base=diagram() if source_type=='diagram' else render_text('Document comparison keeps source references.\nStudents review matching passages and images.',font)
            if source_type not in sources:
                sources[source_type]=extract_bytes('source.png',image_bytes(base),is_cancelled=cancelled)
            target,fmt,opts=changed_image(base,case['transform'],font);raw=image_bytes(target,fmt,**opts)
            extracted=extract_bytes('target.jpg' if fmt=='JPEG' else 'target.png',raw,is_cancelled=cancelled)
            result=compare_visual(extracted['assets'],[{'id':'source','filename':'source.png','assets':sources[source_type]['assets']}],cancelled)
            predicted=bool(result['matched_count']);expected=case['expected_match']
            image_tp+=int(predicted and expected);image_fp+=int(predicted and not expected)
            image_fn+=int(not predicted and expected);image_tn+=int(not predicted and not expected)
            record({'id':case['id'],'name':case['name'],'category':'image','status':'measured','expected_match':expected,
                    'predicted_match':predicted,'passed':predicted==expected,
                    'score':max((match['score'] for match in result['matches']),default=None),
                    'input_sha256':sha256(raw).hexdigest(),'elapsed_ms':round((perf_counter()-tick)*1000,2)})
        except ComparisonCancelled:raise
        except Exception as error:
            image_errors+=1;record({'id':case['id'],'name':case['name'],'category':'image','status':'error','error':str(error),
                                    'elapsed_ms':round((perf_counter()-tick)*1000,2)})
    models={}
    for language in ('vie','eng'):
        path=tessdata()/(language+'.traineddata')
        models[language]=sha256(path.read_bytes()).hexdigest() if path.is_file() else None
    return {'created_at_utc':datetime.now(timezone.utc).isoformat(),'dataset_version':manifest['version'],'dataset_sha256':digest,'generator_version':GENERATOR_VERSION,'seed':manifest['seed'],
            'data_kind':manifest['data_kind'],'limitations':manifest['description'],
            'environment':{'python':platform.python_version(),'platform':platform.platform(),'pymupdf':pymupdf.VersionBind,
                           'pillow':pillow_version,'font':font.name,'font_sha256':sha256(font.read_bytes()).hexdigest(),'models_sha256':models},
            'normalization':'NFC + casefold; WER dùng đơn vị từ Unicode, CER chuẩn hóa khoảng trắng',
            'elapsed_ms':round((perf_counter()-started)*1000,2),'cases':cases,
            'summary':{'total':len(cases),'errors':ocr_errors+image_errors,'text':classification(tp,fp,fn,tn),
                       'text_cases_passed':sum(row.get('passed',False) for row in cases if row['category']=='text'),
                       'text_cases':sum(row['category']=='text' for row in cases),
                       'ocr_cases':len(manifest['ocr_cases']),'ocr_errors':ocr_errors,
                       'wer':{**word_totals,'rate':word_totals['errors']/word_totals['reference_units'] if word_totals['reference_units'] else None},
                       'cer':{**char_totals,'rate':char_totals['errors']/char_totals['reference_units'] if char_totals['reference_units'] else None},
                       'images':classification(image_tp,image_fp,image_fn,image_tn),'image_errors':image_errors}}


def run_dict(row,include_report=False):
    value={'id':row.id,'status':row.status,'processed':row.processed,'total':row.total,'current_case':row.current_case,
           'error':row.error,'created_at':row.created_at.replace(tzinfo=timezone.utc).isoformat(),
           'updated_at':row.updated_at.replace(tzinfo=timezone.utc).isoformat()}
    if row.report:
        value['summary']=row.report['summary'];value['dataset_version']=row.report['dataset_version']
    if include_report:value['report']=row.report
    return value


class QualityManager:
    def __init__(self,engine,lock):
        self.sessions=sessionmaker(bind=engine,expire_on_commit=False);self.lock=lock
        self.executor=ThreadPoolExecutor(max_workers=1,thread_name_prefix='dauvet-quality');self.events={};self.closed=False
        with self.lock,self.sessions.begin() as db:
            for row in db.scalars(select(QualityRun).where(QualityRun.status.in_(('queued','running','cancelling')))):
                row.status='failed';row.error='Đánh giá bị gián đoạn do khởi động lại. Có thể chạy lại trên cùng bộ mẫu.'

    def start(self, *, owner_id=None):
        if not ocr_available():raise ComparisonError('Thiếu mô hình OCR tiếng Việt/Anh. Cài mô hình trước khi chạy bộ đánh giá.')
        _,_,total=inventory()
        with self.lock:
            with self.sessions.begin() as db:
                if self.closed or db.scalar(select(QualityRun.id).where(QualityRun.status.in_(('queued','running','cancelling')))):
                    raise ComparisonError('Đã có một lượt đánh giá đang chạy. Hãy đợi hoặc hủy lượt đó.')
                row=QualityRun(total=total, owner_id=owner_id);db.add(row);db.flush();identifier=row.id
            event=Event();self.events[identifier]=event
            self.executor.submit(self._run,identifier,event)
        return self.get(identifier)

    def get(self,identifier,include_report=False):
        with self.sessions() as db:
            row=db.get(QualityRun,identifier);return run_dict(row,include_report) if row else None

    def listing(self, *, owner_id=None, scoped=False):
        with self.sessions() as db:return [run_dict(row) for row in db.scalars(select(QualityRun).where(QualityRun.owner_id == owner_id if scoped else True).order_by(QualityRun.created_at.desc()).limit(20))]

    def cancel(self,identifier):
        with self.lock,self.sessions.begin() as db:
            row=db.get(QualityRun,identifier)
            if row is None:return None
            if row.status in ('queued','running','cancelling'):
                event=self.events.get(identifier)
                if event:event.set()
                row.status='cancelling';row.updated_at=utcnow()
            return run_dict(row)

    def _run(self,identifier,event):
        try:
            def progress(processed,total,name):
                checkpoint(event.is_set)
                with self.lock,self.sessions.begin() as db:
                    row=db.get(QualityRun,identifier);row.processed=processed;row.total=total;row.current_case=name;row.updated_at=utcnow()
            with self.lock,self.sessions.begin() as db:
                checkpoint(event.is_set);row=db.get(QualityRun,identifier);row.status='running'
            report=evaluate(event.is_set,progress)
            with self.lock,self.sessions.begin() as db:
                checkpoint(event.is_set);row=db.get(QualityRun,identifier)
                row.report=report;row.status='completed';row.updated_at=utcnow()
        except Exception as error:
            with self.lock,self.sessions.begin() as db:
                row=db.get(QualityRun,identifier);row.status='cancelled' if event.is_set() or isinstance(error,ComparisonCancelled) else 'failed'
                row.error=None if row.status=='cancelled' else str(error);row.updated_at=utcnow()
        finally:
            with self.lock:self.events.pop(identifier,None)

    def shutdown(self):
        with self.lock:
            self.closed=True
            for event in self.events.values():event.set()
        self.executor.shutdown(wait=True)
