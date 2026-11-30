// Keep the progress bar mounted across polls so its animation never restarts every 400ms.
export function updateScanProgress(host, {value = 0, indeterminate = false, paused = false, stopping = false, label = 'Tiến trình kiểm tra'} = {}) {
  if (!host.querySelector('.scan-loader')) {
    host.innerHTML = `<div class="scan-loader" role="progressbar" aria-valuemin="0" aria-valuemax="100">
      <div class="scan-track" aria-hidden="true"><span class="scan-rail"><span class="scan-fill"></span></span></div>
      <div class="scan-caption"><span class="scan-caption-label">ĐANG QUÉT TÀI LIỆU</span><span class="scan-caption-value"></span></div>
    </div>`;
  }
  const loader = host.querySelector('.scan-loader');
  const progress = Math.max(0, Math.min(100, Number(value) || 0));
  loader.classList.toggle('is-indeterminate', indeterminate);
  loader.classList.toggle('is-paused', paused);
  loader.style.setProperty('--scan-progress', progress + '%');
  loader.setAttribute('aria-label', label);
  if (indeterminate) loader.removeAttribute('aria-valuenow');
  else loader.setAttribute('aria-valuenow', String(progress));
  const finished = progress === 100 && !indeterminate;
  const caption = finished ? '100%' : stopping ? 'Đang dừng…' : paused ? 'Đã dừng' : indeterminate ? 'Đang xử lý…' : `${progress}%`;
  loader.setAttribute('aria-valuetext', indeterminate ? label + ' · đang xử lý' : caption);
  const captionNode = loader.querySelector('.scan-caption-value');
  if (captionNode.textContent !== caption) captionNode.textContent = caption;
  const labelNode = loader.querySelector('.scan-caption-label');
  const captionLabel = finished ? 'QUÉT HOÀN TẤT' : stopping ? 'ĐANG DỪNG XỬ LÝ' : paused ? 'XỬ LÝ ĐÃ DỪNG' : 'ĐANG QUÉT TÀI LIỆU';
  if (labelNode.textContent !== captionLabel) labelNode.textContent = captionLabel;
}
