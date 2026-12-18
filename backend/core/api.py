from __future__ import annotations

import os
import csv
import json
from io import BytesIO, StringIO
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path
from threading import RLock
from time import perf_counter

from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_file
from sqlalchemy import String, and_, func, or_, select
from sqlalchemy.orm import defer

from .auth import actor_id, authorize_collection, can_write_collection, check_scope, collection_scope, document_scope, enabled, name_key, register_auth
from .document_management import publication_fields, register_document_management, store_uploads, update_metadata
from .document_history import document_state, record_event, register_history
from .document_exports import register_exports
from .document_preview import register_preview
from .auth import admin_document_context, collection_documents, owns_document, published_scope
from .checks import empty_comparison, save_result, select_sources, snapshot_sources
from .catalog import collection_dict, collection_values, metadata_values, required_collection, upload_metadata
from .database import setup_database
from .jobs import CheckJobs
from .extractor import DocumentError, EXTRACTION_VERSION, extract_bytes, read_upload, safe_filename
from .media import compare_visual, preview
from .ocr import available as ocr_available
from .matcher import ComparisonError, compare
from .models import Check, CheckAnalysis, CheckFile, CheckSource, Collection, Document, Match, ReviewRevision
from .reports import ReportError, generate_pdf
from .locations import source_reference
from .warnings import threshold_options, warning_for
from .web_sources import capability as internet_capability, requested as internet_requested
from .review import ReviewConflict, exclusion_options, mutate_review, read_review, source_exclusion_ranges
from .quality import QualityManager, inventory as quality_inventory

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def dt(value):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat().replace('+00:00', 'Z')


def document_dict(d, include_content=False):
    obj = {
        'id': d.id, 'filename': d.filename, 'file_type': d.file_type,
        'size_bytes': d.size_bytes, 'word_count': d.word_count,
        'sha256': d.sha256, 'created_at': dt(d.created_at),
        'collection_id': d.collection_id, 'collection_name': d.collection.name,
        'is_shared': d.publication_status == 'approved' and bool(d.published_collection_id),
        **publication_fields(d),
        'title': d.title, 'author': d.author, 'publication_year': d.publication_year,
        'description': d.description, 'tags': d.tags,
        'extraction': d.extraction if include_content else {key:value for key,value in d.extraction.items() if key != 'layout'},
        'page_count': len(d.extraction.get('layout', {}).get('pages', [])),
    }
    if enabled() and not owns_document(d) and not admin_document_context() and d.published_collection:
        obj['collection_id'] = d.published_collection_id
        obj['collection_name'] = d.published_collection.name
    if include_content:
        obj['content'] = d.content
        obj['images'] = [preview(asset) for asset in d.assets]
    return obj


def check_dict(c):
    return {
        'id': c.id, 'filename': c.filename, 'created_at': dt(c.created_at),
        'word_count': c.word_count, 'covered_words': c.covered_words,
        'similarity': round(c.similarity, 2), 'source_count': c.source_count,
        'match_count': c.match_count, 'options': c.options,
        'warning': warning_for(c.similarity, c.word_count, c.options),
    }


def match_dict(m):
    return {
        'id': m.id, 'document_id': m.document_id, 'source_key': m.source_key, 'source_name': m.source_name,
        'start_token': m.start_token, 'end_token': m.end_token,
        'start_char': m.start_char, 'end_char': m.end_char,
        'source_start_char': m.source_start_char, 'source_end_char': m.source_end_char,
        'source_excerpt': m.source_excerpt, 'word_count': m.word_count,
        'reference': m.reference,
    }


def derive_sources(matches, word_count):
    from .matcher import merge_ranges
    by_source = {}
    for m in matches:
        key = m.source_key
        d = by_source.setdefault(key, {'document_id': m.document_id, 'source_key': m.source_key,
                                       'name': m.reference.get('title') or m.source_name,
                                       'url': m.reference.get('url'), 'ranges': [], 'match_count': 0})
        d['ranges'].append((m.start_token, m.end_token))
        d['match_count'] += 1
    sources = []
    for d in by_source.values():
        covered = sum(e-s for s, e in merge_ranges(d.pop('ranges')))
        d['covered_words'] = covered
        d['similarity'] = round(100 * covered / word_count, 2) if word_count else 0
        sources.append(d)
    return sorted(sources, key=lambda s: (-s['covered_words'], s['name']))


def build_app(test_config=None):
    load_dotenv(PROJECT_ROOT / '.env', override=False)
    app = Flask(__name__, static_folder=str(PROJECT_ROOT / 'frontend'), static_url_path='')
    app.config.update(MAX_CONTENT_LENGTH=22 * 1024 * 1024, JSON_AS_ASCII=False,
                      TRUSTED_HOSTS=['localhost', '127.0.0.1'])
    app.json.ensure_ascii = False
    # Legacy algorithm/API tests opt out; authentication tests explicitly enable auth.
    app.config['AUTH_ENABLED'] = not bool((test_config or {}).get('TESTING'))
    app.config['DEMO_QUICK_LOGIN'] = os.getenv('DEMO_QUICK_LOGIN', '').lower() == 'true'
    app.config['DEMO_ADMIN_PASSWORD'] = os.getenv('DEMO_ADMIN_PASSWORD', '')
    app.config['DEMO_USER_PASSWORD'] = os.getenv('DEMO_USER_PASSWORD', '')
    if test_config:
        app.config.update(test_config)
    if not app.testing and not app.config['AUTH_ENABLED']:
        raise RuntimeError('Authentication can only be disabled in a TESTING application.')
    engine, Session = setup_database(PROJECT_ROOT, app.config.get('DATABASE_URL'))
    app.extensions['dauvet_database'] = (engine, Session)
    mutation_lock = RLock()
    jobs = CheckJobs(engine, mutation_lock)
    app.extensions["dauvet_jobs"] = jobs
    quality=QualityManager(engine,mutation_lock)
    app.extensions['dauvet_quality']=quality

    def serialized_write(view):
        # The local Waitress deployment has one process. Serialize mutations so
        # a source cannot disappear between comparison and saving its matches.
        @wraps(view)
        def wrapped(*args, **kwargs):
            with mutation_lock:
                return view(*args, **kwargs)
        return wrapped

    @app.teardown_appcontext
    def clean_session(_error=None):
        Session.remove()

    @app.after_request
    def cors_and_security(response):
        origin = request.headers.get('Origin', '')
        # Intended for local development. Never echo arbitrary origins.
        if origin in {
            'http://127.0.0.1:5173', 'http://localhost:5173',
            'http://127.0.0.1:5500', 'http://localhost:5500',
        }:
            response.headers['Access-Control-Allow-Origin'] = origin
            response.headers['Vary'] = 'Origin'
            response.headers['Access-Control-Allow-Methods'] = 'GET, POST, PATCH, DELETE, OPTIONS'
            response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-CSRF-Token'
            response.headers['Access-Control-Allow-Credentials'] = 'true'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Cache-Control'] = 'no-store'
        return response

    @app.before_request
    def handle_preflight():
        origin = request.headers.get('Origin')
        allowed = {request.host_url.rstrip('/'), 'http://127.0.0.1:5173', 'http://localhost:5173',
                   'http://127.0.0.1:5500', 'http://localhost:5500'}
        if request.method in {'POST', 'PATCH', 'DELETE'} and origin and origin not in allowed:
            return jsonify({'error': 'Nguồn gửi yêu cầu không được phép thay đổi dữ liệu.'}), 403
        if request.method == 'OPTIONS':
            return '', 204

    @app.errorhandler(DocumentError)
    @app.errorhandler(ComparisonError)
    @app.errorhandler(ReportError)
    def validation_error(e):
        return jsonify({'error': str(e)}), 422

    @app.errorhandler(413)
    def too_large(_):
        return jsonify({'error': 'Tổng dung lượng tải lên vượt giới hạn 22 MB.'}), 413

    @app.errorhandler(ReviewConflict)
    def stale_review(error):
        return jsonify({'error':str(error)}),409

    @app.errorhandler(403)
    @app.errorhandler(415)
    @app.errorhandler(409)
    def forbidden(error):
        return jsonify({'error': error.description}), error.code

    @app.errorhandler(404)
    def not_found(_):
        return jsonify({'error': 'Không tìm thấy dữ liệu yêu cầu.'}), 404

    @app.errorhandler(500)
    def internal_error(_):
        app.logger.exception('Unexpected error')
        return jsonify({'error': 'Máy chủ gặp lỗi. Xem terminal backend để biết thêm chi tiết.'}), 500

    @app.get('/api/health')
    def health():
        return jsonify({'status': 'ok', 'app': 'Dấu Vết', 'version': '1.0.0',
                        'database': engine.dialect.name, 'supported_types': ['TXT', 'DOCX', 'PDF', 'PNG', 'JPG'],
                        'ocr': {'available': ocr_available(), 'languages': ['vie', 'eng']},
                        'internet': internet_capability(),
                        'document_management': {'approval_required': True, 'admin_self_publication': True, 'original_downloads': True,
                                                'notifications': True, 'versions': True, 'audit': True,
                                                'export_formats': ['xlsx']}})

    @app.get('/api/collections')
    def list_collections():
        db = Session()
        rows = db.execute(select(Collection, func.count(Document.id), func.coalesce(func.sum(Document.word_count), 0))
                          .outerjoin(Document, or_(and_(Collection.is_shared.is_(False), Document.collection_id == Collection.id),
                                                    and_(Collection.is_shared.is_(True), Document.published_collection_id == Collection.id, published_scope())))
                          .where(collection_scope()).group_by(Collection.id).order_by(Collection.name)).all()
        return jsonify({'items': [{'id': c.id, 'name': c.name, 'description': c.description,
                                   'document_count': count, 'word_count': words, 'is_shared': c.is_shared,
                                   'can_write': can_write_collection(c)} for c, count, words in rows]})

    @app.post('/api/collections')
    @serialized_write
    def create_collection():
        db = Session()
        body = request.get_json(silent=True)
        values = collection_values(body)
        shared = body.get('is_shared', False)
        if type(shared) is not bool:
            raise DocumentError('Phạm vi kho phải là true hoặc false.')
        if shared and enabled():
            from .auth import actor
            if actor().role != 'admin':
                return jsonify({'error': 'Chỉ quản trị viên được tạo kho dùng chung.'}), 403
        values['name_key'] = name_key(values['name_key'], shared)
        if db.scalar(select(Collection.id).where(Collection.name_key == values['name_key'])):
            raise DocumentError('Tên kho đã tồn tại. Hãy chọn kho đó hoặc dùng tên khác.')
        if db.scalar(select(func.count()).select_from(Collection).where(collection_scope())) >= 1000:
            raise DocumentError('Tối đa 1.000 kho. Hãy sử dụng kho hiện có.')
        item = Collection(**values, owner_id=actor_id(), is_shared=shared)
        db.add(item)
        db.commit()
        return jsonify(collection_dict(db, item)), 201

    @app.patch('/api/collections/<collection_id>')
    @serialized_write
    def update_collection(collection_id):
        db = Session()
        item = required_collection(db, collection_id, write=True)
        body = request.get_json(silent=True)
        values = collection_values(body)
        if 'is_shared' in body and body['is_shared'] != item.is_shared:
            raise DocumentError('Không đổi phạm vi kho đã tạo. Hãy tạo kho mới và chuyển tài liệu có chủ đích.')
        values['name_key'] = name_key(values['name_key'], item.is_shared)
        if db.scalar(select(Collection.id).where(Collection.name_key == values['name_key'], Collection.id != item.id)):
            raise DocumentError('Tên kho đã tồn tại.')
        for key, value in values.items():
            setattr(item, key, value)
        db.commit()
        return jsonify(collection_dict(db, item))

    @app.delete('/api/collections/<collection_id>')
    @serialized_write
    def delete_collection(collection_id):
        db = Session()
        item = required_collection(db, collection_id, write=True)
        if db.scalar(select(func.count()).select_from(Document).where(or_(Document.collection_id == item.id, Document.published_collection_id == item.id))):
            return jsonify({'error': 'Kho còn tài liệu. Chuyển hoặc xóa tài liệu trước khi xóa kho.'}), 409
        db.delete(item)
        db.commit()
        return jsonify({'message': 'Đã xóa kho trống.'})

    @app.get('/api/overview')
    def overview():
        db = Session()
        docs = db.scalar(select(func.count()).select_from(Document).where(document_scope())) or 0
        checks = db.scalar(select(func.count()).select_from(Check).where(check_scope())) or 0
        average = db.scalar(select(func.avg(Check.similarity)).where(Check.word_count > 0, check_scope())) or 0
        total_words = db.scalar(select(func.sum(Document.word_count)).where(document_scope())) or 0
        recent_checks = db.scalars(select(Check).where(check_scope()).options(defer(Check.content)).order_by(Check.created_at.desc(), Check.id.desc()).limit(5)).all()
        recent_docs = db.scalars(select(Document).where(document_scope()).options(defer(Document.content), defer(Document.assets)).order_by(Document.created_at.desc(), Document.id.desc()).limit(5)).all()
        return jsonify({'documents': docs, 'checks': checks, 'average_similarity': round(average, 2),
                        'total_words': total_words, 'recent_checks': [check_dict(c) for c in recent_checks],
                        'recent_documents': [document_dict(d) for d in recent_docs]})

    @app.get('/api/evaluation')
    def evaluation_overview():
        manifest,digest,total=quality_inventory()
        return jsonify({'dataset':{'version':manifest['version'],'sha256':digest,'total':total,
                                   'text':len(manifest['text_cases'])*4,'ocr':len(manifest['ocr_cases']),'image':len(manifest['image_cases']),
                                   'description':manifest['description']},'ocr_available':ocr_available(),'runs':quality.listing(owner_id=actor_id(), scoped=enabled())})

    @app.get('/api/evaluation/dataset.json')
    def evaluation_dataset():
        manifest,_,_=quality_inventory()
        payload={'manifest':manifest,'text_samples':json.loads((PROJECT_ROOT/'samples/evaluation_cases.json').read_text(encoding='utf-8'))}
        return send_file(BytesIO(json.dumps(payload,ensure_ascii=False,indent=2).encode('utf-8')),mimetype='application/json',
                         as_attachment=True,download_name='DauVet-bo-mau-danh-gia.json')

    @app.post('/api/evaluation/runs')
    def start_evaluation():
        return jsonify(quality.start(owner_id=actor_id())),202

    @app.get('/api/evaluation/runs/<run_id>')
    def get_evaluation(run_id):
        result=quality.get(run_id,include_report=True)
        if result is None:return jsonify({'error':'Không tìm thấy lượt đánh giá.'}),404
        return jsonify(result)

    @app.post('/api/evaluation/runs/<run_id>/cancel')
    def cancel_evaluation(run_id):
        result=quality.cancel(run_id)
        if result is None:return jsonify({'error':'Không tìm thấy lượt đánh giá.'}),404
        return jsonify(result)

    @app.get('/api/evaluation/runs/<run_id>/report.<format>')
    def evaluation_report(run_id,format):
        result=quality.get(run_id,include_report=True)
        if result is None or format not in ('json','csv'):return jsonify({'error':'Không tìm thấy báo cáo.'}),404
        if result['status']!='completed':return jsonify({'error':'Chỉ xuất báo cáo khi lượt đánh giá đã hoàn tất.'}),409
        if format=='json':
            return send_file(BytesIO(json.dumps(result,ensure_ascii=False,indent=2).encode()),mimetype='application/json',
                             as_attachment=True,download_name=f'DauVet-danh-gia-{run_id[:8]}.json')
        stream=StringIO();writer=csv.writer(stream)
        writer.writerow(['id','name','category','status','passed','expected_words','actual_words','expected_match','predicted_match','wer','cer','score','elapsed_ms','error'])
        for row in result['report']['cases']:
            writer.writerow([row.get(key,'') for key in ('id','name','category','status','passed','expected_words','actual_words','expected_match','predicted_match')]
                            +[row.get('wer',{}).get('rate',''),row.get('cer',{}).get('rate',''),row.get('score',''),row.get('elapsed_ms',''),row.get('error','')])
        return send_file(BytesIO(stream.getvalue().encode('utf-8-sig')),mimetype='text/csv',as_attachment=True,
                         download_name=f'DauVet-danh-gia-{run_id[:8]}.csv')

    @app.get('/api/documents')
    def get_documents():
        db = Session()
        q = request.args.get('q', '').strip()[:120]
        limit = min(max(int_arg('limit', 40), 1), 100)
        page = min(max(int_arg('page', 1), 1), 100000)
        query = select(Document).where(document_scope()).options(defer(Document.content), defer(Document.assets))
        if request.args.get('collection_id'):
            collection = required_collection(db, request.args['collection_id'])
            query = query.where(collection_documents(collection))
        view = request.args.get('view', '')
        if view == 'mine' and enabled():
            query = query.where(or_(Document.uploader_id == actor_id(),
                                   and_(Document.uploader_id.is_(None), Document.collection.has(Collection.owner_id == actor_id()))))
        elif view == 'shared':
            query = query.where(published_scope())
        elif view not in ('', 'mine'):
            raise DocumentError('Phạm vi tài liệu không hợp lệ.')
        if q:
            query = query.where(or_(Document.filename.ilike(f'%{q}%'), Document.title.ilike(f'%{q}%'),
                                    Document.author.ilike(f'%{q}%'), Document.description.ilike(f'%{q}%'),
                                    Document.tags.cast(String).ilike(f'%{q}%')))
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        docs = db.scalars(query.order_by(Document.created_at.desc(), Document.id.desc()).offset((page-1)*limit).limit(limit)).all()
        return jsonify({'items': [document_dict(d) for d in docs], 'total': total, 'page': page, 'limit': limit})

    @app.post('/api/documents')
    def upload_documents():
        return store_uploads(Session, mutation_lock, document_dict)

    @app.patch('/api/documents/<document_id>')
    @serialized_write
    def update_document(document_id):
        db = Session()
        item = db.get(Document, document_id)
        if item is None:
            return jsonify({'error': 'Không tìm thấy tài liệu.'}), 404
        try:
            update_metadata(db, item, request.get_json(silent=True))
            db.commit()
        except Exception:
            db.rollback(); raise
        return jsonify(document_dict(item, include_content=True))

    @app.get('/api/documents/<document_id>')
    def get_document(document_id):
        d = Session().get(Document, document_id)
        if not d:
            return jsonify({'error': 'Không tìm thấy tài liệu.'}), 404
        return jsonify(document_dict(d, include_content=True))

    @app.delete('/api/documents/<document_id>')
    @serialized_write
    def delete_document(document_id):
        db = Session()
        d = db.get(Document, document_id)
        if not d:
            return jsonify({'error': 'Không tìm thấy tài liệu.'}), 404
        record_event(db, d, 'deleted', before=document_state(d))
        db.delete(d)
        db.commit()
        return jsonify({'message': 'Đã xóa tài liệu. Lịch sử kiểm tra vẫn được giữ lại.'})

    @app.post('/api/checks')
    @serialized_write
    def create_check():
        upload = request.files.get('file')
        if upload is None:
            raise DocumentError('Hãy tải lên tài liệu cần kiểm tra.')
        if internet_requested(request.form):
            raise ComparisonError('Đối chiếu internet cần dùng hàng đợi /api/check-jobs để theo dõi và hủy.')
        original = read_upload(upload)
        data = extract_bytes(original['filename'], original['_raw'])
        min_words = int_arg('min_words', 8, values=request.form)
        if not (4 <= min_words <= 24):
            raise ComparisonError('Ngưỡng đoạn trùng phải từ 4 đến 24 từ.')
        db = Session()
        metadata, options = select_sources(db, request.form)
        identifiers = [row['id'] for row in metadata]
        references = db.execute(select(Document.id, Document.filename, Document.content)
                                .where(Document.id.in_(identifiers)).execution_options(yield_per=8)).mappings()
        started = perf_counter()
        try:
            comparison = compare(data['content'], references, min_words=min_words) if data['word_count'] else empty_comparison()
        finally:
            references.close()
        image_sources = db.execute(select(Document.id, Document.filename, Document.assets).where(Document.id.in_(identifiers))).mappings()
        try:
            comparison['visual'] = compare_visual(data['assets'], image_sources) if data['assets'] else compare_visual([], [])
        finally:
            image_sources.close()
        options.update(min_words=min_words, elapsed_ms=round((perf_counter() - started) * 1000, 2))
        options['warning_thresholds'] = threshold_options(request.form)
        options['exclusion_rules'] = exclusion_options(request.form)
        try:
            c = save_result(db, data, comparison, options)
            db.add(CheckFile(check_id=c.id, payload=original['_raw']))
            matched = {match['source_key'] for match in comparison['matches']} | {match['source_key'] for match in comparison['visual']['matches']}
            if matched:
                snapshot_sources(db, matched, check_id=c.id)
            db.commit()
        except Exception:
            db.rollback()
            raise
        return jsonify({'id': c.id, 'similarity': c.similarity}), 201

    @app.post('/api/check-jobs')
    @serialized_write
    def create_check_job():
        upload = request.files.get('file')
        if upload is None:
            raise DocumentError('Hãy tải lên tài liệu cần kiểm tra.')
        data = read_upload(upload)
        minimum = int_arg('min_words', 8, values=request.form)
        if not 4 <= minimum <= 24:
            raise ComparisonError('Ngưỡng đoạn trùng phải từ 4 đến 24 từ.')
        internet_enabled = internet_requested(request.form)
        metadata, options = select_sources(Session(), request.form, allow_empty_selection=internet_enabled)
        options['min_words'] = minimum
        options['warning_thresholds'] = threshold_options(request.form)
        options['internet_enabled'] = internet_enabled
        options['exclusion_rules'] = exclusion_options(request.form)
        Session.remove()
        return jsonify(jobs.submit(data, metadata, options)), 202

    @app.get('/api/check-jobs')
    def active_check_jobs():
        return jsonify({'items': jobs.list_active(owner_id=actor_id(), scoped=enabled())})

    @app.get('/api/check-jobs/<job_id>')
    def get_check_job(job_id):
        job = jobs.get(job_id, include_sources=request.args.get('include_sources') == '1')
        if job is None:
            return jsonify({'error': 'Không tìm thấy lượt xử lý.'}), 404
        return jsonify(job)

    @app.post('/api/check-jobs/<job_id>/cancel')
    def cancel_check_job(job_id):
        job = jobs.cancel(job_id)
        if job is None:
            return jsonify({'error': 'Không tìm thấy lượt xử lý.'}), 404
        return jsonify(job)

    @app.get('/api/checks/<check_id>/matches/<match_id>/source')
    def get_match_source(check_id, match_id):
        db = Session()
        match = db.get(Match, match_id)
        if match is None or match.check_id != check_id:
            return jsonify({'error': 'Không tìm thấy đoạn đối chiếu.'}), 404
        def source_response(payload):
            payload['exclusions']=source_exclusion_ranges(db,db.get(Check,check_id),match,
                                                         payload['content'],payload['content_offset'])
            return jsonify(payload)
        source = db.scalar(select(CheckSource).where(CheckSource.check_id == check_id,
                                                     CheckSource.source_key == match.source_key))
        if source is not None:
            return source_response({'source_name': source.source_name, 'content': source.content,
                            'content_offset': 0, 'mode': 'internet' if source.reference.get('url') else 'snapshot',
                            'reference': {key:value for key,value in source.reference.items() if key != 'extraction'},
                            'layout': source.reference.get('extraction', {}).get('layout', {}),
                            'deleted': source.document_id is None and not source.reference.get('url')})
        document = db.scalar(select(Document).where(Document.id == match.document_id, document_scope())) if match.document_id else None
        if document is not None:
            return source_response({'source_name': match.source_name, 'content': document.content,
                            'content_offset': 0, 'mode': 'library', 'deleted': False,
                            'layout': document.extraction.get('layout', {}), 'reference': source_reference(document)})
        return source_response({'source_name': match.source_name, 'content': match.source_excerpt,
                        'content_offset': max(0, match.source_start_char - 95), 'mode': 'excerpt', 'deleted': True})

    @app.get('/api/checks')
    def list_checks():
        db = Session()
        q = request.args.get('q', '').strip()[:120]
        page = min(max(int_arg('page', 1), 1), 100000)
        limit = min(max(int_arg('limit', 40), 1), 100)
        query = select(Check).where(check_scope()).options(defer(Check.content))
        if q:
            query = query.where(Check.filename.ilike(f'%{q}%'))
        total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
        checks = db.scalars(query.order_by(Check.created_at.desc(), Check.id.desc()).offset((page-1)*limit).limit(limit)).all()
        return jsonify({'items': [check_dict(c) for c in checks], 'total': total, 'page': page, 'limit': limit})

    @app.get('/api/checks/<check_id>')
    def get_check(check_id):
        db = Session()
        c = db.get(Check, check_id)
        if not c:
            return jsonify({'error': 'Không tìm thấy lượt kiểm tra.'}), 404
        matches = c.matches
        analysis = db.get(CheckAnalysis, check_id)
        review=read_review(db,c,matches)
        entries=review.pop('entries')
        return jsonify({**check_dict(c), 'content': c.content,
                        'original_available': bool(db.scalar(select(CheckFile.check_id).where(CheckFile.check_id == c.id))),
                        'visual': {key:value for key,value in analysis.data.items() if key not in ('target_layout','internet')} if analysis else None,
                        'layout': analysis.data.get('target_layout', {}) if analysis else {},
                        'internet': c.options.get('internet', {}),
                        'review':review,
                        'sources': derive_sources(matches, c.word_count),
                        'matches': [{**match_dict(m),'review':entries.get(m.id,{'status':'unreviewed','comment':''})} for m in matches]})

    @app.get('/api/checks/<check_id>/file')
    def check_original_file(check_id):
        db = Session()
        original = db.get(CheckFile, check_id)
        if original is None:
            return jsonify({'error': 'Lượt kiểm tra cũ chưa lưu tệp gốc. Hãy chọn lại tệp để kiểm tra tiếp.'}), 404
        check = db.get(Check, check_id)
        return send_file(BytesIO(original.payload), mimetype='application/octet-stream',
                         as_attachment=True, download_name=safe_filename(check.filename))

    @app.get('/api/checks/<check_id>/review')
    def get_check_review(check_id):
        db=Session();check=db.get(Check,check_id)
        if check is None:return jsonify({'error':'Không tìm thấy kết quả.'}),404
        return jsonify(read_review(db,check))

    @app.post('/api/checks/<check_id>/review')
    @serialized_write
    def save_check_review(check_id):
        db=Session();check=db.get(Check,check_id)
        if check is None:return jsonify({'error':'Không tìm thấy kết quả.'}),404
        try:
            result=mutate_review(db,check,request.get_json(silent=True))
            db.commit()
        except Exception:
            db.rollback();raise
        return jsonify(result)

    @app.get('/api/checks/<check_id>/review/history')
    def review_history(check_id):
        db=Session()
        if db.get(Check,check_id) is None:return jsonify({'error':'Không tìm thấy kết quả.'}),404
        page=min(max(1,int_arg('page',1)),100000);limit=20
        total=db.scalar(select(func.count()).select_from(ReviewRevision).where(ReviewRevision.check_id==check_id)) or 0
        rows=db.scalars(select(ReviewRevision).where(ReviewRevision.check_id==check_id)
                        .order_by(ReviewRevision.version.desc()).offset((page-1)*limit).limit(limit)).all()
        return jsonify({'items':[{'version':row.version,'action':row.action,'payload':row.payload,'created_at':dt(row.created_at)} for row in rows],
                        'page':page,'limit':limit,'total':total})

    @app.delete('/api/checks/<check_id>')
    @serialized_write
    def delete_check(check_id):
        db = Session()
        c = db.get(Check, check_id)
        if not c:
            return jsonify({'error': 'Không tìm thấy lượt kiểm tra.'}), 404
        db.delete(c)
        db.commit()
        return jsonify({'message': 'Đã xóa lịch sử kiểm tra.'})

    @app.get('/api/checks/<check_id>/report.pdf')
    def download_report(check_id):
        db = Session()
        c = db.get(Check, check_id)
        if not c:
            return jsonify({'error': 'Không tìm thấy lượt kiểm tra.'}), 404
        analysis = db.get(CheckAnalysis, check_id)
        contents = generate_pdf(c, c.matches, derive_sources(c.matches, c.word_count), analysis.data if analysis else None,
                                review=read_review(db,c))
        return send_file(contents, mimetype='application/pdf', as_attachment=True,
                         download_name=f'DauVet-BaoCao-{c.id[:8]}.pdf')

    @app.get('/')
    def root():
        return app.send_static_file('index.html')

    register_document_management(app, Session, mutation_lock, document_dict)
    register_history(app, Session, mutation_lock)
    register_exports(app, Session, mutation_lock)
    register_preview(app)
    register_auth(app, Session, mutation_lock)
    return app


def int_arg(name, default, values=None):
    values = values if values is not None else request.args
    try:
        return int(values.get(name, default))
    except (TypeError, ValueError):
        raise ComparisonError(f'Tham số {name} phải là số nguyên.')
