"""Single-process local check queue with cooperative cancellation and DB snapshots."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timezone
import logging
from threading import Event
from time import perf_counter, monotonic

from sqlalchemy import delete, func, select
from sqlalchemy.orm import defer, sessionmaker

from .checks import empty_comparison, save_result, snapshot_sources
from .extractor import DocumentError, extract_bytes
from .media import checkpoint, compare_visual
from .web_sources import InternetError, discover
from .matcher import ComparisonCancelled, ComparisonError, compare
from .models import CheckFile, CheckJob, CheckSource, JobUpload, utcnow

ACTIVE_STATUSES = ('queued', 'running', 'cancelling')


def job_dict(job):
    percent = min(99, int(100 * job.processed_sources / max(1, job.total_sources)))
    return {
        'id': job.id, 'filename': job.filename, 'status': job.status,
        'total_sources': job.total_sources, 'processed_sources': job.processed_sources,
        'current_source': job.current_source, 'progress': 100 if job.status == 'completed' else percent,
        'check_id': job.check_id, 'error': job.error,
        'min_words': job.options.get('min_words', 8),
        'source_selection': job.options.get('source_selection', 'all'),
        'source_collection_id': job.options.get('source_collection_id'),
        'phase': job.options.get('phase', 'compare'),
        'internet_enabled': job.options.get('internet_enabled', False),
        'warning_thresholds': job.options.get('warning_thresholds', {'review':15, 'high':30}),
        'exclusion_rules':job.options.get('exclusion_rules',{'references':False,'templates':[]}),
        'source_word_count': job.options.get('source_word_count', 0),
        'created_at': job.created_at.replace(tzinfo=timezone.utc).isoformat(),
        'updated_at': job.updated_at.replace(tzinfo=timezone.utc).isoformat(),
    }


class CheckJobs:
    def __init__(self, engine, mutation_lock):
        self.sessions = sessionmaker(bind=engine, expire_on_commit=False)
        self.lock = mutation_lock
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='dauvet-check')
        self.events = {}
        self.closed = False
        with self.lock, self.sessions.begin() as db:
            for job in db.scalars(select(CheckJob).where(CheckJob.status.in_(ACTIVE_STATUSES))):
                job.status = 'failed'
                job.error = 'Ứng dụng đã khởi động lại trước khi kiểm tra hoàn tất. Hãy chạy lại.'
                job.content = ''
                job.updated_at = utcnow()
                db.execute(delete(CheckSource).where(CheckSource.job_id == job.id, CheckSource.check_id.is_(None)))
                db.execute(delete(JobUpload).where(JobUpload.job_id == job.id))

    def submit(self, data, metadata, options):
        with self.lock:
            with self.sessions.begin() as db:
                active = db.scalar(select(func.count()).select_from(CheckJob).where(CheckJob.status.in_(ACTIVE_STATUSES)))
                if self.closed or active >= 4:
                    raise ComparisonError('Hàng đợi đã đầy. Hãy đợi hoặc hủy lượt kiểm tra đang chạy.')
                job = CheckJob(owner_id=options.get('owner_id'), filename=data['filename'], content=data.get('content', ''), options={**options, 'phase': 'extract' if '_raw' in data else 'compare'},
                               total_sources=len(metadata))
                db.add(job)
                db.flush()
                snapshot_sources(db, [row['id'] for row in metadata], job_id=job.id)
                identifier = job.id
                if '_raw' in data:
                    db.add(JobUpload(job_id=job.id, payload=data['_raw']))
            event = Event()
            self.events[identifier] = event
            try:
                self.executor.submit(self._run, identifier, event)
            except RuntimeError:
                self._finish(identifier, 'failed', 'Không thể khởi động lượt kiểm tra. Hãy thử lại.')
                self.events.pop(identifier, None)
        return self.get(identifier)

    def get(self, identifier, include_sources=False):
        with self.sessions() as db:
            job = db.get(CheckJob, identifier)
            if job is None:
                return None
            value = job_dict(job)
            if include_sources:
                value['selected_sources'] = job.options.get('selected_sources', [])
            return value

    def list_active(self, *, owner_id=None, scoped=False):
        with self.sessions() as db:
            return [job_dict(job) for job in db.scalars(
                select(CheckJob).where(CheckJob.status.in_(ACTIVE_STATUSES), CheckJob.owner_id == owner_id if scoped else True).order_by(CheckJob.created_at.desc())
            )]

    def cancel(self, identifier):
        with self.lock, self.sessions.begin() as db:
            job = db.get(CheckJob, identifier)
            if job is None:
                return None
            if job.status in ACTIVE_STATUSES:
                event = self.events.get(identifier)
                if event:
                    event.set()
                if job.status == 'queued':
                    job.status = 'cancelled'
                    job.content = ''
                    db.execute(delete(CheckSource).where(CheckSource.job_id == identifier))
                    db.execute(delete(JobUpload).where(JobUpload.job_id == identifier))
                else:
                    job.status = 'cancelling'
                job.updated_at = utcnow()
            return job_dict(job)

    def _finish(self, identifier, status, error=None):
        with self.lock, self.sessions.begin() as db:
            job = db.get(CheckJob, identifier)
            if job is not None and job.status != 'completed':
                job.status = status
                job.error = error
                job.content = ''
                job.updated_at = utcnow()
                db.execute(delete(CheckSource).where(CheckSource.job_id == identifier, CheckSource.check_id.is_(None)))
                db.execute(delete(JobUpload).where(JobUpload.job_id == identifier))

    def _sources(self, identifiers, with_assets=False):
        for identifier in identifiers:
            with self.sessions() as db:
                source = db.get(CheckSource, identifier, options=[defer(CheckSource.content)] if with_assets else [defer(CheckSource.assets)])
                if source is None:
                    raise ComparisonCancelled('Đã hủy kiểm tra.')
                value = {'id': source.source_key, 'filename': source.source_name, 'content': '' if with_assets else source.content,
                         'assets': source.assets if with_assets else []}
            # Close the read transaction before reporting progress on another connection.
            yield value

    def _run(self, identifier, event):
        try:
            with self.lock, self.sessions.begin() as db:
                job = db.get(CheckJob, identifier)
                if job is None or job.status != 'queued':
                    return
                job.status = 'running'
                job.updated_at = utcnow()
                data = {'filename': job.filename, 'content': job.content}
                options = dict(job.options)
                upload = db.get(JobUpload, identifier)
                payload = upload.payload if upload else None
                source_ids = db.scalars(select(CheckSource.id).where(CheckSource.job_id == identifier).order_by(CheckSource.id)).all()
            last_update = 0.0

            def progress(processed, name):
                nonlocal last_update
                now = monotonic()
                if now - last_update < .15 and processed != len(source_ids):
                    return
                last_update = now
                with self.lock, self.sessions.begin() as db:
                    row = db.get(CheckJob, identifier)
                    row.processed_sources = processed
                    row.current_source = name
                    row.updated_at = utcnow()

            started = perf_counter()
            if payload is not None:
                def extraction_progress(label, current, total):
                    checkpoint(event.is_set)
                    with self.lock, self.sessions.begin() as db:
                        row = db.get(CheckJob, identifier)
                        row.current_source = f'{label} · {current + 1}/{total}'
                        row.updated_at = utcnow()
                data = extract_bytes(data['filename'], payload, is_cancelled=event.is_set, on_progress=extraction_progress)
                with self.lock, self.sessions.begin() as db:
                    row = db.get(CheckJob, identifier)
                    row.options = {**row.options, 'phase': 'compare'}
                    db.execute(delete(JobUpload).where(JobUpload.job_id == identifier))
            checkpoint(event.is_set)
            if options.get('internet_enabled'):
                def internet_progress(label):
                    checkpoint(event.is_set)
                    with self.lock, self.sessions.begin() as db:
                        row = db.get(CheckJob, identifier)
                        row.options = {**row.options, 'phase': 'internet'}
                        row.current_source = label[:255]
                        row.updated_at = utcnow()
                internet_progress('Đang tìm nguồn công khai qua Brave Search')
                online_sources, report = discover(data['content'], cancelled=event.is_set, on_progress=internet_progress)
                options['internet'] = report
                if not online_sources and not source_ids:
                    raise InternetError(report.get('error') or 'Không đọc được nguồn internet nào để đối chiếu. Hãy thử lại hoặc thêm nguồn nội bộ.')
                with self.lock, self.sessions.begin() as db:
                    checkpoint(event.is_set)
                    for source in online_sources:
                        snapshot = CheckSource(job_id=identifier, document_id=None, source_key=source['id'],
                                               source_name=source['filename'], content=source['content'],
                                               word_count=source['word_count'], assets=source['assets'], reference=source['reference'])
                        db.add(snapshot);db.flush();source_ids.append(snapshot.id)
                    options['local_corpus_count'] = options.get('corpus_count', 0)
                    options['corpus_count'] = len(source_ids)
                    options['source_word_count'] += sum(source['word_count'] for source in online_sources)
                    row = db.get(CheckJob, identifier)
                    row.total_sources = len(source_ids)
                    row.options = {**options, 'phase':'compare'}
            result = compare(data['content'], self._sources(source_ids), options['min_words'],
                             on_progress=progress, is_cancelled=event.is_set) if data.get('word_count', 1) else empty_comparison()
            with self.lock, self.sessions.begin() as db:
                row = db.get(CheckJob, identifier)
                row.options = {**row.options, 'phase': 'images'}
            result['visual'] = compare_visual(data.get('assets', []), self._sources(source_ids, with_assets=True) if data.get('assets') else [], event.is_set)
            options['elapsed_ms'] = round((perf_counter() - started) * 1000, 2)
            with self.lock, self.sessions.begin() as db:
                if event.is_set():
                    raise ComparisonCancelled('Đã hủy kiểm tra.')
                snapshots = db.scalars(select(CheckSource).options(defer(CheckSource.content), defer(CheckSource.assets)).where(CheckSource.job_id == identifier)).all()
                source_map = {source.source_key: source for source in snapshots}
                matched = {match['source_key'] for match in result['matches']} | {match['source_key'] for match in result['visual']['matches']}
                for match in result['matches']:
                    match['document_id'] = source_map[match['source_key']].document_id
                check = save_result(db, data, result, options,
                                    source_references={source.source_key: source.reference for source in snapshots})
                for source in snapshots:
                    if source.source_key in matched:
                        source.check_id = check.id
                    else:
                        db.delete(source)
                job = db.get(CheckJob, identifier)
                if payload is not None:
                    db.add(CheckFile(check_id=check.id, payload=payload))
                job.check_id = check.id
                job.status = 'completed'
                job.processed_sources = job.total_sources
                job.content = ''
                job.updated_at = utcnow()
        except ComparisonCancelled:
            self._finish(identifier, 'cancelled')
        except (ComparisonError, DocumentError) as error:
            self._finish(identifier, 'cancelled' if event.is_set() else 'failed', None if event.is_set() else str(error))
        except Exception:
            logging.getLogger(__name__).exception('Check job failed')
            self._finish(identifier, 'failed', 'Không thể hoàn tất kiểm tra. Hãy thử lại hoặc xem nhật ký máy chủ.')
        finally:
            with self.lock:
                self.events.pop(identifier, None)

    def shutdown(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            for event in self.events.values():
                event.set()
        self.executor.shutdown(wait=True)
