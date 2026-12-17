"""Shared source selection and atomic result storage for both check entry points."""
import json

from sqlalchemy import case, func, insert, literal, select
from sqlalchemy.orm import aliased, defer

from .matcher import ComparisonError
from .models import Check, CheckAnalysis, CheckSource, Collection, Document, Match, User
from .locations import match_reference, source_reference
from .review import EMPTY_RULES, initialize_review


def select_sources(db, form, *, allow_empty_selection=False):
    from .auth import actor_id, document_scope, collection_documents
    query = select(Document.id, Document.filename, Document.title, Document.word_count, Document.sha256,
                   Document.collection_id, case((Document.published_collection_id.is_not(None), 'Kho chung'), else_=Collection.name).label('collection_name')).join(Collection, Document.collection_id == Collection.id).where(document_scope()).order_by(Document.id)
    total = db.scalar(select(func.count()).select_from(Document).where(document_scope())) or 0
    mode = 'all'
    collection_id = form.get('source_collection_id')
    if collection_id:
        from .catalog import required_collection
        collection = required_collection(db, collection_id)
        query = query.where(collection_documents(collection))
        mode = 'collection'
    if 'source_ids' in form:
        mode = 'selected'
        try:
            identifiers = json.loads(form['source_ids'])
        except (ValueError, TypeError):
            raise ComparisonError('Danh sách nguồn phải là một mảng JSON hợp lệ.')
        if not isinstance(identifiers, list) or (not identifiers and not allow_empty_selection) or len(identifiers) > 10_000:
            raise ComparisonError('Hãy chọn ít nhất một tài liệu nguồn (tối đa 10.000 nguồn).')
        if any(not isinstance(value, str) or not value or len(value) > 36 for value in identifiers):
            raise ComparisonError('Mã tài liệu nguồn không hợp lệ.')
        identifiers = set(identifiers)
        query = query.where(Document.id.in_(identifiers))
    metadata = [dict(row) for row in db.execute(query).mappings()]
    if mode == 'selected' and len(metadata) != len(identifiers):
        raise ComparisonError('Một nguồn đã chọn không còn trong kho. Hãy làm mới và chọn lại nguồn.')
    return metadata, {'owner_id': actor_id(), 'source_selection': mode, 'source_collection_id': collection_id, 'selected_sources': metadata,
                      'corpus_count': len(metadata), 'total_corpus_count': total,
                      'source_word_count': sum(row['word_count'] for row in metadata)}


def snapshot_sources(db, identifiers, *, job_id=None, check_id=None):
    published_collection = aliased(Collection)
    build_json = func.json_object if db.bind.dialect.name == 'sqlite' else func.json_build_object
    extraction = func.json(Document.extraction) if db.bind.dialect.name == 'sqlite' else Document.extraction
    reference = build_json('title', Document.title, 'filename', Document.filename, 'author', Document.author,
                           'year', Document.publication_year, 'file_type', Document.file_type,
                           'collection_name', func.coalesce(published_collection.name, Collection.name),
                           'origin_collection_name', Collection.name,
                           'is_shared_source', Document.published_collection_id.is_not(None),
                           'uploader_name', func.coalesce(User.display_name, ''),
                           'uploader_username', func.coalesce(User.username, ''), 'extraction', extraction)
    db.execute(insert(CheckSource).from_select(
        ['job_id', 'check_id', 'document_id', 'source_key', 'source_name', 'content', 'word_count', 'assets', 'reference'],
        select(literal(job_id), literal(check_id), Document.id, Document.id,
               Document.filename, Document.content, Document.word_count, Document.assets, reference)
        .join(Collection, Document.collection_id == Collection.id)
        .outerjoin(published_collection, Document.published_collection_id == published_collection.id)
        .outerjoin(User, Document.uploader_id == User.id).where(Document.id.in_(identifiers)),
    ))


def save_result(db, data, comparison, options, source_references=None):
    if source_references is None:
        keys = {match['source_key'] for match in comparison['matches']}
        keys.update(match['source_key'] for match in comparison.get('visual', {}).get('matches', []))
        source_references = {document.id: source_reference(document) for document in db.scalars(
            select(Document).options(defer(Document.content), defer(Document.assets)).where(Document.id.in_(keys)))}
    extraction = dict(data.get('extraction', {}))
    target_layout = extraction.pop('layout', {})
    result = Check(owner_id=options.get('owner_id'), filename=data['filename'], content=data['content'],
                   word_count=comparison['word_count'], covered_words=comparison['covered_words'],
                   similarity=comparison['similarity'], source_count=comparison['source_count'],
                   match_count=comparison['match_count'], options={
                       **options, 'method': comparison['method'],
                       'normalization': 'NFC', 'offset_unit': 'unicode_code_point',
                       'extraction': extraction,
                       'visual_summary': {key: comparison.get('visual', {}).get(key, 0)
                                          for key in ('target_count', 'matched_count', 'coverage')},
                   })
    db.add(result)
    db.flush()
    db.add_all(Match(check_id=result.id, **match,
                     reference=match_reference(source_references.get(match['source_key']), match, target_layout))
               for match in comparison['matches'])
    visual = comparison.get('visual', {})
    for match in visual.get('matches', []):
        reference = source_references.get(match['source_key'], {})
        match['reference'] = {key: reference.get(key) for key in ('title', 'author', 'year', 'url', 'retrieved_at')}
    db.add(CheckAnalysis(check_id=result.id, data={**visual, 'target_layout': target_layout,
                                                  'internet': options.get('internet', {})}))
    initialize_review(db,result,options.get('exclusion_rules') or dict(EMPTY_RULES))
    return result


def empty_comparison():
    return {'word_count': 0, 'covered_words': 0, 'similarity': 0, 'source_count': 0,
            'match_count': 0, 'matches': [], 'method': 'exact_word_ngram_union_v2_nfc'}
