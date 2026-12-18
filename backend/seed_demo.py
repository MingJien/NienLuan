"""Populate one explicitly selected account's private sample library."""
import argparse
from hashlib import sha256
from pathlib import Path
from sqlalchemy import select
from core.api import build_app
from core.extractor import extract_upload
from core.models import Collection, Document, DocumentFile, User
from core.document_history import capture_version, record_event

parser=argparse.ArgumentParser(description='Nạp dữ liệu mẫu vào kho riêng của tài khoản đã tạo.')
parser.add_argument('--username',required=True,help='Tên đăng nhập sở hữu kho tài liệu mẫu')
args=parser.parse_args()
app=build_app()
engine,sessions=app.extensions['dauvet_database']
try:
    with sessions() as db:
        user=db.scalar(select(User).where(User.username==args.username.lower(),User.is_active.is_(True)))
        if user is None:
            parser.error('Không tìm thấy tài khoản đang hoạt động. Tạo tài khoản trong giao diện trước.')
        key=user.id+':'+sha256('tài liệu mẫu'.encode()).hexdigest()
        group=db.scalar(select(Collection).where(Collection.name_key==key))
        if group is None:
            group=Collection(name='Tài liệu mẫu',name_key=key,owner_id=user.id,is_shared=False)
            db.add(group);db.flush()
        count=0
        for path in (Path(__file__).resolve().parents[1]/'samples').glob('reference_*.txt'):
            with path.open('rb') as stream:
                class Upload:
                    filename=path.name
                    def read(self,size=-1):return stream.read(size)
                item=extract_upload(Upload())
            if db.scalar(select(Document.id).where(Document.collection_id==group.id,Document.sha256==item['sha256'])):
                continue
            payload=path.read_bytes()
            document=Document(**item,collection_id=group.id,title=item['filename'],uploader_id=user.id,
                              uploader_role=user.role,original_size=len(payload))
            db.add(document);db.flush();db.add(DocumentFile(document_id=document.id,payload=payload))
            capture_version(db,document,payload=payload,reason='sample_seed');record_event(db,document,'uploaded');count+=1
        db.commit()
        print(f'Đã thêm {count} tài liệu mẫu vào kho riêng của {user.username}.')
finally:
    app.extensions['dauvet_jobs'].shutdown();app.extensions['dauvet_quality'].shutdown()
    sessions.remove();engine.dispose()
