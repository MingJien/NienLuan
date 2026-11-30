"""Generate a print-quality Vietnamese PDF summary using a local Unicode font."""
from __future__ import annotations

from datetime import timezone
from functools import lru_cache
from io import BytesIO
from pathlib import Path
import unicodedata
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import simpleSplit
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether, HRFlowable
from reportlab.lib.pagesizes import A4


FONT_CANDIDATES = [
    'C:/Windows/Fonts/arial.ttf', 'C:/Windows/Fonts/Arial.ttf',
    'C:/Windows/Fonts/tahoma.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
    '/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf',
    '/System/Library/Fonts/Supplemental/Arial Unicode.ttf',
]
FONT_BOLD_CANDIDATES = [
    'C:/Windows/Fonts/arialbd.ttf', 'C:/Windows/Fonts/tahomabd.ttf',
    '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',
    '/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf',
]


class ReportError(ValueError):
    pass


@lru_cache(maxsize=1)
def _font():
    font = 'Helvetica'
    bold = 'Helvetica-Bold'
    for candidate in FONT_CANDIDATES:
        if Path(candidate).exists():
            pdfmetrics.registerFont(TTFont('DauVetRegular', candidate))
            font = 'DauVetRegular'
            break
    for candidate in FONT_BOLD_CANDIDATES:
        if Path(candidate).exists():
            pdfmetrics.registerFont(TTFont('DauVetBold', candidate))
            bold = 'DauVetBold'
            break
    if font == 'Helvetica':
        raise ReportError('Cần cài font Arial, Tahoma hoặc DejaVu Sans để xuất báo cáo tiếng Việt.')
    if bold == 'Helvetica-Bold':
        bold = font
    pdfmetrics.registerFontFamily(font, normal=font, bold=bold, italic=font, boldItalic=bold)
    return font, bold


def generate_pdf(check, matches, sources, visual=None, review=None):
    from .warnings import warning_for
    font, bold = _font()
    supported_characters = pdfmetrics.getFont(font).face.charWidths
    unsupported_symbols = False

    def text(value):
        nonlocal unsupported_symbols
        normalized = unicodedata.normalize('NFC', value)
        visible = []
        for char in normalized:
            if ord(char) in supported_characters or char in '\n\t':
                visible.append(char)
            else:
                unsupported_symbols = True
                visible.append(f'[U+{ord(char):04X}]')
        return escape(''.join(visible))

    ink = colors.HexColor('#22303a')
    grey = colors.HexColor('#677078')
    copper = colors.HexColor('#ad6047')
    canvas_background = colors.HexColor('#f5f2ed')
    body = ParagraphStyle('BodyDV', fontName=font, fontSize=9.5, leading=16, textColor=ink, spaceAfter=8)
    small = ParagraphStyle('SmallDV', parent=body, fontSize=8, leading=13, textColor=grey)
    heading = ParagraphStyle('HeadingDV', fontName=bold, fontSize=17, leading=22, textColor=ink, spaceAfter=12)
    overline = ParagraphStyle('OverlineDV', fontName=bold, fontSize=8, leading=12, textColor=copper, spaceAfter=6)
    subhead = ParagraphStyle('SubDV', fontName=bold, fontSize=11, leading=17, textColor=ink, spaceBefore=15, spaceAfter=9)
    cell = ParagraphStyle('CellDV', fontName=font, fontSize=8.5, leading=13, textColor=ink)
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, rightMargin=45, leftMargin=45, topMargin=55, bottomMargin=55,
                            title='Dấu Vết - Báo cáo kiểm tra trùng lặp', author='Dấu Vết')
    story = [Paragraph('DẤU VẾT  /  DOCUMENT ANALYSIS', overline),
             Paragraph('Báo cáo kiểm tra trùng lặp', heading),
             Paragraph(f'<b>Tài liệu:</b> {text(check.filename)}', body),
             Paragraph(f'<b>Ngày kiểm tra:</b> {check.created_at.strftime("%d/%m/%Y %H:%M")} (UTC) · <b>Mã:</b> {escape(check.id[:12])}', small),
             HRFlowable(width='100%', thickness=1, color=colors.HexColor('#ddd8d0')),
             Spacer(1, 18)]
    metrics = [
        [Paragraph('TỶ LỆ TRÙNG CHỮ', overline), Paragraph('SỐ TỪ ĐƯỢC PHỦ', overline), Paragraph('NGUỒN KHỚP CHỮ', overline)],
        [Paragraph(f'<font size="19" color="#ad6047"><b>{f"{check.similarity:.2f}%" if check.word_count else "—"}</b></font>', body),
         Paragraph(f'<font size="15"><b>{check.covered_words:,} / {check.word_count:,}</b></font>', body),
         Paragraph(f'<font size="15"><b>{check.source_count}</b></font>', body)],
    ]
    mt = Table(metrics, colWidths=[170, 192, 142])
    mt.setStyle(TableStyle([('BACKGROUND', (0,0),(-1,-1), canvas_background),('BOX',(0,0),(-1,-1),0.5,colors.HexColor('#e1dcd4')),
                            ('VALIGN',(0,0),(-1,-1),'MIDDLE'),('LEFTPADDING',(0,0),(-1,-1),12),('TOPPADDING',(0,0),(-1,-1),10),('BOTTOMPADDING',(0,0),(-1,-1),8)]))
    story.append(mt)
    warning = warning_for(check.similarity, check.word_count, check.options)
    story.append(Spacer(1, 8))
    story.append(Paragraph(f'<b>Mức độ cảnh báo: {text(warning["label"])}</b> · cần xem lại từ {warning["thresholds"]["review"]}%, '
                           f'cao từ {warning["thresholds"]["high"]}%. {text(warning["note"])}', small))
    if review:
        summary=review['summary']
        fmt=lambda value:'—' if value is None else f'{value:.2f}%'
        story.append(Paragraph(f'Loại trừ và rà soát · phiên bản {review["version"]}',subhead))
        adjusted=Table([[Paragraph('<b>Tỷ lệ gốc</b>',cell),Paragraph('<b>Sau loại trừ</b>',cell),Paragraph('<b>Còn cần xử lý</b>',cell)],
                        [Paragraph(fmt(summary['original']['similarity']),body),Paragraph(fmt(summary['adjusted']['similarity']),body),
                         Paragraph(fmt(summary['remaining']['similarity']),body)]],colWidths=[168,168,168])
        adjusted.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),canvas_background),('VALIGN',(0,0),(-1,-1),'TOP'),
                                      ('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7)]))
        story.append(adjusted)
        story.append(Paragraph(f'Đã loại {summary["excluded_words"]} từ, gồm {summary["excluded_covered_words"]} từ trùng. '
                               f'Còn {summary["adjusted"]["words"]} từ trong mẫu số; đã rà soát {summary["reviewed_matches"]}/{summary["total_matches"]} đoạn. '
                               'Các chỉ số điều chỉnh không thay thế kết quả gốc. Chỉ bỏ phần trùng khỏi chỉ số còn cần xử lý khi mọi nguồn liên quan đều được xác nhận hợp lệ.',small))
        if summary.get('note'):story.append(Paragraph(text(summary['note']),small))
        for notice in review.get('notices',[]):story.append(Paragraph(text(notice),small))
        active=[item for item in review['exclusions'] if item['active']]
        for item in active[:10]:
            story.append(Paragraph('Loại trừ '+text(item['location']['label'])+': '+text(item['reason'][:250]),small))
        if len(active)>10:story.append(Paragraph(f'PDF tóm tắt 10/{len(active)} vùng loại trừ; toàn bộ vùng và lịch sử chỉnh sửa có trong ứng dụng.',small))
    if 'corpus_count' in check.options:
        scope = {'selected':'Các nguồn được chọn riêng', 'collection':'Các tài liệu trong kho đã chọn'}.get(check.options.get('source_selection'), 'Toàn bộ kho tại thời điểm kiểm tra')
        story.append(Spacer(1, 8))
        story.append(Paragraph(f'{scope} · {check.options["corpus_count"]} tài liệu nguồn.', small))
    story.append(Paragraph('Nguồn tài liệu trùng khớp', subhead))
    rows = [[Paragraph('<b>Tài liệu nguồn</b>', cell), Paragraph('<b>Số từ trùng</b>', cell), Paragraph('<b>Tỷ lệ</b>', cell)]]
    for s in sources:
        rows.append([Paragraph(text(s['name']), cell), Paragraph(str(s['covered_words']), cell), Paragraph(f"{s['similarity']:.2f}%", cell)])
    if len(rows) == 1:
        story.append(Paragraph('Không phát hiện đoạn trùng nào đạt ngưỡng.', body))
    else:
        tab = Table(rows, colWidths=[320, 100, 84], repeatRows=1, hAlign='LEFT')
        tab.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),canvas_background), ('LINEBELOW',(0,0),(-1,0),0.8,colors.HexColor('#dbd6ce')),
                                 ('LINEBELOW',(0,1),(-1,-1),0.35,colors.HexColor('#e5e0d9')),
                                 ('VALIGN',(0,0),(-1,-1),'TOP'), ('TOPPADDING',(0,0),(-1,-1),9),('BOTTOMPADDING',(0,0),(-1,-1),9)]))
        story.append(tab)
    story.append(Paragraph('Một số đoạn đối chiếu', subhead))
    if len(matches) > 20:
        story.append(Paragraph(f'Báo cáo tóm tắt trình bày 20 trong {len(matches)} đoạn. Toàn bộ các đoạn được lưu trong lịch sử trên ứng dụng.', small))
    if not matches:
        story.append(Paragraph('Không có trích đoạn để hiển thị.', body))
    for index, match in enumerate(sorted(matches, key=lambda m: -m.word_count)[:20], 1):
        excerpt = match.source_excerpt
        if getattr(match, 'source_start_char', None) is not None and getattr(match, 'source_end_char', None) is not None:
            relative_start = min(95, match.source_start_char)
            excerpt = excerpt[relative_start:relative_start + match.source_end_char - match.source_start_char]
        excerpt = (excerpt[:420] + '…') if len(excerpt) > 420 else excerpt
        snippet = text(excerpt).replace('\n','<br/>')
        story.append(KeepTogether([
            Paragraph(f'<b>{index:02d}. {text(match.source_name)}</b> · {match.word_count} từ', body),
            Paragraph('(' + text((getattr(match, 'reference', None) or {}).get('citation', match.source_name)) + ')', small),
            Paragraph(snippet, small), Spacer(1, 5)
        ]))
        reference = getattr(match, 'reference', None) or {}
        if reference.get('url'):
            story.append(Paragraph('Nguồn: ' + text(reference['url']) + ' · đã đọc ' + text(reference.get('retrieved_at') or ''), small))
    extraction = check.options.get('extraction', {})
    if review:
        from .review import STATUSES
        entries=[(match,review.get('entries',{}).get(match.id)) for match in matches]
        entries=[(match,entry) for match,entry in entries if entry and (entry['status']!='unreviewed' or entry['comment'])]
        if entries:
            story.append(Paragraph('Nhận xét rà soát đã lưu',subhead))
            for match,entry in entries[:50]:
                story.append(KeepTogether([Paragraph(text(match.source_name)+' · '+text(STATUSES[entry['status']]),body),
                                            Paragraph(text(entry['comment'][:500] or 'Không có nhận xét bổ sung.'),small)]))
            if len(entries)>50:story.append(Paragraph(f'Tóm tắt 50/{len(entries)} nhận xét trong PDF; xem toàn bộ trong ứng dụng.',small))
    if extraction.get('ocr_units'):
        story.append(Paragraph(f'OCR tiếng Việt/Anh: {extraction["ocr_units"]} trang / ảnh. Chữ OCR được tính trong kết quả văn bản; '
                               'lỗi nhận diện chữ hoặc khoảng trắng có thể ảnh hưởng tỷ lệ.', small))
    if visual and visual.get('target_count'):
        story.append(Paragraph('Đối chiếu hình ảnh (tính riêng với văn bản)', subhead))
        story.append(Paragraph(f'{visual["matched_count"]}/{visual["target_count"]} ảnh có nguồn gần giống; độ phủ ảnh {visual["coverage"]:.2f}%. '
                               'Dấu vân tay pHash kết hợp kiểm tra màu, cấu trúc và tỷ lệ khung ảnh; điểm gần giống không phải xác suất sao chép hay tương đồng ngữ nghĩa.', body))
        for item in visual['matches'][:20]:
            target = visual['target_assets'][item['target_index']]
            source = visual['source_assets'][item['source_asset']]
            story.append(Paragraph(f'{text(target["label"])} ↔ {text(item["source_name"])} · {text(source["label"])}: {item["score"]:.2f}%', small))
        if len(visual['matches']) > 20 or visual.get('truncated'):
            story.append(Paragraph('PDF tóm tắt tối đa 20 cặp ảnh. Xem lịch sử trên ứng dụng để đối chiếu ảnh trực quan.', small))
    internet = check.options.get('internet', {})
    if internet.get('enabled'):
        story.append(Paragraph('Phạm vi đối chiếu internet', subhead))
        story.append(Paragraph(f'Trạng thái: {text(internet.get("status", "unknown"))}. Đọc thành công {len(internet.get("sources", []))} nguồn công khai. '
                               'Kết quả chỉ áp dụng cho các URL đã đọc, không đại diện toàn bộ internet.', body))
        if internet.get('error'):
            story.append(Paragraph(text(internet['error']), small))
        for source in internet.get('sources', []):
            story.append(Paragraph(text(source.get('title') or source['url']) + ' · ' + text(source['url']) + ' · ' + text(source.get('retrieved_at') or ''), small))
    method_story = [
        Paragraph('Phương pháp và giới hạn', subhead),
        Paragraph(f'So khớp chính xác theo chuỗi từ Unicode (n-gram có mở rộng), không phân biệt chữ hoa/thường và dấu câu; vẫn phân biệt dấu tiếng Việt. '
                  f'Một đoạn cần ít nhất {check.options.get("min_words", 8)} từ liên tiếp để được ghi nhận.', body),
        Paragraph(f'Phiên bản phương pháp: {escape(check.options.get("method", "exact_word_ngram_union_v1"))}. '
                  f'Chuẩn hóa: {escape(check.options.get("normalization", "NFKC"))}.', small),
        Paragraph('Tỷ lệ = số vị trí từ duy nhất của tài liệu cần kiểm tra nằm trong ít nhất một đoạn khớp / tổng số từ của tài liệu đó × 100. '
                  'Phần trùng với nhiều tài liệu chỉ được tính một lần. Kết quả không khẳng định đạo văn, nguồn gốc tác giả hoặc tương đồng về ngữ nghĩa.', small),
        Paragraph('Số trang nguồn theo thứ tự trang trong tệp PDF, có thể khác số in trên sách. Word/TXT dùng số đoạn trích khi không có phân trang cố định.', small),
    ]
    if not check.word_count:
        method_story.append(Paragraph('Không có chữ được nhận diện trong tài liệu; tỷ lệ trùng văn bản không áp dụng. Xem kết quả ảnh riêng.', small))
    if unsupported_symbols:
        method_story.append(Paragraph('Ký tự nằm ngoài bộ ký tự của font PDF được ghi bằng mã [U+XXXX] để người đọc nhận diện.', small))
    story.append(KeepTogether(method_story))

    def footer(can, pdfdoc):
        can.saveState()
        can.setStrokeColor(colors.HexColor('#ddd8d0'))
        can.line(45, 42, 550, 42)
        can.setFillColor(grey)
        can.setFont(font, 8)
        can.drawString(45, 30, 'DẤU VẾT  •  Báo cáo lưu trữ nội bộ')
        can.drawRightString(550, 30, f'Trang {pdfdoc.page}')
        can.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    buf.seek(0)
    return buf
