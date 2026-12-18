import {API_ROOT, api, uploadForm} from './api.js';
import {requireAccount,renderAccount,renderUsers,accountAction} from './account.js';
import {renderDocumentText, renderMatchDetail, renderSourceText} from './result.js';
import {renderResultPage, renderMatchReference} from './result-view.js';
import {createChecker} from './checker.js';
import {createCatalog} from './catalog.js';
import {createEvaluation} from './evaluation.js';
import {createReview,renderReviewPanel,renderMatchReview,REVIEW_LABELS} from './review.js';
import {icon,esc,num,percent,formatBytes,dateTime,shortDate,fileIcon,header,empty,skeleton,scorePill,scoreClass,progress,showToast,modal,closeModal,modalHeading} from './ui.js';

const app = document.querySelector('#app');
const state = {
  route: '/', checkFile: null, uploadFiles: [], check: null, selectedMatchId: null,
  collectionId: '', documentSearch: '', documentPage: 1, historySearch: '', historyPage: 1,
  minWords: Math.max(4, Math.min(24, Number(localStorage.getItem('dv-min-words')) || 8)),
};
let requestVersion = 0;
let searchTimer;
let sourceLoadVersion = 0;
const sourceCache = new Map();
const checker = createChecker({state, render: setContent, navigate: go});
const catalog = createCatalog({state, render: setContent, refresh: go});
const reviewer = createReview({state,onUpdated:updateReview});
const evaluator = createEvaluation({state,render:setContent});

function go(path) { const target = '#' + path; if (window.location.hash === target) route(); else window.location.hash = target; }
function activeNavigation(path) {
  const section = path.startsWith('/admin/') ? 'users' : path === '/account' ? 'account' : path.startsWith('/result/') ? 'history' : path.startsWith('/check') ? 'check' : path.startsWith('/library') ? 'library' : path.startsWith('/history') ? 'history' : path.startsWith('/evaluation') ? 'evaluation' : path.startsWith('/method') ? 'method' : 'home';
  document.querySelectorAll('[data-nav]').forEach(el => el.classList.toggle('active', el.dataset.nav === section));
  const labels = {account:'Tài khoản & mật khẩu',users:'Quản lý tài khoản',home:'Tổng quan',check:'Kiểm tra tài liệu',library:'Kho tài liệu',history:'Lịch sử kiểm tra',method:'Phương pháp & cài đặt',evaluation:'Đánh giá chất lượng'};
  const pageLabel = path.startsWith('/result/') ? 'Kết quả đối chiếu' : labels[section];
  document.querySelector('#breadcrumb-current').textContent = pageLabel;
  document.title = `${pageLabel} · Dấu Vết`;
  document.querySelector('#shell').classList.remove('menu-open');
}
async function health() {
  try {
    const status = await api('/health');
    document.querySelector('#status-led').className = 'status-led connected';
    document.querySelector('#status-label').textContent = `Máy chủ sẵn sàng · ${status.database.toUpperCase()}`;
  } catch {
    document.querySelector('#status-led').className = 'status-led offline';
    document.querySelector('#status-label').textContent = 'Backend chưa hoạt động';
  }
}
async function route() {
  const path = decodeURIComponent((window.location.hash || '#/').slice(1)) || '/';
  const version = ++requestVersion;
  const focused = document.activeElement;
  const searchFocus = ['document-search', 'history-search'].includes(focused?.id)
    ? {id: focused.id, start: focused.selectionStart, end: focused.selectionEnd} : null;
  state.route = path;
  activeNavigation(path);
  app.innerHTML = skeleton();
  window.scrollTo({top:0,behavior:'instant'});
  try {
    if (!await requireAccount() || version !== requestVersion) return;
    if (path === '/') await showOverview(version);
    else if (path === '/check') await showChecker(version);
    else if (path === '/library') await showLibrary(version);
    else if (path === '/history') await showHistory(version);
    else if (path === '/evaluation') await evaluator.show(version);
    else if (path === '/account') setContent(version, renderAccount());
    else if (path === '/admin/users') setContent(version, await renderUsers());
    else if (path === '/method') await showMethod(version);
    else if (path.startsWith('/result/')) await showResult(path.slice('/result/'.length), version);
    else app.innerHTML = `<div class="panel">${empty('help', 'Trang không tồn tại', 'Đường dẫn bạn vừa mở không có trong ứng dụng.', '<a class="btn btn-primary" href="#/">Về tổng quan</a>')}</div>`;
  } catch (error) {
    if (version !== requestVersion) return;
    app.innerHTML = `<div class="panel">${empty('info','Không tải được dữ liệu',esc(error.message),'<button class="btn btn-primary" data-action="reload">Thử kết nối lại</button>')}</div>`;
  }
  if (version === requestVersion) {
    const input = searchFocus && document.getElementById(searchFocus.id);
    if (input) {input.focus();input.setSelectionRange(searchFocus.start, searchFocus.end);}
    health();
  }
}
function setContent(version, html) {if(version === requestVersion) app.innerHTML = html;}
const newCheckButton = `<a href="#/check" class="btn btn-primary">${icon('file-check')} Kiểm tra tài liệu ${icon('arrow')}</a>`;
function recentCheckItem(c) {
  return `<button class="activity-item" data-action="open-result" data-id="${esc(c.id)}"><span class="activity-icon">${icon('file-check')}</span><span class="activity-info"><strong>${esc(c.filename)}</strong><small>${dateTime(c.created_at)} · ${num(c.word_count)} từ</small></span><span class="activity-score">${percent(c.similarity)}</span>${icon('chevron')}</button>`;
}
async function showOverview(version) {
  const data = await api('/overview');
  const cards = [
    ['TÀI LIỆU TRONG KHO', num(data.documents),'Tài liệu nguồn đã lưu','layers'],
    ['LƯỢT ĐÃ KIỂM TRA',num(data.checks),'Tất cả lượt đối chiếu','file-check'],
    ['DỮ LIỆU PHÂN TÍCH',num(data.total_words),'Từ trong kho nội bộ','file'],
    ['TỶ LỆ TRÙNG TRUNG BÌNH',percent(data.average_similarity),'Trung bình các lần kiểm tra','sliders'],
  ];
  const html = `${header('TRUNG TÂM ĐIỀU KHIỂN','Chào mừng trở lại.','Một không gian đủ yên tĩnh để bạn tập trung vào điều quan trọng: tính nguyên bản của tài liệu.', `<a href="#/library" class="btn btn-secondary">${icon('layers')} Quản lý kho</a>`)}
    <section class="hero-card"><div class="hero-copy"><div class="overline">KHÔNG GIAN ĐỐI CHIẾU TÀI LIỆU</div><h2 class="hero-title">Mỗi câu chữ<br>đều có <em>dấu vết.</em></h2><p>Phân tích sự trùng khớp, tìm về đoạn nguồn và nhìn thấy bức tranh rõ ràng — trong một quy trình.</p><div class="hero-actions"><a href="#/check" class="btn">Bắt đầu kiểm tra ${icon('arrow')}</a><a href="#/method" class="hero-action-link">Tìm hiểu cách hoạt động ↗</a></div></div><div class="hero-art" aria-hidden="true"><div class="paper-illustration secondary"></div><div class="paper-illustration"></div><span class="paper-badge">MATCH / 01</span></div></section>
    <section class="metric-grid" aria-label="Thống kê">${cards.map(([label,value,foot,ico]) => `<div class="metric-card"><div class="metric-label"><span>${esc(label)}</span>${icon(ico)}</div><div class="metric-value">${value}</div><div class="metric-bottom">${esc(foot)}</div></div>`).join('')}</section>
    <section class="split-board"><div class="panel"><div class="panel-head"><div><h2>Hoạt động gần đây</h2><p>Những lần kiểm tra mới nhất của bạn</p></div><a class="text-link" href="#/history">Xem tất cả ${icon('arrow')}</a></div>${data.recent_checks.length ? `<div class="activity-list">${data.recent_checks.map(recentCheckItem).join('')}</div>` : empty('clock','Chưa có lượt kiểm tra nào','Tải lên một tài liệu để bắt đầu theo dõi lịch sử đối chiếu.',newCheckButton)}</div>
    <div class="panel"><div class="panel-head"><div><h2>Kho tài liệu</h2><p>Những nguồn vừa được thêm vào hệ thống</p></div><a class="text-link" href="#/library">Mở kho ${icon('arrow')}</a></div><div class="panel-body">${data.recent_documents.length ? `<div class="source-list-compact">${data.recent_documents.map(d => `<div class="source-compact"><strong>${esc(d.filename)}</strong><span>${num(d.word_count)} từ</span>${progress(Math.min(100, data.total_words ? (d.word_count/data.total_words)*100 : 0))}</div>`).join('')}</div>` : `<div class="empty-state" style="padding:20px 0"><h3>Kho vẫn còn trống</h3><p>Thêm tài liệu nội bộ để xây dựng nguồn đối chiếu.</p><a href="#/library" class="btn btn-secondary btn-small">Thêm tài liệu</a></div>`}<div class="insight-note">${icon('info')}<span>Mọi quá trình so khớp diễn ra ở backend cục bộ. Chỉ gửi cụm từ ngắn tới Brave Search khi bạn bật tìm nguồn internet; tệp gốc không được tải lên dịch vụ tìm kiếm.</span></div></div></div></section>`;
  setContent(version, html);
}

async function showChecker(version) {await checker.show(version);}

function pagination(data, type) {
  const totalPages = Math.max(1, Math.ceil(data.total/data.limit));
  return `<div class="pager"><span>Hiển thị ${data.items.length ? (data.page-1)*data.limit + 1 : 0}–${Math.min(data.total, data.page*data.limit)} / ${num(data.total)} bản ghi</span><div class="pager-controls"><button data-action="page-${type}" data-page="${data.page-1}" ${data.page===1?'disabled':''}>Trước</button><span>${data.page} / ${totalPages}</span><button data-action="page-${type}" data-page="${data.page+1}" ${data.page>=totalPages?'disabled':''}>Sau</button></div></div>`;
}
async function showLibrary(version) {await catalog.show(version);}
function historyTable(items) {
  if (!items.length) return empty('clock','Chưa có dữ liệu kiểm tra','Sau khi chạy đối chiếu, lịch sử và kết quả sẽ được lưu tại đây.', newCheckButton);
  return `<div class="table-wrap" tabindex="0" role="region" aria-label="Bảng lịch sử kiểm tra"><table class="data-table"><thead><tr><th scope="col">TÀI LIỆU KIỂM TRA</th><th scope="col">TRÙNG CHỮ</th><th scope="col">CẢNH BÁO</th><th scope="col">ẢNH CÓ NGUỒN KHỚP</th><th scope="col">SỐ NGUỒN CHỮ</th><th scope="col">NGÀY KIỂM TRA</th><th scope="col" style="text-align:right">THAO TÁC</th></tr></thead><tbody>${items.map(c=>`<tr><td><span class="name-cell">${fileIcon((c.filename.split('.').pop() || 'TXT').toUpperCase())}<strong>${esc(c.filename)}</strong></span></td><td class="cell-nowrap">${c.word_count ? scorePill(c.similarity) : '—'}</td><td class="cell-nowrap"><span class="warning-badge level-${esc(c.warning?.level || 'unknown')}">${esc(c.warning?.label || '—')}</span></td><td class="cell-nowrap">${c.options.visual_summary?.target_count ? num(c.options.visual_summary.matched_count) + ' / ' + num(c.options.visual_summary.target_count) + ' ảnh' : '—'}</td><td class="cell-nowrap">${num(c.source_count)} nguồn</td><td class="cell-nowrap">${dateTime(c.created_at)}</td><td><div class="row-actions"><button class="table-tool" data-action="open-result" data-id="${esc(c.id)}" aria-label="Xem kết quả" title="Xem kết quả">${icon('eye')}</button><button class="table-tool danger" data-action="delete-check" data-id="${esc(c.id)}" data-name="${esc(c.filename)}" aria-label="Xóa lịch sử" title="Xóa lịch sử">${icon('trash')}</button></div></td></tr>`).join('')}</tbody></table></div>`;
}
async function showHistory(version) {
  const data = await api(`/checks?page=${state.historyPage}&limit=20&q=${encodeURIComponent(state.historySearch)}`);
  setContent(version, `${header('NHẬT KÝ / 03','Lịch sử kiểm tra.','Mọi kết quả được ghi lại để bạn có thể đối chiếu lần nữa mà không cần tải tệp lại.',newCheckButton)}
    <div class="toolbar"><label class="search-field">${icon('search')}<input id="history-search" placeholder="Tìm tài liệu từng kiểm tra..." value="${esc(state.historySearch)}" autocomplete="off"></label><span class="toolbar-meta">${num(data.total)} lượt kiểm tra đã lưu</span></div><div class="panel">${historyTable(data.items)}${pagination(data,'history')}</div>`);
}

async function showResult(id, version) {
  const data = await api('/checks/' + encodeURIComponent(id));
  if (version !== requestVersion) return;
  state.check = data;
  state.selectedMatchId = data.matches[0]?.id || null;
  state.selectedSourceKey = null;state.reviewFilter = 'all';
  sourceCache.clear();
  sourceLoadVersion++;
  state.readerFormatted = true;state.readerContext = false;
  setContent(version, renderResultPage(data));
  selectMatch(state.selectedMatchId);
}
function visibleMatches(matches) {
  return matches.filter(match=>(!state.selectedSourceKey || match.source_key===state.selectedSourceKey)
    && (!state.reviewFilter || state.reviewFilter==='all' || (match.review?.status || 'unreviewed')===state.reviewFilter));
}
function updateReview(next) {
  if (!state.check) return;
  const rulesOpen=document.querySelector('#review-rules')?.open;
  const {entries,...review}=next;
  state.check.review=review;
  state.check.matches=state.check.matches.map(match=>({...match,review:entries?.[match.id] || {status:'unreviewed',comment:''}}));
  document.querySelector('#review-workspace').innerHTML=renderReviewPanel(review);
  if(document.querySelector('#review-rules'))document.querySelector('#review-rules').open=!!rulesOpen;
  const visible=visibleMatches(state.check.matches);
  const selected=visible.find(match=>match.id===state.selectedMatchId) || visible[0];
  if(selected)selectMatch(selected.id,false);
  else {
    state.selectedMatchId=null;sourceLoadVersion++;
    document.querySelector('#match-navigation').innerHTML=matchNavigation(state.check.matches,null);
    document.querySelector('#match-reference').hidden=true;document.querySelector('#match-review-panel').hidden=true;
    document.querySelector('#marked-document').innerHTML=renderDocumentText(state.check.content,state.check.matches,state.check.layout,{formatted:state.readerFormatted,exclusions:review.exclusions});
    document.querySelector('#match-detail').textContent='Không có đoạn phù hợp bộ lọc. Chọn trạng thái khác để tiếp tục rà soát.';
  }
}
function matchNavigation(matches, id) {
  const visible = visibleMatches(matches);
  const index = visible.findIndex(match => match.id === id);
  return '<div class="match-navigation"><label for="match-picker">Chọn đoạn đối chiếu (' + num(visible.length) + ')</label>'
    + '<label class="review-filter-label">Trạng thái rà soát<select id="review-filter"><option value="all">Tất cả trạng thái</option>' + Object.entries(REVIEW_LABELS).map(([key,label])=>'<option value="'+key+'"'+(state.reviewFilter===key?' selected':'')+'>'+label+'</option>').join('') + '</select></label>'
    + '<select id="match-picker"'+(!visible.length?' disabled':'')+'>' + visible.map((match, i) =>
      '<option value="' + esc(match.id) + '"' + (match.id === id ? ' selected' : '') + '>'
      + (i + 1) + '. ' + esc(REVIEW_LABELS[match.review?.status || 'unreviewed']) + ' · ' + esc(match.source_name) + ' · ' + num(match.word_count) + ' từ · nguồn '
      + esc(match.reference?.source?.label || (num(match.source_start_char + 1) + '–' + num(match.source_end_char))) + '</option>').join('') + '</select>'
    + '<div class="match-controls"><button class="btn btn-secondary btn-small" data-action="previous-match"' + (index <= 0 ? ' disabled' : '') + '>Đoạn trước</button>'
    + '<button class="btn btn-secondary btn-small" data-action="next-match"' + (index >= visible.length - 1 ? ' disabled' : '') + '>Đoạn tiếp</button></div>'
    + (state.selectedSourceKey ? '<button class="text-link" data-action="all-matches">Xem tất cả đoạn và nguồn</button>' : '') + '</div>';
}
function centerPassage(container, marker) {
  if (!container || !marker) return;
  const position = container.scrollTop + marker.getBoundingClientRect().top - container.getBoundingClientRect().top;
  container.scrollTo({top: Math.max(0, position - container.clientHeight / 3), behavior: 'auto'});
}
async function selectMatch(id, shouldScroll = true) {
  const data = state.check;
  const match = data?.matches.find(item => item.id === id);
  if (!match) return;
  const version = ++sourceLoadVersion;
  if (state.selectedSourceKey && state.selectedSourceKey !== match.source_key) state.selectedSourceKey = null;
  if (state.reviewFilter && state.reviewFilter!=='all' && (match.review?.status || 'unreviewed')!==state.reviewFilter) state.reviewFilter='all';
  state.selectedMatchId = id;
  const navigation = document.querySelector('#match-navigation');
  if (navigation) navigation.innerHTML = matchNavigation(data.matches, id);
  const paper = document.querySelector('#marked-document');
  document.querySelector('.comparison-panes')?.classList.toggle('is-context', !!state.readerContext);
  if (paper) paper.innerHTML = renderDocumentText(data.content, data.matches, data.layout, {formatted:state.readerFormatted,context:state.readerContext,preferredSourceKey:match.source_key,selectedMatchId:id,exclusions:data.review?.exclusions});
  const reference = document.querySelector('#match-reference');
  if (reference) {reference.hidden=false;reference.innerHTML = renderMatchReference(match);}
  const reviewPanel=document.querySelector('#match-review-panel');
  if(reviewPanel){reviewPanel.hidden=!data.review;reviewPanel.innerHTML=renderMatchReview(match,!!document.querySelector('.selected-review-form')?.open);}
  const targetPosition = document.querySelector('#target-view-position');
  if (targetPosition) targetPosition.textContent = 'Vị trí đoạn đang chọn · ' + (match.reference?.target?.label || 'văn bản trích xuất');
  document.querySelectorAll('#marked-document mark').forEach(element => element.classList.toggle('focused', element.dataset.match === id));
  document.querySelectorAll('.result-source').forEach(element => element.classList.toggle('active', element.dataset.sourceKey === match.source_key));
  if (shouldScroll) centerPassage(paper, paper?.querySelector('mark.focused'));
  const detail = document.querySelector('#match-detail');
  const title = document.querySelector('#source-view-name');
  const status = document.querySelector('#source-view-status');
  if (!detail || !title || !status) return;
  title.textContent = match.source_name;
  title.title = match.source_name;
  status.textContent = 'Đang tải văn bản nguồn...';
  detail.innerHTML = renderMatchDetail(match);
  const key = data.id + '/' + match.source_key;
  try {
    let source = sourceCache.get(key);
    if (!source) {
      source = await api('/checks/' + encodeURIComponent(data.id) + '/matches/' + encodeURIComponent(id) + '/source');
      if (source.mode !== 'excerpt') {
        sourceCache.set(key, source);
        while (sourceCache.size > 8) sourceCache.delete(sourceCache.keys().next().value);
      }
    }
    if (version !== sourceLoadVersion || state.route !== '/result/' + data.id) return;
    detail.innerHTML = renderSourceText(match, source, {formatted:state.readerFormatted,context:state.readerContext});
    const labels = {snapshot: 'Bản văn bản được lưu khi kiểm tra', library: 'Văn bản nguồn hiện có trong kho', excerpt: 'Lịch sử cũ · trích đoạn nguồn đã lưu', internet: 'Nguồn internet · bản nội dung đã đọc'};
    status.textContent = (match.reference?.source?.label ? match.reference.source.label + ' · ' : '') + labels[source.mode];
    centerPassage(detail, detail.querySelector('.source-highlight'));
  } catch (error) {
    sourceCache.delete(key);
    if (version !== sourceLoadVersion) return;
    status.textContent = 'Đang hiển thị trích đoạn đã lưu. Chọn lại đoạn để thử tải nguồn.';
  }
}

async function showMethod(version) {
  const status = await api('/health');
  setContent(version, `${header('GHI CHÚ KỸ THUẬT / 04','Phương pháp & cài đặt.','Mỗi con số đều có cách tính rõ ràng. Bạn có thể điều chỉnh độ nhạy trước mỗi lượt kiểm tra.')}
  <div class="method-grid"><section class="panel method-card"><div class="overline">01 / CÁCH TÍNH TỶ LỆ</div><h2>Không đếm lặp nội dung trùng.</h2><p>Tỷ lệ chỉ tính những vị trí từ duy nhất trong tài liệu đang kiểm tra mà xuất hiện trong ít nhất một đoạn khớp. Dù một đoạn trùng 2 hay 20 nguồn, chỉ tính đúng một lần.</p><div class="formula"><span>TỶ LỆ = </span>(SỐ TỪ TRÙNG DUY NHẤT / TỔNG SỐ TỪ) × 100</div><p>Ví dụ: tài liệu 1.000 từ, nguồn A phủ 300 từ, nguồn B phủ 200 từ, 100 từ giao nhau ⇒ (300 + 200 − 100) / 1.000 = <b>40%</b>.</p><div class="method-warning">Tổng phần trăm của các nguồn có thể lớn hơn tỷ lệ toàn tài liệu do các nguồn cùng chứa một đoạn khớp.</div></section>
  <section class="panel method-card"><div class="overline">02 / QUY TRÌNH THUẬT TOÁN</div><h2>So khớp chuỗi từ liên tiếp.</h2><ol class="logic-steps"><li>Đọc TXT/DOCX/PDF/PNG/JPG; nhận diện chữ trong scan và ảnh bằng OCR tiếng Việt/Anh, sau đó đánh dấu vị trí mỗi từ trong nội dung trích xuất.</li><li>Chuẩn hóa Unicode NFC, gồm cả dấu tổ hợp, và chữ hoa/thường; bỏ qua dấu câu khi so khớp nhưng bảo toàn dấu tiếng Việt.</li><li>Tạo chỉ mục n-gram từ tài liệu cần kiểm tra và quét các nguồn nội bộ.</li><li>Mở rộng mỗi cặp n-gram thành chuỗi từ khớp dài nhất, chỉ giữ đoạn đạt ngưỡng.</li><li>Hợp nhất các khoảng vị trí từ, tính độ phủ duy nhất, lưu từng nguồn và trích đoạn đối chiếu.</li></ol></section>
  <section class="panel method-card"><div class="overline">03 / TÙY CHỈNH SO KHỚP</div><h2>Ngưỡng đoạn khớp tối thiểu.</h2><p>Ngưỡng thấp bắt được nhiều đoạn ngắn, nhưng có thể tạo nhiều trùng lặp thông thường. Ngưỡng cao chặt chẽ hơn, phù hợp báo cáo dài.</p><div class="range-row" style="margin-top:28px"><label for="method-range">Số từ liên tiếp tối thiểu</label><span class="range-value" id="method-range-value">${state.minWords} từ</span></div><input type="range" min="4" max="24" step="1" value="${state.minWords}" id="method-range"><div class="range-ends"><span>4 từ · Nhạy</span><span>24 từ · Chặt chẽ</span></div><div class="method-actions"><a class="btn btn-primary" href="#/check">Áp dụng trong lượt kiểm tra ${icon('arrow')}</a><button class="btn btn-quiet" data-action="reset-min">Mặc định: 8 từ</button></div></section>
  <section class="panel method-card"><div class="overline">04 / CẤU HÌNH HỆ THỐNG</div><h2>Hạ tầng cục bộ.</h2><p>Mỗi tài khoản có kho tài liệu và lịch sử riêng; kho dùng chung do quản trị viên quản lý. Cơ sở dữ liệu có thể sử dụng SQLite hoặc PostgreSQL.</p><div class="method-spec"><div class="spec-cell"><small>BACKEND</small><strong>Python + Flask</strong></div><div class="spec-cell"><small>DATABASE</small><strong>${esc(status.database.toUpperCase())}</strong></div><div class="spec-cell"><small>ĐỊNH DẠNG</small><strong>TXT · DOCX · PDF</strong></div><div class="spec-cell"><small>TRẠNG THÁI</small><strong>● Đang kết nối</strong></div></div><div class="method-warning">OCR tiếng Việt/Anh cho PDF scan và ảnh PNG/JPG, kể cả ảnh nhúng DOCX. Tương đồng ảnh dùng dấu vân tay thị giác (pHash), kiểm tra màu và cấu trúc; không phát hiện tương đồng ngữ nghĩa hoặc diễn đạt lại. Không công khai backend trực tiếp lên Internet nếu chưa cấu hình HTTPS và bảo mật triển khai phù hợp.</div></section></div>`);
}

async function handleAction(element) {
  if (await evaluator.action(element)) return;
  if (await reviewer.action(element)) return;
  if (await accountAction(element)) return;
  if (await catalog.action(element)) return;
  if (await checker.action(element)) return;
  const action = element.dataset.action;
  if (action === 'menu') {document.querySelector('#shell').classList.toggle('menu-open');return;}
  if (action === 'close-modal') {closeModal();return;}
  if (action === 'reload') {route();return;}
  if (action === 'open-result') {go('/result/' + element.dataset.id);return;}
  if (action === 'copy-citation') {
    const match = state.check?.matches.find(m=>m.id===state.selectedMatchId);
    try {await navigator.clipboard.writeText(match?.reference?.citation || match?.source_name || '');showToast('Đã sao chép ghi chú nguồn.');} catch {showToast('Không sao chép được. Bạn có thể chọn và sao chép ghi chú trực tiếp.','error');}
    return;
  }
  if (action === 'select-match') {selectMatch(element.dataset.match, true);return;}
  if (action === 'select-source') {
    const match = state.check?.matches.find(m => m.source_key === element.dataset.sourceKey);
    if (match) { state.selectedSourceKey = match.source_key; selectMatch(match.id); }
    return;
  }
  if (action === 'all-matches') {state.selectedSourceKey = null;selectMatch(state.selectedMatchId, false);return;}
  if (action === 'previous-match' || action === 'next-match') {
    const matches = visibleMatches(state.check.matches);
    const index = matches.findIndex(match => match.id === state.selectedMatchId);
    const next = matches[index + (action === 'next-match' ? 1 : -1)];
    if (next) selectMatch(next.id);
    return;
  }
  if (action === 'page-documents') {state.documentPage = Number(element.dataset.page);route();return;}
  if (action === 'page-history') {state.historyPage = Number(element.dataset.page);route();return;}
  if (action === 'reset-min') {state.minWords=8;localStorage.setItem('dv-min-words', '8');document.querySelector('#method-range').value=8;document.querySelector('#method-range-value').textContent='8 từ';showToast('Đã đặt ngưỡng mặc định: 8 từ.');return;}
  if (action === 'delete-document' || action === 'delete-check') {
    const isDocument = action === 'delete-document';
    const label = isDocument ? 'tài liệu nguồn' : 'lượt kiểm tra';
    if (!window.confirm(`Xóa ${label} “${element.dataset.name}”?\n\n${isDocument ? 'Lịch sử kết quả vẫn được giữ lại.' : 'Báo cáo và kết quả lưu của lượt này sẽ bị xóa.'}`)) return;
    try {
      await api(`/${isDocument?'documents':'checks'}/${encodeURIComponent(element.dataset.id)}`,{method:'DELETE'});
      closeModal();showToast(`Đã xóa ${label}.`);
      route();
    } catch (error) {showToast(error.message,'error');}
    return;
  }
  if (action === 'download-report') {
    // Direct browser download; report is generated from persisted backend history.
    window.open(`${API_ROOT}/checks/${encodeURIComponent(element.dataset.id)}/report.pdf`, '_blank','noopener');
    return;
  }

}

document.addEventListener('click', async e => {
  if(e.target.id==='mobile-scrim'){document.querySelector('#shell').classList.remove('menu-open');return;}
  const action = e.target.closest('[data-action]');
  if(!action) return;
  if(action.classList.contains('modal-backdrop') && e.target!==action) return;
  if(action.dataset.action === 'close-modal' && e.target.closest('.dialog') && action.classList.contains('modal-backdrop')) return;
  await handleAction(action);
});

document.addEventListener('change', e => {
  if(e.target.id==='quality-run-picker'){evaluator.change(e.target).catch(error=>showToast(error.message,'error'));return;}
  if(e.target.dataset.exclusionId){reviewer.change(e.target);return;}
  if(e.target.id==='review-filter'){state.reviewFilter=e.target.value;updateReview({...state.check.review,entries:Object.fromEntries(state.check.matches.filter(m=>m.review).map(m=>[m.id,m.review]))});return;}
  if (e.target.id === 'reader-format' || e.target.id === 'reader-context') {
    state.readerFormatted = document.querySelector('#reader-format').value === 'formatted';
    state.readerContext = document.querySelector('#reader-context').checked;
    if (!state.selectedMatchId && state.check) {
      document.querySelector('#marked-document').innerHTML = renderDocumentText(state.check.content,[],state.check.layout,{formatted:state.readerFormatted});return;
    }
    selectMatch(state.selectedMatchId);return;
  }
  if (e.target.id === 'match-picker') {
    selectMatch(e.target.value);
    document.querySelector('#match-picker')?.focus();
    return;
  }
  if (checker.change(e.target)) return;
  if (catalog.change(e.target)) return;
});

document.addEventListener('input', e => {
  if (checker.input(e.target)) return;
  if(e.target.id==='match-range' || e.target.id==='method-range') {
    state.minWords=Number(e.target.value);localStorage.setItem('dv-min-words', String(state.minWords));
    const other=document.querySelector(e.target.id==='match-range'?'#range-value':'#method-range-value');
    if(other) other.textContent=`${state.minWords} từ`;
  }
  if(e.target.id==='document-search' || e.target.id==='history-search') {
    const isDocs=e.target.id==='document-search';
    if(isDocs){state.documentSearch=e.target.value;state.documentPage=1;}
    else{state.historySearch=e.target.value;state.historyPage=1;}
    clearTimeout(searchTimer);
    searchTimer=setTimeout(()=>route(),420);
  }
});

document.addEventListener('submit', async event => {
  if (event.target.id !== 'check-form') return;
  event.preventDefault();
  await checker.submit();
});

// Consistent drag/drop handling without external libraries.
document.addEventListener('dragover', e => {
  const zone=e.target.closest('.dropzone');
  if(zone){e.preventDefault();zone.classList.add('dragover');}
});
document.addEventListener('dragleave',e=>{const zone=e.target.closest('.dropzone');if(zone && !zone.contains(e.relatedTarget))zone.classList.remove('dragover');});
document.addEventListener('drop',e=>{
  const zone=e.target.closest('.dropzone');
  if(!zone) return;
  e.preventDefault();zone.classList.remove('dragover');
  const files=[...e.dataTransfer.files];
  if(zone.id==='check-drop'){
    checker.setFile(files[0] || null);
  } else if(zone.id==='library-drop') {catalog.setFiles(files);}
});

document.addEventListener('mousedown',e=>{if(e.target.closest('[data-action="review-exclude-selection"]'))e.preventDefault();});

document.addEventListener('keydown',e=>{if(e.key==='Escape')closeModal();if((e.key==='Enter'||e.key===' ') && e.target.matches('[data-action="select-match"]')) {e.preventDefault(); selectMatch(e.target.dataset.match, true);}});
window.addEventListener('hashchange',route);
document.querySelector('#today').textContent=new Date().toLocaleDateString('vi-VN',{weekday:'short',day:'numeric',month:'short',year:'numeric'});
health();route();
