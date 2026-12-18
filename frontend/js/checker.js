import {api, uploadForm} from './api.js';
import {esc, icon, num, percent, fileIcon, formatBytes, header, showToast} from './ui.js';
import {updateScanProgress} from './scan-progress.js';
import {createCheckFilePreview} from './check-file-preview.js';
import {documentOrigin} from './publication.js';

const active = job => job && ['queued', 'running', 'cancelling'].includes(job.status);

export function createChecker({state, render, navigate}) {
  const filePreview = createCheckFilePreview();
  let mode = 'all';
  let collections = [], collectionId = '';
  let internetEnabled = false, internet = {configured:false};
  let warningReview = 15, warningHigh = 30;
  let excludeReferences=false,templateLines='';
  const selected = new Map();
  let overview = {documents: 0, total_words: 0};
  let sources = {items: [], total: 0, page: 1, limit: 20};
  let page = 1, search = '', sourceRequest = 0, searchTimer;
  let job = null, starting = false, resumed = false, pollTimer, pollVersion = 0, pollError = '';
  function busy() {return starting || active(job);}
  function count() {return mode === 'all' ? overview.documents : mode === 'collection' ? collections.find(c=>c.id===collectionId)?.document_count || 0 : selected.size;}
  function canSubmit() {
    return !busy() && !!state.checkFile &&
      (mode !== 'collection' || !!collectionId) &&
      (mode !== 'selected' || selected.size > 0 || internetEnabled);
  }
  function fileCopy() {
    const file = state.checkFile;
    if (!file && active(job)) return `<span class="upload-glyph">${icon('file')}</span><strong>${esc(job.filename)}</strong><p>Đang sử dụng tệp đã gửi lên máy chủ</p>`;
    if (!file) return `<span class="upload-glyph">${icon('upload')}</span><strong>Kéo thả tệp vào đây, hoặc bấm để chọn</strong><p>TXT, DOCX, PDF scan, PNG hoặc JPG</p><small>TỐI ĐA 6 MB / TÀI LIỆU · OCR VIỆT / ANH</small>`;
    const extension = file.name.split('.').pop().toUpperCase();
    return `<div class="check-preview-file"><div class="file-chosen">${fileIcon(['TXT', 'DOCX', 'PDF', 'PNG', 'JPG', 'JPEG'].includes(extension) ? extension : 'FILE')}<div><strong title="${esc(file.name)}">${esc(file.name)}</strong><small>${formatBytes(file.size)}</small></div></div><button class="btn btn-secondary btn-small" type="button" data-action="replace-check-file">Thay tệp</button></div>${filePreview.markup()}`;
  }

  function sourceList() {
    const pages = Math.max(1, Math.ceil(sources.total / sources.limit));
    return `<div class="source-picker-list">${sources.items.length ? sources.items.map(source => `
      <label class="source-picker-row"><input type="checkbox" data-source-id="${esc(source.id)}" ${mode !== 'selected' || selected.has(source.id) ? 'checked' : ''} ${mode !== 'selected' ? 'disabled' : ''}>
      ${fileIcon(source.file_type)}<span><strong title="${esc(source.filename)}">${esc(source.title || source.filename)}</strong><small>${esc(source.collection_name)} · ${num(source.word_count)} từ · ${formatBytes(source.size_bytes)}</small>${documentOrigin(source)}</span></label>`).join('') : '<p class="picker-empty">Không tìm thấy tài liệu nguồn.</p>'}</div>
      <div class="source-picker-pages"><span>${page} / ${pages} · ${num(sources.total)} tài liệu</span><div>
      <button type="button" class="btn btn-secondary btn-small" data-action="source-page" data-page="${page - 1}" ${page <= 1 ? 'disabled' : ''}>Trước</button>
      <button type="button" class="btn btn-secondary btn-small" data-action="source-page" data-page="${page + 1}" ${page >= pages ? 'disabled' : ''}>Sau</button></div></div>`;
  }

  function updateControls() {
    document.querySelectorAll('#check-form fieldset').forEach(fieldset => {fieldset.disabled = busy();});
    const button = document.querySelector('#start-check');
    if (button) {
      button.disabled = !canSubmit();
      button.innerHTML = busy() ? '<span class="spinner"></span> Đang xử lý tài liệu...' : `${icon('search')} Bắt đầu kiểm tra ${icon('arrow')}`;
    }
    const summary = document.querySelector('#source-selection-summary');
    const words = active(job) ? job.source_word_count : mode === 'all' ? overview.total_words : mode === 'collection' ? collections.find(c=>c.id===collectionId)?.word_count || 0 : [...selected.values()].reduce((sum, source) => sum + source.word_count, 0);
    const sourceCount = active(job) ? job.total_sources : count();
    if (summary) summary.innerHTML = `<strong>${num(sourceCount)} nguồn đã chọn</strong><span>${num(words)} từ trong phạm vi đối chiếu</span>`;
    const clear = document.querySelector('[data-action="clear-sources"]');
    if (clear) clear.hidden = mode !== 'selected';
  }

  function updateProgress() {
    const container = document.querySelector('#job-progress');
    if (!container) return;
    if (!job && !starting) {container.innerHTML = '';updateControls();return;}
    const labels = {queued: 'Đang chờ xử lý', running: 'Đang đối chiếu nguồn', cancelling: 'Đang dừng kiểm tra',
      cancelled: 'Đã hủy kiểm tra', completed: 'Kiểm tra hoàn tất', failed: 'Kiểm tra chưa hoàn tất'};
    const status = starting ? 'Đang tải tệp lên máy chủ' : job.status === 'running' && job.phase === 'extract' ? 'Đang đọc tài liệu / nhận diện chữ OCR' : job.status === 'running' && job.phase === 'internet' ? 'Đang tìm và đọc nguồn internet' : job.status === 'running' && job.phase === 'images' ? 'Đang đối chiếu hình ảnh' : labels[job.status];
    const value = job?.progress || 0;
    if (!container.querySelector('.job-card')) container.innerHTML = `<section class="panel job-card" aria-live="polite">
      <div class="job-heading"><div><h2></h2><p></p></div><strong></strong></div>
      <div class="job-scan-progress"></div><div class="job-details"><span></span>
        <button type="button" class="btn btn-danger btn-small" data-action="cancel-job" hidden>Hủy kiểm tra</button>
        <a class="btn btn-primary btn-small job-result-link" hidden>Mở kết quả</a></div>
      <p class="job-current" hidden></p><p class="job-error" hidden></p><p class="job-cancel-note job-current" hidden></p></section>`;
    const setText = (selector, text) => {
      const element = container.querySelector(selector);
      if (element.textContent !== text) element.textContent = text;
      return element;
    };
    setText('.job-heading h2', status);
    setText('.job-heading p', job?.filename || state.checkFile?.name || '');
    setText('.job-heading strong', job?.status === 'running' && job.phase === 'extract' ? 'OCR' : num(value) + '%');
    updateScanProgress(container.querySelector('.job-scan-progress'), {
      value, indeterminate: starting || job?.status === 'queued' || (job?.status === 'running' && ['extract','internet'].includes(job.phase)),
      paused: ['cancelling','cancelled','failed','completed'].includes(job?.status), label: status,
      stopping: job?.status === 'cancelling',
    });
    setText('.job-details > span', job ? `${num(job.processed_sources)} / ${num(job.total_sources)} nguồn đã xử lý` : 'Đang chuẩn bị dữ liệu');
    const cancel = setText('[data-action="cancel-job"]', job?.status === 'cancelling' ? 'Đang hủy...' : 'Hủy kiểm tra');
    cancel.hidden = !active(job);cancel.disabled = job?.status === 'cancelling';
    const resultLink = container.querySelector('.job-result-link');
    resultLink.hidden = !(job?.status === 'completed' && job.check_id);
    if (job?.check_id) resultLink.href = '#/result/' + encodeURIComponent(job.check_id);
    const current = setText('.job-card > .job-current', `${job?.phase === 'extract' ? 'Bước hiện tại' : 'Nguồn hiện tại'} · ${job?.current_source || 'Đang chuẩn bị'}`);
    current.hidden = job?.status !== 'running';
    const error = setText('.job-error', [job?.error, pollError && pollError + ' · Đang thử kết nối lại.'].filter(Boolean).join(' '));
    error.hidden = !error.textContent;
    setText('.job-cancel-note', 'Lượt đã hủy được dừng trên máy chủ. Bạn có thể chọn lại nguồn và kiểm tra lại.').hidden = job?.status !== 'cancelled';
    updateControls();
  }

  function receive(next, announce = true) {
    if (job?.id === next.id && job.status === 'cancelling' && ['queued','running'].includes(next.status)) return;
    job = next;
    pollError = '';
    updateProgress();
    if (active(job)) return;
    clearTimeout(pollTimer);
    pollVersion++;
    localStorage.removeItem('dv-active-job');
    if (job.status === 'completed' && job.check_id && announce) {
      state.checkFile = null;
      filePreview.select(null);
      if (state.route === '/check') navigate('/result/' + job.check_id);
      else showToast('Đã kiểm tra xong. Mở trang Kiểm tra tài liệu để xem kết quả.');
    }
    if (job.status === 'cancelled' && announce) showToast('Đã hủy kiểm tra.');
    if (job.status === 'failed' && announce) showToast(job.error || 'Không thể hoàn tất kiểm tra.', 'error');
  }

  function watch(identifier) {
    clearTimeout(pollTimer);
    const version = ++pollVersion;
    async function poll() {
      try {
        const next = await api(`/check-jobs/${encodeURIComponent(identifier)}`);
        if (version !== pollVersion) return;
        receive(next);
      } catch (error) {
        if (version !== pollVersion) return;
        if (error.status === 404) receive({...job, status: 'failed', error: 'Lượt xử lý không còn tồn tại. Hãy chạy lại.'});
        else {pollError = error.message;updateProgress();}
      }
      if (version === pollVersion && active(job)) pollTimer = setTimeout(poll, pollError ? 2000 : 400);
    }
    poll();
  }

  async function resume() {
    if (resumed) return;
    const identifier = localStorage.getItem('dv-active-job');
    if (identifier) {
      try {job = await api(`/check-jobs/${encodeURIComponent(identifier)}`);}
      catch (error) {if (error.status !== 404) throw error;localStorage.removeItem('dv-active-job');}
    }
    if (!active(job)) job = (await api('/check-jobs')).items[0] || job;
    if (active(job)) {
      job = await api(`/check-jobs/${encodeURIComponent(job.id)}?include_sources=1`);
      mode = job.source_selection;
      collectionId = job.source_collection_id || '';
      internetEnabled = !!job.internet_enabled;
      excludeReferences=!!job.exclusion_rules?.references;templateLines=(job.exclusion_rules?.templates || []).join('\n');
      warningReview = job.warning_thresholds?.review || 15;warningHigh = job.warning_thresholds?.high || 30;
      state.minWords = job.min_words;
      selected.clear();
      for (const source of job.selected_sources) selected.set(source.id, source);
      localStorage.setItem('dv-active-job', job.id);watch(job.id);
    }
    resumed = true;
  }

  async function loadSources() {
    const version = ++sourceRequest;
    const data = await api(`/documents?page=${page}&limit=20&q=${encodeURIComponent(search)}&collection_id=${encodeURIComponent(collectionId)}`);
    if (version !== sourceRequest) return;
    sources = data;
    const list = document.querySelector('#source-picker-results');
    if (list) list.innerHTML = sourceList();
    updateControls();
  }

  async function show(version) {
    await resume();
    const values = await Promise.all([api('/overview'), api(`/documents?page=${page}&limit=20&q=${encodeURIComponent(search)}&collection_id=${encodeURIComponent(collectionId)}`), api('/collections'), api('/health')]);
    overview = values[0];sources = values[1];collections = values[2].items;
    internet = values[3].internet || {configured:false};
    if (!internet.configured) internetEnabled = false;
    if (mode === 'collection' && !collections.some(c => c.id === collectionId)) collectionId = '';
    filePreview.select(state.checkFile);
    render(version, `${header('BỘ CÔNG CỤ / 01', 'Kiểm tra trùng lặp.', 'Chọn tài liệu cần kiểm tra, xác định phạm vi nguồn và theo dõi quá trình đối chiếu.')}
      <form id="check-form" class="check-workspace">
        <div id="job-progress" class="job-progress-slot"></div>
        <section class="panel form-panel"><div class="panel-head"><div><h2>1. Tài liệu và tham số</h2><p>Tải tệp cần đối chiếu với kho nội bộ</p></div></div>
        <fieldset class="check-form"><label class="input-label">Tài liệu cần kiểm tra</label>
          <div class="dropzone ${state.checkFile ? 'selected' : ''}" id="check-drop"><input id="check-file-input" type="file" accept=".txt,.docx,.pdf,.png,.jpg,.jpeg" aria-label="Chọn tài liệu cần kiểm tra"><div id="check-drop-copy">${fileCopy()}</div></div>
          <div class="form-divider"></div><div class="range-row"><label for="match-range">Độ dài đoạn khớp tối thiểu</label><span class="range-value" id="range-value">${state.minWords} từ</span></div>
          <input type="range" id="match-range" min="4" max="24" value="${state.minWords}" step="1"><div class="range-ends"><span>4 từ</span><span>24 từ</span></div>
          <div class="hint-strip">${icon('info')}<span>Tỷ lệ tính trên tài liệu kiểm tra. Vị trí trùng với nhiều nguồn được tính một lần.</span></div>
          <details id="check-advanced" class="ui-group check-advanced" data-ui-group><summary>Cài đặt nâng cao <small>Loại trừ · cảnh báo · Internet</small></summary><div class="ui-group-body"><details class="check-exclusion-options"><summary>Quy tắc loại trừ nội dung (tùy chọn)</summary><label><input id="check-exclude-references" type="checkbox" ${excludeReferences ? 'checked' : ''}> Mục tài liệu tham khảo theo tiêu đề</label><label class="input-label">Nội dung mẫu: mỗi dòng một cụm từ<textarea id="check-template-lines" rows="3" maxlength="24000" placeholder="Mỗi mẫu 4–256 từ, tối đa 12 mẫu">${esc(templateLines)}</textarea></label><p>Tỷ lệ gốc vẫn giữ nguyên. Bạn có thể xem và khôi phục từng vùng sau khi kiểm tra; trích dẫn hợp lệ cần rà soát thủ công.</p></details>
          <details class="check-warning-options"><summary>Ngưỡng mức độ cảnh báo</summary><div class="warning-inputs"><label>Cần xem lại từ (%)<input id="warning-review" type="number" min="1" max="99" value="${warningReview}"></label><label>Cao từ (%)<input id="warning-high" type="number" min="2" max="100" value="${warningHigh}"></label></div><p>Ngưỡng tham khảo; được lưu cùng kết quả và không tự kết luận đạo văn.</p></details>
          <div class="internet-control"><label><input id="internet-enabled" type="checkbox" ${internetEnabled ? 'checked' : ''} ${internet.configured ? '' : 'disabled'}> Tìm thêm nguồn trên internet</label><p>${internet.configured ? 'Khi bật, tối đa 3 đoạn ngắn được gửi tới Brave Search để tìm và đọc tối đa 6 nguồn công khai. Không tải toàn bộ tệp lên dịch vụ tìm kiếm.' : 'Chưa cấu hình dịch vụ tìm kiếm trên máy này.'}</p>${internet.configured ? '' : '<details><summary>Cách bật tìm kiếm tự động</summary><p>Thêm BRAVE_SEARCH_API_KEY vào tệp .env của dự án rồi khởi động lại. Không đưa khóa vào mã giao diện hoặc kho Git.</p></details>'}</div>
          </div></details><button class="btn btn-copper check-submit" type="submit" id="start-check">Bắt đầu kiểm tra</button>
        </fieldset></section>
        <section class="panel source-picker"><div class="panel-head"><div><h2>2. Chọn nguồn đối chiếu</h2><p>${num(overview.documents)} tài liệu trong kho</p></div><a href="#/library" class="text-link">Quản lý kho</a></div>
          <fieldset class="source-picker-body"><div class="source-mode">
            <label><input type="radio" name="source-mode" value="all" ${mode === 'all' ? 'checked' : ''}> Toàn bộ kho</label>
            <label><input type="radio" name="source-mode" value="selected" ${mode === 'selected' ? 'checked' : ''}> Chọn tài liệu</label>
            <label><input type="radio" name="source-mode" value="collection" ${mode === 'collection' ? 'checked' : ''}> Theo kho</label></div>
            <label class="input-label" for="source-collection">Kho nguồn / lọc danh sách</label><select id="source-collection" class="field-control"><option value="">Tất cả kho</option>${collections.map(c=>`<option value="${esc(c.id)}" ${collectionId===c.id ? 'selected' : ''}>${esc(c.name)} (${num(c.document_count)} tài liệu)</option>`).join('')}</select>
            <label class="search-field source-search">${icon('search')}<input id="source-search" aria-label="Tìm tài liệu nguồn" placeholder="Tìm tên tài liệu nguồn..." value="${esc(search)}"></label>
            <div id="source-picker-results">${sourceList()}</div>
            <div class="source-selection-footer"><div id="source-selection-summary"></div><button type="button" class="text-link" data-action="clear-sources">Bỏ chọn tất cả</button></div>
          </fieldset></section>
      </form>`);
    updateProgress();updateControls();
  }

  async function submit() {
    if (!canSubmit()) return;
    if (!Number.isInteger(warningReview) || !Number.isInteger(warningHigh) || warningReview<1 || warningReview>=warningHigh || warningHigh>100) {showToast('Ngưỡng cảnh báo cần thỏa 1 ≤ cần xem lại < cao ≤ 100%.','error');return;}
    starting = true;job = null;pollError = '';updateProgress();
    const options = {min_words: state.minWords, warning_review:warningReview, warning_high:warningHigh, internet_enabled:internetEnabled ? 1 : 0, exclusion_rules:JSON.stringify({references:excludeReferences,templates:templateLines.split('\n').map(v=>v.trim()).filter(Boolean)})};
    if (mode === 'selected') options.source_ids = JSON.stringify([...selected.keys()]);
    if (mode === 'collection') options.source_collection_id = collectionId;
    try {
      const next = await api('/check-jobs', {method: 'POST', body: uploadForm('file', state.checkFile, options)});
      localStorage.setItem('dv-active-job', next.id);
      starting = false;
      receive(next);
      if (active(next)) watch(next.id);
    } catch (error) {showToast(error.message, 'error');}
    finally {starting = false;updateProgress();}
  }

  function setFile(file) {
    if (busy()) return;
    if (job && !active(job)) job = null;
    state.checkFile = file;
    filePreview.select(file);
    const copy = document.querySelector('#check-drop-copy');
    if (copy) copy.innerHTML = fileCopy();
    document.querySelector('#check-drop')?.classList.toggle('selected', !!file);
    updateProgress();updateControls();
  }

  function change(element) {
    if (element.id === 'check-exclude-references') {excludeReferences=element.checked;return true;}
    if (element.id === 'internet-enabled') {internetEnabled = internet.configured && element.checked;updateControls();return true;}
    if (element.id === 'check-file-input') {setFile(element.files?.[0] || null);return true;}
    if (element.id === 'source-collection') {
      collectionId = element.value;page = 1;sourceRequest++;
      if (mode !== 'selected') mode = collectionId ? 'collection' : 'all';
      document.querySelectorAll('[name="source-mode"]').forEach(radio=>{radio.checked=radio.value===mode;});
      loadSources().catch(error=>showToast(error.message,'error'));updateControls();return true;
    }
    if (element.name === 'source-mode') {
      mode = element.value;
      if (mode === 'all') {collectionId = '';document.querySelector('#source-collection').value = '';page = 1;loadSources().catch(error=>showToast(error.message,'error'));}
      document.querySelector('#source-picker-results').innerHTML = sourceList();
      updateControls();return true;
    }
    if (element.dataset.sourceId) {
      const source = sources.items.find(item => item.id === element.dataset.sourceId);
      if (element.checked && source) selected.set(source.id, source);
      else selected.delete(element.dataset.sourceId);
      updateControls();return true;
    }
    return false;
  }

  function input(element) {
    if (element.id==='check-template-lines'){templateLines=element.value;return true;}
    if (element.id === 'warning-review') {warningReview = Number(element.value);return true;}
    if (element.id === 'warning-high') {warningHigh = Number(element.value);return true;}
    if (element.id !== 'source-search') return false;
    search = element.value;page = 1;sourceRequest++;clearTimeout(searchTimer);
    searchTimer = setTimeout(() => loadSources().catch(error => showToast(error.message, 'error')), 300);
    return true;
  }

  async function action(element) {
    if (element.dataset.action === 'new-check') {
      if (busy()) {showToast('Hãy đợi hoặc hủy lượt đang chạy trước khi kiểm tra mới.','error');return true;}
      clearTimeout(pollTimer);pollVersion++;job=null;pollError='';
      state.checkFile=null;filePreview.select(null);selected.clear();
      mode='all';collectionId='';search='';page=1;
      excludeReferences=false;templateLines='';internetEnabled=false;warningReview=15;warningHigh=30;
      localStorage.removeItem('dv-active-job');navigate('/check');return true;
    }
    if (element.dataset.action === 'replace-check-file') {
      if (!busy()) document.querySelector('#check-file-input')?.click();
      return true;
    }
    if (element.dataset.action === 'retry-check-preview') {
      if (!busy()) await filePreview.retry();
      return true;
    }
    if (element.dataset.action === 'cancel-job') {
      element.disabled = true;
      try {receive(await api(`/check-jobs/${job.id}/cancel`, {method: 'POST'}));}
      catch (error) {showToast(error.message, 'error');updateProgress();}
      return true;
    }
    if (element.dataset.action === 'source-page') {
      if (busy()) return true;
      page = Number(element.dataset.page);
      try {await loadSources();} catch (error) {showToast(error.message, 'error');}
      return true;
    }
    if (element.dataset.action === 'clear-sources') {
      if (busy()) return true;
      selected.clear();document.querySelector('#source-picker-results').innerHTML = sourceList();updateControls();return true;
    }
    return false;
  }

  return {show, submit, change, input, action, setFile};
}
