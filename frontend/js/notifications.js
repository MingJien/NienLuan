import {api} from './api.js';
import {identity} from './account.js';
import {esc,header,dateTime,num,showToast,icon} from './ui.js';

export function createNotifications({state,render,navigate}) {
  let timer=null,person=null,page=1,unread=false,opened=false,epoch=0,badgeRequest=0,popupRequest=0;
  const items=new Map();
  const popup=()=>document.querySelector('#notifications-popover');
  const trigger=()=>document.querySelector('#notifications-link');
  function paint(count) {
    const badge=document.querySelector('#notification-count');
    badge.textContent=count>99?'99+':String(count);badge.hidden=!count;
    trigger().setAttribute('aria-label',`Thông báo · ${count} chưa xem`);
  }
  async function refreshBadge(){
    if(!identity.user)return;
    const current=epoch,request=++badgeRequest,data=await api('/notifications/unread-count');
    if(current===epoch&&request===badgeRequest)paint(data.unread_count);
  }
  function close(restoreFocus=false){
    opened=false;++popupRequest;popup().hidden=true;trigger().setAttribute('aria-expanded','false');
    if(restoreFocus)trigger().focus();
  }
  function stop(){
    clearInterval(timer);timer=null;person=null;++epoch;++badgeRequest;close();items.clear();page=1;unread=false;paint(0);
  }
  function start(){
    if(!identity.user){stop();return;}if(person===identity.user.id)return;
    stop();person=identity.user.id;refreshBadge().catch(()=>{});
    timer=setInterval(()=>{
      if(opened)loadPopup().catch(()=>{});
      else if(state.route==='/notifications')navigate('/notifications');
      else refreshBadge().catch(()=>{});
    },20000);
  }
  function remember(data){for(const item of data.items)items.set(item.id,item);}
  function entry(item,preview=false){
    return `<button type="button" class="${preview?'notice-preview':'notice-entry'}" data-action="notice-open" data-id="${esc(item.id)}"><span class="notice-dot ${item.read_at?'is-read':''}" aria-hidden="true"></span><span class="notice-copy"><strong>${esc(item.title)}</strong><span class="notice-body">${esc(item.body)}</span><small>${dateTime(item.created_at)}${item.document_id?'':' · Tài liệu không còn trong kho'}</small>${!preview?`<span class="notice-read-status">${item.read_at?'Đã xem':'Chưa xem'}</span>`:''}</span>${icon('chevron','notice-arrow')}</button>`;
  }
  async function loadPopup(){
    const current=epoch,request=++popupRequest,badge=++badgeRequest;
    const data=await api('/notifications?page=1&limit=10&unread=1');
    if(current!==epoch||request!==popupRequest||!opened)return;
    remember(data);if(badge===badgeRequest)paint(data.unread_count);
    const focused=document.activeElement?.closest('.notice-preview')?.dataset.id;
    popup().innerHTML=`<div class="notice-popover-heading"><div><strong>Thông báo chưa xem</strong><small>${num(data.unread_count)} thông báo</small></div><button type="button" class="icon-button" data-action="notice-close" aria-label="Đóng thông báo">${icon('x')}</button></div><div class="notice-preview-list">${data.items.length?data.items.map(item=>entry(item,true)).join(''):'<div class="notice-empty">'+icon('check')+'<strong>Bạn đã xem hết thông báo</strong><p>Thông báo mới sẽ xuất hiện tại đây.</p></div>'}</div><a class="notice-view-all" href="#/notifications" data-action="notice-all">Xem tất cả thông báo ${icon('arrow')}</a>`;
    if(focused)popup().querySelector(`[data-id="${CSS.escape(focused)}"]`)?.focus();
  }
  async function toggle(){
    if(opened){close();return;}
    opened=true;popup().hidden=false;trigger().setAttribute('aria-expanded','true');
    popup().innerHTML='<div class="notice-loading" role="status">Đang tải thông báo...</div>';
    try{await loadPopup();}catch(error){
      if(!opened)return;
      popup().innerHTML=`<div class="notice-empty"><p>${esc(error.message)}</p><button type="button" class="btn btn-secondary btn-small" data-action="notice-popup-refresh">Thử lại</button></div><a class="notice-view-all" href="#/notifications" data-action="notice-all">Xem tất cả thông báo ${icon('arrow')}</a>`;
    }
  }
  async function show(version) {
    const current=epoch,badge=++badgeRequest;
    let data=await api(`/notifications?page=${page}&limit=20&unread=${unread?1:0}`);
    const last=Math.max(1,Math.ceil(data.total/data.limit));
    if(page>last){page=last;data=await api(`/notifications?page=${page}&limit=20&unread=${unread?1:0}`);}
    if(current!==epoch)return;
    remember(data);if(badge===badgeRequest)paint(data.unread_count);
    const pages=Math.max(1,Math.ceil(data.total/data.limit));
    render(version,`${header('TÀI KHOẢN / THÔNG BÁO','Lịch sử thông báo.','Xem lại thông báo và mở chức năng liên quan bằng cách chọn một thông báo.',`<button class="btn btn-secondary" data-action="notice-refresh">Làm mới</button><button class="btn btn-secondary" data-action="notice-read-all" ${data.unread_count?'':'disabled'}>Đánh dấu tất cả đã xem</button>`)}
      <div class="managed-tabs notice-tabs" role="group" aria-label="Lọc thông báo"><button class="btn ${!unread?'btn-primary':'btn-secondary'}" aria-pressed="${!unread}" data-action="notice-filter" data-unread="0">Tất cả</button><button class="btn ${unread?'btn-primary':'btn-secondary'}" aria-pressed="${unread}" data-action="notice-filter" data-unread="1">Chưa xem · ${num(data.unread_count)}</button></div>
      <section class="panel notice-list">${data.items.length?data.items.map(item=>`<article class="notice-item ${item.read_at?'':'is-unread'}">${entry(item)}</article>`).join(''):`<div class="notice-empty">${icon('bell')}<strong>${unread?'Bạn đã xem hết thông báo':'Chưa có thông báo'}</strong><p>${unread?'Chọn Tất cả để xem lại lịch sử.':'Thông báo mới sẽ xuất hiện tại đây.'}</p></div>`}<div class="pager"><span>${num(data.total)} thông báo · ${page}/${pages}</span><div class="pager-controls"><button data-action="notice-page" data-page="${page-1}" ${page<=1?'disabled':''}>Trước</button><button data-action="notice-page" data-page="${page+1}" ${page>=pages?'disabled':''}>Sau</button></div></div></section>`);
  }
  async function action(element){
    const type=element.dataset.action;if(!type?.startsWith('notice-'))return false;
    try{
      if(type==='notice-toggle'){await toggle();return true;}
      if(type==='notice-close'){close(true);return true;}
      if(type==='notice-popup-refresh'){await loadPopup();return true;}
      if(type==='notice-all'){close();unread=false;page=1;navigate('/notifications');return true;}
      if(type==='notice-open'){
        const item=items.get(element.dataset.id);if(!item)return true;
        element.disabled=true;++badgeRequest;++popupRequest;
        if(!item.read_at)await api('/notifications/'+encodeURIComponent(item.id)+'/read',{method:'PATCH'});
        await refreshBadge();close();
        if(item.document_id)navigate((identity.user.role==='admin'?'/admin/documents/':'/library/document/')+encodeURIComponent(item.document_id));
        else{
          navigate(identity.user.role==='admin'?'/admin/activity':'/library');
          showToast('Tài liệu đã bị xóa. Nội dung thông báo vẫn được lưu trong lịch sử.');
        }
        return true;
      }
      if(type==='notice-filter'){unread=element.dataset.unread==='1';page=1;}
      else if(type==='notice-page')page=Number(element.dataset.page);
      else if(type==='notice-read-all'){
        element.disabled=true;++badgeRequest;
        await api('/notifications/read-all',{method:'POST'});page=1;
      }
      await refreshBadge();navigate('/notifications');
    }catch(error){element.disabled=false;showToast(error.message,'error');}
    return true;
  }
  document.addEventListener('click',event=>{if(opened&&!event.target.closest('.notification-center'))close();});
  document.addEventListener('keydown',event=>{if(event.key==='Escape'&&opened){event.preventDefault();close(true);}});
  return {start,stop,show,action,refreshBadge,close};
}
