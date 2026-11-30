from datetime import datetime, timezone
from types import SimpleNamespace
from core.reports import generate_pdf


def test_pdf_is_generated_with_unicode():
    check = SimpleNamespace(filename='Bài luận tiếng Việt.txt',created_at=datetime.now(timezone.utc),id='abc123456789',
                            similarity=43.75,covered_words=35,word_count=80,source_count=1,options={'min_words':8})
    source = [{'name':'Nguồn tài liệu mẫu.docx', 'covered_words':35, 'similarity':43.75}]
    match = SimpleNamespace(source_name='Nguồn tài liệu mẫu.docx',source_excerpt='Thông tin người học được trích từ kho tài liệu nội bộ.',word_count=10)
    pdf = generate_pdf(check,[match],source)
    data = pdf.getvalue()
    assert data[:5] == b'%PDF-'
    assert len(data) > 1000


def test_pdf_preserves_vietnamese_and_identifies_unsupported_symbols():
    import fitz
    import unicodedata
    check = SimpleNamespace(filename='Kết quả.txt', created_at=datetime.now(timezone.utc), id='unicode-report',
                            similarity=100, covered_words=4, word_count=4, source_count=1, options={'min_words': 4})
    match = SimpleNamespace(source_name='Nguồn thử.txt', source_excerpt='📚 ' + unicodedata.normalize('NFD', 'người học nghiên cứu'), word_count=4)
    data = generate_pdf(check, [match], [{'name': match.source_name, 'covered_words': 4, 'similarity': 100}]).getvalue()
    with fitz.open(stream=data, filetype='pdf') as document:
        text = ''.join(page.get_text() for page in document)
    assert 'người học nghiên cứu' in text
    assert '[U+1F4DA]' in text
