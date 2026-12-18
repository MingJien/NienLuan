import {api} from './api.js';
import {esc,num,percent,dateTime,modal,modalHeading,showToast,icon} from './ui.js';

export const REVIEW_LABELS={unreviewed:'Chưa rà soát',valid_citation:'Trích dẫn hợp lệ',template:'Nội dung mẫu',needs_changes:'Cần chỉnh sửa'};
const shown=value=>value==null ? '—' : percent(value);

export function renderRecheckStatus(review,remainingOnly=true) {
  if(!review?.recheck)return '';
  const run=review.recheck,s=run.summary;
  return `<div class="panel recheck-status" role="status"><div><strong>Đã kiểm tra lại lần ${num(run.round)}</strong><p>${run.current?`Đã áp dụng ${num(s.active_exclusions)} vùng loại trừ · còn ${num(s.adjusted.covered_words)} / ${num(s.adjusted.words)} từ trùng (${shown(s.adjusted.similarity)}).`:'Có thay đổi sau lần kiểm tra này. Bấm Kiểm tra lại để cập nhật kết quả tiếp theo.'}</p><small>Dùng tài liệu và nguồn đã lưu của lượt hiện tại. ${remainingOnly?'Đang xem phần trùng còn lại.':'Đang xem các đoạn trùng gốc.'}</small></div><button type="button" class="btn btn-secondary btn-small" data-action="review-toggle-original">${remainingOnly?'Xem các đoạn gốc':'Xem phần còn lại'}</button></div>`;
}

export function renderReviewPanel(review) {
  if (!review) return '';
  const s=review.summary;
  return `<div class="panel summary-metric result-score"><span class="summary-label">Tỷ lệ trùng gốc</span><strong>${shown(s.original.similarity)}</strong><p>${num(s.original.covered_words)} / ${num(s.original.words)} từ trùng</p><small>Kết quả đối chiếu ban đầu</small></div><div class="panel summary-metric"><span class="summary-label">Sau loại trừ</span><strong id="adjusted-score">${shown(s.adjusted.similarity)}</strong><p>Đã bỏ ${num(s.excluded_words)} từ khỏi phép tính</p><small>Điều chỉnh khi bạn loại trừ nội dung</small></div><div class="panel summary-metric"><span class="summary-label">Còn cần xử lý</span><strong id="remaining-score">${shown(s.remaining.similarity)}</strong><p>Đã rà soát ${num(s.reviewed_matches)} / ${num(s.total_matches)} đoạn</p><small>Phần trùng chưa được xác nhận hợp lệ</small></div>`;
}

export function renderReviewSettings(review) {
  if (!review) return '';
  const {summary:s,rules,exclusions}=review;
  return `<details id="review-settings" class="result-settings"><summary><span>${icon('sliders')} Loại trừ & lịch sử</span><small>${num(s.active_exclusions)} vùng đang áp dụng</small></summary><div class="review-body"><p class="review-explanation">Loại trừ thay đổi phần nội dung được tính. Đánh giá đoạn chỉ cập nhật phần còn cần xử lý. Tỷ lệ gốc luôn được giữ nguyên.</p>${s.note ? `<p class="method-warning">${esc(s.note)}</p>` : ''}
      <div class="review-settings-columns">
      <details id="review-rules" class="review-rules"><summary>Quy tắc loại trừ đã lưu</summary><label><input id="review-exclude-references" type="checkbox" ${rules.references ? 'checked' : ''}> Loại trừ mục tài liệu tham khảo nhận diện theo tiêu đề</label><label class="input-label" for="review-template-lines">Nội dung mẫu: mỗi dòng một cụm từ (4–256 từ, tối đa 12 mẫu)</label><textarea id="review-template-lines" rows="3" maxlength="24000">${esc((rules.templates || []).join('\n'))}</textarea><p>Tiêu đề ở đầu tài liệu có thể là mục lục nên không tự bỏ. Trích dẫn hợp lệ cần được người dùng rà soát hoặc chọn vùng thủ công.</p><button class="btn btn-primary btn-small" data-action="review-save-rules" ${s.compatible ? '' : 'disabled'}>Áp dụng quy tắc</button></details>
      <details id="review-exclusions" class="review-exclusion-details"><summary>Vùng đã loại trừ · ${num(exclusions.length)}</summary><div class="review-exclusion-list">${exclusions.length ? exclusions.map(item=>`<label class="exclusion-row"><input type="checkbox" data-exclusion-id="${esc(item.id)}" ${item.active ? 'checked' : ''} ${s.compatible ? '' : 'disabled'}><span><strong>${esc(item.location.label)} · ${esc(item.reason)}</strong><small>${esc(item.excerpt)}${item.excerpt.length>=200 ? '…' : ''}</small><em>${item.origin==='rule' ? 'Theo quy tắc' : 'Người dùng chọn'} · bỏ chọn để khôi phục</em></span></label>`).join('') : '<p class="field-help">Chưa có vùng loại trừ. Bôi chọn chữ ở khung tài liệu kiểm tra hoặc áp dụng quy tắc.</p>'}</div></details>
      </div>
      ${(review.notices || []).map(notice=>`<p class="field-help">${esc(notice)}</p>`).join('')}
      <div class="review-actions"><button class="btn btn-secondary btn-small" data-action="review-history" data-page="1">Lịch sử thay đổi</button><button class="btn btn-quiet btn-small" data-action="review-reload">Làm mới trạng thái</button><span class="field-help">Lần lưu ${num(review.version)}</span></div>
    </div></details>`;
}

export function renderMatchReview(match,open=false,compatible=true) {
  if (!match) return '';
  const entry=match.review || {status:'unreviewed',comment:''};
  return `<details class="selected-review-form" ${open ? 'open' : ''}><summary><span>${icon('file-check')} Đánh giá đoạn đang chọn</span><strong>${esc(REVIEW_LABELS[entry.status] || REVIEW_LABELS.unreviewed)}</strong></summary><div class="match-review-fields"><label>Đánh giá của bạn<select id="match-review-status">${Object.entries(REVIEW_LABELS).map(([key,label])=>`<option value="${key}" ${entry.status===key ? 'selected' : ''}>${label}</option>`).join('')}</select></label><label>Nhận xét<textarea id="match-review-comment" rows="2" maxlength="1000" placeholder="Ví dụ: đã dẫn nguồn đúng / cần bổ sung nguồn...">${esc(entry.comment)}</textarea></label><button class="btn btn-primary btn-small" data-action="review-save-match">Lưu đánh giá</button></div><div class="selected-review-footer"><p class="field-help">Đánh giá không làm thay đổi tỷ lệ trùng gốc.</p><button class="btn btn-secondary btn-small" data-action="review-exclude-match" ${compatible?'':'disabled'}>Loại trừ cả đoạn này</button></div></details>`;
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
  let saving=false,picked=null,selectionFrame=0;
  function hideSelection(){picked=null;const bar=document.querySelector('#selection-toolbar');if(bar)bar.hidden=true;}
  function showSelection(){
    selectionFrame=0;
    const bar=document.querySelector('#selection-toolbar'),paper=document.querySelector('#marked-document');
    if(!bar||!paper||saving||state.route!=='/result/'+state.check?.id||!state.check?.review?.summary.compatible){hideSelection();return;}
    const selection=window.getSelection(),range=targetSelection(selection);
    if(!range||!/[\p{L}\p{N}]/u.test(selection.toString())){
      if(!bar.contains(document.activeElement))hideSelection();return;
    }
    const bounds=paper.getBoundingClientRect();
    const rects=[...selection.getRangeAt(0).getClientRects()].filter(rect=>rect.width&&rect.height
      &&rect.bottom>Math.max(0,bounds.top)&&rect.top<Math.min(innerHeight,bounds.bottom)
      &&rect.right>bounds.left&&rect.left<bounds.right);
    if(!rects.length){hideSelection();return;}
    picked={...range,id:state.check.id};
    const overlapping=state.check.review.exclusions.some(item=>item.active&&item.end_char>range.start_char&&item.start_char<range.end_char);
    bar.querySelector('[data-action="review-restore-selection"]').disabled=!overlapping;
    bar.querySelector('[data-action="review-exclude-selection"]').disabled=false;
    bar.hidden=false;
    const size=bar.getBoundingClientRect(),anchor=rects.at(-1),margin=8;
    const left=Math.max(margin,Math.min(innerWidth-size.width-margin,(anchor.left+anchor.right-size.width)/2));
    const below=anchor.bottom+margin;
    const top=below+size.height<=Math.min(innerHeight,bounds.bottom)-margin?below:anchor.top-size.height-margin;
    bar.style.left=left+'px';bar.style.top=Math.max(margin,Math.min(innerHeight-size.height-margin,top))+'px';
  }
  function scheduleSelection(){if(!selectionFrame)selectionFrame=requestAnimationFrame(showSelection);}
  document.addEventListener('selectionchange',scheduleSelection);
  document.addEventListener('pointerup',scheduleSelection);
  document.addEventListener('keyup',event=>{if(event.key!=='Escape')scheduleSelection();});
  document.addEventListener('scroll',scheduleSelection,true);
  window.addEventListener('resize',scheduleSelection);
  window.addEventListener('hashchange',hideSelection);
  document.addEventListener('pointerdown',event=>{
    if(event.target.closest('#selection-toolbar'))event.preventDefault();
    else if(!event.target.closest('#marked-document'))hideSelection();
  });
  document.addEventListener('keydown',event=>{if(event.key==='Escape')hideSelection();});
  async function send(payload) {
    if (saving || !state.check?.review) return;
    saving=true;hideSelection();const id=state.check.id;
    const buttons=[...document.querySelectorAll('[data-action^="review-"],#review-settings-panel input,#review-settings-panel textarea,#match-review-panel textarea,#match-review-panel select')].map(node=>[node,node.disabled]);buttons.forEach(([node])=>{node.disabled=true;});
    try {
      const result=await api('/checks/'+encodeURIComponent(id)+'/review',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({version:state.check.review.version,...payload})});
      if (state.check?.id===id && state.route==='/result/'+id) onUpdated(result);
      showToast(payload.action==='recheck'?'Đã kiểm tra lại trên phần còn lại sau loại trừ.':'Đã lưu. Tỷ lệ gốc được giữ nguyên.');return result;
    } catch(error) {showToast(error.message,'error');throw error;}
    finally {saving=false;buttons.forEach(([node,disabled])=>{if(node.isConnected)node.disabled=disabled;});scheduleSelection();}
  }
  async function excludeRange(range) {
    await send({action:'add_exclusion',exclusion:{start_char:range.start_char,end_char:range.end_char}});
  }
  async function history(page=1) {
    const id=state.check.id;
    const data=await api(`/checks/${encodeURIComponent(id)}/review/history?page=${page}`);
    const labels={created:'Khởi tạo',rules:'Đổi quy tắc',add_exclusion:'Thêm vùng loại trừ',restore_range:'Thêm vùng đã chọn vào vùng quét',set_exclusion:'Bật / tắt vùng loại trừ',match:'Rà soát đoạn khớp',recheck:'Kiểm tra lại sau loại trừ'};
    modal(`${modalHeading('KẾT QUẢ / NHẬT KÝ','Lịch sử loại trừ và rà soát')}<div class="dialog-body review-history-list">${data.items.map(item=>{
      const p=item.payload;
      return `<article><strong>Phiên bản ${num(item.version)} · ${esc(labels[item.action] || item.action)}</strong><small>${dateTime(item.created_at)}</small>${p.exclusion ? `<p>${esc(p.exclusion.reason)}</p>` : ''}${p.source_name ? `<p>${esc(p.source_name)} · ${esc(REVIEW_LABELS[p.old.status])} → ${esc(REVIEW_LABELS[p.new.status])}</p><p class="review-comment">${esc(p.new.comment)}</p>` : ''}${p.after ? `<p>Sau loại trừ: ${shown(p.after.adjusted.similarity)} · còn cần xử lý: ${shown(p.after.remaining.similarity)}</p>` : ''}${p.rules ? `<p>Tài liệu tham khảo: ${p.rules.references ? 'bật' : 'tắt'} · ${num(p.rules.templates?.length)} mẫu</p>` : ''}${typeof p.active==='boolean' ? `<p>Vùng loại trừ: ${p.active ? 'đang áp dụng' : 'đã khôi phục vào phép tính'}</p>` : ''}</article>`;
    }).join('') || '<p>Chưa có thay đổi được lưu.</p>'}</div><div class="dialog-actions"><button class="btn btn-secondary btn-small" data-action="review-history" data-page="${page-1}" ${page<=1 ? 'disabled' : ''}>Trước</button><span>${page} / ${Math.max(1,Math.ceil(data.total/data.limit))}</span><button class="btn btn-secondary btn-small" data-action="review-history" data-page="${page+1}" ${page*data.limit>=data.total ? 'disabled' : ''}>Sau</button><button class="btn btn-primary btn-small" data-action="close-modal">Đóng</button></div>`);
  }
  async function action(element) {
    const action=element.dataset.action;
    if (!action?.startsWith('review-')) return false;
    try {
      if (action==='review-recheck') await send({action:'recheck'});
      if (action==='review-toggle-original') {state.remainingOnly=!state.remainingOnly;onUpdated(state.check.review);}
      if (action==='review-save-rules') await send({action:'rules',rules:{references:document.querySelector('#review-exclude-references').checked,templates:document.querySelector('#review-template-lines').value.split('\n').map(v=>v.trim()).filter(Boolean)}});
      if (action==='review-save-match') {const match=state.check.matches.find(m=>m.id===state.selectedMatchId);if(match)await send({action:'match',match_id:match.id,status:document.querySelector('#match-review-status').value,comment:document.querySelector('#match-review-comment').value});}
      if (action==='review-exclude-match') {const match=state.check.matches.find(m=>m.id===state.selectedMatchId);if(match)await excludeRange({start_char:match.start_char,end_char:match.end_char});else showToast('Chọn một đoạn khớp trước.','error');}
      if (action==='review-exclude-selection'||action==='review-restore-selection') {
        const range=picked?.id===state.check?.id?picked:targetSelection();
        if(range){
          if(action==='review-restore-selection')await send({action:'restore_range',range:{start_char:range.start_char,end_char:range.end_char}});
          else await excludeRange(range);
        }else showToast('Bôi chọn chữ trong khung Tài liệu kiểm tra, không chọn ghi chú nguồn.','error');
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
