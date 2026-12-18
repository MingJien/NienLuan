"""Additive upgrades for installations that predate collections and OCR."""
from sqlalchemy import inspect, text

LEGACY_COLLECTION = '00000000-0000-4000-8000-000000000001'


def upgrade(engine):
    inspector = inspect(engine)
    publication_upgrade = 'publication_status' not in {c['name'] for c in inspector.get_columns('documents')}
    additions = {
        'collections': {'owner_id': 'VARCHAR(36) REFERENCES users(id)', 'is_shared': 'BOOLEAN NOT NULL DEFAULT FALSE'},
        'checks': {'owner_id': 'VARCHAR(36) REFERENCES users(id)'},
        'check_jobs': {'owner_id': 'VARCHAR(36) REFERENCES users(id)'},
        'quality_runs': {'owner_id': 'VARCHAR(36) REFERENCES users(id)'},
        'documents': {
            'uploader_id': 'VARCHAR(36) REFERENCES users(id)',
            'uploader_role': "VARCHAR(16) NOT NULL DEFAULT 'user'",
            'visibility': "VARCHAR(16) NOT NULL DEFAULT 'private'",
            'publication_status': "VARCHAR(16) NOT NULL DEFAULT 'private'",
            'published_collection_id': 'VARCHAR(36) REFERENCES collections(id)',
            'review_note': "TEXT NOT NULL DEFAULT ''",
            'reviewed_by': 'VARCHAR(36) REFERENCES users(id)',
            'reviewed_at': 'TIMESTAMP',
            'revision': 'INTEGER NOT NULL DEFAULT 1',
            'original_size': 'INTEGER NOT NULL DEFAULT 0',
            'file_version': 'INTEGER NOT NULL DEFAULT 1',
            'collection_id': 'VARCHAR(36) REFERENCES collections(id) ON DELETE RESTRICT',
            'title': "VARCHAR(255) NOT NULL DEFAULT ''",
            'author': "VARCHAR(255) NOT NULL DEFAULT ''",
            'publication_year': 'INTEGER',
            'description': "TEXT NOT NULL DEFAULT ''",
            'tags': "JSON NOT NULL DEFAULT '[]'",
            'assets': "JSON NOT NULL DEFAULT '[]'",
            'extraction': "JSON NOT NULL DEFAULT '{}'",
        },
        'check_sources': {'assets': "JSON NOT NULL DEFAULT '[]'", 'reference': "JSON NOT NULL DEFAULT '{}'"},
        'matches': {'reference': "JSON NOT NULL DEFAULT '{}'"},
    }
    with engine.begin() as connection:
        for table, columns in additions.items():
            existing = {column['name'] for column in inspector.get_columns(table)}
            for name, declaration in columns.items():
                if name not in existing:
                    connection.execute(text(f'ALTER TABLE {table} ADD COLUMN {name} {declaration}'))
        missing = connection.scalar(text('SELECT COUNT(*) FROM documents WHERE collection_id IS NULL'))
        if missing:
            if not connection.scalar(text('SELECT COUNT(*) FROM collections WHERE id=:id'), {'id': LEGACY_COLLECTION}):
                connection.execute(text('INSERT INTO collections (id,name,name_key,description,created_at) '
                                        'VALUES (:id,:name,:key,:description,CURRENT_TIMESTAMP)'),
                                   {'id': LEGACY_COLLECTION, 'name': 'Tài liệu trước phân nhóm',
                                    'key': 'tài liệu trước phân nhóm', 'description': 'Tự chuyển từ dữ liệu cũ. Có thể chuyển sang kho khác trong thông tin tài liệu.'})
            connection.execute(text('UPDATE documents SET collection_id=:id WHERE collection_id IS NULL'), {'id': LEGACY_COLLECTION})
        connection.execute(text("UPDATE documents SET title=filename WHERE title=''"))
        if publication_upgrade:
            connection.execute(text('UPDATE documents SET uploader_id=(SELECT owner_id FROM collections WHERE collections.id=documents.collection_id)'))
            connection.execute(text("UPDATE documents SET uploader_role=COALESCE((SELECT role FROM users WHERE users.id=documents.uploader_id),'user')"))
            # Existing shared sources were already published under the previous workflow.
            # Run once only: never approve pending/rejected uploads on subsequent starts.
            connection.execute(text("UPDATE documents SET visibility='public', publication_status='approved', "
                                    "published_collection_id=collection_id, review_note='Đã công khai trước khi có quy trình duyệt' "
                                    "WHERE collection_id IN (SELECT id FROM collections WHERE is_shared=TRUE)"))
        if engine.dialect.name == 'sqlite':
            # SQLite cannot add NOT NULL on a populated FK column without rebuilding.
            for action in ('INSERT', 'UPDATE'):
                connection.execute(text(f'''CREATE TRIGGER IF NOT EXISTS documents_collection_required_{action.lower()}
                    BEFORE {action} ON documents WHEN NEW.collection_id IS NULL
                    BEGIN SELECT RAISE(ABORT, 'collection_id is required'); END'''))
        else:
            connection.execute(text('ALTER TABLE documents ALTER COLUMN collection_id SET NOT NULL'))
