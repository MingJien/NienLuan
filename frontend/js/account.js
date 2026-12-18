import {api, setCsrfToken} from './api.js';
import {esc,header,modal,modalHeading,closeModal,showToast} from './ui.js';

export const identity = {user:null};
const json = (method,body) => ({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
const roleLabel = role => role === 'admin' ? 'Quản trị viên' : 'Người dùng';
let firstRun = false, accounts = [], quickLoginAccounts = [];

function initials(name) {
  const parts = String(name || '').trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return 'DV';
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

function accountBar() {
  const user = identity.user;
  const shortRole = user?.role === 'admin' ? 'Admin' : 'User';
  document.body.dataset.role = user?.role || '';
  document.body.dataset.userId = user?.id || '';
  const box = document.querySelector('#account-summary');
  if (box) box.innerHTML = user ? `<strong>${esc(user.display_name)}</strong><small>${esc(roleLabel(user.role))} · ${esc(user.username)}</small>` : '';
  const avatar = document.querySelector('.workspace-avatar');
  if (avatar) avatar.textContent = user ? initials(user.display_name) : 'DV';
  document.querySelector('#admin-nav').hidden = user?.role !== 'admin';
  document.querySelector('#admin-documents-nav').hidden = user?.role !== 'admin';
  document.querySelector('#admin-activity-nav').hidden = user?.role !== 'admin';
  document.querySelector('#admin-nav-group').hidden = user?.role !== 'admin';
  const badge = document.querySelector('#user-account-label');
  badge.textContent = user ? shortRole : '—';
  badge.dataset.role = user?.role || '';
  badge.title = user ? `${shortRole} · ${user.username}` : 'Tài khoản';
  badge.setAttribute('aria-label', user ? `Tài khoản ${user.username} · ${roleLabel(user.role)}` : 'Tài khoản');
}

function quickLogin() {
  if (firstRun || !quickLoginAccounts.length) return '';
  return `<details class="auth-quick-login"><summary>Đăng nhập nhanh</summary><div class="auth-quick-options">${quickLoginAccounts.map(user => `<button type="button" data-action="account-demo-login" data-role="${esc(user.role)}"><strong>${user.role === 'admin' ? 'Admin' : 'User'}</strong><span>${esc(user.username)}</span></button>`).join('')}</div><small>Tài khoản kiểm thử trên máy này.</small></details>`;
}

function drawLogin(error = '') {
  document.body.classList.add('auth-locked');
  document.querySelector('#shell')?.removeAttribute('inert');
  document.querySelector('#modal-root').replaceChildren();
  const root = document.querySelector('#auth-root');
  root.hidden = false;
  root.innerHTML = `<section class="auth-layout"><div class="auth-story"><a class="auth-brand" href="#/" aria-label="Dấu Vết"><img class="brand-logo" src="assets/brand-logo-transparent.png" alt="Dấu Vết — Đối chiếu · Truy nguồn" width="1956" height="804" decoding="async"></a><div class="overline">KHÔNG GIAN ĐỐI CHIẾU TÀI LIỆU</div><h1>Tài liệu của bạn.<br>Nguồn gốc rõ ràng.</h1><p>Đối chiếu từng đoạn văn, tìm về đúng nguồn và lưu lại kết quả trong không gian riêng của bạn.</p><div class="auth-story-note">Kho cá nhân riêng biệt · Lịch sử được lưu · Đối chiếu nguồn minh bạch</div></div><div class="auth-form-side"><form id="auth-login-form" class="auth-card"><div class="overline">${firstRun ? 'BẮT ĐẦU / QUẢN TRỊ' : 'CHÀO MỪNG TRỞ LẠI'}</div><h2>${firstRun ? 'Thiết lập tài khoản đầu tiên' : 'Đăng nhập Dấu Vết'}</h2><p>${firstRun ? 'Tạo quản trị viên để bắt đầu. Tài liệu và lịch sử có sẵn sẽ thuộc tài khoản này.' : 'Đăng nhập để mở kho tài liệu và lịch sử kiểm tra của bạn.'}</p>${firstRun ? '<label>Tên hiển thị<input name="display_name" autocomplete="name" maxlength="100" required></label>' : ''}<label>Tên đăng nhập<input name="username" autocomplete="username" autocorrect="off" autocapitalize="none" spellcheck="false" minlength="3" maxlength="64" pattern="[A-Za-z0-9_.-]+" required autofocus></label><label>Mật khẩu<input name="password" type="password" autocomplete="${firstRun ? 'new-password' : 'current-password'}" ${firstRun ? 'minlength="10"' : ''} maxlength="128" required></label>${firstRun ? '<label>Nhập lại mật khẩu<input name="confirm_password" type="password" autocomplete="new-password" minlength="10" maxlength="128" required></label><small>Mật khẩu từ 10 ký tự. Không dùng mật khẩu mặc định.</small>' : '<small>Tài khoản được quản trị viên cấp. Liên hệ quản trị viên nếu cần đặt lại mật khẩu.</small>'}<p class="account-error" role="alert">${esc(error)}</p><button class="btn btn-copper" type="submit">${firstRun ? 'Tạo quản trị viên và bắt đầu' : 'Đăng nhập'}</button>${quickLogin()}</form></div></section>`;
}

export async function requireAccount() {
  let status;
  try {status = await api('/auth/status');} catch (error) {drawLogin(error.message);return false;}
  firstRun = status.needs_setup;
  quickLoginAccounts = status.quick_login_accounts || [];
  if (identity.user && status.user && identity.user.id !== status.user.id) {location.reload();return false;}
  identity.user = status.user;
  setCsrfToken(status.csrf_token);
  accountBar();
  if (!status.user) {drawLogin();return false;}
  document.body.classList.remove('auth-locked');
  document.querySelector('#auth-root').hidden = true;
  return true;
}

export function renderAccount() {
  const user = identity.user;
  return `${header('TÀI KHOẢN / BẢO MẬT','Tài khoản của bạn.','Quản lý mật khẩu và kiểm tra thông tin tài khoản đang sử dụng.')}
  <div class="account-grid"><section class="panel account-panel"><h2>${esc(user.display_name)}</h2><p>Tên đăng nhập: <strong>${esc(user.username)}</strong></p><p>Vai trò: ${esc(roleLabel(user.role))}</p><p>Kho cá nhân không chia sẻ với người dùng khác; quản trị viên có quyền quản lý tài liệu. Lịch sử kiểm tra vẫn thuộc riêng tài khoản của bạn. Tài liệu công khai cần được duyệt trước khi vào kho chung.</p></section><form id="account-password-form" class="panel account-panel"><h2>Đổi mật khẩu</h2><label>Mật khẩu hiện tại<input name="current_password" type="password" autocomplete="current-password" maxlength="128" required></label><label>Mật khẩu mới<input name="new_password" type="password" autocomplete="new-password" minlength="10" maxlength="128" required></label><label>Nhập lại mật khẩu mới<input name="confirm_password" type="password" autocomplete="new-password" minlength="10" maxlength="128" required></label><p class="field-help">Sau khi đổi, các phiên đăng nhập khác sẽ bị thu hồi.</p><p class="account-error" role="alert"></p><button class="btn btn-primary" type="submit">Lưu mật khẩu mới</button></form></div>`;
}

export async function renderUsers() {
  if (identity.user.role !== 'admin') return '<div class="panel"><div class="empty-state"><h3>Không có quyền truy cập</h3><p>Bạn không có quyền quản lý tài khoản.</p><a class="btn btn-secondary" href="#/">Về tổng quan</a></div></div>';
  accounts = (await api('/admin/users')).items;
  return `${header('QUẢN TRỊ / TÀI KHOẢN','Quản lý tài khoản.','Cấp tài khoản, cập nhật quyền, khóa truy cập và đặt lại mật khẩu. Quản lý tài liệu của các tài khoản tại trang Quản lý tài liệu.')}
  <form id="account-create-form" class="panel account-panel"><h2>Cấp tài khoản mới</h2><div class="account-create-grid"><label>Tên đăng nhập<input name="username" autocomplete="off" autocorrect="off" autocapitalize="none" spellcheck="false" minlength="3" maxlength="64" pattern="[A-Za-z0-9_.\\-]+" required></label><label>Tên hiển thị<input name="display_name" maxlength="100" required></label><label>Mật khẩu ban đầu<input name="password" type="password" autocomplete="new-password" minlength="10" maxlength="128" required></label><label>Vai trò<select name="role"><option value="user">Người dùng</option><option value="admin">Quản trị viên</option></select></label></div><p class="account-error" role="alert"></p><button class="btn btn-primary" type="submit">Tạo tài khoản</button></form>
  <section class="panel"><div class="panel-head"><div><h2>${accounts.length} tài khoản</h2><p>Khóa tài khoản giữ nguyên tài liệu và lịch sử đã lưu.</p></div></div><div class="table-wrap" tabindex="0" role="region" aria-label="Danh sách tài khoản"><table class="data-table"><thead><tr><th scope="col">TÀI KHOẢN</th><th scope="col">VAI TRÒ</th><th scope="col">TRẠNG THÁI</th><th scope="col" style="text-align:right">THAO TÁC</th></tr></thead><tbody>${accounts.map(user=>`<tr><td><strong>${esc(user.display_name)}</strong><br><small>${esc(user.username)}</small></td><td><span class="role-badge role-${esc(user.role)}">${roleLabel(user.role)}</span></td><td><span class="status-badge ${user.is_active ? 'is-active' : 'is-locked'}">${user.is_active ? 'Đang hoạt động' : 'Đã khóa'}</span></td><td><div class="row-actions"><button class="btn btn-secondary btn-small" data-action="account-edit" data-id="${esc(user.id)}">Cập nhật</button>${user.id !== identity.user.id ? `<button class="btn btn-secondary btn-small" data-action="account-reset" data-id="${esc(user.id)}">Đặt lại mật khẩu</button>` : ''}</div></td></tr>`).join('')}</tbody></table></div></section>`;
}

export async function accountAction(element) {
  const action = element.dataset.action;
  if (!action?.startsWith('account-')) return false;
  try {
    if (action === 'account-demo-login') {
      const form = element.closest('form');
      const buttons = [...form.querySelectorAll('button')];
      buttons.forEach(button => button.disabled = true);
      form.querySelector('.account-error').textContent = '';
      try {
        await api('/auth/demo-login', json('POST', {role: element.dataset.role}));
        localStorage.removeItem('dv-active-job');location.reload();
      } catch (error) {
        form.querySelector('.account-error').textContent = error.message;
        buttons.forEach(button => button.disabled = false);
      }
    } else if (action === 'account-logout') {
      element.disabled = true;
      await api('/auth/logout', json('POST', {}));
      localStorage.removeItem('dv-active-job');
      location.replace(location.pathname + '#/');location.reload();
    } else if (action === 'account-edit' || action === 'account-reset') {
      const user = accounts.find(row=>row.id === element.dataset.id);
      if (!user) return true;
      const editing = action === 'account-edit';
      modal(`${modalHeading('QUẢN TRỊ / TÀI KHOẢN',editing ? 'Cập nhật tài khoản' : 'Đặt lại mật khẩu')}<form id="account-admin-form" data-id="${esc(user.id)}" data-kind="${editing ? 'edit' : 'reset'}"><div class="dialog-body account-panel"><p>${esc(user.username)}</p>${editing ? `<label>Tên hiển thị<input name="display_name" value="${esc(user.display_name)}" maxlength="100" required></label><label>Vai trò<select name="role" ${user.id === identity.user.id ? 'disabled' : ''}><option value="user" ${user.role === 'user' ? 'selected' : ''}>Người dùng</option><option value="admin" ${user.role === 'admin' ? 'selected' : ''}>Quản trị viên</option></select></label><label class="account-checkbox"><input name="is_active" type="checkbox" ${user.is_active ? 'checked' : ''} ${user.id === identity.user.id ? 'disabled' : ''}> Tài khoản hoạt động</label>` : '<label>Mật khẩu mới<input name="new_password" type="password" autocomplete="new-password" minlength="10" maxlength="128" required></label><label>Nhập lại mật khẩu<input name="confirm_password" type="password" autocomplete="new-password" minlength="10" maxlength="128" required></label><p>Các phiên đăng nhập cũ sẽ bị thu hồi.</p>'}<p class="account-error" role="alert"></p></div><div class="dialog-actions"><button type="button" class="btn btn-secondary" data-action="close-modal">Hủy</button><button class="btn btn-primary" type="submit">Lưu thay đổi</button></div></form>`);
    }
  } catch (error) {element.disabled=false;showToast(error.message,'error');}
  return true;
}

document.addEventListener('submit', async event => {
  const form = event.target;
  if (!['auth-login-form','account-password-form','account-create-form','account-admin-form'].includes(form.id)) return;
  event.preventDefault();
  const button = form.querySelector('[type="submit"]');
  const errorBox = form.querySelector('.account-error');
  const values = Object.fromEntries(new FormData(form));
  button.disabled = true;errorBox.textContent='';
  try {
    const candidate = values.new_password || values.password;
    if ('confirm_password' in values && candidate !== values.confirm_password) throw new Error('Hai lần nhập mật khẩu chưa khớp.');
    delete values.confirm_password;
    if (form.id === 'auth-login-form') {
      await api(firstRun ? '/auth/setup' : '/auth/login',json('POST',values));
      localStorage.removeItem('dv-active-job');location.reload();
    } else if (form.id === 'account-password-form') {
      await api('/auth/password',json('POST',values));form.reset();showToast('Đã đổi mật khẩu. Các phiên khác đã được thu hồi.');
    } else if (form.id === 'account-create-form') {
      await api('/admin/users',json('POST',values));showToast('Đã tạo tài khoản.');window.dispatchEvent(new HashChangeEvent('hashchange'));
    } else {
      const id = form.dataset.id;
      const reset = form.dataset.kind === 'reset';
      const old = accounts.find(user=>user.id === id);
      if (!reset) {values.is_active = form.elements.is_active.checked;values.role = form.elements.role.value || old.role;}
      await api(`/admin/users/${encodeURIComponent(id)}${reset ? '/password' : ''}`,json(reset ? 'POST' : 'PATCH',values));
      closeModal();showToast('Đã cập nhật tài khoản.');window.dispatchEvent(new HashChangeEvent('hashchange'));
    }
  } catch (error) {errorBox.textContent=error.message;}
  finally {button.disabled=false;}
});
window.addEventListener('dauvet-auth-expired',()=>location.reload());
