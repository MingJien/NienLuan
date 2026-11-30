from io import BytesIO
import pytest
from docx import Document
from core.extractor import extract_upload, DocumentError, safe_filename, MAX_FILE_BYTES


class Upload(BytesIO):
    def __init__(self, filename, raw):
        super().__init__(raw)
        self.filename = filename


def test_txt_utf8_and_utf16():
    for content in ['Tài liệu có dấu tiếng Việt ở đây', 'Một Hai Ba Bốn Năm Sáu']:
        for raw in [content.encode('utf-8-sig'), content.encode('utf-16')]:
            parsed = extract_upload(Upload('test.TXT', raw))
            assert parsed['content'] == content
            assert parsed['file_type'] == 'TXT'


def test_docx_extraction_preserves_paragraph_and_table():
    doc = Document()
    doc.add_paragraph('Nội dung thứ nhất thuộc tài liệu.')
    table = doc.add_table(rows=1,cols=2)
    table.cell(0,0).text='Dòng bảng đầu'
    table.cell(0,1).text='Dòng bảng sau'
    stream = BytesIO(); doc.save(stream)
    parsed = extract_upload(Upload('example.docx',stream.getvalue()))
    assert 'Nội dung thứ nhất' in parsed['content']
    assert 'Dòng bảng đầu | Dòng bảng sau' in parsed['content']


def test_docx_merged_cells_are_not_duplicated_and_nested_tables_are_read():
    doc = Document()
    table = doc.add_table(rows=2, cols=2)
    merged = table.cell(0, 0).merge(table.cell(1, 0))
    merged.text = 'Nội dung ô được gộp'
    nested = table.cell(0, 1).add_table(rows=1, cols=1)
    nested.cell(0, 0).text = 'Nội dung bảng lồng nhau'
    stream = BytesIO()
    doc.save(stream)
    content = extract_upload(Upload('merged.docx', stream.getvalue()))['content']
    assert content.count('Nội dung ô được gộp') == 1
    assert 'Nội dung bảng lồng nhau' in content


def test_pdf_with_text_layer():
    fitz = pytest.importorskip('fitz')
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((60,70),'This is a valid text PDF sample for testing')
    parsed = extract_upload(Upload('sample.pdf',doc.tobytes()))
    assert 'valid text PDF' in parsed['content']


def test_empty_pdf_rejected_after_ocr():
    fitz = pytest.importorskip('fitz')
    doc = fitz.open(); doc.new_page()
    with pytest.raises(DocumentError,match='Không tìm thấy'):
        extract_upload(Upload('scanned.pdf', doc.tobytes()))


def test_unsupported_extension_rejected():
    with pytest.raises(DocumentError,match='TXT, DOCX'):
        extract_upload(Upload('script.py',b'print(1)'))


def test_too_large_rejected():
    with pytest.raises(DocumentError,match='6 MB'):
        extract_upload(Upload('big.txt', b'a' * (MAX_FILE_BYTES + 1)))


def test_safe_filename():
    assert safe_filename('C:\\secret\\test.txt') == 'test.txt'
    assert safe_filename('../../test.txt') == 'test.txt'
