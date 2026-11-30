const browserLocation = globalThis.location || globalThis.window?.location;
export const API_ROOT = ['5173', '5500'].includes(browserLocation?.port)
  ? `${browserLocation.protocol}//${browserLocation.hostname}:8000/api`
  : '/api';

export async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(`${API_ROOT}${path}`, options);
  } catch {
    throw new Error('Không thể kết nối backend. Hãy chạy run_backend.bat rồi tải lại trang.');
  }
  let data;
  try { data = await response.json(); } catch { data = {}; }
  if (!response.ok) {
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
