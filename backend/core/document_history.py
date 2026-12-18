"""Transactional file versions, immutable management events and in-app notices."""
from copy import deepcopy
from datetime import timezone
from io import BytesIO
import mimetypes
from pathlib import Path

from flask import abort, jsonify, request, send_file
from sqlalchemy import and_, exists, func, or_, select, update
from sqlalchemy.orm import sessionmaker

from .auth import actor, actor_id, admin_document_context, authorize_document, enabled, owns_document
from .extractor import DocumentError
from .media import preview
from .models import Document, DocumentAudit, DocumentFile, DocumentVersion, Notification, User, utcnow

ACTIONS = {
    'baseline': 'Ghi nhận dữ liệu cũ', 'uploaded': 'Tải tài liệu lên',
    'metadata_updated': 'Sửa thông tin', 'submitted': 'Gửi duyệt công khai',
    'file_replaced': 'Thay tệp / tạo phiên bản', 'original_restored': 'Bổ sung tệp gốc',
    'approved': 'Duyệt công khai', 'published': 'Quản trị viên công khai tài liệu', 'rejected': 'Từ chối công khai',
    'deleted': 'Xóa tài liệu', 'exported': 'Xuất danh sách',
}


def timestamp(value):
    if value is None: return None
    if value.tzinfo is None: value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def document_state(document):
    return deepcopy({key: getattr(document, key) for key in (
        'filename', 'title', 'author', 'publication_year', 'description', 'tags', 'sha256',
        'visibility', 'publication_status', 'published_collection_id', 'review_note',
        'revision', 'file_version', 'original_size')})


def capture_version(db, document, *, payload=None, reason='upload', legacy=False):
    """Version bytes never change, except restoring missing identical original bytes."""
    db.flush()
    number = document.file_version or 1
    existing = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document.id,
                                                      DocumentVersion.version_no == number))
    if existing:
        if payload is not None and not existing.original_available and existing.sha256 == document.sha256:
            existing.original = payload; existing.original_available = True
        return existing
    if payload is None:
        original = db.get(DocumentFile, document.id)
        payload = original.payload if original else None
    current = None if legacy else actor()
    row = DocumentVersion(document_id=document.id, version_no=number, filename=document.filename,
                          file_type=document.file_type, sha256=document.sha256, size_bytes=document.size_bytes,
                          word_count=document.word_count, content=document.content, assets=deepcopy(document.assets),
                          extraction=deepcopy(document.extraction), metadata_snapshot=document_state(document),
                          original=payload, original_available=payload is not None,
                          created_by=current.id if current else None,
                          actor_name=current.display_name if current else 'Hệ thống (ghi nhận bản hiện có)',
                          reason='legacy_baseline' if legacy else reason)
    db.add(row)
    return row


def record_event(db, document, action, *, before=None, details=None):
    current = actor()
    title = (document.title or document.filename) if document else 'Danh sách quản lý tài liệu'
    row = DocumentAudit(document_id=document.id if document else None,
                        document_key=document.id if document else None,
                        owner_id=(document.uploader_id or document.collection.owner_id) if document else None,
                        actor_id=current.id if current else None,
                        actor_name=current.display_name if current else 'Hệ thống',
                        actor_username=current.username if current else '',
                        actor_role=current.role if current else 'system', action=action, title=title,
                        details={'before': before, 'after': document_state(document) if document and action != 'deleted' else None,
                                 **(details or {})})
    db.add(row); db.flush()
    if document is None: return row
    recipients = {}
    if document.publication_status == 'pending' and action in {
            'uploaded','submitted','metadata_updated','file_replaced','original_restored'}:
        for identifier in db.scalars(select(User.id).where(User.role == 'admin', User.is_active.is_(True))):
            recipients[identifier] = ('admin', 'submission', 'Có tài liệu chờ duyệt',
                                     f'{title} · phiên bản tệp {document.file_version}. Cần quản trị viên xem và duyệt.')
    owner = document.uploader_id or document.collection.owner_id
    if owner and action in {'approved','rejected'}:
        message = 'Tài liệu đã được duyệt vào kho chung' if action == 'approved' else 'Tài liệu bị từ chối công khai'
        recipients[owner] = ('owner', action, message, f'{title}. {document.review_note}'.strip())
    elif owner and current and owner != current.id and action in {'metadata_updated','file_replaced','deleted','original_restored'}:
        recipients[owner] = ('owner', action, 'Quản trị viên đã cập nhật tài liệu' if action != 'deleted' else 'Tài liệu đã được xóa',
                             f'{title}. {ACTIONS[action]}.')
    for recipient, (audience, kind, heading, body) in recipients.items():
        db.add(Notification(recipient_id=recipient, event_id=row.id, document_id=document.id,
                            audience=audience, kind=kind, title=heading, body=body[:2400]))
    db.flush()
    return row


def initialize_versions(engine):
    """Add a truthful baseline once; never invent earlier versions or past actions."""
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    while True:
        with sessions.begin() as db:
            rows = db.scalars(select(Document).where(~exists(select(DocumentVersion.id).where(
                DocumentVersion.document_id == Document.id))).order_by(Document.id).limit(25)).all()
            if not rows: return
            for document in rows:
                capture_version(db, document, legacy=True)
                db.add(DocumentAudit(document_id=document.id, document_key=document.id,
                                     owner_id=document.uploader_id or document.collection.owner_id,
                                     actor_name='Hệ thống (nâng cấp)', actor_role='system', action='baseline',
                                     title=document.title or document.filename,
                                     details={'note':'Ghi nhận bản hiện có khi nâng cấp; không có lịch sử trước thời điểm này.'}))


def version_dict(row):
    return {'id':row.id, 'version_no':row.version_no, 'filename':row.filename, 'file_type':row.file_type,
            'sha256':row.sha256, 'size_bytes':row.size_bytes, 'word_count':row.word_count,
            'original_available':row.original_available, 'actor_name':row.actor_name,
            'created_at':timestamp(row.created_at), 'reason':row.reason, 'metadata':row.metadata_snapshot}


def audit_dict(row):
    return {'id':row.id, 'document_id':row.document_id, 'document_key':row.document_key, 'title':row.title,
            'actor_name':row.actor_name, 'actor_username':row.actor_username, 'actor_role':row.actor_role,
            'action':row.action, 'action_label':ACTIONS.get(row.action,row.action),
            'details':row.details, 'created_at':timestamp(row.created_at)}


def register_history(app, Session, lock):
    def page_args():
        try:
            page = max(1,min(100000,int(request.args.get('page',1))))
            limit = max(1,min(100,int(request.args.get('limit',20))))
        except (TypeError,ValueError): raise DocumentError('Trang và số dòng phải là số nguyên.')
        return page,limit

    def personal_document(document_id):
        document = Session().get(Document,document_id)
        authorize_document(document)
        if enabled() and not owns_document(document) and not admin_document_context(): abort(404)
        return document

    def notifications_scope():
        return and_(Notification.recipient_id == actor_id(),
                    or_(Notification.audience == 'owner', actor().role == 'admin'))

    @app.get('/api/notifications/unread-count')
    def unread_count():
        count = Session().scalar(select(func.count()).select_from(Notification).where(
            notifications_scope(),Notification.read_at.is_(None))) or 0
        return jsonify({'unread_count':count})

    @app.get('/api/notifications')
    def notifications():
        db = Session();page,limit = page_args()
        query = select(Notification).where(notifications_scope())
        if request.args.get('unread') == '1': query = query.where(Notification.read_at.is_(None))
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = db.scalars(query.order_by(Notification.created_at.desc(),Notification.id.desc()).offset((page-1)*limit).limit(limit)).all()
        count = db.scalar(select(func.count()).select_from(Notification).where(notifications_scope(),Notification.read_at.is_(None))) or 0
        return jsonify({'items':[{'id':r.id,'title':r.title,'body':r.body,'kind':r.kind,
                                 'document_id':r.document_id,'read_at':timestamp(r.read_at),'created_at':timestamp(r.created_at)} for r in rows],
                        'total':total,'page':page,'limit':limit,'unread_count':count})

    @app.patch('/api/notifications/<notification_id>/read')
    def mark_read(notification_id):
        with lock:
            db = Session()
            row = db.scalar(select(Notification).where(Notification.id == notification_id,notifications_scope()))
            if row is None: abort(404)
            if row.read_at is None: row.read_at = utcnow()
            db.commit()
        return jsonify({'message':'Đã đánh dấu đã đọc.'})

    @app.post('/api/notifications/read-all')
    def read_all():
        with lock:
            db = Session();db.execute(update(Notification).where(notifications_scope(),Notification.read_at.is_(None))
                                      .values(read_at=utcnow()).execution_options(synchronize_session=False));db.commit()
        return jsonify({'message':'Đã đánh dấu tất cả đã đọc.'})

    @app.get('/api/documents/<document_id>/versions')
    @app.get('/api/admin/documents/<document_id>/versions')
    def versions(document_id):
        document = personal_document(document_id);db = Session();page,limit = page_args()
        query = select(DocumentVersion).where(DocumentVersion.document_id == document.id)
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = db.scalars(query.order_by(DocumentVersion.version_no.desc()).offset((page-1)*limit).limit(limit)).all()
        return jsonify({'items':[version_dict(row) for row in rows], 'total':total,'page':page,'limit':limit,
                        'current_version':document.file_version,'title':document.title or document.filename})

    @app.get('/api/documents/<document_id>/versions/<version_id>')
    @app.get('/api/admin/documents/<document_id>/versions/<version_id>')
    def version_detail(document_id,version_id):
        personal_document(document_id)
        row = Session().scalar(select(DocumentVersion).where(DocumentVersion.id == version_id,DocumentVersion.document_id == document_id))
        if row is None: abort(404)
        return jsonify({**version_dict(row),'content':row.content,'images':[preview(a) for a in row.assets]})

    @app.get('/api/documents/<document_id>/versions/<version_id>/download')
    @app.get('/api/admin/documents/<document_id>/versions/<version_id>/download')
    def version_download(document_id,version_id):
        personal_document(document_id)
        row = Session().scalar(select(DocumentVersion).where(DocumentVersion.id == version_id,DocumentVersion.document_id == document_id))
        if row is None: abort(404)
        if request.args.get('format') == 'text':
            return send_file(BytesIO(row.content.encode('utf-8')),mimetype='text/plain; charset=utf-8',as_attachment=True,
                             download_name=f'{Path(row.filename).stem}-v{row.version_no}-trich-xuat.txt')
        if not row.original_available: abort(409,description='Phiên bản cũ chưa có tệp gốc. Hãy tải bản chữ trích xuất.')
        return send_file(BytesIO(row.original),mimetype=mimetypes.guess_type(row.filename)[0] or 'application/octet-stream',
                         as_attachment=True,download_name=f'{Path(row.filename).stem}-v{row.version_no}{Path(row.filename).suffix}')

    @app.get('/api/documents/<document_id>/activity')
    @app.get('/api/admin/documents/<document_id>/activity')
    def document_activity(document_id):
        personal_document(document_id);db = Session();page,limit = page_args()
        query = select(DocumentAudit).where(DocumentAudit.document_key == document_id)
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = db.scalars(query.order_by(DocumentAudit.id.desc()).offset((page-1)*limit).limit(limit)).all()
        return jsonify({'items':[audit_dict(row) for row in rows],'total':total,'page':page,'limit':limit})

    @app.get('/api/admin/document-activity')
    def management_activity():
        db = Session();page,limit = page_args();query = select(DocumentAudit)
        action = request.args.get('action','')
        if action:
            if action not in ACTIONS: raise DocumentError('Loại thao tác không hợp lệ.')
            query = query.where(DocumentAudit.action == action)
        q = request.args.get('q','').strip()[:120]
        if q: query = query.where(or_(DocumentAudit.title.ilike(f'%{q}%'),DocumentAudit.actor_username.ilike(f'%{q}%'),DocumentAudit.actor_name.ilike(f'%{q}%')))
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = db.scalars(query.order_by(DocumentAudit.id.desc()).offset((page-1)*limit).limit(limit)).all()
        return jsonify({'items':[audit_dict(row) for row in rows],'total':total,'page':page,'limit':limit,'actions':ACTIONS})
