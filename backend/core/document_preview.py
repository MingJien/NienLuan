"""Bounded, transient upload previews; no library, check or OCR side effects."""
import base64
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from flask import jsonify, request

from .extractor import DocumentError, _extract_docx, extract_bytes, read_upload
from .media import open_image
from .ocr import ENGINE_LOCK

MAX_PREVIEW_PAGES = 3
MAX_PREVIEW_TEXT = 20000


def image_data(image):
    image.thumbnail((1200, 1200))
    output = BytesIO()
    image.save(output, format='PNG')
    return 'data:image/png;base64,' + base64.b64encode(output.getvalue()).decode('ascii')


def preview_upload(upload):
    source = read_upload(upload)
    name, raw = source['filename'], source['_raw']
    extension = Path(name).suffix.lower()
    result = {'filename': name, 'kind': 'text', 'text': '', 'images': [], 'page_count': None, 'note': ''}
    if extension == '.pdf':
        import pymupdf
        try:
            with ENGINE_LOCK, pymupdf.open(stream=raw, filetype='pdf') as document:
                if document.needs_pass:
                    raise DocumentError('PDF có mật khẩu. Hãy mở khóa trước khi tải lên.')
                if not len(document) or len(document) > 200:
                    raise DocumentError('PDF cần có từ 1 đến 200 trang.')
                result.update(kind='pages', page_count=len(document))
                for index in range(min(len(document), MAX_PREVIEW_PAGES)):
                    page = document[index]
                    scale = min(1.5, 1200 / max(page.rect.width, page.rect.height, 1))
                    pixmap = page.get_pixmap(matrix=pymupdf.Matrix(scale, scale), alpha=False)
                    result['images'].append({'label': f'Trang {index + 1}',
                        'src': 'data:image/png;base64,' + base64.b64encode(pixmap.tobytes('png')).decode('ascii')})
                result['note'] = f"Hiển thị {len(result['images'])}/{len(document)} trang. Khi kiểm tra, hệ thống đọc toàn bộ tài liệu trong giới hạn cho phép."
        except DocumentError:
            raise
        except Exception as exc:
            raise DocumentError('Không xem trước được PDF. Hãy kiểm tra tệp và thử lại.') from exc
    elif extension in {'.png', '.jpg', '.jpeg'}:
        try:
            result.update(kind='image', images=[{'label': name, 'src': image_data(open_image(raw))}])
        except Exception as exc:
            raise DocumentError('Không đọc được ảnh. Hãy kiểm tra tệp và thử lại.') from exc
    else:
        text = _extract_docx(raw) if extension == '.docx' else extract_bytes(name, raw)['content']
        result['text'] = text[:MAX_PREVIEW_TEXT]
        if len(text) > MAX_PREVIEW_TEXT:
            result['note'] = 'Xem trước 20.000 ký tự đầu; khi kiểm tra hệ thống đọc toàn bộ tài liệu trong giới hạn cho phép.'
        if extension == '.docx':
            with ZipFile(BytesIO(raw)) as archive:
                names = [entry for entry in archive.namelist() if entry.startswith('word/media/') and
                         Path(entry).suffix.lower() in {'.png', '.jpg', '.jpeg'}][:MAX_PREVIEW_PAGES]
                for index, entry in enumerate(names):
                    try:
                        result['images'].append({'label': f'Ảnh đính kèm {index + 1}', 'src': image_data(open_image(archive.read(entry)))})
                    except (ValueError, OSError):
                        continue
            result['note'] = 'Xem trước phần chữ và tối đa 3 ảnh; bố cục có thể khác tệp DOCX gốc. ' + result['note']
    return result


def register_preview(app):
    @app.post('/api/check-preview')
    def check_preview():
        upload = request.files.get('file')
        if upload is None:
            raise DocumentError('Hãy chọn tài liệu để xem trước.')
        return jsonify(preview_upload(upload))
