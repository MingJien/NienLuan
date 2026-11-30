"""Optional script: populate the library from samples/reference_*.txt."""
from pathlib import Path
from sqlalchemy import select
from core.api import build_app
from core import database
from core.extractor import extract_upload
from core.models import Collection, Document

app = build_app()
with app.app_context():
    db = database.Session()
    folder = Path(__file__).resolve().parents[1] / 'samples'
    group = db.scalar(select(Collection).where(Collection.name_key == 'tài liệu mẫu'))
    if group is None:
        group = Collection(name='Tài liệu mẫu',name_key='tài liệu mẫu')
        db.add(group);db.flush()
    count = 0
    for path in folder.glob('reference_*.txt'):
        with path.open('rb') as stream:
            class Upload:
                filename = path.name
                def read(self, size=-1):
                    return stream.read(size)
            item = extract_upload(Upload())
            if db.scalar(select(Document.id).where(Document.sha256 == item['sha256'])):
                print('Bỏ qua (đã có):', item['filename'])
                continue
            db.add(Document(**item, collection_id=group.id, title=item['filename']))
            count += 1
    db.commit()
    print(f'Đã thêm {count} tài liệu mẫu. Mở http://127.0.0.1:8000')
