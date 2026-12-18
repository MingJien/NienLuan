import {API_ROOT,api} from './api.js';
import {esc,num,percent,dateTime,header,showToast} from './ui.js';

const running=run=>run && ['queued','running','cancelling'].includes(run.status);
const rate=value=>value==null ? '—' : percent(100*value);
const LABELS={queued:'Đang chờ',running:'Đang đo chất lượng',cancelling:'Đang dừng',cancelled:'Đã hủy',failed:'Lỗi thực thi',completed:'Đã hoàn tất'};

export function createEvaluation({state,render}) {
  let overview=null,selected=null,version=0,pollVersion=0,timer;
  function reportHtml(report) {
    if(!report)return '<div class="panel panel-body"><p>Chưa có báo cáo hoàn tất cho lượt đang chọn. Bấm Chạy bộ đánh giá để đo trên các mẫu tổng hợp.</p></div>';
    const s=report.summary;
    return `<div class="quality-metrics"><section class="panel"><span>Văn bản đúng độ phủ</span><strong>${num(s.text_cases_passed)} / ${num(s.text_cases)}</strong><small>Precision ${rate(s.text.precision)} · Recall ${rate(s.text.recall)}</small></section><section class="panel"><span>Lỗi nhận diện từ OCR · WER</span><strong>${rate(s.wer.rate)}</strong><small>${num(s.wer.errors)} lỗi / ${num(s.wer.reference_units)} đơn vị từ</small></section><section class="panel"><span>Lỗi nhận diện ký tự · CER</span><strong>${rate(s.cer.rate)}</strong><small>${num(s.cer.errors)} lỗi / ${num(s.cer.reference_units)} ký tự</small></section><section class="panel"><span>Phát hiện ảnh cùng nguồn</span><strong>F1 ${rate(s.images.f1)}</strong><small>Precision ${rate(s.images.precision)} · Recall ${rate(s.images.recall)}</small></section></div>
      <section class="panel quality-report"><div class="panel-head"><div><h2>Kết quả đo từng mẫu</h2><p>${num(s.total)} ca · ${num(s.errors)} lỗi thực thi · ${num(report.elapsed_ms)} ms. Các ca sai/bỏ sót được giữ nguyên.</p></div></div><div class="table-wrap quality-case-table" tabindex="0" role="region" aria-label="Bảng kết quả từng mẫu"><table class="data-table"><thead><tr><th scope="col">MẪU / NHÓM</th><th scope="col">ĐÁP ÁN VÀ KẾT QUẢ</th><th scope="col">THỜI GIAN</th></tr></thead><tbody>${report.cases.map(row=>`<tr class="${row.status==='error' || row.passed===false ? 'quality-case-failed' : ''}"><td><strong>${esc(row.name)}</strong><small>${esc(row.id)} · ${esc(row.category)}</small></td><td>${row.status==='error' ? `<span class="job-error">${esc(row.error)}</span>` : row.category==='text' ? `<span class="eval-badge ${row.passed ? 'is-pass' : 'is-fail'}">${row.passed ? 'Đúng' : 'Sai'}</span> · đáp án ${num(row.expected_words)} từ, phát hiện ${num(row.actual_words)} từ` : row.category==='image' ? `<span class="eval-badge ${row.passed ? 'is-pass' : 'is-fail'}">${row.passed ? 'Đúng' : row.expected_match ? 'Bỏ sót' : 'Nhận nhầm'}</span> · đáp án ${row.expected_match ? 'cùng nguồn' : 'khác nguồn'}, dự đoán ${row.predicted_match ? 'có khớp' : 'không khớp'}` : `<details class="quality-ocr-detail"><summary>WER ${rate(row.wer.rate)} · CER ${rate(row.cer.rate)}</summary><p>Thay thế ${num(row.wer.substitutions)} · thêm ${num(row.wer.insertions)} · thiếu ${num(row.wer.deletions)} đơn vị từ.</p><div class="quality-text-pair"><div><small>Đáp án xác định trước</small><p>${esc(row.reference_text)}</p></div><div><small>Nội dung OCR thực tế</small><p>${esc(row.recognized_text)}</p></div></div></details>`}</td><td class="cell-nowrap">${num(row.elapsed_ms)} ms</td></tr>`).join('')}</tbody></table></div></section>
      <details class="panel quality-environment"><summary>Phiên bản bộ mẫu, môi trường và phương pháp đo</summary><div class="panel-body"><p>Bộ mẫu ${esc(report.dataset_version)} · ${esc(report.generator_version)} · seed ${num(report.seed)}</p><p>SHA-256 bộ mẫu: <code>${esc(report.dataset_sha256)}</code></p><p>Python ${esc(report.environment.python)} · PyMuPDF ${esc(report.environment.pymupdf)} · Pillow ${esc(report.environment.pillow)} · font ${esc(report.environment.font)}</p><p>${esc(report.normalization)}</p><p>WER/CER càng thấp càng tốt; đây là tỷ lệ lỗi, không phải tỷ lệ trùng. Precision đo phần dự đoán đúng; recall đo phần đáp án tìm được. Ảnh xoay/cắt/lật là ca dương để đo giới hạn hiện tại.</p><p>Fingerprint font và mô hình OCR được lưu trong báo cáo JSON. Khi khác môi trường hoặc mô hình, không coi thay đổi điểm là do thuật toán đơn thuần.</p></div></details>`;
  }
  function draw() {
    if(state.route!=='/evaluation' || !overview)return;
    const busy=running(selected),report=selected?.report;
    render(version,`${header('ĐÁNH GIÁ / CHẤT LƯỢNG','Bộ mẫu và kết quả thực nghiệm.','Đo riêng độ phủ văn bản, lỗi OCR và nhận nhầm/bỏ sót ảnh trên dữ liệu có đáp án biết trước.',`<a class="btn btn-secondary" href="${API_ROOT}/evaluation/dataset.json">Tải bộ đáp án JSON</a><button class="btn btn-primary" data-action="quality-start" ${busy || !overview.ocr_available ? 'disabled' : ''}>Chạy bộ đánh giá</button>`)}
      <section class="panel quality-intro"><strong>${num(overview.dataset.total)} ca: ${num(overview.dataset.text)} văn bản, ${num(overview.dataset.ocr)} OCR, ${num(overview.dataset.image)} ảnh</strong><p>${esc(overview.dataset.description)} Bộ đánh giá không đọc tài liệu trong kho và không gửi dữ liệu ra internet. Quá trình chạy có dùng tài nguyên OCR trên máy.</p>${overview.ocr_available ? '' : '<p class="job-error">Cần cài mô hình OCR tiếng Việt/Anh trước khi chạy.</p>'}</section>
      <section class="panel quality-run-state" aria-live="polite"><div><h2>${selected ? LABELS[selected.status] : 'Chưa có lượt đánh giá'}</h2><p>${esc(selected?.current_case || 'Chạy lại cùng phiên bản bộ mẫu để đối chiếu kết quả.')} ${selected ? `· ${num(selected.processed)} / ${num(selected.total)} ca` : ''}</p></div>${busy ? `<button class="btn btn-danger btn-small" data-action="quality-cancel" ${selected.status==='cancelling' ? 'disabled' : ''}>Hủy đánh giá</button>` : ''}${selected?.error ? `<p class="job-error">${esc(selected.error)}</p>` : ''}</section>
      <div class="toolbar quality-toolbar"><label>Lượt đánh giá<select id="quality-run-picker" ${busy ? 'disabled' : ''}><option value="">Chọn lượt đã lưu</option>${overview.runs.map(run=>`<option value="${esc(run.id)}" ${run.id===selected?.id ? 'selected' : ''}>${dateTime(run.created_at)} · ${esc(LABELS[run.status])}</option>`).join('')}</select></label>${report ? `<div><a class="btn btn-secondary btn-small" href="${API_ROOT}/evaluation/runs/${esc(selected.id)}/report.json">Báo cáo JSON</a><a class="btn btn-secondary btn-small" href="${API_ROOT}/evaluation/runs/${esc(selected.id)}/report.csv">Bảng CSV</a></div>` : ''}</div>
      ${reportHtml(report)}`);
  }
  function watch(id) {
    clearTimeout(timer);const token=++pollVersion;
    async function poll(){
      try{
        const run=await api('/evaluation/runs/'+encodeURIComponent(id));
        if(token!==pollVersion)return;
        selected=run;
        if(!running(run)) {
          overview=await api('/evaluation');
          if(token!==pollVersion)return;
          draw();if(state.route!=='/evaluation')showToast('Lượt đánh giá đã kết thúc. Xem trong Đánh giá chất lượng.');return;
        }
        draw();
      }catch(error){if(token===pollVersion)showToast(error.message,'error');}
      if(token===pollVersion)timer=setTimeout(poll,1000);
    }
    poll();
  }
  async function show(renderVersion) {
    version=renderVersion;overview=await api('/evaluation');
    const candidate=overview.runs.find(running) || overview.runs.find(run=>run.id===selected?.id) || overview.runs[0];
    selected=candidate ? await api('/evaluation/runs/'+encodeURIComponent(candidate.id)) : null;
    draw();if(running(selected))watch(selected.id);
  }
  async function action(element) {
    if(!element.dataset.action?.startsWith('quality-'))return false;
    element.disabled=true;
    try{
      if(element.dataset.action==='quality-start') {selected=await api('/evaluation/runs',{method:'POST'});overview=await api('/evaluation');draw();watch(selected.id);}
      if(element.dataset.action==='quality-cancel' && selected){selected=await api('/evaluation/runs/'+selected.id+'/cancel',{method:'POST'});draw();}
    }catch(error){showToast(error.message,'error');element.disabled=false;}
    return true;
  }
  async function change(element) {
    if(element.id!=='quality-run-picker' || !element.value)return;
    clearTimeout(timer);pollVersion++;selected=await api('/evaluation/runs/'+encodeURIComponent(element.value));draw();
    if(running(selected))watch(selected.id);
  }
  return {show,action,change};
}
