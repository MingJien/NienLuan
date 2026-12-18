export const icon = (id, cls = '') => `<svg class="icon ${cls}" aria-hidden="true"><use href="#i-${id}"></use></svg>`;
export const esc = (value) => String(value ?? '').replace(/[&<>"']/g, x => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
export const num = n => new Intl.NumberFormat('vi-VN').format(n || 0);
export const percent = n => `${Number(n || 0).toLocaleString('vi-VN', {minimumFractionDigits: 1, maximumFractionDigits: 2})}%`;
export const formatBytes = n => n < 1024 ? `${n} B` : n < 1048576 ? `${(n/1024).toFixed(1)} KB` : `${(n/1048576).toFixed(1)} MB`;
export const dateTime = date => date ? new Date(date).toLocaleString('vi-VN', {day: '2-digit',month: '2-digit',year:'numeric',hour:'2-digit',minute:'2-digit'}) : '—';
export const shortDate = date => date ? new Date(date).toLocaleDateString('vi-VN', {day:'2-digit',month:'short',year:'numeric'}) : '—';
export function fileIcon(ext) { return `<span class="format format-${esc(String(ext).toLowerCase())}">${esc(ext)}</span>`; }
export function header(kicker, title, description, action = '') {
  return `<div class="page-heading"><div><div class="overline">${esc(kicker)}</div><h1>${title}</h1><p>${description}</p></div>${action ? `<div class="heading-action">${action}</div>` : ''}</div>`;
}
export function empty(iconName, title, sub, cta = '') {
  return `<div class="empty-state"><span class="empty-icon">${icon(iconName)}</span><h3>${title}</h3><p>${sub}</p>${cta}</div>`;
}
export function skeleton() { return `<div class="content-loading"><div class="loader-orbit"></div><p>Đang lấy dữ liệu...</p></div>`; }
export function scoreClass(score) { return score > 50 ? 'score-high' : score > 15 ? 'score-mid' : 'score-low'; }
export function scorePill(score) {return `<span class="score-pill ${scoreClass(score)}"><i></i>${percent(score)}</span>`;}
export function progress(score, cls = '') {return `<div class="progress-rail ${cls}"><span style="width:${Math.min(100,Math.max(0,Number(score || 0)))}%"></span></div>`;}
export function showToast(message, type = 'success') {
  const region = document.querySelector('#toast-region');
  const el = document.createElement('div');
  el.className = `toast toast-${type}`;
  el.innerHTML = `${icon(type === 'error' ? 'info' : 'check')}<span>${esc(message)}</span>`;
  region.append(el);
  setTimeout(() => {el.classList.add('fade');setTimeout(() => el.remove(), 250);}, 4200);
}
let lastFocus = null;
export function modal(html) {
  lastFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
  document.querySelector('#shell')?.setAttribute('inert', '');
  const root = document.querySelector('#modal-root');
  root.innerHTML = `<div class="modal-backdrop" data-action="close-modal"><div class="dialog" role="dialog" aria-modal="true" aria-label="Hộp thoại" tabindex="-1">${html}</div></div>`;
  const first = root.querySelector('.dialog-body input:not([type="hidden"]), .dialog-body select, .dialog-body textarea, .dialog-actions .btn-primary, .dialog button');
  if (first) first.focus();
}
export function closeModal() {
  document.querySelector('#modal-root').innerHTML = '';
  document.querySelector('#shell')?.removeAttribute('inert');
  if (lastFocus?.isConnected) {
    lastFocus.focus();
    lastFocus = null;
  }
}
export function modalHeading(kicker, title, button = true) {return `<div class="dialog-heading"><div><div class="overline">${kicker}</div><h2>${title}</h2></div>${button ? `<button class="icon-button" data-action="close-modal" aria-label="Đóng">${icon('x')}</button>` : ''}</div>`;}
