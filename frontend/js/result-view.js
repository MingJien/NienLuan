import {esc, icon, num, percent, dateTime, header} from './ui.js';
import {renderDocumentText} from './result.js';
import {renderVisualResult} from './visual-result.js';
import {renderReviewPanel} from './review.js';

export function safeWebUrl(value) {
  try {const url=new URL(value);return ['http:','https:'].includes(url.protocol) && !url.username && !url.password ? url.href : '';}
  catch {return '';}
}

export function renderMatchReference(match) {
  if (!match) return '';
  const reference=match.reference || {};
  const citation=reference.citation || `${match.source_name}, ký tự ${num(match.source_start_char+1)}–${num(match.source_end_char)}`;
  const url=safeWebUrl(reference.url);
  return `<div class="reference-copy"><span class="reference-kicker">GHI CHÚ NGUỒN CHO ĐOẠN ĐANG CHỌN</span><strong>(${esc(citation)})</strong><span>Trong tài liệu kiểm tra: ${esc(reference.target?.label || `ký tự ${num(match.start_char+1)}–${num(match.end_char)}`)} · ${num(match.word_count)} từ khớp</span>${url ? `<a class="text-link reference-url" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)} ↗</a>` : ''}</div><button type="button" class="btn btn-secondary btn-small" data-action="copy-citation">${icon('file')} Sao chép ghi chú</button>`;
}

function renderInternet(data) {
  const report=data.internet || {};
  if (!report.enabled) return '';
  const complete=report.status==='completed';
  const label=complete ? 'Đã đọc nguồn công khai' : report.status==='partial' ? 'Một số nguồn chưa đọc được' : report.status==='no_results' ? 'Không tìm thấy nguồn đọc được' : 'Đối chiếu internet chưa hoàn tất';
  return `<details class="panel internet-result ${complete ? '' : 'internet-incomplete'}"><summary><strong>Nguồn internet · ${esc(label)}</strong><span>${num(report.sources?.length)} nguồn · ${esc(report.provider || 'Brave Search')}</span></summary><div class="internet-result-body"><p>Kết quả giới hạn trong các URL đã tải và đọc thành công, không đại diện toàn bộ internet. Trang HTML đối chiếu phần chữ; PDF/DOCX còn được trích xuất ảnh và OCR.</p>${report.error ? `<p class="job-error">${esc(report.error)}</p>` : ''}<ol>${(report.sources || []).map(source=>`<li><a href="${esc(safeWebUrl(source.url))}" target="_blank" rel="noopener noreferrer">${esc(source.title)} ↗</a><small>${esc(source.url)} · Đã đọc ${dateTime(source.retrieved_at)}</small></li>`).join('')}</ol>${report.errors?.length ? `<p class="job-error">${report.errors.length} nguồn bị chặn hoặc không đọc được.</p><ul>${report.errors.map(item=>`<li>${esc(item.url)}: ${esc(item.error)}</li>`).join('')}</ul>` : ''}<details><summary>Các cụm từ đã dùng để tìm nguồn</summary><ul>${(report.queries || []).map(query=>`<li>${esc(query)}</li>`).join('')}</ul></details></div></details>`;
}

export function renderResultPage(data) {
  const warning=data.warning || {level:'unknown',label:'Chưa có cảnh báo',thresholds:{review:15,high:30}};
  const images=data.visual?.target_count || 0;
  const emptyResult = data.options.corpus_count === 0
    ? 'Phạm vi kiểm tra không có tài liệu nguồn.'
    : 'Chưa có đoạn trùng đạt ngưỡng đã chọn.';
  return `<div class="result-workspace">
    ${header('TRUY VẾT / KẾT QUẢ','Kết quả đối chiếu.',`<strong>${esc(data.filename)}</strong> · ${dateTime(data.created_at)}`,`<button class="btn btn-secondary" data-action="download-report" data-id="${esc(data.id)}">${icon('download')} Xuất báo cáo PDF</button><a href="#/check" class="btn btn-primary">Kiểm tra mới</a>`)}
    <section class="result-summary-grid"><div class="panel summary-metric result-score"><span class="summary-label">TƯƠNG ĐỒNG VĂN BẢN</span><strong>${data.word_count ? percent(data.similarity) : '—'}</strong><p>${num(data.covered_words)} / ${num(data.word_count)} từ được phủ duy nhất</p><small>So khớp chuỗi từ · không cộng trùng nhiều nguồn</small></div>
      <div class="panel summary-metric"><span class="summary-label">ẢNH CÓ NGUỒN GẦN GIỐNG</span><strong>${images ? percent(data.visual.coverage) : '—'}</strong><p>${num(data.visual?.matched_count)} / ${num(images)} ảnh có nguồn khớp</p><small>Tính riêng với văn bản · xem từng cặp ảnh bên dưới</small></div>
      <div class="panel summary-metric warning-summary level-${esc(warning.level)}"><span class="summary-label">MỨC ĐỘ CẢNH BÁO</span><strong>${esc(warning.label)}</strong><p>Cần xem lại từ ${num(warning.thresholds.review)}% · cao từ ${num(warning.thresholds.high)}%</p><small>${esc(warning.note || 'Ngưỡng tham khảo, không kết luận đạo văn.')}${warning.image_review ? ' Có ảnh cần đối chiếu.' : ''}</small></div></section>
    <p class="result-method">Ngưỡng đoạn khớp ${num(data.options.min_words)} từ · Unicode ${esc(data.options.normalization || 'NFKC (phiên bản cũ)')} · ${num(data.options.corpus_count)} nguồn đã đọc
      · ${data.options.source_selection==='selected' ? 'Nguồn được chọn riêng' : data.options.source_selection==='collection' ? 'Kho đã chọn' : 'Toàn bộ kho tại thời điểm kiểm tra'}${data.internet?.enabled ? ' + nguồn internet' : ''} · ${num(data.options.elapsed_ms)} ms</p>
    ${data.options.selected_sources?.length ? `<details class="scope-details panel"><summary>Phạm vi nguồn nội bộ · ${num(data.options.selected_sources.length)} tài liệu</summary><ul>${data.options.selected_sources.map(source=>`<li><span>${esc(source.title || source.filename)}</span><small>${num(source.word_count)} từ</small></li>`).join('')}</ul></details>` : ''}
    ${renderInternet(data)}
    <section id="review-workspace" class="panel review-workspace">${renderReviewPanel(data.review)}</section>
    <section class="panel result-toolbar"><div class="panel-head"><div><h2>Đối chiếu đoạn văn bản</h2><p>Chọn đoạn hoặc bấm vùng đỏ. Ghi chú trong ngoặc dẫn tới đúng vị trí nguồn.</p></div><span class="result-count-note">${num(data.match_count)} đoạn · ${num(data.source_count)} nguồn khớp chữ</span></div>
      ${data.sources.length ? `<div class="result-source-list compact-source-list">${data.sources.map((source,index)=>`<button class="result-source" data-action="select-source" data-source-key="${esc(source.source_key)}"><span class="source-id">${index+1}</span><div><strong title="${esc(source.name)}">${esc(source.name)}</strong><small>${num(source.match_count)} đoạn · ${num(source.covered_words)} từ</small></div><span>${percent(source.similarity)}</span></button>`).join('')}</div>` : `<p class="panel-body">${emptyResult}</p>`}
      <div id="match-navigation" class="comparison-navigation"></div>
      <div class="reader-controls"><label>Hiển thị<select id="reader-format"><option value="formatted">Dễ đọc · chia trang và đoạn</option><option value="raw">Giữ dòng gốc</option></select></label><label class="reader-context-control"><input type="checkbox" id="reader-context" ${data.matches.length ? '' : 'disabled'}> Chỉ đoạn đang chọn và ngữ cảnh</label><span>Trang theo thứ tự tệp PDF; Word/TXT dùng đoạn trích.</span></div>
    </section>
    <section id="match-reference" class="panel match-reference" ${data.matches.length ? '' : 'hidden'}></section>
    <section id="match-review-panel" class="panel match-review-panel" ${data.matches.length ? '' : 'hidden'}></section>
    <div class="comparison-panes"><section class="panel comparison-panel"><div class="panel-head"><div><h2>Tài liệu kiểm tra</h2><strong class="comparison-filename" title="${esc(data.filename)}">${esc(data.filename)}</strong><p id="target-view-position">Bấm đoạn đỏ hoặc ghi chú trong ngoặc để đối chiếu</p></div></div><div class="document-paper comparison-scroll reader" id="marked-document">${renderDocumentText(data.content,data.matches,data.layout)}</div></section>
      <section class="panel comparison-panel"><div class="panel-head"><div><h2>Tài liệu nguồn</h2><strong class="comparison-filename" id="source-view-name">Chọn một đoạn khớp</strong><p id="source-view-status">Văn bản nguồn tương ứng sẽ hiển thị tại đây</p></div></div><div class="document-paper comparison-scroll reader" id="match-detail">Chưa có đoạn đối chiếu được chọn.</div></section></div>
    ${renderVisualResult(data)}
  </div>`;
}
