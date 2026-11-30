from __future__ import annotations

import hashlib
import io
import zipfile
from pathlib import Path

from docx import Document as WordDocument
from docx.oxml.ns import qn
from docx.table import Table
from docx.text.paragraph import Paragraph

from .matcher import ComparisonCancelled, tokenize
from .media import MAX_ASSETS, checkpoint, fingerprint, open_image
from .ocr import ENGINE_LOCK, LANGUAGES, image_text, require_ocr, tessdata
from .locations import normalize_text, pdf_blocks, simple_layout

MAX_FILE_BYTES = 6 * 1024 * 1024
MAX_TEXT_CHARS = 250_000
SUPPORTED_EXTENSIONS = {'.txt', '.docx', '.pdf', '.png', '.jpg', '.jpeg'}
EXTRACTION_VERSION = 'ocr_media_v2_locations'
MAX_OCR_UNITS = 30


class DocumentError(ValueError):
    pass


def safe_filename(filename: str) -> str:
    name = (filename or '').replace('\\', '/').split('/')[-1]
    name = ''.join(c for c in name if c.isprintable() and c not in '\x00<>:"|?*').strip(' .')
    return (name or 'tai-lieu')[:255]


def _docx_blocks(parent, element):
    lines = []
    for child in element.iterchildren():
        if child.tag == qn('w:p'):
            text = Paragraph(child, parent).text
            if text.strip():
                lines.append(text)
        elif child.tag == qn('w:tbl'):
            seen_cells = set()
            for row in Table(child, parent).rows:
                cells = []
                for cell in row.cells:
                    if cell._tc not in seen_cells:
                        seen_cells.add(cell._tc)
                        cells.append('\n'.join(_docx_blocks(cell, cell._tc)))
                if cells:
                    lines.append(' | '.join(cells))
        elif child.tag in {qn('w:sdt'), qn('w:sdtContent')}:
            lines.extend(_docx_blocks(parent, child))
    return lines


def _extract_docx(data: bytes) -> str:
    # Guard against compressed archive bombs before letting python-docx expand the ZIP.
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            if len(zf.infolist()) > 3500 or sum(x.file_size for x in zf.infolist()) > 30 * 1024 * 1024:
                raise DocumentError('DOCX vượt quá giới hạn dữ liệu sau giải nén (30 MB).')
    except (zipfile.BadZipFile, OSError) as exc:
        raise DocumentError('Tệp DOCX bị hỏng hoặc không đúng định dạng.') from exc
    try:
        doc = WordDocument(io.BytesIO(data))
        return '\n'.join(_docx_blocks(doc, doc.element.body))
    except Exception as exc:
        raise DocumentError('Không đọc được DOCX. Hãy kiểm tra tệp và thử lại.') from exc


def _extract_pdf(data: bytes, cancelled=None, report=None):
    from PIL import Image
    lines, assets, ocr_units, pages = [], [], 0, []
    try:
        import pymupdf
        with ENGINE_LOCK, pymupdf.open(stream=data, filetype='pdf') as doc:
            if doc.needs_pass:
                raise DocumentError('PDF có mật khẩu. Hãy mở khóa trước khi tải lên.')
            if len(doc) > 200:
                raise DocumentError('PDF có quá 200 trang; hãy tách thành nhiều tài liệu.')
            for index, page in enumerate(doc):
                checkpoint(cancelled)
                if report:
                    report('Đọc / OCR trang PDF', index, len(doc))
                text = page.get_text('text', sort=True)
                tp = None
                images = page.get_images(full=True)
                existing_ocr = bool(text.strip()) and (
                    any('glyphlessfont' in font[3].lower() for font in page.get_fonts())
                    or any(span.get('type') == 3 for span in page.get_texttrace())
                )
                # OCR text is usually invisible over the original scan. OCRing the
                # still-visible raster again would duplicate words at the same location.
                if (images or not text.strip()) and not existing_ocr:
                    require_ocr()
                    ocr_units += 1
                    if ocr_units > MAX_OCR_UNITS:
                        raise DocumentError('Tối đa 30 trang cần OCR mỗi tệp. Hãy tách PDF scan thành nhiều phần.')
                    if page.rect.width * page.rect.height * (300/72)**2 > 20_000_000:
                        raise DocumentError('Trang PDF quá lớn để OCR (tối đa 20 triệu điểm ảnh ở 300 DPI).')
                    # Partial OCR preserves native text and recognizes remaining image regions.
                    tp = page.get_textpage_ocr(language=LANGUAGES, dpi=300,
                                               full=not text.strip(), tessdata=str(tessdata()))
                    recognized = page.get_text('text', textpage=tp, sort=True)
                    if recognized.strip():
                        text = recognized
                text = normalize_text(text)
                offset = sum(map(len, lines)) + 2 * len(lines)
                pages.append({'number': index + 1, 'start': offset, 'end': offset + len(text),
                              'blocks': pdf_blocks(page, text, offset, tp)})
                lines.append(text)
                if images:
                    # A scan is represented by its whole page; embedded figures otherwise.
                    if not page.get_text('text').strip():
                        pix = page.get_pixmap(matrix=pymupdf.Matrix(1.5, 1.5), colorspace=pymupdf.csRGB, alpha=False)
                        image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
                        asset = fingerprint(image, f'Trang scan {index + 1}', index + 1)
                        if asset:
                            asset['ocr_text'] = text
                            assets.append(asset)
                    else:
                        seen = set()
                        for item in images:
                            checkpoint(cancelled)
                            if item[0] in seen:
                                continue
                            seen.add(item[0])
                            pix = pymupdf.Pixmap(doc, item[0])
                            if pix.width * pix.height > 20_000_000:
                                raise DocumentError('Ảnh nhúng PDF vượt quá 20 triệu điểm ảnh.')
                            if pix.colorspace is None:
                                continue
                            if pix.colorspace.n != 3:
                                pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
                            if pix.alpha:
                                pix = pymupdf.Pixmap(pix, 0)
                            image = Image.frombytes('RGB', (pix.width, pix.height), pix.samples)
                            asset = fingerprint(image, f'Trang {index + 1} · ảnh {len(seen)}', index + 1)
                            if asset:
                                assets.append(asset)
                if len(assets) > MAX_ASSETS:
                    raise DocumentError('Tối đa 60 ảnh được phân tích mỗi tệp. Hãy tách tài liệu.')
                if sum(map(len, lines)) > MAX_TEXT_CHARS:
                    raise DocumentError('Tài liệu quá dài (tối đa 250.000 ký tự được trích xuất).')
    except DocumentError:
        raise
    except ComparisonCancelled:
        raise
    except ValueError as exc:
        raise DocumentError(str(exc)) from exc
    except Exception as exc:
        if isinstance(exc, ComparisonCancelled):
            raise
        raise DocumentError('Không đọc được PDF. Hãy kiểm tra cấu trúc tệp.') from exc
    return '\n\n'.join(lines), assets, ocr_units, {'version': 1, 'kind': 'pdf', 'pages': pages, 'blocks': []}


def read_upload(upload) -> dict:
    name = safe_filename(getattr(upload, 'filename', ''))
    ext = Path(name).suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        raise DocumentError('Chỉ hỗ trợ TXT, DOCX, PDF và ảnh PNG/JPG/JPEG.')
    data = upload.read(MAX_FILE_BYTES + 1)
    if not data:
        raise DocumentError('Tệp rỗng. Hãy chọn tài liệu có nội dung.')
    if len(data) > MAX_FILE_BYTES:
        raise DocumentError('Mỗi tệp được giới hạn 6 MB.')
    return {'filename': name, '_raw': data}


def extract_bytes(name, data, *, is_cancelled=None, on_progress=None):
    checkpoint(is_cancelled)
    ext = Path(name).suffix.lower()
    assets, ocr_units, warnings, layout = [], 0, [], None
    if ext == '.txt':
        try:
            if data[:2] in (b'\xff\xfe', b'\xfe\xff'):
                content = data.decode('utf-16')
            else:
                content = data.decode('utf-8-sig')
        except UnicodeError as exc:
            raise DocumentError('TXT cần dùng bảng mã UTF-8 hoặc UTF-16.') from exc
    elif ext == '.docx':
        content = _extract_docx(data)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            names = [name for name in archive.namelist() if name.startswith('word/media/') and not name.endswith('/')]
            seen = set()
            for index, image_name in enumerate(names):
                checkpoint(is_cancelled)
                if on_progress:
                    on_progress('OCR ảnh DOCX', index, len(names))
                image_data = archive.read(image_name)
                digest = hashlib.sha256(image_data).hexdigest()
                if digest in seen:
                    continue
                seen.add(digest)
                try:
                    image = open_image(image_data)
                except Exception as exc:
                    if Path(image_name).suffix.lower() in {'.emf', '.wmf', '.svg'}:
                        warnings.append(f'Chưa đọc ảnh vector {Path(image_name).name}; chuyển sang PNG để phân tích.')
                        continue
                    raise DocumentError(f'Không đọc được ảnh nhúng {Path(image_name).name}: {exc}') from exc
                asset = fingerprint(image, f'Ảnh DOCX {index + 1}')
                if not asset:
                    continue
                ocr_units += 1
                if ocr_units > MAX_OCR_UNITS:
                    raise DocumentError('Tối đa 30 ảnh OCR mỗi DOCX. Hãy tách tài liệu.')
                try:
                    recognized = image_text(image)
                except ValueError as exc:
                    raise DocumentError(str(exc)) from exc
                content += '\n\n' + recognized
                asset['ocr_text'] = recognized
                assets.append(asset)
    elif ext == '.pdf':
        content, assets, ocr_units, layout = _extract_pdf(data, is_cancelled, on_progress)
    else:
        try:
            image = open_image(data)
            if on_progress:
                on_progress('OCR chữ trong ảnh', 0, 1)
            content = image_text(image)
            asset = fingerprint(image, 'Ảnh tải lên', 1)
            if asset:
                asset['ocr_text'] = content
            assets = [asset] if asset else []
            ocr_units = 1
        except Exception as exc:
            from .matcher import ComparisonCancelled
            if isinstance(exc, ComparisonCancelled):
                raise
            raise DocumentError(f'Không đọc được ảnh: {exc}') from exc
    checkpoint(is_cancelled)
    content = normalize_text(content)
    layout = layout or simple_layout(content, 'docx' if ext == '.docx' else 'image' if assets else 'text')
    if len(content) > MAX_TEXT_CHARS:
        raise DocumentError('Tài liệu quá dài (tối đa 250.000 ký tự được trích xuất).')
    count = len(tokenize(content))
    if count < 3 and not assets:
        raise DocumentError('Không tìm thấy đủ văn bản hoặc hình ảnh để phân tích trong tệp.')
    return {
        'filename': name, 'file_type': ext[1:].upper(), 'size_bytes': len(data),
        'sha256': hashlib.sha256(data).hexdigest(), 'content': content,
        'word_count': count, 'assets': assets,
        'extraction': {'version': EXTRACTION_VERSION, 'ocr_units': ocr_units,
                       'languages': LANGUAGES if ocr_units else None, 'image_count': len(assets),
                       'warnings': warnings, 'layout': layout},
    }


def extract_upload(upload) -> dict:
    data = read_upload(upload)
    return extract_bytes(data['filename'], data['_raw'])
