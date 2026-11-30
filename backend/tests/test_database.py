from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from core.database import Base
from core.models import Collection, Document, Check, Match


def test_delete_source_retains_snapshot(tmp_path):
    engine = create_engine('sqlite:///' + str(tmp_path/'db.sqlite'))
    @event.listens_for(engine,'connect')
    def fk(conn, _record):
        cur=conn.cursor();cur.execute('PRAGMA foreign_keys=ON');cur.close()
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        group=Collection(name='Kho test',name_key='kho test')
        db.add(group);db.flush()
        d=Document(collection_id=group.id,filename='source.txt',file_type='TXT',size_bytes=100,sha256='x'*64,content='word ' * 12,word_count=12)
        c=Check(filename='check.txt',content='word ' * 12,word_count=12,covered_words=12,similarity=100.0,
                source_count=1,match_count=1,options={'min_words':6})
        db.add_all([d,c]);db.flush()
        m=Match(check_id=c.id,document_id=d.id,source_key=d.id,source_name='source.txt',start_token=0,end_token=12,
                start_char=0,end_char=60,source_start_char=0,source_end_char=60,
                source_excerpt='word ' * 12,word_count=12)
        db.add(m);db.commit()
        mid=m.id;cid=c.id;did=d.id
    with Session(engine) as db:
        db.delete(db.get(Document,did));db.commit()
    with Session(engine) as db:
        archived = db.get(Match,mid)
        assert archived.document_id is None
        assert archived.source_name=='source.txt'
        assert archived.source_excerpt
        assert db.get(Check,cid)
        db.delete(db.get(Check,cid));db.commit()
    with Session(engine) as db:
        assert db.get(Match,mid) is None
