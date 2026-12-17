from __future__ import annotations

import os
import json
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, scoped_session, sessionmaker


class Base(DeclarativeBase):
    pass


engine = None
Session = None


def setup_database(project_root: Path, database_url: str | None = None):
    global engine, Session
    instance = project_root / 'instance'
    instance.mkdir(parents=True, exist_ok=True)
    url = (os.environ.get('DATABASE_URL', '') if database_url is None else database_url).strip()
    if not url:
        url = 'sqlite:///' + (instance / 'dauvet.sqlite3').as_posix()
    if url.startswith('postgres://'):
        url = 'postgresql+psycopg://' + url[len('postgres://'):]
    elif url.startswith('postgresql://'):
        url = 'postgresql+psycopg://' + url[len('postgresql://'):]
    engine = create_engine(url, pool_pre_ping=True, json_serializer=lambda value: json.dumps(value, ensure_ascii=False),
                           connect_args={'check_same_thread': False, 'timeout': 30} if url.startswith('sqlite') else {})
    if url.startswith('sqlite'):
        @event.listens_for(engine, 'connect')
        def _sqlite_fk(dbapi_connection, _record):
            cursor = dbapi_connection.cursor()
            cursor.execute('PRAGMA foreign_keys=ON')
            cursor.close()
    Session = scoped_session(sessionmaker(bind=engine, autoflush=False, expire_on_commit=False))
    Base.metadata.create_all(engine)
    from .migrations import upgrade
    upgrade(engine)
    from .document_history import initialize_versions
    initialize_versions(engine)
    # create_all skips indexes on pre-existing tables. Apply additive indexes to
    # existing installations too, keeping documents and historical checks intact.
    for table in Base.metadata.sorted_tables:
        for index in table.indexes:
            index.create(engine, checkfirst=True)
    return engine, Session
