import {api} from './api.js';
import {esc,num,percent,dateTime,modal,modalHeading,closeModal,showToast} from './ui.js';

export const REVIEW_LABELS={unreviewed:'Chưa rà soát',valid_citation:'Trích dẫn hợp lệ',template:'Nội dung mẫu',needs_changes:'Cần chỉnh sửa'};
const shown=value=>value==null ? '—' : percent(value);

export function renderReviewPanel(review) {
  if (!review) return '';
  const {summary:s,rules,exclusions}=review;
  return `<div class="panel-head"><div><h2>Loại trừ và rà soát kết quả</h2><p>Tỷ lệ gốc được giữ nguyên. Các chỉ số dưới đây chỉ điều chỉnh phần văn bản.</p></div><span class="result-count-note">Phiên bản rà soát ${num(review.version)}</span></div>
    <div class="review-metrics"><div><span>Tỷ lệ gốc</span><strong>${shown(s.original.similarity)}</strong><small>${num(s.original.covered_words)} / ${num(s.original.words)} từ</small></div><div><span>Sau loại trừ</span><strong id="adjusted-score">${shown(s.adjusted.similarity)}</strong><small>${num(s.adjusted.covered_words)} / ${num(s.adjusted.words)} từ còn tính</small></div><div><span>Phần trùng còn cần xử lý</span><strong id="remaining-score">${shown(s.remaining.similarity)}</strong><small>${num(s.remaining.covered_words)} / ${num(s.remaining.words)} từ còn tính</small></div></div>
    <div class="review-body"><p class="review-explanation">Đã loại ${num(s.excluded_words)} từ, gồm ${num(s.excluded_covered_words)} từ trùng. Đã rà soát ${num(s.reviewed_matches)} / ${num(s.total_matches)} đoạn. Phần trùng còn cần xử lý chỉ bỏ các vị trí đã được xác nhận hợp lệ ở tất cả nguồn liên quan; mẫu số giữ theo phần nội dung sau loại trừ.</p>${s.note ? `<p class="method-warning">${esc(s.note)}</p>` : ''}
      <details id="review-rules" class="review-rules"><summary>Quy tắc loại trừ đã lưu</summary><label><input id="review-exclude-references" type="checkbox" ${rules.references ? 'checked' : ''}> Loại trừ mục tài liệu tham khảo nhận diện theo tiêu đề</label><label class="input-label" for="review-template-lines">Nội dung mẫu: mỗi dòng một cụm từ (4–256 từ, tối đa 12 mẫu)</label><textarea id="review-template-lines" rows="3" maxlength="24000">${esc((rules.templates || []).join('\n'))}</textarea><p>Tiêu đề ở đầu tài liệu có thể là mục lục nên không tự bỏ. Trích dẫn hợp lệ cần được người dùng rà soát hoặc chọn vùng thủ công.</p><button class="btn btn-primary btn-small" data-action="review-save-rules" ${s.compatible ? '' : 'disabled'}>Áp dụng quy tắc</button></details>
      ${(review.notices || []).map(notice=>`<p class="field-help">${esc(notice)}</p>`).join('')}
      <div class="review-actions"><button class="btn btn-secondary btn-small" data-action="review-exclude-match" ${s.compatible && s.total_matches ? '' : 'disabled'}>Loại trừ đoạn đang chọn</button><button class="btn btn-secondary btn-small" data-action="review-exclude-selection" ${s.compatible ? '' : 'disabled'}>Loại trừ vùng bôi chọn trong tài liệu kiểm tra</button><button class="btn btn-secondary btn-small" data-action="review-history" data-page="1">Lịch sử thay đổi</button><button class="btn btn-quiet btn-small" data-action="review-reload">Tải lại trạng thái</button></div>
      <details class="review-exclusion-details" ${exclusions.length ? 'open' : ''}><summary>Vùng loại trừ · ${num(s.active_exclusions)} đang áp dụng / ${num(exclusions.length)} đã lưu</summary><div class="review-exclusion-list">${exclusions.length ? exclusions.map(item=>`<label class="exclusion-row"><input type="checkbox" data-exclusion-id="${esc(item.id)}" ${item.active ? 'checked' : ''} ${s.compatible ? '' : 'disabled'}><span><strong>${esc(item.location.label)} · ${esc(item.reason)}</strong><small>${esc(item.excerpt)}${item.excerpt.length>=200 ? '…' : ''}</small><em>${item.origin==='rule' ? 'Theo quy tắc' : 'Người dùng chọn'} · bỏ chọn để khôi phục</em></span></label>`).join('') : '<p class="field-help">Chưa có vùng loại trừ. Bôi chọn chữ ở khung tài liệu kiểm tra hoặc áp dụng quy tắc.</p>'}</div></details>
    </div>`;
}

export function renderMatchReview(match,open=false) {
  if (!match) return '';
  const entry=match.review || {status:'unreviewed',comment:''};
  return `<details class="selected-review-form" ${open ? 'open' : ''}><summary>Rà soát đoạn đang chọn · <strong>${esc(REVIEW_LABELS[entry.status] || REVIEW_LABELS.unreviewed)}</strong></summary><div class="match-review-fields"><label>Trạng thái đoạn đang chọn<select id="match-review-status">${Object.entries(REVIEW_LABELS).map(([key,label])=>`<option value="${key}" ${entry.status===key ? 'selected' : ''}>${label}</option>`).join('')}</select></label><label>Nhận xét (tối đa 1.000 ký tự)<textarea id="match-review-comment" rows="2" maxlength="1000" placeholder="Ví dụ: đã dẫn nguồn đúng / cần bổ sung nguồn...">${esc(entry.comment)}</textarea></label><button class="btn btn-primary btn-small" data-action="review-save-match">Lưu rà soát đoạn</button></div><p class="field-help">Xác nhận hợp lệ điều chỉnh chỉ số còn cần xử lý, không xóa đoạn khớp hoặc đổi tỷ lệ gốc. Muốn bỏ cả phần nội dung khỏi mẫu số, dùng Loại trừ đoạn đang chọn.</p></details>`;
}

export function targetSelection(selection=window.getSelection()) {
  if (!selection || selection.isCollapsed || !selection.rangeCount) return null;
  const range=selection.getRangeAt(0),paper=document.querySelector('#marked-document');
  const parent=node=>node.nodeType===Node.ELEMENT_NODE ? node : node.parentElement;
  const start=parent(range.startContainer)?.closest('.reader-paragraph-content');
  const end=parent(range.endContainer)?.closest('.reader-paragraph-content');
  if (!start || !end || !paper?.contains(start) || !paper.contains(end)
      || parent(range.startContainer)?.closest('.inline-citation') || parent(range.endContainer)?.closest('.inline-citation')) return null;
  function offset(root,node,index) {
    const prefix=document.createRange();prefix.selectNodeContents(root);prefix.setEnd(node,index);
    const fragment=prefix.cloneContents();fragment.querySelectorAll('.inline-citation').forEach(el=>el.remove());
    return Number(root.dataset.start)+Array.from(fragment.textContent).length;
  }
  const startChar=offset(start,range.startContainer,range.startOffset),endChar=offset(end,range.endContainer,range.endOffset);
  return Number.isInteger(startChar) && Number.isInteger(endChar) && endChar>startChar ? {start_char:startChar,end_char:endChar} : null;
}

export function createReview({state,onUpdated}) {
  let saving=false,pending=null;
  async function send(payload) {
    if (saving || !state.check?.review) return;
    saving=true;const id=state.check.id;
    const buttons=[...document.querySelectorAll('[data-action^="review-"],#review-workspace input,#review-workspace textarea,#match-review-panel textarea,#match-review-panel select')].map(node=>[node,node.disabled]);buttons.forEach(([node])=>{node.disabled=true;});
    try {
      const result=await api('/checks/'+encodeURIComponent(id)+'/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({version:state.check.review.version,...payload})});
      if (state.check?.id===id && state.route==='/result/'+id) onUpdated(result);
      showToast('Đã lưu. Tỷ lệ gốc được giữ nguyên.');return result;
    } catch(error) {showToast(error.message,'error');throw error;}
    finally {saving=false;buttons.forEach(([node,disabled])=>{if(node.isConnected)node.disabled=disabled;});}
  }
  function excludeDialog(range) {
    const characters=Array.from(state.check.content);
    pending={...range,check_id:state.check.id};
    modal(`${modalHeading('KẾT QUẢ / LOẠI TRỪ','Xác nhận vùng loại trừ')}<div class="dialog-body"><p class="field-help">Hệ thống làm tròn vùng đã chọn theo biên từ. Vùng này vẫn xem được trong kết quả gốc.</p><blockquote class="exclusion-preview">${esc(characters.slice(range.start_char,Math.min(range.end_char,range.start_char+350)).join(''))}${range.end_char-range.start_char>350 ? '…' : ''}</blockquote><label class="input-label">Loại vùng<select id="exclusion-kind" class="field-control"><option value="manual">Vùng người dùng chọn</option><option value="citation">Trích dẫn đã xác nhận hợp lệ</option><option value="template">Nội dung mẫu</option><option value="references">Tài liệu tham khảo</option></select></label><label class="input-label">Lý do (bắt buộc)<textarea id="exclusion-reason" rows="3" maxlength="1000"></textarea></label></div><div class="dialog-actions"><button class="btn btn-secondary" data-action="close-modal">Hủy</button><button class="btn btn-primary" data-action="review-confirm-exclusion">Lưu vùng loại trừ</button></div>`);
  }
  async function history(page=1) {
    const id=state.check.id;
    const data=await api(`/checks/${encodeURIComponent(id)}/review/history?page=${page}`);
    const labels={created:'Khởi tạo',rules:'Đổi quy tắc',add_exclusion:'Thêm vùng loại trừ',set_exclusion:'Bật / tắt vùng loại trừ',match:'Rà soát đoạn khớp'};
    modal(`${modalHeading('KẾT QUẢ / NHẬT KÝ','Lịch sử loại trừ và rà soát')}<div class="dialog-body review-history-list">${data.items.map(item=>{
      const p=item.payload;
      return `<article><strong>Phiên bản ${num(item.version)} · ${esc(labels[item.action] || item.action)}</strong><small>${dateTime(item.created_at)}</small>${p.exclusion ? `<p>${esc(p.exclusion.reason)}</p>` : ''}${p.source_name ? `<p>${esc(p.source_name)} · ${esc(REVIEW_LABELS[p.old.status])} → ${esc(REVIEW_LABELS[p.new.status])}</p><p class="review-comment">${esc(p.new.comment)}</p>` : ''}${p.after ? `<p>Sau loại trừ: ${shown(p.after.adjusted.similarity)} · còn cần xử lý: ${shown(p.after.remaining.similarity)}</p>` : ''}${p.rules ? `<p>Tài liệu tham khảo: ${p.rules.references ? 'bật' : 'tắt'} · ${num(p.rules.templates?.length)} mẫu</p>` : ''}${typeof p.active==='boolean' ? `<p>Vùng loại trừ: ${p.active ? 'đang áp dụng' : 'đã khôi phục vào phép tính'}</p>` : ''}</article>`;
    }).join('') || '<p>Chưa có thay đổi được lưu.</p>'}</div><div class="dialog-actions"><button class="btn btn-secondary btn-small" data-action="review-history" data-page="${page-1}" ${page<=1 ? 'disabled' : ''}>Trước</button><span>${page} / ${Math.max(1,Math.ceil(data.total/data.limit))}</span><button class="btn btn-secondary btn-small" data-action="review-history" data-page="${page+1}" ${page*data.limit>=data.total ? 'disabled' : ''}>Sau</button><button class="btn btn-primary btn-small" data-action="close-modal">Đóng</button></div>`);
  }
  async function action(element) {
    const action=element.dataset.action;
    if (!action?.startsWith('review-')) return false;
    try {
      if (action==='review-save-rules') await send({action:'rules',rules:{references:document.querySelector('#review-exclude-references').checked,templates:document.querySelector('#review-template-lines').value.split('\n').map(v=>v.trim()).filter(Boolean)}});
      if (action==='review-save-match') {const match=state.check.matches.find(m=>m.id===state.selectedMatchId);if(match)await send({action:'match',match_id:match.id,status:document.querySelector('#match-review-status').value,comment:document.querySelector('#match-review-comment').value});}
      if (action==='review-exclude-match') {const match=state.check.matches.find(m=>m.id===state.selectedMatchId);if(match)excludeDialog({start_char:match.start_char,end_char:match.end_char});else showToast('Chọn một đoạn khớp trước.','error');}
      if (action==='review-exclude-selection') {const range=targetSelection();if(range)excludeDialog(range);else showToast('Bôi chọn chữ trong khung Tài liệu kiểm tra, không chọn ghi chú nguồn.','error');}
      if (action==='review-confirm-exclusion') {
        if (!pending || state.check.id!==pending.check_id) throw new Error('Kết quả đã thay đổi. Hãy chọn lại vùng.');
        const result=await send({action:'add_exclusion',exclusion:{start_char:pending.start_char,end_char:pending.end_char,kind:document.querySelector('#exclusion-kind').value,reason:document.querySelector('#exclusion-reason').value}});
        if(result){pending=null;closeModal();}
      }
      if (action==='review-reload') onUpdated(await api('/checks/'+encodeURIComponent(state.check.id)+'/review'));
      if (action==='review-history') await history(Number(element.dataset.page)||1);
    }catch(error){if(!saving && !error.status)showToast(error.message,'error');}
    return true;
  }
  async function change(element) {
    if (!element.dataset.exclusionId) return false;
    try {await send({action:'set_exclusion',id:element.dataset.exclusionId,active:element.checked});}
    catch {element.checked=!element.checked;}
    return true;
  }
  return {action,change};
}
