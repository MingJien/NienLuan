import {API_ROOT,api} from './api.js';
import {identity} from './account.js';
import {esc,header,dateTime,num,formatBytes,modal,modalHeading,showToast} from './ui.js';

const FIELDS={filename:'Tên tệp',title:'Tên tài liệu',author:'Tác giả',publication_year:'Năm',description:'Mô tả',tags:'Nhãn',visibility:'Phạm vi',publication_status:'Trạng thái duyệt',review_note:'Ghi chú duyệt',file_version:'Phiên bản tệp'};
const value=v=>v==null||v===''?'—':Array.isArray(v)?v.join(', '):String(v);
const labels={private:'Riêng tư',public:'Công khai',pending:'Chờ duyệt',approved:'Đã công khai',rejected:'Bị từ chối'};
const friendly=v=>Object.hasOwn(labels,v)?labels[v]:value(v);
function changes(entry){
  if(entry.action==='baseline')return `<p>${esc(entry.details.note || 'Ghi nhận dữ liệu hiện có khi nâng cấp.')}</p>`;
  if(entry.action==='exported')return `<p>Xuất ${esc((entry.details.format || '').toUpperCase())} · ${num(entry.details.count)} tài liệu.</p>`;
  if(entry.action==='deleted')return '<p>Tài liệu đã bị xóa. Nhật ký thao tác được giữ lại.</p>';
  const before=entry.details.before||{},after=entry.details.after||{};
  const rows=Object.entries(FIELDS).filter(([key])=>JSON.stringify(before[key])!==JSON.stringify(after[key])).map(([key,label])=>`<div><dt>${label}</dt><dd><span>${esc(friendly(before[key]))}</span><b>→</b><span>${esc(friendly(after[key]))}</span></dd></div>`).join('');
  return rows?`<details class="audit-change-detail"><summary>Chi tiết thay đổi</summary><dl>${rows}</dl></details>`:'<p>Đã ghi nhận thao tác.</p>';
}
function events(items){return items.map(entry=>`<article class="audit-entry"><div><strong>${esc(entry.action_label)}</strong><small>${dateTime(entry.created_at)}</small></div><p>${esc(entry.actor_name)}${entry.actor_username?' · '+esc(entry.actor_username):''} · ${entry.actor_role==='admin'?'Admin':entry.actor_role==='user'?'User':'Hệ thống'}</p>${changes(entry)}</article>`).join('');}

export function createDocumentHistory({state,render,navigate}){
  let identifier='',admin=false,tab='versions',versionPage=1,auditPage=1,query='',actionFilter='',journalPage=1,searchTimer;
  const base=()=>`${admin?'/admin':''}/documents/${encodeURIComponent(identifier)}`;
  async function open(id,administrative=false,reset=true){
    identifier=id;admin=administrative;if(reset){tab='versions';versionPage=1;auditPage=1;}
    const [versions,activity]=await Promise.all([api(base()+`/versions?page=${versionPage}&limit=10`),api(base()+`/activity?page=${auditPage}&limit=10`)]);
    const content=tab==='versions'?`<p class="field-help">Giữ bản tệp theo từng lần tải/thay thế. Bản ghi khi nâng cấp không đại diện cho các phiên bản đã mất trước đó.</p><div class="version-list">${versions.items.map(v=>`<article><div><strong>Phiên bản ${v.version_no}${v.version_no===versions.current_version?' · Hiện tại':''}</strong><p>${esc(v.filename)} · ${formatBytes(v.size_bytes)}</p><small>${dateTime(v.created_at)} · ${esc(v.actor_name)}${v.reason==='legacy_baseline'?' · Ghi nhận khi nâng cấp':''}</small></div><div class="notice-actions"><button class="btn btn-secondary btn-small" data-action="doc-history-preview" data-version="${esc(v.id)}">Xem bản này</button>${v.original_available?`<a class="btn btn-primary btn-small" href="${API_ROOT}${base()}/versions/${encodeURIComponent(v.id)}/download">Tải tệp v${v.version_no}</a>`:''}<a class="btn btn-secondary btn-small" href="${API_ROOT}${base()}/versions/${encodeURIComponent(v.id)}/download?format=text">Chữ trích xuất</a></div></article>`).join('')}</div>`:events(activity.items);
    const page=tab==='versions'?versionPage:auditPage,total=tab==='versions'?versions.total:activity.total,pages=Math.max(1,Math.ceil(total/10));
    modal(`${modalHeading('TÀI LIỆU / LỊCH SỬ',esc(versions.title))}<div class="dialog-body"><div class="managed-tabs"><button class="btn ${tab==='versions'?'btn-primary':'btn-secondary'}" data-action="doc-history-tab" data-tab="versions">Phiên bản tệp · ${versions.total}</button><button class="btn ${tab==='activity'?'btn-primary':'btn-secondary'}" data-action="doc-history-tab" data-tab="activity">Nhật ký · ${activity.total}</button></div>${content || '<p>Chưa có bản ghi trong mục này.</p>'}<div class="pager"><span>${page}/${pages}</span><div class="pager-controls"><button data-action="doc-history-page" data-page="${page-1}" ${page<=1?'disabled':''}>Trước</button><button data-action="doc-history-page" data-page="${page+1}" ${page>=pages?'disabled':''}>Sau</button></div></div></div><div class="dialog-actions"><button class="btn btn-secondary" data-action="close-modal">Đóng</button></div>`);
  }
  async function showJournal(version){
    if(identity.user?.role!=='admin'){render(version,'<div class="panel account-panel">Chỉ quản trị viên xem được nhật ký quản lý.</div>');return;}
    const data=await api('/admin/document-activity?'+new URLSearchParams({page:journalPage,limit:20,q:query,action:actionFilter}));
    const pages=Math.max(1,Math.ceil(data.total/data.limit));
    render(version,`${header('QUẢN TRỊ / NHẬT KÝ','Nhật ký quản lý tài liệu.','Theo dõi người thực hiện, thời gian và thay đổi. Bản ghi vẫn được giữ sau khi xóa tài liệu.','<button class="btn btn-secondary" data-action="doc-journal-refresh">Làm mới</button>')}<div class="toolbar management-filters"><label class="search-field"><input id="journal-search" value="${esc(query)}" placeholder="Tìm tài liệu hoặc người thực hiện..."></label><label>Thao tác<select id="journal-action"><option value="">Tất cả thao tác</option>${Object.entries(data.actions).map(([key,label])=>`<option value="${key}" ${key===actionFilter?'selected':''}>${esc(label)}</option>`).join('')}</select></label></div><section class="panel journal-list">${data.items.length?data.items.map(entry=>`<section class="journal-item"><header><h2>${esc(entry.title)}</h2>${entry.document_id?`<button class="btn btn-secondary btn-small" data-action="doc-history-open" data-id="${esc(entry.document_id)}" data-admin="1">Lịch sử tài liệu</button>`:'<small>Không có tài liệu hiện hành</small>'}</header>${events([entry])}</section>`).join(''):'<div class="account-panel">Chưa có bản ghi phù hợp.</div>'}<div class="pager"><span>${num(data.total)} bản ghi · ${journalPage}/${pages}</span><div class="pager-controls"><button data-action="doc-journal-page" data-page="${journalPage-1}" ${journalPage<=1?'disabled':''}>Trước</button><button data-action="doc-journal-page" data-page="${journalPage+1}" ${journalPage>=pages?'disabled':''}>Sau</button></div></div></section>`);
  }
  async function handle(element){
    const type=element.dataset.action;if(!type?.startsWith('doc-history-')&&!type?.startsWith('doc-journal-'))return false;
    try{
      if(type==='doc-history-open')await open(element.dataset.id,element.dataset.admin==='1');
      else if(type==='doc-history-tab'){tab=element.dataset.tab;await open(identifier,admin,false);}
      else if(type==='doc-history-page'){if(tab==='versions')versionPage=Number(element.dataset.page);else auditPage=Number(element.dataset.page);await open(identifier,admin,false);}
      else if(type==='doc-history-back')await open(identifier,admin,false);
      else if(type==='doc-history-preview'){
        const v=await api(base()+'/versions/'+encodeURIComponent(element.dataset.version));
        modal(`${modalHeading('PHIÊN BẢN '+v.version_no,esc(v.filename))}<div class="dialog-body"><p>${dateTime(v.created_at)} · ${esc(v.actor_name)}</p><p class="field-help">Đây là nội dung được lưu tại phiên bản này.</p><div class="document-preview">${esc(v.content || 'Không có chữ.')}</div>${v.images?.length?`<div class="media-gallery">${v.images.map(image=>`<figure><img src="${esc(image.thumbnail)}" alt="${esc(image.label)}"></figure>`).join('')}</div>`:''}</div><div class="dialog-actions"><button class="btn btn-secondary" data-action="doc-history-back">Quay lại lịch sử</button></div>`);
      } else {if(type==='doc-journal-page')journalPage=Number(element.dataset.page);navigate('/admin/activity');}
    }catch(error){showToast(error.message,'error');}
    return true;
  }
  function change(input){if(input.id!=='journal-action')return false;actionFilter=input.value;journalPage=1;navigate('/admin/activity');return true;}
  function input(input){if(input.id!=='journal-search')return false;query=input.value;journalPage=1;clearTimeout(searchTimer);searchTimer=setTimeout(()=>navigate('/admin/activity'),400);return true;}
  return {open,showJournal,action:handle,change,input};
}
