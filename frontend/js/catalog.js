import {api, uploadForm} from './api.js';
import {esc, icon, num, formatBytes, dateTime, shortDate, fileIcon, header, empty, modal, closeModal, modalHeading, showToast} from './ui.js';
import {updateScanProgress} from './scan-progress.js';
import {publicationBadge,visibilityField,documentOrigin,canPublishDirectly,publicationTargetField,confirmPublication} from './publication.js';
import {API_ROOT} from './api.js';

const json = (method, data) => ({method, headers:{'Content-Type':'application/json'}, body:JSON.stringify(data)});
const accept = '.txt,.docx,.pdf,.png,.jpg,.jpeg';

export function createCatalog({state, render, refresh}) {
  let editingDocument=null;
  let collections = [], files = [], details = [], step = 1, saving = false, uploadCollectionId = '', uploadVisibility = 'private', view = '';
  const options = (selected, allowShared = true) => '<option value="">— Bắt buộc chọn kho —</option>' + collections.filter(c=>c.can_write !== false && (allowShared || !c.is_shared || c.id===selected)).map(c => `<option value="${esc(c.id)}" ${c.id === selected ? 'selected' : ''}>${esc(c.name)} (${num(c.document_count)} tài liệu)</option>`).join('');
  async function loadCollections() {collections = (await api('/collections')).items;}
  function updateUploadCollections() {
    if (!collections.some(c => c.id === uploadCollectionId && c.can_write !== false)) uploadCollectionId = '';
    const select = document.querySelector('#upload-collection');
    if (select) {select.innerHTML = options(uploadCollectionId);select.value = uploadCollectionId;}
    updateFiles();
  }
  const fields = (data = {}, index = 0) => `<div class="metadata-grid" data-file-meta="${index}">
    <label>Tên hiển thị<input data-meta="title" maxlength="255" value="${esc(data.title || '')}"></label>
    <label>Tác giả<input data-meta="author" maxlength="255" value="${esc(data.author || '')}"></label>
    <label>Năm xuất bản<input data-meta="publication_year" type="number" min="1000" max="2100" value="${esc(data.publication_year || '')}"></label>
    <label>Nhãn (ngăn bằng dấu phẩy)<input data-meta="tags" maxlength="1000" value="${esc((data.tags || []).join(', '))}"></label>
    <label class="metadata-wide">Mô tả<textarea data-meta="description" maxlength="4000" rows="3">${esc(data.description || '')}</textarea></label></div>`;
  function readFields() {
    return [...document.querySelectorAll('[data-file-meta]')].map(root => {
      const values = Object.fromEntries([...root.querySelectorAll('[data-meta]')].map(input => [input.dataset.meta, input.value]));
      values.tags = values.tags.split(',').map(value => value.trim()).filter(Boolean);
      return values;
    });
  }
  function table(data) {
    if (!data.items.length) return empty('layers', 'Chưa có tài liệu phù hợp', 'Chọn kho khác, đổi từ khóa hoặc thêm tài liệu mới.', '<button class="btn btn-primary" data-action="open-upload">Thêm tài liệu</button>');
    return `<div class="table-wrap"><table class="data-table"><thead><tr><th>TÀI LIỆU / KHO</th><th>SỐ TỪ / ẢNH</th><th>DUNG LƯỢNG</th><th>NGÀY THÊM</th><th>THAO TÁC</th></tr></thead><tbody>${data.items.map(d => `<tr><td><span class="name-cell">${fileIcon(d.file_type)}<span class="catalog-name"><strong title="${esc(d.title || d.filename)}">${esc(d.title || d.filename)}</strong><small title="${esc(d.filename)}">${esc(d.collection_name)} · ${esc(d.filename)}</small>${publicationBadge(d)}${documentOrigin(d)}</span></span></td><td>${num(d.word_count)} từ<br><small>${num(d.extraction?.image_count)} ảnh · ${num(d.extraction?.ocr_units)} lượt OCR</small></td><td>${formatBytes(d.size_bytes)}</td><td>${shortDate(d.created_at)}</td><td><div class="row-actions"><button class="table-tool" data-action="view-document" data-id="${esc(d.id)}" title="Xem tài liệu" aria-label="Xem tài liệu">${icon('eye')}</button>${d.can_view_history?`<button class="table-tool" data-action="doc-history-open" data-id="${esc(d.id)}" data-admin="${document.body.dataset.role==='admin'?'1':'0'}" title="Phiên bản & nhật ký" aria-label="Lịch sử tài liệu">${icon('clock')}</button>`:''}<a class="table-tool" href="${API_ROOT}/documents/${encodeURIComponent(d.id)}/download${d.original_available?'':'?format=text'}" title="${d.original_available?'Tải tệp gốc':'Tải chữ trích xuất'}" aria-label="Tải tài liệu">${icon('download')}</a><button class="table-tool" data-action="edit-document" data-id="${esc(d.id)}" ${d.can_write === false ? 'disabled' : ''} title="Sửa thông tin / chuyển kho" aria-label="Sửa thông tin / chuyển kho">${icon('sliders')}</button><button class="table-tool danger" data-action="delete-document" data-id="${esc(d.id)}" ${d.can_write === false ? 'disabled' : ''} data-name="${esc(d.filename)}" title="Xóa tài liệu" aria-label="Xóa tài liệu">${icon('trash')}</button></div></td></tr>`).join('')}</tbody></table></div>`;
  }
  async function show(version) {
    const [data] = await Promise.all([api(`/documents?page=${state.documentPage}&limit=20&view=${encodeURIComponent(view)}&q=${encodeURIComponent(state.documentSearch)}&collection_id=${encodeURIComponent(state.collectionId || '')}`), loadCollections()]);
    const selected = collections.find(c => c.id === state.collectionId);
    const pages = Math.max(1, Math.ceil(data.total/data.limit));
    render(version, `${header('THƯ VIỆN / 02', 'Kho tài liệu.', 'Mỗi tài liệu thuộc một kho. Chọn kho để xem, bổ sung thông tin hoặc chuyển tài liệu sang kho khác.', '<button class="btn btn-secondary" data-action="new-collection">Tạo kho</button><button class="btn btn-primary" data-action="open-upload">' + icon('upload') + ' Thêm tài liệu</button>')}
      <details id="library-collections" class="panel ui-group collection-group" data-ui-group open><summary>Kho tài liệu <small>${num(collections.length)} kho</small></summary><div class="collection-grid"><button class="collection-card ${!state.collectionId ? 'active' : ''}" data-action="filter-collection" data-id=""><strong>Tất cả kho</strong><span>Kho cá nhân và tài liệu đã duyệt</span></button>${collections.map(c => `<div class="collection-card ${state.collectionId === c.id ? 'active' : ''}"><button class="collection-choice" data-action="filter-collection" data-id="${esc(c.id)}" title="${esc(c.description || c.name)}"><strong>${esc(c.name)}${c.is_shared ? ' · Dùng chung' : ''}</strong><span>${num(c.document_count)} tài liệu · ${num(c.word_count)} từ</span></button><button class="table-tool" data-action="edit-collection" data-id="${esc(c.id)}" ${c.can_write === false ? 'disabled' : ''} title="Sửa kho" aria-label="Sửa kho ${esc(c.name)}">${icon('sliders')}</button></div>`).join('')}</div></details>
      <div class="toolbar"><label class="catalog-view-label">Phạm vi<select id="catalog-view"><option value="" ${view===''?'selected':''}>Tất cả được phép xem</option><option value="mine" ${view==='mine'?'selected':''}>Tài liệu của tôi</option><option value="shared" ${view==='shared'?'selected':''}>Đã duyệt vào kho chung</option></select></label><label class="search-field">${icon('search')}<input id="document-search" placeholder="Tìm tên, tác giả, mô tả hoặc nhãn..." value="${esc(state.documentSearch)}" autocomplete="off"></label><span class="toolbar-meta">${esc(selected?.name || 'Tất cả kho')} · ${num(data.total)} tài liệu</span></div>
      <section class="panel" id="library-results">${table(data)}<div class="pager"><span>${num(data.total)} tài liệu · trang ${data.page}/${pages}</span><div class="pager-controls"><button data-action="page-documents" data-page="${data.page - 1}" ${data.page <= 1 ? 'disabled' : ''}>Trước</button><button data-action="page-documents" data-page="${data.page + 1}" ${data.page >= pages ? 'disabled' : ''}>Sau</button></div></div></section>`);
  }
  async function uploadDialog() {
    await loadCollections();files = [];details = [];step = 1;saving = false;uploadVisibility='private';uploadCollectionId = state.collectionId || '';drawUpload();
  }
  function drawUpload() {
    const fileStep = `<div class="dropzone" id="library-drop"><input type="file" id="library-file-input" multiple accept="${accept}" aria-label="Chọn các tài liệu nguồn"><span class="upload-glyph">${icon('upload')}</span><strong>Kéo thả hoặc chọn các tài liệu</strong><p>TXT, DOCX, PDF scan, PNG hoặc JPG</p><small>TỐI ĐA 12 TỆP · 6 MB / TỆP · TỔNG 22 MB</small></div><div class="selected-files" id="selected-files"></div>`;
    const groupStep = `<label class="input-label" for="upload-collection">Kho lưu tài liệu <span class="required-note">(bắt buộc)</span></label><select id="upload-collection" class="field-control" required>${options(uploadCollectionId)}</select><button class="btn btn-quiet btn-small" data-action="refresh-upload-collections">${icon('reset')} Làm mới danh sách kho</button>
      ${visibilityField(uploadVisibility,'upload-visibility')}${publicationTargetField(collections,null,uploadVisibility==='public')}<details class="inline-collection" ${collections.length ? '' : 'open'}><summary>Chưa có kho phù hợp? Tạo kho mới</summary><label>Tên kho<input id="inline-collection-name" maxlength="120" placeholder="Ví dụ: Báo cáo CNTT"></label><label>Mô tả kho<textarea id="inline-collection-description" rows="2" maxlength="2000"></textarea></label><button class="btn btn-secondary btn-small" data-action="create-inline-collection">Tạo và chọn kho</button></details>
      <p class="field-help">Thông tin bổ sung có thể để trống và sửa sau. OCR tiếng Việt/Anh và đối chiếu ảnh được xử lý tại máy.</p>
      <div class="upload-metadata-list">${files.map((file,index) => `<details class="file-metadata" ${files.length === 1 ? 'open' : ''}><summary title="${esc(file.name)}">${esc(file.name)} · ${formatBytes(file.size)}</summary>${fields(details[index] || {title:file.name},index)}</details>`).join('')}</div><div id="upload-status" role="status"></div>`;
    const wizard = `<ol class="wizard-steps" aria-label="Các bước thêm tài liệu"><li class="${step === 1 ? 'is-active' : 'is-done'}"><span>1</span>Chọn tệp</li><li class="${step === 2 ? 'is-active' : ''}"><span>2</span>Chọn kho & thông tin</li></ol>`;
    modal(`${modalHeading('THÊM TÀI LIỆU / ' + step + ' TRÊN 2', step === 1 ? '1. Chọn tệp tài liệu' : '2. Chọn kho và thông tin')}<div class="dialog-body">${wizard}${step === 1 ? fileStep : groupStep}</div><div class="dialog-actions"><button class="btn btn-secondary" data-action="${step === 1 ? 'close-modal' : 'upload-back'}">${step === 1 ? 'Hủy' : 'Quay lại'}</button>${step === 1 ? '<button class="btn btn-primary" id="upload-next" data-action="upload-next">Tiếp tục: chọn kho</button>' : '<button class="btn btn-primary" id="save-upload" data-action="save-upload">Lưu vào kho</button>'}</div>`);
    updateFiles();
  }
  function updateFiles() {
    const box = document.querySelector('#selected-files');
    if (box) box.innerHTML = files.length ? `<strong>Đã chọn ${files.length} tệp</strong><ul>${files.map(file => `<li>${esc(file.name)} (${formatBytes(file.size)})</li>`).join('')}</ul>` : 'Chưa chọn tệp nào.';
    const visibilityInput=document.querySelector('#upload-visibility');
    if(visibilityInput){const shared=collections.find(c=>c.id===document.querySelector('#upload-collection')?.value)?.is_shared;visibilityInput.querySelector('[value=private]').disabled=!!shared;if(shared){visibilityInput.value='public';uploadVisibility='public';}}
    const target=document.querySelector('.publication-target');if(target)target.hidden=uploadVisibility!=='public';
    const next = document.querySelector('#upload-next');if (next) next.disabled = !files.length;
    const save = document.querySelector('#save-upload');if (save) save.disabled = saving || !document.querySelector('#upload-collection')?.value;
  }
  function setFiles(next) {
    if (saving) return;
    const invalid = next.length > 12 || next.some(f => !/\.(txt|docx|pdf|png|jpe?g)$/i.test(f.name) || f.size > 6*1024*1024) || next.reduce((sum,f)=>sum+f.size,0)>22*1024*1024;
    if (invalid) {showToast('Chọn tối đa 12 tệp TXT/DOCX/PDF/PNG/JPG, mỗi tệp 6 MB, tổng tối đa 22 MB.','error');return;}
    files = next;details = [];updateFiles();
  }
  async function documentDialog(id, edit = false) {
    const [d] = await Promise.all([api('/documents/' + encodeURIComponent(id)), loadCollections()]);
    if (edit) {
      editingDocument=d;
      modal(`${modalHeading('THƯ VIỆN / THÔNG TIN', 'Sửa thông tin tài liệu')}<div class="dialog-body"><p class="field-help">${esc(d.filename)}</p><label class="input-label" for="edit-document-collection">Kho lưu (bắt buộc)</label><select class="field-control" id="edit-document-collection">${options(d.collection_id,false)}</select>${visibilityField(d.visibility)}${publicationTargetField(collections,d,d.visibility==='public')}${fields(d)}</div><div class="dialog-actions"><button class="btn btn-secondary" data-action="close-modal">Hủy</button><button class="btn btn-primary" data-action="save-document-meta" data-id="${esc(id)}">Lưu thông tin</button></div>`);
      return;
    }
    modal(`${modalHeading('THƯ VIỆN / CHI TIẾT',esc(d.title || d.filename))}<div class="dialog-body"><div class="document-info"><p><b>Kho:</b> ${esc(d.collection_name)}</p>${documentOrigin(d)}<p><b>Người tải:</b> ${esc(d.uploader_name)}${d.uploader_username?' (@'+esc(d.uploader_username)+')':''} · ${d.uploader_role==='admin'?'Quản trị viên':'Người dùng'}</p><p><b>Phạm vi:</b> ${d.visibility==='public'?'Yêu cầu công khai':'Riêng tư'} · ${publicationBadge(d)}</p>${d.review_note?`<p><b>Ghi chú duyệt:</b> ${esc(d.review_note)}</p>`:''}<p><b>Tệp:</b> ${esc(d.filename)} · ${formatBytes(d.size_bytes)} · ${num(d.word_count)} từ</p><p><b>Tác giả:</b> ${esc(d.author || 'Chưa bổ sung')} · <b>Năm:</b> ${esc(d.publication_year || '—')}</p><p><b>Nhãn:</b> ${esc(d.tags.join(', ') || '—')}</p><p class="document-description">${esc(d.description || '')}</p></div><p class="field-help">${num(d.extraction?.ocr_units)} lượt OCR · ${num(d.images?.length)} ảnh đã phân tích${d.extraction?.version ? '' : ' · Dữ liệu cũ: tải lại tệp gốc vào cùng kho để bổ sung OCR/ảnh'}</p>${(d.extraction?.warnings || []).map(w=>`<p class="method-warning">${esc(w)}</p>`).join('')}<div class="document-downloads">${d.original_available?`<a class="btn btn-secondary btn-small" href="${API_ROOT}/documents/${encodeURIComponent(d.id)}/download">Tải tệp gốc</a>`:'<p class="field-help">Tài liệu cũ chưa lưu tệp gốc; có thể tải bản chữ trích xuất.</p>'}<a class="btn btn-secondary btn-small" href="${API_ROOT}/documents/${encodeURIComponent(d.id)}/download?format=text">Tải chữ trích xuất (.txt)</a></div><div class="input-label">Nội dung đã trích xuất (gồm chữ OCR)</div><div class="document-preview">${esc(d.content || 'Không nhận diện được chữ. Tài liệu được dùng để đối chiếu hình ảnh.')}</div>${d.images?.length ? `<div class="media-gallery">${d.images.map(a=>`<figure><img src="${esc(a.thumbnail)}" alt="${esc(a.label)}" loading="lazy"><figcaption>${esc(a.label)}</figcaption></figure>`).join('')}</div>` : ''}<div class="detail-hash">SHA-256: ${esc(d.sha256)}<br>Đã thêm: ${dateTime(d.created_at)}</div></div><div class="dialog-actions">${d.can_view_history?`<button class="btn btn-secondary" data-action="doc-history-open" data-id="${esc(d.id)}" data-admin="${document.body.dataset.role==='admin'?'1':'0'}">Phiên bản & nhật ký</button>`:''}<button class="btn btn-secondary" data-action="close-modal">Đóng</button><button class="btn btn-primary" data-action="edit-document" data-id="${esc(id)}">Sửa thông tin / chuyển kho</button></div>`);
  }
  function collectionDialog(id) {
    const c = collections.find(c=>c.id===id);
    modal(`${modalHeading('PHÂN NHÓM / KHO',c ? 'Sửa kho tài liệu' : 'Tạo kho tài liệu')}<div class="dialog-body metadata-grid"><label class="metadata-wide">Tên kho (bắt buộc)<input id="collection-name" maxlength="120" value="${esc(c?.name || '')}"></label>${!c && document.body.dataset.role === 'admin' ? '<label class="metadata-wide account-checkbox"><input type="checkbox" id="collection-shared"> Kho dùng chung · mọi tài khoản được đọc và đối chiếu</label>' : ''}<label class="metadata-wide">Mô tả<textarea id="collection-description" maxlength="2000" rows="3">${esc(c?.description || '')}</textarea></label>${c ? '<p class="field-help">Chỉ xóa được kho trống; tài liệu có thể chuyển kho trong phần Sửa thông tin.</p>' : ''}</div><div class="dialog-actions">${c ? `<button class="btn btn-danger" data-action="delete-collection" data-id="${esc(c.id)}">Xóa kho trống</button>` : ''}<button class="btn btn-secondary" data-action="close-modal">Hủy</button><button class="btn btn-primary" data-action="save-collection" data-id="${esc(c?.id || '')}">Lưu kho</button></div>`);
  }
  async function action(element) {
    const action = element.dataset.action, id = element.dataset.id;
    const actions = ['open-upload','upload-next','upload-back','save-upload','create-inline-collection','refresh-upload-collections','view-document','edit-document','save-document-meta','new-collection','edit-collection','save-collection','delete-collection','filter-collection'];
    if (!actions.includes(action)) return false;
    try {
      if (action === 'open-upload') await uploadDialog();
      if (action === 'upload-next' && files.length) {
        element.disabled = true;
        await loadCollections();
        if (!collections.some(c => c.id === uploadCollectionId && c.can_write !== false)) uploadCollectionId = '';
        step = 2;drawUpload();
      }
      if (action === 'upload-back') {details = readFields();step = 1;drawUpload();}
      if (action === 'refresh-upload-collections') {
        element.disabled = true;
        await loadCollections();updateUploadCollections();element.disabled = false;
        showToast('Đã cập nhật danh sách kho.');
      }
      if (action === 'create-inline-collection') {
        element.disabled = true;
        const created = await api('/collections', json('POST',{name:document.querySelector('#inline-collection-name').value, description:document.querySelector('#inline-collection-description').value}));
        collections = [...collections.filter(c => c.id !== created.id), created].sort((a,b) => a.name.localeCompare(b.name,'vi'));
        uploadCollectionId = created.id;updateUploadCollections();
        document.querySelector('.inline-collection').open = false;element.disabled = false;showToast('Đã tạo và chọn kho.');
      }
      if (action === 'save-upload' && !saving) {
        const collectionId = document.querySelector('#upload-collection').value;
        if (!collectionId) {showToast('Bắt buộc chọn kho trước khi lưu.','error');return true;}
        const direct=canPublishDirectly()&&uploadVisibility==='public';
        if(direct&&!confirmPublication(collections))return true;
        const publicCollectionId=document.querySelector('#public-collection-id')?.value||'';
        const metadata = readFields();saving = true;
        document.querySelectorAll('.dialog input,.dialog textarea,.dialog select,.dialog button').forEach(el=>{el.disabled=true;});
        element.innerHTML = '<span class="spinner"></span> Đang đọc / OCR và lưu...';
        const status = document.querySelector('#upload-status');
        updateScanProgress(status, {indeterminate:true, label:'Đang đọc / OCR và lưu tài liệu vào kho'});
        status.scrollIntoView({block:'nearest',behavior:'smooth'});
        const result = await api('/documents', {method:'POST',body:uploadForm('files',files,{collection_id:collectionId, visibility:uploadVisibility, public_collection_id:publicCollectionId, metadata:JSON.stringify(metadata)})});
        saving = false;closeModal();showToast(`Đã thêm / cập nhật ${result.added.length} tài liệu. ${result.skipped.length} tệp đã có trong kho.${uploadVisibility==='public'?(direct?' Tài liệu đã được công khai vào kho chung.':' Tài liệu công khai đang chờ duyệt.'):''}`);
        state.documentPage = 1;state.documentSearch = '';state.collectionId = uploadVisibility==='public'?'':collectionId;view=uploadVisibility==='public'?'mine':'';refresh('/library');
      }
      if (action === 'view-document' || action === 'edit-document') await documentDialog(id, action === 'edit-document');
      if (action === 'save-document-meta') {
        const visibility=document.querySelector('#document-visibility').value;
        if(canPublishDirectly(editingDocument)&&visibility==='public'&&!confirmPublication(collections))return true;
        element.disabled = true;
        await api('/documents/' + encodeURIComponent(id),json('PATCH',{...readFields()[0],collection_id:document.querySelector('#edit-document-collection').value,visibility,
          revision:editingDocument.revision,public_collection_id:document.querySelector('#public-collection-id')?.value||''}));
        closeModal();showToast('Đã cập nhật thông tin và kho lưu.');refresh('/library');
      }
      if (action === 'new-collection' || action === 'edit-collection') {await loadCollections();collectionDialog(id);}
      if (action === 'save-collection') {
        element.disabled = true;
        const saved = await api('/collections' + (id ? '/' + encodeURIComponent(id) : ''),json(id ? 'PATCH' : 'POST',{name:document.querySelector('#collection-name').value, description:document.querySelector('#collection-description').value,...(!id ? {is_shared:!!document.querySelector('#collection-shared')?.checked} : {})}));
        state.collectionId = saved.id;state.documentPage = 1;state.documentSearch = '';view = '';
        closeModal();showToast('Đã lưu kho tài liệu.');refresh('/library');
      }
      if (action === 'delete-collection') {
        if (!confirm('Xóa kho trống này?')) return true;
        await api('/collections/' + encodeURIComponent(id),{method:'DELETE'});
        if (state.collectionId === id) state.collectionId = '';
        closeModal();showToast('Đã xóa kho trống.');refresh('/library');
      }
      if (action === 'filter-collection') {view='';state.collectionId = id;state.documentPage = 1;refresh('/library');}
    } catch (error) {
      saving = false;element.disabled = false;
      if (action === 'save-upload') {document.querySelectorAll('.dialog input,.dialog textarea,.dialog select,.dialog button').forEach(el=>{el.disabled=false;});element.textContent='Thử lưu lại';document.querySelector('#upload-status')?.replaceChildren();updateFiles();}
      showToast(error.message,'error');
    }
    return true;
  }
  function change(input) {
    if(input.id==='upload-visibility'){uploadVisibility=input.value;const target=document.querySelector('.publication-target');if(target)target.hidden=input.value!=='public';return true;}
    if(input.id==='document-visibility'){const target=document.querySelector('.publication-target');if(target)target.hidden=input.value!=='public';return true;}
    if(input.id==='catalog-view'){view=input.value;state.collectionId='';state.documentPage=1;refresh('/library');return true;}
    if (input.id === 'library-file-input') {setFiles([...input.files]);return true;}
    if (input.id === 'upload-collection') {uploadCollectionId = input.value;updateFiles();return true;}
    return false;
  }
  return {show, action, change, setFiles, openDocument:documentDialog};
}
