import {api,uploadForm} from './api.js';
import {esc,icon} from './ui.js';

export function createCheckFilePreview(){
  let file=null,data=null,error='',loading=false,controller=null,revision=0;
  function content(){
    if(loading)return '<div class="check-preview-status" role="status"><span class="spinner"></span>Đang tạo bản xem trước...</div>';
    if(error)return `<div class="check-preview-status" role="alert">${icon('info')}<p>${esc(error)}</p><button class="btn btn-secondary btn-small" type="button" data-action="retry-check-preview">Thử xem lại</button></div>`;
    if(!data)return '';
    return `<div class="check-preview-scroll" tabindex="0" aria-label="Nội dung xem trước">${data.text?`<pre class="check-preview-text">${esc(data.text)}</pre>`:''}${data.images.map(image=>`<figure class="check-preview-page"><img src="${esc(image.src)}" alt="${esc(image.label)}" loading="lazy"><figcaption>${esc(image.label)}</figcaption></figure>`).join('')}${!data.text&&!data.images.length?'<p class="check-preview-status">Tệp chưa có nội dung để hiển thị. Hình ảnh và chữ OCR sẽ được xử lý khi kiểm tra.</p>':''}</div>${data.note?`<p class="check-preview-note">${esc(data.note)}</p>`:''}`;
  }
  function markup(){return `<section class="check-preview" aria-label="Xem trước tài liệu"><div class="check-preview-title">${icon('eye')} Xem trước tài liệu</div><div id="check-preview-content">${content()}</div></section>`;}
  function draw(){const root=document.querySelector('#check-preview-content');if(root)root.innerHTML=content();}
  async function load(){
    const current=++revision;controller?.abort();controller=new AbortController();loading=true;error='';data=null;draw();
    try{
      if(file.size>6*1024*1024)throw new Error('Mỗi tệp được giới hạn 6 MB.');
      if(!/\.(txt|docx|pdf|png|jpe?g)$/i.test(file.name))throw new Error('Chỉ hỗ trợ TXT, DOCX, PDF và ảnh PNG/JPG/JPEG.');
      const result=await api('/check-preview',{method:'POST',body:uploadForm('file',file),signal:controller.signal});
      if(current!==revision)return;data=result;
    }catch(reason){if(current!==revision)return;error=reason.message;}
    finally{if(current===revision){loading=false;draw();}}
  }
  function select(next){
    if(file===next)return;file=next;++revision;controller?.abort();data=null;error='';loading=false;
    if(file)load();
  }
  return {select,markup,retry:()=>file&&load()};
}
