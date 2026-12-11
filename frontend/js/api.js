const browserLocation = globalThis.location || globalThis.window?.location;
export const API_ROOT = ['5173', '5500'].includes(browserLocation?.port)
  ? `${browserLocation.protocol}//${browserLocation.hostname}:8000/api`
  : '/api';

let csrfToken = '';
export function setCsrfToken(value) {csrfToken = value || '';}

export async function api(path, options = {}) {
  let response;
  try {
    const headers = new Headers(options.headers || {});
    if (csrfToken && ['POST','PATCH','DELETE','PUT'].includes((options.method || 'GET').toUpperCase())) headers.set('X-CSRF-Token', csrfToken);
    response = await fetch(`${API_ROOT}${path}`, {...options, headers, credentials:'include'});
  } catch {
    throw new Error('Không thể kết nối backend. Hãy chạy run_backend.bat rồi tải lại trang.');
  }
  let data;
  try { data = await response.json(); } catch { data = {}; }
  if (data.csrf_token) setCsrfToken(data.csrf_token);
  if (!response.ok) {
    if (response.status === 401 && !path.startsWith('/auth/')) globalThis.dispatchEvent?.(new CustomEvent('dauvet-auth-expired'));
    const error = new Error(data.error || `Máy chủ trả về lỗi HTTP ${response.status}.`);
    error.status = response.status;
    throw error;
  }
  return data;
}

export function uploadForm(fileKey, files, data = {}) {
  const form = new FormData();
  for (const f of (Array.isArray(files) ? files : [files])) form.append(fileKey, f);
  Object.entries(data).forEach(([key, val]) => form.append(key, String(val)));
  return form;
}
