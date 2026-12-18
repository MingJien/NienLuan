"""Filtered management exports with real XLSX files and safe spreadsheet text."""
from datetime import datetime, timezone
from io import BytesIO
import re
from xml.etree import ElementTree as ET
from zipfile import ZIP_DEFLATED, ZipFile

from flask import request, send_file
from sqlalchemy import func, or_, select
from sqlalchemy.orm import defer

from .document_history import record_event, timestamp
from .extractor import DocumentError
from .models import Document, User

STATUS = {'private':'Riêng tư','pending':'Chờ duyệt','approved':'Đã công khai','rejected':'Bị từ chối'}
HEADERS = ['STT','Tên tài liệu','Tên tệp','Người tải','Tên đăng nhập','Vai trò khi tải','Kho lưu',
           'Kho chung','Phạm vi','Trạng thái','Phiên bản tệp','Số từ','Dung lượng (byte)',
           'Ngày tải (UTC)','Ngày duyệt (UTC)','Ghi chú duyệt']
BAD_XML = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff\ufffe\uffff]')


def filtered_documents(args, *, for_export=False):
    query = select(Document).options(defer(Document.content),defer(Document.assets))
    if for_export: query = query.options(defer(Document.extraction))
    q = args.get('q','').strip()[:120]
    if q:
        query = query.where(or_(Document.title.ilike(f'%{q}%'),Document.filename.ilike(f'%{q}%'),
                                Document.uploader.has(or_(User.username.ilike(f'%{q}%'),User.display_name.ilike(f'%{q}%')))))
    for key,allowed in [('visibility',('private','public')),
                        ('publication_status',('private','pending','approved','rejected')),('uploader_role',('admin','user'))]:
        value = args.get(key,'')
        if value:
            if value not in allowed: raise DocumentError('Bộ lọc tài liệu không hợp lệ.')
            query = query.where(getattr(Document,key) == value)
    if args.get('uploader_id'): query = query.where(Document.uploader_id == args['uploader_id'])
    return query


def export_row(number,document):
    user = document.uploader
    return [number,document.title or document.filename,document.filename,
            user.display_name if user else 'Chưa xác định',user.username if user else '',
            'Admin' if document.uploader_role == 'admin' else 'User',document.collection.name,
            document.published_collection.name if document.published_collection else '',
            'Công khai' if document.visibility == 'public' else 'Riêng tư',
            STATUS.get(document.publication_status,document.publication_status),document.file_version,
            document.word_count,document.size_bytes,timestamp(document.created_at),timestamp(document.reviewed_at) or '',document.review_note]


def clean_cell(value):
    return BAD_XML.sub('',str(value if value is not None else ''))


def xlsx_bytes(rows):
    ns = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
    ET.register_namespace('',ns)
    def tag(name): return '{'+ns+'}'+name
    sheet = ET.Element(tag('worksheet'))
    ET.SubElement(sheet,tag('dimension'),ref=f'A1:P{len(rows)+1}')
    views = ET.SubElement(sheet,tag('sheetViews'));view = ET.SubElement(views,tag('sheetView'),workbookViewId='0')
    ET.SubElement(view,tag('pane'),ySplit='1',topLeftCell='A2',activePane='bottomLeft',state='frozen')
    columns = ET.SubElement(sheet,tag('cols'))
    widths = [7,36,30,24,21,17,26,26,16,19,17,12,21,26,26,42]
    for index,width in enumerate(widths,1): ET.SubElement(columns,tag('col'),min=str(index),max=str(index),width=str(width),customWidth='1')
    data = ET.SubElement(sheet,tag('sheetData'))
    for row_number,values in enumerate([HEADERS,*rows],1):
        row = ET.SubElement(data,tag('row'),r=str(row_number),**({'ht':'30','customHeight':'1'} if row_number == 1 else {}))
        for index,value in enumerate(values):
            ref = chr(65+index)+str(row_number)
            if row_number > 1 and isinstance(value,(int,float)):
                cell = ET.SubElement(row,tag('c'),r=ref);ET.SubElement(cell,tag('v')).text=str(value)
            else:
                cell = ET.SubElement(row,tag('c'),r=ref,t='inlineStr',**({'s':'1'} if row_number == 1 else {}))
                inline = ET.SubElement(cell,tag('is'));text = ET.SubElement(inline,tag('t'),{'{http://www.w3.org/XML/1998/namespace}space':'preserve'})
                text.text=clean_cell(value)
    ET.SubElement(sheet,tag('autoFilter'),ref=f'A1:P{len(rows)+1}')
    parts = {
        '[Content_Types].xml':'''<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>''',
        '_rels/.rels':'''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>''',
        'xl/workbook.xml':'''<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="Tài liệu" sheetId="1" r:id="rId1"/></sheets></workbook>''',
        'xl/_rels/workbook.xml.rels':'''<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>''',
        'xl/styles.xml':'''<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font></fonts><fills count="3"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF25483F"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyAlignment="1"><alignment vertical="center" wrapText="1"/></xf></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>''',
        'xl/worksheets/sheet1.xml':ET.tostring(sheet,encoding='utf-8',xml_declaration=True),
    }
    output = BytesIO()
    with ZipFile(output,'w',ZIP_DEFLATED) as archive:
        for name,value in parts.items(): archive.writestr(name,value.encode('utf-8') if isinstance(value,str) else value)
    return output.getvalue()


def register_exports(app,Session,lock):
    @app.get('/api/admin/documents/export.xlsx')
    def export_documents():
        with lock:
            db = Session();query = filtered_documents(request.args,for_export=True)
            total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
            if total > 20000: raise DocumentError('Mỗi lần xuất tối đa 20.000 tài liệu. Hãy thu hẹp bộ lọc.')
            rows = [export_row(index,document) for index,document in enumerate(db.scalars(
                query.order_by(Document.created_at.desc(),Document.id.desc())),1)]
            payload = xlsx_bytes(rows)
            record_event(db,None,'exported',details={'format':'xlsx','count':len(rows),
                         'filters':{key:request.args.get(key,'') for key in ('q','uploader_role','visibility','publication_status','uploader_id')}})
            db.commit()
        return send_file(BytesIO(payload),mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                         as_attachment=True,download_name=f'DauVet-danh-sach-{datetime.now(timezone.utc):%Y%m%d}.xlsx')
