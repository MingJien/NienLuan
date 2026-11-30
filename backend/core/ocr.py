import os
from pathlib import Path
from threading import RLock

import pymupdf

ENGINE_LOCK = RLock()
DEFAULT_DATA = Path(__file__).resolve().parents[2] / 'instance' / 'tessdata'
LANGUAGES = 'vie+eng'


def tessdata():
    path = Path(os.environ.get('TESSDATA_PREFIX') or DEFAULT_DATA).resolve()
    # Tesseract's native Windows file loader cannot open non-ASCII paths.
    if os.name == 'nt' and path.exists() and not str(path).isascii():
        import ctypes
        buffer = ctypes.create_unicode_buffer(32768)
        if ctypes.windll.kernel32.GetShortPathNameW(str(path), buffer, len(buffer)):
            path = Path(buffer.value)
    return path


def available():
    return all((tessdata() / (name + '.traineddata')).is_file() for name in LANGUAGES.split('+'))


def require_ocr():
    if not available():
        raise ValueError('Thiếu mô hình OCR tiếng Việt/Anh. Chạy .venv/Scripts/python.exe scripts/setup_ocr.py rồi thử lại.')
    if os.name == 'nt' and not str(tessdata()).isascii():
        raise ValueError('Tesseract cần đường dẫn mô hình không dấu trên Windows. Đặt TESSDATA_PREFIX tới thư mục tessdata không dấu rồi khởi động lại.')


def image_text(image):
    require_ocr()
    # Recognition uses a bounded RGB image, avoiding huge Tesseract allocations.
    image = image.copy()
    image.thumbnail((2800, 2800))
    pix = pymupdf.Pixmap(pymupdf.csRGB, image.width, image.height, image.tobytes(), False)
    with ENGINE_LOCK, pymupdf.open(stream=pix.pdfocr_tobytes(language=LANGUAGES, tessdata=str(tessdata())), filetype='pdf') as doc:
        return doc[0].get_text('text', sort=True)
