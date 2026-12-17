import json
import unicodedata

from sqlalchemy import func, select

from .extractor import DocumentError
from .models import Collection, Document


def clean_text(value, label, maximum):
    if not isinstance(value, str):
        raise DocumentError(f'{label} phải là văn bản.')
    value = unicodedata.normalize('NFC', value).strip()
    if len(value) > maximum or '\x00' in value:
        raise DocumentError(f'{label} tối đa {maximum} ký tự và không chứa ký tự NUL.')
    return value


def collection_values(data):
    if not isinstance(data, dict):
        raise DocumentError('Thông tin kho phải là một đối tượng JSON.')
    name = clean_text(data.get('name', ''), 'Tên kho', 120)
    if not name:
        raise DocumentError('Tên kho không được để trống.')
    return {'name': name, 'name_key': ' '.join(name.casefold().split()),
            'description': clean_text(data.get('description', ''), 'Mô tả kho', 2000)}


def required_collection(db, identifier, *, write=False):
    if not isinstance(identifier, str) or not identifier or len(identifier) > 36:
        raise DocumentError('Bắt buộc chọn kho lưu tài liệu. Hãy chọn kho hoặc tạo kho mới.')
    collection = db.get(Collection, identifier)
    if collection is None:
        raise DocumentError('Kho đã chọn không còn tồn tại. Hãy chọn lại kho.')
    from .auth import authorize_collection
    authorize_collection(collection, write=write)
    return collection


def metadata_values(data, filename=None):
    if not isinstance(data, dict):
        raise DocumentError('Thông tin tài liệu phải là một đối tượng JSON.')
    result = {}
    for field, label, maximum in [('title', 'Tên hiển thị', 255), ('author', 'Tác giả', 255), ('description', 'Mô tả', 4000)]:
        if field in data or filename is not None:
            result[field] = clean_text(data.get(field, filename if field == 'title' else ''), label, maximum)
    if filename is not None and not result.get('title'):
        result['title'] = filename
    if 'publication_year' in data or filename is not None:
        value = data.get('publication_year')
        if value in ('', None):
            value = None
        elif type(value) not in (int, str) or len(str(value)) != 4 or not str(value).isdecimal() or not 1000 <= int(value) <= 2100:
            raise DocumentError('Năm xuất bản phải từ 1000 đến 2100 hoặc để trống.')
        else:
            value = int(value)
        result['publication_year'] = value
    if 'tags' in data or filename is not None:
        tags = data.get('tags', [])
        if not isinstance(tags, list) or len(tags) > 20:
            raise DocumentError('Nhãn phải là danh sách tối đa 20 nhãn.')
        result['tags'] = list(dict.fromkeys(clean_text(tag, 'Mỗi nhãn', 50) for tag in tags if tag != ''))
    return result


def upload_metadata(form, filenames):
    try:
        data = json.loads(form.get('metadata', '[]'))
    except (ValueError, TypeError):
        raise DocumentError('Thông tin tài liệu không phải JSON hợp lệ.')
    if not isinstance(data, list) or (data and len(data) != len(filenames)):
        raise DocumentError('Thông tin tài liệu cần theo đúng thứ tự và số tệp được tải lên.')
    return [metadata_values(data[index] if data else {}, name) for index, name in enumerate(filenames)]


def collection_dict(db, collection):
    from .auth import collection_documents
    count, words = db.execute(select(func.count(), func.coalesce(func.sum(Document.word_count), 0))
                             .where(collection_documents(collection))).one()
    from .auth import can_write_collection
    return {'is_shared': collection.is_shared, 'can_write': can_write_collection(collection), 'id': collection.id, 'name': collection.name, 'description': collection.description,
            'document_count': count, 'word_count': words}
