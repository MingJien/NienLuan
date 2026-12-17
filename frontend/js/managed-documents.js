import {API_ROOT,api,uploadForm} from './api.js';
import {identity} from './account.js';
import {PUBLICATION_LABELS,publicationBadge,canPublishDirectly,publicationTargetField,confirmPublication} from './publication.js';
import {esc,header,num,formatBytes,dateTime,modal,modalHeading,closeModal,showToast} from './ui.js';

const json = (method,body) => ({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
const roleName = role => role==='admin'?'Quản trị viên':'Người dùng';

export function createManagedDocuments({state,render,refresh}) {
  let role='',status='',visibility='',query='',page=1,data=null,current=null,searchTimer;
  const endpoint = id => `/admin/documents/${encodeURIComponent(id)}`;
  const downloads = document => `<div class="document-downloads">${document.original_available ? `<a class="btn btn-secondary btn-small" href="${API_ROOT}${endpoint(document.id)}/download">Tải tệp gốc</a>` : '<span class="field-help">Tài liệu cũ chưa lưu tệp gốc. Thay/tải lại tệp để bổ sung.</span>'}<a class="btn btn-secondary btn-small" href="${API_ROOT}${endpoint(document.id)}/download?format=text">Tải chữ trích xuất (.txt)</a></div>`;

  async function show(version) {
    if (identity.user?.role !== 'admin') {render(version,'<div class="panel account-panel">Trang này dành cho quản trị viên.</div>');return;}
    const params = new URLSearchParams({page,limit:20,q:query,uploader_role:role,visibility,publication_status:status});
    data = await api('/admin/documents?'+params);
    const exportParams = new URLSearchParams({q:query,uploader_role:role,visibility,publication_status:status});
    const exportLinks = `<a class="btn btn-secondary" id="export-documents-xlsx" href="${API_ROOT}/admin/documents/export.xlsx?${exportParams}">Xuất Excel</a>`;
    const pages = Math.max(1,Math.ceil(data.total/data.limit));
    const rows = data.items.map(d=>`<tr><td><strong>${esc(d.title || d.filename)}</strong><small class="managed-file-name">${esc(d.filename)} · ${formatBytes(d.size_bytes)} · v${d.file_version}</small><small>${esc(d.collection_name)}</small></td><td><strong>${esc(d.uploader_name)}</strong><small class="managed-file-name">${esc(d.uploader_username)}</small><span class="role-badge role-${esc(d.uploader_role)}">${roleName(d.uploader_role)}</span></td><td>${publicationBadge(d)}<small class="managed-file-name">${d.visibility==='public'?'Yêu cầu công khai':'Riêng tư'}${d.published_collection_name?' · '+esc(d.published_collection_name):''}</small></td><td>${dateTime(d.created_at)}</td><td><div class="managed-row-actions"><button class="btn btn-secondary btn-small" data-action="managed-preview" data-id="${esc(d.id)}">Xem trước</button><button class="btn btn-secondary btn-small" data-action="managed-edit" data-id="${esc(d.id)}">Sửa</button><button class="btn btn-secondary btn-small" data-action="managed-replace" data-id="${esc(d.id)}">Thay tệp</button><button class="btn btn-secondary btn-small" data-action="doc-history-open" data-id="${esc(d.id)}" data-admin="1">Phiên bản / nhật ký</button>${d.original_available?`<a class="btn btn-secondary btn-small" href="${API_ROOT}${endpoint(d.id)}/download">Tải xuống</a>`:`<a class="btn btn-secondary btn-small" href="${API_ROOT}${endpoint(d.id)}/download?format=text">Tải chữ (.txt)</a>`}${d.publication_status==='pending'?`<button class="btn btn-primary btn-small" data-action="managed-approve" data-id="${esc(d.id)}">Duyệt</button><button class="btn btn-secondary btn-small" data-action="managed-reject" data-id="${esc(d.id)}">Từ chối</button>`:''}<button class="btn btn-danger btn-small" data-action="managed-delete" data-id="${esc(d.id)}">Xóa</button></div></td></tr>`).join('');
    render(version,`${header('QUẢN TRỊ / TÀI LIỆU','Quản lý & duyệt tài liệu.','Tất cả tài liệu do quản trị viên và người dùng tải lên, gồm riêng tư, chờ duyệt và đã công khai.',exportLinks+'<button class="btn btn-secondary" data-action="managed-refresh">Làm mới</button>')}
      <section class="management-summary"><div class="panel"><small>ADMIN TẢI LÊN</small><strong>${num(data.counts.admin)}</strong></div><div class="panel"><small>NGƯỜI DÙNG TẢI LÊN</small><strong>${num(data.counts.user)}</strong></div><div class="panel"><small>CHỜ DUYỆT CÔNG KHAI</small><strong>${num(data.counts.pending)}</strong></div></section>
      <div class="managed-tabs" aria-label="Phân loại người tải">${[['','Tất cả'],['admin','Admin tải lên'],['user','Người dùng tải lên']].map(([value,label])=>`<button class="btn ${role===value?'btn-primary':'btn-secondary'}" data-action="managed-role" data-value="${value}" aria-pressed="${role===value}">${label}</button>`).join('')}</div>
      <div class="toolbar management-filters"><label class="search-field"><input id="managed-search" value="${esc(query)}" placeholder="Tìm tài liệu hoặc tài khoản người tải..."></label><label>Trạng thái<select id="managed-status"><option value="">Tất cả</option>${Object.entries(PUBLICATION_LABELS).map(([value,label])=>`<option value="${value}" ${status===value?'selected':''}>${label}</option>`).join('')}</select></label><label>Phạm vi<select id="managed-visibility"><option value="">Tất cả</option><option value="private" ${visibility==='private'?'selected':''}>Riêng tư</option><option value="public" ${visibility==='public'?'selected':''}>Yêu cầu công khai</option></select></label></div>
      <section class="panel"><div class="table-wrap managed-table"><table class="data-table"><thead><tr><th>TÀI LIỆU</th><th>NGƯỜI TẢI / VAI TRÒ KHI TẢI</th><th>PHẠM VI / DUYỆT</th><th>NGÀY TẢI</th><th>THAO TÁC</th></tr></thead><tbody>${rows || '<tr><td colspan="5">Không có tài liệu phù hợp.</td></tr>'}</tbody></table></div><div class="pager"><span>${num(data.total)} tài liệu · trang ${page}/${pages}</span><div class="pager-controls"><button data-action="managed-page" data-page="${page-1}" ${page<=1?'disabled':''}>Trước</button><button data-action="managed-page" data-page="${page+1}" ${page>=pages?'disabled':''}>Sau</button></div></div></section>`);
  }

  async function dialog(id,kind) {
    current=await api(endpoint(id));const d=current;
    if(kind==='preview') {
      modal(`${modalHeading('QUẢN TRỊ / XEM TRƯỚC',esc(d.title || d.filename))}<div class="dialog-body"><div class="document-info"><p><b>Người tải:</b> ${esc(d.uploader_name)} (${esc(d.uploader_username)}) · ${roleName(d.uploader_role)}</p><p><b>Phạm vi:</b> ${d.visibility==='public'?'Yêu cầu công khai':'Riêng tư'} · ${publicationBadge(d)}</p><p><b>Tệp:</b> ${esc(d.filename)} · ${num(d.word_count)} từ · phiên bản tệp ${num(d.file_version)}</p><p>${esc(d.description)}</p>${d.review_note?`<p><b>Ghi chú duyệt:</b> ${esc(d.review_note)}</p>`:''}</div>${downloads(d)}<div class="input-label">Nội dung đã trích xuất / OCR</div><div class="document-preview">${esc(d.content || 'Không có chữ; xem hình ảnh bên dưới.')}</div>${d.images?.length?`<div class="media-gallery">${d.images.map(image=>`<figure><img src="${esc(image.thumbnail)}" alt="${esc(image.label)}"><figcaption>${esc(image.label)}</figcaption></figure>`).join('')}</div>`:''}</div><div class="dialog-actions">${d.publication_status==='pending'?`<button class="btn btn-primary" data-action="managed-approve" data-id="${esc(d.id)}">Duyệt</button><button class="btn btn-secondary" data-action="managed-reject" data-id="${esc(d.id)}">Từ chối</button>`:''}<button class="btn btn-secondary" data-action="close-modal">Đóng</button></div>`);return;
    }
    let title='',body='';
    if(kind==='edit') {
      title='Sửa thông tin tài liệu';
      body=`<label>Tên hiển thị<input name="title" maxlength="255" value="${esc(d.title)}"></label><div class="metadata-grid"><label>Tác giả<input name="author" maxlength="255" value="${esc(d.author)}"></label><label>Năm xuất bản<input name="publication_year" type="number" min="1000" max="2100" value="${esc(d.publication_year || '')}"></label></div><label>Nhãn, cách nhau bằng dấu phẩy<input name="tags" value="${esc(d.tags.join(', '))}"></label><label>Mô tả<textarea name="description" rows="3" maxlength="4000">${esc(d.description)}</textarea></label><label>Phạm vi<select name="visibility"><option value="private" ${d.visibility==='private'?'selected':''}>Riêng tư</option><option value="public" ${d.visibility==='public'?'selected':''}>Công khai</option></select></label><p class="field-help">${canPublishDirectly(d)?'Bạn xác nhận để công khai ngay tài liệu của mình.':'Sửa tài liệu công khai của người khác sẽ đưa tài liệu về chờ duyệt.'} Người tải và vai trò khi tải được giữ nguyên.</p>`;
    } else if(kind==='replace') {
      title='Cập nhật tệp gốc';body=`<p>${esc(d.filename)}</p><label>Chọn tệp thay thế<input name="file" type="file" accept=".txt,.docx,.pdf,.png,.jpg,.jpeg" required></label><p class="field-help">Tối đa 6 MB. Nội dung và tệp tải xuống được cập nhật cùng nhau. ${canPublishDirectly(d)?'Tài liệu công khai của bạn được cập nhật ngay sau khi xác nhận.':'Tài liệu công khai của người khác phải được duyệt lại.'}</p>`;
    } else {
      const approving=kind==='approve';title=approving?'Duyệt vào kho chung':'Từ chối công khai';
      body=`<p><strong>${esc(d.title || d.filename)}</strong><br>${esc(d.uploader_name)} · ${roleName(d.uploader_role)}</p>${approving?`<label>Kho chung đích<select name="collection_id" required><option value="">Chọn kho chung</option>${data.shared_collections.map(c=>`<option value="${esc(c.id)}">${esc(c.name)}</option>`).join('')}</select></label>${data.shared_collections.length?'':'<p class="account-error">Chưa có kho chung. Hãy tạo kho chung ở trang Kho tài liệu trước khi duyệt.</p>'}`:''}<label>${approving?'Ghi chú duyệt (tùy chọn)':'Lý do từ chối (bắt buộc)'}<textarea name="note" rows="3" maxlength="2000" ${approving?'':'required'}></textarea></label>`;
    }
    if(kind==='edit'||(kind==='replace'&&d.visibility==='public'))body+=publicationTargetField(data.shared_collections,d,d.visibility==='public');
    modal(`${modalHeading('QUẢN TRỊ / TÀI LIỆU',title)}<form id="managed-document-form" data-kind="${kind}" data-id="${esc(d.id)}" data-revision="${d.revision}"><div class="dialog-body account-panel managed-edit-form">${body}<p class="account-error" role="alert"></p></div><div class="dialog-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">Hủy</button><button class="btn btn-primary" type="submit">${kind==='approve'?'Duyệt công khai':kind==='reject'?'Từ chối':'Lưu cập nhật'}</button></div></form>`);
  }

  async function action(element) {
    const type=element.dataset.action;
    if(!type?.startsWith('managed-'))return false;
    try {
      if(type==='managed-refresh')refresh('/admin/documents');
      else if(type==='managed-role'){role=element.dataset.value;page=1;refresh('/admin/documents');}
      else if(type==='managed-page'){page=Number(element.dataset.page);refresh('/admin/documents');}
      else if(type==='managed-delete') {
        if(!confirm('Xóa tài liệu này khỏi hệ thống? Kết quả đối chiếu trước đây vẫn được giữ.'))return true;
        element.disabled=true;await api(endpoint(element.dataset.id),{method:'DELETE'});showToast('Đã xóa tài liệu.');refresh('/admin/documents');
      } else await dialog(element.dataset.id,type.slice('managed-'.length));
    } catch(error){element.disabled=false;showToast(error.message,'error');}
    return true;
  }
  function change(input) {
    if(input.name==='visibility'&&input.closest('#managed-document-form')){const target=document.querySelector('.publication-target');if(target)target.hidden=input.value!=='public';return true;}
    if(input.id==='managed-status')status=input.value;
    else if(input.id==='managed-visibility')visibility=input.value;
    else return false;
    page=1;refresh('/admin/documents');return true;
  }
  function input(input) {
    if(input.id!=='managed-search')return false;
    query=input.value;page=1;clearTimeout(searchTimer);searchTimer=setTimeout(()=>refresh('/admin/documents'),400);return true;
  }
  async function submit(form) {
    if(form.id!=='managed-document-form')return false;
    const button=form.querySelector('[type="submit"]'),errorBox=form.querySelector('.account-error');button.disabled=true;
    try {
      const values=Object.fromEntries(new FormData(form));const revision=Number(form.dataset.revision),kind=form.dataset.kind;
      if(canPublishDirectly(current)&&(values.visibility||current.visibility)==='public'&&(kind==='edit'||kind==='replace')&&!confirmPublication(data.shared_collections)){button.disabled=false;return true;}
      if(kind==='edit') {
        values.tags=values.tags.split(',').map(v=>v.trim()).filter(Boolean);values.revision=revision;
        await api(endpoint(form.dataset.id),json('PATCH',values));
      } else if(kind==='replace') {
        if(values.file.size>6*1024*1024)throw new Error('Mỗi tệp tối đa 6 MB.');
        await api(endpoint(form.dataset.id)+'/file',{method:'POST',body:uploadForm('file',values.file,{revision,public_collection_id:values.public_collection_id||''})});
      } else await api(endpoint(form.dataset.id)+'/review',json('POST',{...values,revision,decision:kind}));
      closeModal();showToast(kind==='approve'?'Đã duyệt vào kho chung.':kind==='reject'?'Đã từ chối và lưu lý do.':'Đã cập nhật tài liệu.');refresh('/admin/documents');
    } catch(error){errorBox.textContent=error.message;button.disabled=false;}
    return true;
  }
  return {show,action,change,input,submit,openDocument:dialog};
}
