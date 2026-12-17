import {esc} from './ui.js';
export const canPublishDirectly = item => globalThis.document?.body?.dataset.role==='admin'&&(!item||item.uploader_id===globalThis.document?.body?.dataset.userId);
export function publicationTargetField(collections,document=null,visible=false) {
  if(!canPublishDirectly(document))return '';
  const shared=collections.filter(collection=>collection.is_shared!==false);
  const chosen=document?.published_collection_id||(shared.length===1?shared[0].id:'');
  return `<div class="publication-target" ${visible?'':'hidden'}><label class="input-label" for="public-collection-id">Kho chung đích</label><select class="field-control" id="public-collection-id" name="public_collection_id"><option value="">Chọn kho chung</option>${shared.map(collection=>`<option value="${esc(collection.id)}" ${collection.id===chosen?'selected':''}>${esc(collection.name)}</option>`).join('')}</select><p class="field-help">${shared.length?'Xác nhận để công khai ngay, không cần tự duyệt.':'Chưa có kho chung. Hãy tạo kho chung tại Kho tài liệu trước khi công khai.'}</p></div>`;
}
export function confirmPublication(collections) {
  const identifier=document.querySelector('#public-collection-id')?.value;
  const collection=collections.find(item=>item.id===identifier&&item.is_shared!==false);
  if(!collection)throw new Error('Chọn kho chung trước khi xác nhận công khai tài liệu.');
  return window.confirm(`Bạn có chắc muốn chuyển tài liệu sang công khai trong kho “${collection.name}”? Các tài khoản khác sẽ xem và sử dụng được tài liệu ngay.`);
}

export const PUBLICATION_LABELS = {private:'Riêng tư', pending:'Chờ duyệt', approved:'Đã công khai', rejected:'Bị từ chối'};
export function documentOrigin(document) {
  if (!document.is_shared && !document.published_collection_id && !document.is_shared_source) return '';
  const uploader = document.uploader_name || document.uploader_username || 'Chưa xác định';
  return `<small class="document-origin">Kho gốc: ${esc(document.origin_collection_name || document.collection_name)}<br>Người tải: ${esc(uploader)}${document.uploader_username?' (@'+esc(document.uploader_username)+')':''}</small>`;
}
export function publicationBadge(document) {
  const status = document.publication_status || 'private';
  return `<span class="publication-badge status-${esc(status)}">${esc(PUBLICATION_LABELS[status] || status)}</span>`;
}
export function visibilityField(value='private', id='document-visibility') {
  return `<label class="input-label" for="${id}">Phạm vi tài liệu</label><select class="field-control" id="${id}"><option value="private" ${value==='private'?'selected':''}>Riêng tư</option><option value="public" ${value==='public'?'selected':''}>Công khai</option></select><p class="field-help">${globalThis.document?.body?.dataset.role==='admin'?'Tài liệu của bạn được công khai ngay sau khi xác nhận.':'Tài liệu công khai cần quản trị viên duyệt trước khi vào kho chung.'}</p>`;
}
