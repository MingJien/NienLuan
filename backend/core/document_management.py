"""Document ownership, original downloads and explicit publication moderation."""
from functools import wraps
from hashlib import sha256
from io import BytesIO
import json
import mimetypes
from pathlib import Path

from flask import abort, jsonify, request, send_file
from sqlalchemy import func, or_, select
from sqlalchemy.orm import defer

from .auth import (actor, actor_id, authorize_document, can_write_document,
                   collection_documents, enabled, owns_document, published_scope)
from .catalog import clean_text, metadata_values, required_collection, upload_metadata
from .extractor import DocumentError, EXTRACTION_VERSION, extract_bytes, read_upload
from .models import Collection, Document, DocumentFile, User, utcnow
from .document_history import capture_version, document_state, record_event
from .document_exports import filtered_documents


def publication_fields(document):
    uploader = document.uploader
    return {
        'uploader_id': document.uploader_id,
        'uploader_name': uploader.display_name if uploader else 'Dữ liệu cũ chưa xác định',
        'uploader_username': uploader.username if uploader else '',
        'uploader_role': document.uploader_role,
        'origin_collection_name': document.collection.name,
        'visibility': document.visibility, 'publication_status': document.publication_status,
        'published_collection_id': document.published_collection_id,
        'published_collection_name': document.published_collection.name if document.published_collection else None,
        'review_note': document.review_note, 'reviewed_by': document.reviewed_by,
        'reviewed_at': document.reviewed_at.isoformat() if document.reviewed_at else None,
        'revision': document.revision, 'original_available': document.original_size > 0,
        'file_version': document.file_version,
        'can_view_history': not enabled() or owns_document(document) or bool(actor() and actor().role == 'admin'),
        'can_write': can_write_document(document),
        'can_download': True,
    }


def validate_visibility(value):
    if value not in ('private', 'public'):
        raise DocumentError('Chọn riêng tư hoặc công khai cho tài liệu.')
    return value


def personal_collection(db, owner_id):
    if owner_id is None:
        raise DocumentError('Chưa xác định chủ sở hữu. Hãy thiết lập tài khoản quản trị trước.')
    key = owner_id + ':' + sha256('tài liệu cá nhân'.encode()).hexdigest()
    collection = db.scalar(select(Collection).where(Collection.name_key == key))
    if collection is None:
        collection = Collection(name='Tài liệu cá nhân', name_key=key, owner_id=owner_id, is_shared=False)
        db.add(collection); db.flush()
    return collection


def unpublish(db, document, visibility):
    document.visibility = validate_visibility(visibility)
    document.publication_status = 'pending' if visibility == 'public' else 'private'
    document.published_collection_id = None
    document.published_collection = None
    document.review_note = ''
    document.reviewed_by = None
    document.reviewed_at = None
    if visibility == 'private' and document.collection.is_shared:
        collection = personal_collection(db, document.uploader_id or document.collection.owner_id)
        document.collection_id = collection.id
        document.collection = collection


def check_revision(document, value, *, required=False):
    if value is None and not required:
        return
    if type(value) is not int or value != document.revision:
        abort(409, description='Tài liệu đã thay đổi. Tải lại thông tin trước khi tiếp tục.')


def publish_admin_document(db,document,values,previous_collection_id=None):
    """An administrator publishes their own material directly; user submissions stay moderated."""
    if not (enabled() and actor() and actor().role=='admin' and owns_document(document)
            and document.visibility=='public'):
        return False
    identifier=values.get('public_collection_id') or previous_collection_id
    if not identifier and document.collection.is_shared:identifier=document.collection_id
    if not identifier:
        choices=db.scalars(select(Collection).where(Collection.is_shared.is_(True)).limit(2)).all()
        if len(choices)==1:identifier=choices[0].id
    collection=db.get(Collection,identifier) if isinstance(identifier,str) else None
    if collection is None or not collection.is_shared:
        raise DocumentError('Chọn kho dùng chung để công khai tài liệu. Nếu chưa có, hãy tạo kho chung trước.')
    if db.scalar(select(Document.id).where(Document.sha256==document.sha256,Document.id!=document.id,
                                           Document.published_collection_id==collection.id,published_scope())):
        abort(409,description='Kho chung đã có tệp giống hệt. Hãy chọn kho khác.')
    document.publication_status='approved';document.published_collection_id=collection.id;document.published_collection=collection
    document.reviewed_by=actor_id();document.reviewed_at=utcnow();document.review_note=''
    return True


def update_metadata(db, document, values):
    db.refresh(document)
    authorize_document(document, write=True)
    if not isinstance(values, dict):
        raise DocumentError('Thông tin tài liệu phải là JSON hợp lệ.')
    protected = {'uploader_id', 'uploader_role', 'publication_status', 'published_collection_id',
                 'reviewed_by', 'reviewed_at', 'original_size', 'sha256', 'file_version'}
    if protected.intersection(values):
        raise DocumentError('Không sửa trực tiếp người tải hoặc trạng thái duyệt. Hãy dùng thao tác duyệt tài liệu.')
    check_revision(document, values.get('revision'))
    before = document_state(document)
    if 'collection_id' in values and values['collection_id'] != document.collection_id:
        collection = required_collection(db, values['collection_id'], write=True)
        if enabled() and collection.is_shared:
            raise DocumentError('Tài liệu chỉ vào kho chung sau khi được duyệt. Hãy chọn công khai và gửi duyệt.')
        duplicate = db.scalar(select(Document.id).where(Document.collection_id == collection.id,
                                                        Document.sha256 == document.sha256, Document.id != document.id))
        if duplicate:
            raise DocumentError('Tệp này đã có trong kho đích. Hãy chọn kho khác.')
        document.collection_id = collection.id
        document.collection = collection
    metadata = metadata_values(values)
    for key, value in metadata.items():
        setattr(document, key, value)
    visibility = validate_visibility(values.get('visibility', document.visibility))
    # Editing the reviewed material never silently keeps an outdated approval.
    if 'visibility' in values or (metadata and document.visibility == 'public'):
        unpublish(db, document, visibility)
    direct=publish_admin_document(db,document,values,before['published_collection_id'])
    document.revision += 1
    db.flush()
    submitted = values.get('visibility') == 'public' and (before['visibility'] != 'public' or before['publication_status'] == 'rejected')
    record_event(db, document, 'published' if direct else 'submitted' if submitted else 'metadata_updated', before=before)


def store_uploads(Session, lock, serializer):
    uploads = request.files.getlist('files') or request.files.getlist('file')
    if not uploads or len(uploads) > 12:
        raise DocumentError('Chọn từ 1 đến 12 tệp trong mỗi lần tải lên.')
    collection_id = request.form.get('collection_id')
    collection = required_collection(Session(), collection_id, write=True)
    visibility = validate_visibility(request.form.get('visibility', 'public' if collection.is_shared else 'private'))
    if collection.is_shared and visibility == 'private':
        raise DocumentError('Tài liệu riêng tư phải lưu trong kho cá nhân.')
    raw_files = [read_upload(upload) for upload in uploads]
    metadata = upload_metadata(request.form, [item['filename'] for item in raw_files])
    Session.remove()
    parsed = [extract_bytes(item['filename'], item['_raw']) for item in raw_files]
    with lock:
        db = Session()
        collection = required_collection(db, collection_id, write=True)
        added, skipped = [], []
        try:
            hashes = {item['sha256'] for item in parsed}
            known = {item.sha256: item for item in db.scalars(select(Document).where(
                Document.sha256.in_(hashes), Document.collection_id == collection_id))}
            for index, data in enumerate(parsed):
                payload = raw_files[index]['_raw']
                old = known.get(data['sha256'])
                if old:
                    before = document_state(old)
                    capture_version(db, old, legacy=True)
                    changed = False
                    if not old.original_size:
                        db.add(DocumentFile(document_id=old.id, payload=payload))
                        old.original_size = len(payload); changed = True
                    if old.extraction.get('version') != EXTRACTION_VERSION:
                        for key in ('content', 'word_count', 'assets', 'extraction'):
                            setattr(old, key, data[key])
                        changed = True
                    if changed:
                        old.revision += 1
                        if old.visibility == 'public': unpublish(db, old, 'public')
                        publish_admin_document(db,old,request.form,before['published_collection_id'])
                        capture_version(db, old, payload=payload, reason='original_restored')
                        record_event(db, old, 'original_restored', before=before)
                        added.append(serializer(old))
                    else:
                        skipped.append(data['filename'])
                    continue
                document = Document(**data, **metadata[index], collection_id=collection_id,
                                    uploader_id=actor_id(), uploader_role=actor().role if actor() else 'user',
                                    visibility=visibility, publication_status='pending' if visibility == 'public' else 'private',
                                    original_size=len(payload))
                db.add(document); db.flush()
                publish_admin_document(db,document,request.form)
                db.add(DocumentFile(document_id=document.id, payload=payload))
                capture_version(db, document, payload=payload)
                record_event(db, document, 'uploaded')
                added.append(serializer(document)); known[data['sha256']] = document
            db.commit()
        except Exception:
            db.rollback(); raise
    return jsonify({'added': added, 'skipped': skipped}), 201


def register_document_management(app, Session, lock, serializer):
    def serialized(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            with lock:
                return view(*args, **kwargs)
        return wrapped

    def required_document(db, identifier):
        item = db.get(Document, identifier)
        authorize_document(item)
        return item

    def integer_arg(name, default, maximum):
        try:
            value = int(request.args.get(name, default))
        except (TypeError, ValueError):
            raise DocumentError(f'Tham số {name} phải là số nguyên.')
        return min(max(1, value), maximum)

    @app.get('/api/admin/documents')
    def managed_documents():
        db = Session()
        query = filtered_documents(request.args)
        page, limit = integer_arg('page', 1, 100000), integer_arg('limit', 20, 100)
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        rows = db.scalars(query.order_by(Document.created_at.desc(), Document.id.desc()).offset((page-1)*limit).limit(limit)).all()
        counts = dict(db.execute(select(Document.uploader_role, func.count()).group_by(Document.uploader_role)).all())
        pending = db.scalar(select(func.count()).select_from(Document).where(Document.publication_status == 'pending')) or 0
        return jsonify({'items': [serializer(item) for item in rows], 'total': total, 'page': page, 'limit': limit,
                        'counts': {'admin': counts.get('admin', 0), 'user': counts.get('user', 0), 'pending': pending},
                        'shared_collections': [{'id': c.id, 'name': c.name} for c in db.scalars(
                            select(Collection).where(Collection.is_shared.is_(True)).order_by(Collection.name))]})

    @app.get('/api/admin/documents/<document_id>')
    def managed_document(document_id):
        return jsonify(serializer(required_document(Session(), document_id), include_content=True))

    @app.patch('/api/admin/documents/<document_id>')
    @serialized
    def edit_managed_document(document_id):
        db = Session(); document = required_document(db, document_id)
        try:
            update_metadata(db, document, request.get_json(silent=True))
            db.commit()
        except Exception:
            db.rollback(); raise
        return jsonify(serializer(document, include_content=True))

    @app.delete('/api/admin/documents/<document_id>')
    @serialized
    def remove_managed_document(document_id):
        db = Session(); document = required_document(db, document_id)
        record_event(db, document, 'deleted', before=document_state(document))
        db.delete(document); db.commit()
        return jsonify({'message': 'Đã xóa tài liệu. Lịch sử đối chiếu trước đây vẫn được giữ.'})

    @app.post('/api/admin/documents/<document_id>/review')
    @serialized
    def review_publication(document_id):
        db = Session(); document = required_document(db, document_id)
        db.refresh(document)
        data = request.get_json(silent=True)
        if not isinstance(data, dict): raise DocumentError('Thông tin duyệt phải là JSON.')
        check_revision(document, data.get('revision'), required=True)
        before = document_state(document)
        if document.visibility != 'public' or document.publication_status != 'pending':
            abort(409, description='Chỉ duyệt tài liệu công khai đang chờ duyệt.')
        decision = data.get('decision')
        note = clean_text(data.get('note', ''), 'Ghi chú duyệt', 2000)
        if decision == 'approve':
            collection = db.get(Collection, data.get('collection_id')) if isinstance(data.get('collection_id'), str) else None
            if collection is None or not collection.is_shared:
                raise DocumentError('Chọn kho dùng chung để công bố tài liệu.')
            if db.scalar(select(Document.id).where(Document.sha256 == document.sha256, Document.id != document.id,
                                                  Document.published_collection_id == collection.id, published_scope())):
                abort(409, description='Kho chung đã có tệp giống hệt. Chọn kho khác hoặc từ chối bản trùng.')
            document.publication_status = 'approved'
            document.published_collection_id = collection.id
            document.published_collection = collection
        elif decision == 'reject':
            if not note: raise DocumentError('Cần ghi lý do từ chối để người tải chỉnh sửa.')
            document.publication_status = 'rejected'; document.published_collection_id = None
            document.published_collection = None
        else:
            raise DocumentError('Chọn duyệt hoặc từ chối tài liệu.')
        document.review_note, document.reviewed_by, document.reviewed_at = note, actor_id(), utcnow()
        document.revision += 1
        record_event(db, document, 'approved' if decision == 'approve' else 'rejected', before=before)
        db.commit()
        return jsonify(serializer(document, include_content=True))

    @app.get('/api/documents/<document_id>/download')
    @app.get('/api/admin/documents/<document_id>/download')
    def download_document(document_id):
        db = Session(); document = required_document(db, document_id)
        if request.args.get('format') == 'text':
            return send_file(BytesIO(document.content.encode('utf-8')), mimetype='text/plain; charset=utf-8',
                             as_attachment=True, download_name=Path(document.filename).stem + '-trich-xuat.txt')
        original = db.get(DocumentFile, document.id)
        if original is None:
            abort(409, description='Tài liệu cũ chưa lưu tệp gốc. Có thể tải bản chữ trích xuất hoặc tải lại tệp gốc để bổ sung.')
        return send_file(BytesIO(original.payload), mimetype=mimetypes.guess_type(document.filename)[0] or 'application/octet-stream',
                         as_attachment=True, download_name=document.filename)

    @app.post('/api/documents/<document_id>/file')
    @app.post('/api/admin/documents/<document_id>/file')
    def replace_file(document_id):
        db = Session(); document = required_document(db, document_id)
        authorize_document(document, write=True)
        try: revision = int(request.form.get('revision', ''))
        except (TypeError, ValueError): raise DocumentError('Cần phiên bản tài liệu trước khi thay tệp.')
        check_revision(document, revision, required=True)
        upload = request.files.get('file')
        if upload is None: raise DocumentError('Chọn tệp thay thế.')
        raw = read_upload(upload)
        parsed = extract_bytes(raw['filename'], raw['_raw'])
        with lock:
            db.refresh(document)
            check_revision(document, revision, required=True)
            duplicate = db.scalar(select(Document.id).where(Document.collection_id == document.collection_id,
                                                            Document.sha256 == parsed['sha256'], Document.id != document.id))
            if duplicate: abort(409, description='Kho đã có tệp thay thế này.')
            before = document_state(document)
            capture_version(db, document, legacy=True)
            for key, value in parsed.items(): setattr(document, key, value)
            original = db.get(DocumentFile, document.id)
            if original is None: db.add(DocumentFile(document_id=document.id, payload=raw['_raw']))
            else: original.payload = raw['_raw']
            document.original_size = len(raw['_raw'])
            document.file_version += 1
            document.revision += 1
            if document.visibility == 'public': unpublish(db, document, 'public')
            publish_admin_document(db,document,request.form,before['published_collection_id'])
            capture_version(db, document, payload=raw['_raw'], reason='replacement')
            record_event(db, document, 'file_replaced', before=before)
            db.commit()
        return jsonify(serializer(document, include_content=True))
