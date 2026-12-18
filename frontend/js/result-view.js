import {esc, icon, num, percent, dateTime, header} from './ui.js';
import {renderDocumentText} from './result.js';
import {renderVisualResult} from './visual-result.js';
import {renderReviewPanel,renderReviewSettings,renderRecheckStatus} from './review.js';
import {documentOrigin} from './publication.js';

export function safeWebUrl(value) {
  try {const url=new URL(value);return ['http:','https:'].includes(url.protocol) && !url.username && !url.password ? url.href : '';}
  catch {return '';}
}

export function renderMatchReference(match,open=false) {
  if (!match) return '';
  const reference=match.reference || {};
  const citation=reference.citation || `${match.source_name}, ký tự ${num(match.source_start_char+1)}–${num(match.source_end_char)}`;
  const url=safeWebUrl(reference.url);
  return `<details class="reference-details" ${open?'open':''}><summary><span>${icon('file')} Thông tin nguồn & trích dẫn</span></summary><div class="reference-detail-body"><div class="reference-copy"><span class="reference-kicker">GHI CHÚ NGUỒN CHO ĐOẠN ĐANG CHỌN</span><strong>(${esc(citation)})</strong><span>Trong tài liệu kiểm tra: ${esc(reference.target?.label || `ký tự ${num(match.start_char+1)}–${num(match.end_char)}`)} · ${num(match.word_count)} từ khớp</span>${documentOrigin(reference)}${url ? `<a class="text-link reference-url" href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)} ↗</a>` : ''}</div><button type="button" class="btn btn-secondary btn-small" data-action="copy-citation">${icon('file')} Sao chép ghi chú</button></div></details>`;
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
  const emptyResult=data.options.corpus_count===0?'Phạm vi kiểm tra không có tài liệu nguồn.':'Chưa có đoạn trùng đạt ngưỡng đã chọn.';
  return `<div class="result-workspace result-redesigned">
    ${header('KẾT QUẢ KIỂM TRA','Kết quả đối chiếu.',`<strong>${esc(data.filename)}</strong> · ${dateTime(data.created_at)}`,`<button type="button" class="btn btn-secondary" data-action="download-report" data-id="${esc(data.id)}">${icon('download')} Báo cáo PDF</button><button type="button" class="btn btn-primary" data-action="review-recheck" ${data.review?.summary.compatible?'':'disabled'}>${icon('reset')} Kiểm tra lại</button><button type="button" data-action="new-check" class="btn btn-quiet">Kiểm tra mới</button>`)}
    <section id="recheck-status">${renderRecheckStatus(data.review)}</section>
    <section id="review-workspace" class="result-summary-grid" aria-label="Tổng quan kết quả">${renderReviewPanel(data.review)}</section>
    <div class="result-quick-facts"><span class="warning-summary level-${esc(warning.level)}">Cảnh báo: <strong>${esc(warning.label)}</strong><small>từ ${num(warning.thresholds.review)}% · cao từ ${num(warning.thresholds.high)}%</small></span><span>Ban đầu: ${num(data.source_count)} nguồn · ${num(data.match_count)} đoạn trùng</span>${images?`<span>${num(data.visual.matched_count)}/${num(images)} ảnh có nguồn gần giống</span>`:''}<span class="result-human-note">Kết quả cần được xem xét theo ngữ cảnh.</span></div>
    <section class="result-reading-workspace" aria-label="Đọc và đối chiếu tài liệu">
      <aside class="panel result-source-sidebar"><div class="result-source-heading"><h2>Nguồn đối chiếu</h2><small>${num(data.sources.length)} nguồn trùng văn bản</small></div>${data.sources.length?`<div class="result-source-list compact-source-list">${data.sources.map((source,index)=>`<button type="button" class="result-source" data-action="select-source" data-source-key="${esc(source.source_key)}" aria-pressed="false"><span class="source-id">${index+1}</span><div><strong title="${esc(source.name)}">${esc(source.name)}</strong><small>${num(source.match_count)} đoạn · ${num(source.covered_words)} từ</small><span class="source-similarity">${percent(source.similarity)}</span></div></button>`).join('')}</div>`:`<p class="source-sidebar-empty">${emptyResult}</p>`}<p class="source-sidebar-help">Số liệu nguồn là kết quả ban đầu. Chọn nguồn để xem các đoạn tương ứng.</p></aside>
      <div class="result-reading-main">
        <section class="panel result-toolbar"><div class="reading-toolbar-heading"><h2>Đối chiếu văn bản</h2><span>Chọn đoạn để đọc hai bên</span></div><div id="match-navigation" class="comparison-navigation"></div><div class="reader-controls"><label>Hiển thị<select id="reader-format"><option value="formatted">Chia trang & đoạn</option><option value="raw">Giữ dòng gốc</option></select></label><label class="reader-context-control"><input type="checkbox" id="reader-context" ${data.matches.length?'':'disabled'}> Chỉ đoạn đang chọn</label></div></section>
        <div class="comparison-panes"><section class="panel comparison-panel"><div class="panel-head"><div><h2>Tài liệu kiểm tra</h2><strong class="comparison-filename" title="${esc(data.filename)}">${esc(data.filename)}</strong><p id="target-view-position">Bấm vùng đỏ để đối chiếu</p></div></div><div class="document-paper comparison-scroll reader" id="marked-document">${renderDocumentText(data.content,data.matches,data.layout)}</div><div class="reading-pane-footer"><span>Bôi chọn chữ để Thêm hoặc Loại bỏ khỏi vùng quét</span></div></section><section class="panel comparison-panel"><div class="panel-head"><div><h2>Tài liệu nguồn</h2><strong class="comparison-filename" id="source-view-name">Chọn một đoạn khớp</strong><p id="source-view-status">Nội dung nguồn tương ứng sẽ hiện tại đây</p></div></div><div class="document-paper comparison-scroll reader" id="match-detail">Chọn một đoạn trùng để xem nội dung nguồn tương ứng.</div><div class="reading-pane-footer"><span>Đọc nguồn để xác định ngữ cảnh trùng lặp</span></div></section></div>
        <div class="result-detail-grid"><section id="match-reference" class="panel match-reference" ${data.matches.length?'':'hidden'}></section><section id="match-review-panel" class="panel match-review-panel" ${data.matches.length?'':'hidden'}></section></div>
      </div>
    </section>
    <div id="selection-toolbar" class="selection-toolbar" role="toolbar" aria-label="Thao tác vùng đã chọn" hidden><button type="button" data-action="review-restore-selection">Thêm</button><button type="button" data-action="review-exclude-selection">Loại bỏ</button></div>
    <section id="review-settings-panel" class="panel result-review-settings">${renderReviewSettings(data.review)}</section>
    ${renderVisualResult(data)}
    ${renderInternet(data)}
    <details class="panel result-run-details"><summary>Thông tin lượt kiểm tra & phạm vi nguồn</summary><p class="result-method">Đoạn khớp tối thiểu ${num(data.options.min_words)} từ · ${num(data.options.corpus_count)} nguồn đã đọc · ${data.options.source_selection==='selected'?'Nguồn được chọn riêng':data.options.source_selection==='collection'?'Kho đã chọn':'Toàn bộ kho tại thời điểm kiểm tra'}${data.internet?.enabled?' + nguồn internet':''} · ${num(data.options.elapsed_ms)} ms · Unicode ${esc(data.options.normalization || 'NFKC (phiên bản cũ)')}</p>${data.options.selected_sources?.length?`<div class="scope-details"><ul>${data.options.selected_sources.map(source=>`<li><span>${esc(source.title || source.filename)}</span><small>${num(source.word_count)} từ</small></li>`).join('')}</ul></div>`:''}</details>
  </div>`;
}
