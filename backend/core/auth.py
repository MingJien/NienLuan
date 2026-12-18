"""Server-side sessions, CSRF protection and explicit ownership authorization."""
from datetime import timedelta, timezone
from hashlib import sha256
from hmac import compare_digest
from secrets import token_urlsafe
import re
import unicodedata

from flask import abort, current_app, g, has_request_context, jsonify, request
from sqlalchemy import and_, delete, func, or_, select, update, true
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from .extractor import DocumentError
from .models import AuthBootstrap, AuthSession, Check, CheckJob, Collection, Document, LoginThrottle, QualityRun, User, utcnow

COOKIE = 'dauvet_session'
MUTATIONS = {'POST', 'PATCH', 'PUT', 'DELETE'}


def actor():
    return getattr(g, 'user', None) if has_request_context() else None


def actor_id():
    return actor().id if actor() else None


def enabled():
    return has_request_context() and current_app.config['AUTH_ENABLED']


def collection_scope():
    return or_(Collection.owner_id == actor_id(), Collection.is_shared.is_(True)) if enabled() else true()


def document_scope():
    if not enabled():
        return true()
    return or_(Document.uploader_id == actor_id(),
               Document.collection_id.in_(select(Collection.id).where(Collection.owner_id == actor_id(), Collection.is_shared.is_(False))),
               published_scope())


def published_scope():
    return and_(Document.visibility == 'public', Document.publication_status == 'approved',
                Document.published_collection_id.is_not(None))


def collection_documents(collection):
    """A shared collection contains approved publications, not pending submissions."""
    return and_(Document.published_collection_id == collection.id, published_scope()) if collection.is_shared else Document.collection_id == collection.id


def admin_document_context():
    return bool(enabled() and actor() and actor().role == 'admin' and request.path.startswith('/api/admin/'))


def owns_document(document):
    return bool(actor() and (document.uploader_id == actor_id() or
                            (document.uploader_id is None and document.collection.owner_id == actor_id())))


def can_write_document(document):
    return not enabled() or admin_document_context() or bool(actor() and (
        (owns_document(document) and not document.collection.is_shared) or
        (actor().role == 'admin' and document.collection.is_shared)))


def authorize_document(document, write=False):
    if document is None:
        abort(404)
    if not enabled() or admin_document_context():
        return
    published = document.visibility == 'public' and document.publication_status == 'approved' and document.published_collection_id
    if not owns_document(document) and not published:
        abort(404)
    if write and not can_write_document(document):
        abort(403, description='Bạn không được chỉnh sửa tài liệu này.')


def check_scope():
    return Check.owner_id == actor_id() if enabled() else true()


def can_write_collection(item):
    return not enabled() or bool(actor() and ((item.is_shared and actor().role == 'admin') or
                                              (not item.is_shared and item.owner_id == actor_id())))


def authorize_collection(item, write=False):
    if not enabled():
        return
    if item is None or not (item.owner_id == actor_id() or item.is_shared):
        abort(404)
    if write and not can_write_collection(item):
        abort(403, description='Kho dùng chung chỉ được quản trị viên chỉnh sửa.')


def name_key(normalized, shared=False):
    return (('shared' if shared else actor_id()) + ':' + sha256(normalized.encode()).hexdigest()) if enabled() else normalized


def public_user(user):
    return {'id': user.id, 'username': user.username, 'display_name': user.display_name,
            'role': user.role, 'is_active': user.is_active}


def valid_username(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.-]{3,64}', value):
        raise DocumentError('Tên đăng nhập gồm 3–64 ký tự: chữ không dấu, số, dấu chấm, gạch dưới hoặc gạch ngang.')
    return value.lower()


def valid_password(value):
    if not isinstance(value, str) or not 10 <= len(value) <= 128 or not value.strip() or '\x00' in value:
        raise DocumentError('Mật khẩu cần từ 10 đến 128 ký tự.')
    return value


def display_name(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 100 or '\x00' in value:
        raise DocumentError('Tên hiển thị cần từ 1 đến 100 ký tự.')
    return unicodedata.normalize('NFC', value).strip()


def json_body():
    if not request.is_json:
        abort(415, description='Yêu cầu phải dùng JSON.')
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise DocumentError('Nội dung yêu cầu phải là đối tượng JSON.')
    return body


def register_auth(app, Session, lock):
    def demo_accounts():
        # Opt-in local demonstration only; never accept an arbitrary username or role.
        if not app.config.get('DEMO_QUICK_LOGIN') or request.remote_addr not in {'127.0.0.1', '::1'}:
            return []
        db = Session()
        return [user for role in ('admin', 'user')
                if app.config.get('DEMO_' + role.upper() + '_PASSWORD')
                and (user := db.scalar(select(User).where(User.username == role + '_demo',
                                                         User.role == role, User.is_active.is_(True))))]

    def set_session(db, user):
        raw = token_urlsafe(32)
        row = AuthSession(id=sha256(raw.encode()).hexdigest(), user_id=user.id, csrf_token=token_urlsafe(32),
                          auth_version=user.auth_version, expires_at=utcnow() + timedelta(hours=12))
        db.add(row)
        db.commit()
        response = jsonify({'user': public_user(user), 'csrf_token': row.csrf_token, 'needs_setup': False})
        response.set_cookie(COOKIE, raw, max_age=12*60*60, httponly=True, samesite='Strict',
                            secure=app.config.get('SESSION_COOKIE_SECURE', False) or request.is_secure, path='/api')
        return response

    @app.before_request
    def require_identity():
        g.user = None
        g.auth_session = None
        if not app.config['AUTH_ENABLED'] or not request.path.startswith('/api/') or request.method == 'OPTIONS':
            return
        db = Session()
        raw = request.cookies.get(COOKIE, '')
        if raw and len(raw) <= 128:
            row = db.get(AuthSession, sha256(raw.encode()).hexdigest())
            if row:
                expires = row.expires_at.replace(tzinfo=timezone.utc) if row.expires_at.tzinfo is None else row.expires_at
                user = db.get(User, row.user_id)
                if expires > utcnow() and user and user.is_active and user.auth_version == row.auth_version:
                    g.user, g.auth_session = user, row
        public = {'/api/health', '/api/auth/status', '/api/auth/login', '/api/auth/setup', '/api/auth/demo-login'}
        if request.path in public:
            # Login/setup accept JSON only; cross-origin writes are rejected by the existing Origin guard.
            return
        if g.user is None:
            return jsonify({'error': 'Vui lòng đăng nhập để tiếp tục.'}), 401
        supplied_csrf = request.headers.get('X-CSRF-Token', '')
        if request.method in MUTATIONS and (not supplied_csrf.isascii() or not compare_digest(supplied_csrf, g.auth_session.csrf_token)):
            return jsonify({'error': 'Phiên xác thực không hợp lệ. Hãy tải lại trang.'}), 403
        if request.path.startswith('/api/admin/') and g.user.role != 'admin':
            abort(403, description='Chỉ quản trị viên được thực hiện thao tác này.')
        args = request.view_args or {}
        if 'collection_id' in args:
            authorize_collection(db.get(Collection, args['collection_id']), write=request.method in MUTATIONS)
        if 'document_id' in args:
            document = db.get(Document, args['document_id'])
            authorize_document(document, write=request.method in MUTATIONS)
        for key, model in [('check_id', Check), ('job_id', CheckJob), ('run_id', QualityRun)]:
            if key in args:
                item = db.get(model, args[key])
                if item is None or item.owner_id != g.user.id:
                    abort(404)

    @app.get('/api/auth/status')
    def auth_status():
        return jsonify({'needs_setup': not bool(Session().scalar(select(User.id).limit(1))),
                        'user': public_user(g.user) if g.user else None,
                        'csrf_token': g.auth_session.csrf_token if g.auth_session else None,
                        'quick_login_accounts': [{'role': user.role, 'username': user.username} for user in demo_accounts()]})

    @app.post('/api/auth/demo-login')
    def auth_demo_login():
        data = json_body()
        with lock:
            user = next((user for user in demo_accounts() if user.role == data.get('role')), None)
            if user is None:
                abort(404)
            password = app.config['DEMO_' + user.role.upper() + '_PASSWORD']
            if not check_password_hash(user.password_hash, password):
                return jsonify({'error': 'Mật khẩu tài khoản kiểm thử đã thay đổi. Vui lòng đăng nhập bằng mật khẩu mới.'}), 401
            return set_session(Session(), user)

    @app.post('/api/auth/setup')
    def auth_setup():
        data = json_body()
        username = valid_username(data.get('username'))
        password = valid_password(data.get('password'))
        name = display_name(data.get('display_name'))
        with lock:
            db = Session()
            if db.scalar(select(User.id).limit(1)):
                return jsonify({'error': 'Hệ thống đã có quản trị viên. Vui lòng đăng nhập.'}), 409
            user = User(username=username, display_name=name, password_hash=generate_password_hash(password, method='scrypt'), role='admin')
            try:
                db.add(user); db.flush()
                db.add(AuthBootstrap(id=1, user_id=user.id)); db.flush()
                # Legacy single-user data stays private, owned by the initial administrator.
                for model in (Collection, Check, CheckJob, QualityRun):
                    db.execute(update(model).where(model.owner_id.is_(None)).values(owner_id=user.id))
                db.execute(update(Document).where(Document.uploader_id.is_(None)).values(uploader_id=user.id, uploader_role='admin'))
                for collection in db.scalars(select(Collection)):
                    normalized = ' '.join(collection.name.casefold().split())
                    collection.name_key = user.id + ':' + sha256(normalized.encode()).hexdigest()
                return set_session(db, user)
            except IntegrityError:
                db.rollback()
                return jsonify({'error': 'Hệ thống vừa được khởi tạo. Vui lòng đăng nhập.'}), 409

    @app.post('/api/auth/login')
    def auth_login():
        data = json_body()
        raw_name = data.get('username', '')
        username = raw_name.lower() if isinstance(raw_name, str) else ''
        password = data.get('password', '')
        key = sha256((str(request.remote_addr) + '|' + username[:64]).encode()).hexdigest()
        with lock:
            db = Session()
            now = utcnow()
            db.execute(delete(LoginThrottle).where(LoginThrottle.window_started < now - timedelta(days=1)))
            attempt = db.get(LoginThrottle, key)
            if attempt:
                start = attempt.window_started.replace(tzinfo=timezone.utc) if attempt.window_started.tzinfo is None else attempt.window_started
                if now - start >= timedelta(minutes=15):
                    attempt.failures = 0; attempt.window_started = now
                elif attempt.failures >= 8:
                    db.commit()
                    return jsonify({'error': 'Đăng nhập sai quá nhiều lần. Hãy thử lại sau 15 phút.'}), 429
            user = db.scalar(select(User).where(User.username == username))
            good = isinstance(password, str) and len(password) <= 128 and user and user.is_active and check_password_hash(user.password_hash, password)
            if not good:
                if attempt is None:
                    attempt = LoginThrottle(id=key, failures=0, window_started=now); db.add(attempt)
                attempt.failures += 1
                db.commit()
                return jsonify({'error': 'Tên đăng nhập hoặc mật khẩu không đúng, hoặc tài khoản đã bị khóa.'}), 401
            if attempt:
                db.delete(attempt)
            db.execute(delete(AuthSession).where(AuthSession.expires_at <= now))
            return set_session(db, user)

    @app.post('/api/auth/logout')
    def auth_logout():
        db = Session()
        db.delete(g.auth_session); db.commit()
        response = jsonify({'message': 'Đã đăng xuất.'})
        response.delete_cookie(COOKIE, path='/api', samesite='Strict')
        return response

    @app.post('/api/auth/password')
    def change_password():
        data = json_body()
        password = valid_password(data.get('new_password'))
        old = data.get('current_password')
        if not isinstance(old, str) or len(old) > 128 or not check_password_hash(g.user.password_hash, old):
            return jsonify({'error': 'Mật khẩu hiện tại không đúng.'}), 422
        if old == password:
            raise DocumentError('Mật khẩu mới phải khác mật khẩu hiện tại.')
        with lock:
            db = Session()
            g.user.password_hash = generate_password_hash(password, method='scrypt')
            g.user.auth_version += 1
            db.execute(delete(AuthSession).where(AuthSession.user_id == g.user.id))
            return set_session(db, g.user)

    @app.get('/api/admin/users')
    def users():
        db = Session()
        q = request.args.get('q', '').strip()[:100]
        query = select(User)
        if q:
            query = query.where(or_(User.username.ilike(f'%{q}%'), User.display_name.ilike(f'%{q}%')))
        return jsonify({'items': [public_user(u) for u in db.scalars(query.order_by(User.created_at, User.id))]})

    @app.post('/api/admin/users')
    def create_user():
        data = json_body()
        role = data.get('role', 'user')
        if role not in ('admin', 'user'):
            raise DocumentError('Vai trò phải là admin hoặc user.')
        user = User(username=valid_username(data.get('username')), display_name=display_name(data.get('display_name')),
                    password_hash=generate_password_hash(valid_password(data.get('password')), method='scrypt'), role=role)
        with lock:
            db = Session()
            try:
                db.add(user); db.commit()
            except IntegrityError:
                db.rollback()
                return jsonify({'error': 'Tên đăng nhập đã tồn tại.'}), 409
        return jsonify(public_user(user)), 201

    @app.patch('/api/admin/users/<user_id>')
    def update_user(user_id):
        data = json_body()
        with lock:
            db = Session()
            user = db.get(User, user_id)
            if user is None:
                abort(404)
            role = data.get('role', user.role)
            active = data.get('is_active', user.is_active)
            if role not in ('admin', 'user') or type(active) is not bool:
                raise DocumentError('Vai trò hoặc trạng thái tài khoản không hợp lệ.')
            if user.id == g.user.id and (role != 'admin' or not active):
                raise DocumentError('Không thể tự khóa hoặc hạ quyền quản trị của tài khoản đang dùng.')
            if user.role == 'admin' and user.is_active and (role != 'admin' or not active):
                admins = db.scalar(select(func.count()).select_from(User).where(User.role == 'admin', User.is_active.is_(True)))
                if admins <= 1:
                    raise DocumentError('Phải giữ ít nhất một quản trị viên đang hoạt động.')
            if 'display_name' in data:
                user.display_name = display_name(data['display_name'])
            if role != user.role or active != user.is_active:
                user.auth_version += 1
                db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
            user.role, user.is_active = role, active
            db.commit()
        return jsonify(public_user(user))

    @app.post('/api/admin/users/<user_id>/password')
    def reset_password(user_id):
        data = json_body()
        password = valid_password(data.get('new_password'))
        with lock:
            db = Session()
            user = db.get(User, user_id)
            if user is None:
                abort(404)
            if user.id == g.user.id:
                raise DocumentError('Dùng chức năng Đổi mật khẩu cho tài khoản đang đăng nhập.')
            user.password_hash = generate_password_hash(password, method='scrypt')
            user.auth_version += 1
            db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
            db.commit()
        return jsonify({'message': 'Đã đặt lại mật khẩu và thu hồi các phiên đăng nhập cũ.'})
