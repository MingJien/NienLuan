import {esc, num, percent} from './ui.js';

export function renderVisualResult(data) {
  const visual = data.visual, extraction = data.options.extraction || {};
  const warnings = extraction.warnings || [];
  const note = extraction.ocr_units ? `<p class="ocr-notice">Đã OCR ${num(extraction.ocr_units)} trang / ảnh bằng tiếng Việt và Anh. Chữ OCR được so khớp trong hai khung văn bản bên dưới; lỗi nhận diện có thể ảnh hưởng kết quả.</p>` : '';
  if (!visual?.target_count) return note + warnings.map(w=>`<p class="method-warning">${esc(w)}</p>`).join('');
  return `${note}<section class="panel visual-results"><div class="panel-head"><div><h2>Đối chiếu hình ảnh</h2><p>${num(visual.matched_count)} / ${num(visual.target_count)} ảnh có nguồn gần giống · độ phủ ảnh ${percent(visual.coverage)}</p></div></div>
    <p class="visual-method">So hình dạng, cấu trúc và màu sắc (pHash). Điểm gần giống dùng để xem xét từng cặp ảnh, không phải xác suất sao chép hay tương đồng ngữ nghĩa. Kết quả ảnh được tính riêng với tỷ lệ trùng chữ.</p>
    ${visual.matches.length ? `<div class="visual-match-list">${visual.matches.map((match,index) => {
      const target = visual.target_assets[match.target_index], source = visual.source_assets[match.source_asset];
      const sourceTitle = match.reference?.title || match.source_name;
      return `<details class="visual-match" ${index === 0 ? 'open' : ''}><summary><span>${esc(target.label)} ↔ ${esc(sourceTitle)}</span><strong>${percent(match.score)} · ${match.exact ? 'Trùng điểm ảnh' : 'Gần giống'}</strong></summary><div class="visual-pair"><figure><img src="${esc(target.thumbnail)}" alt="${esc(target.label)}" loading="lazy"><figcaption>Tài liệu kiểm tra · ${esc(target.label)}</figcaption></figure><figure><img src="${esc(source.thumbnail)}" alt="${esc(source.label)}" loading="lazy"><figcaption>(${esc(sourceTitle)}, ${source.page ? 'trang ' + num(source.page) + ', ' : ''}${esc(source.label)})</figcaption></figure></div>${match.ocr_score != null ? `<p class="image-ocr-score">Tương đồng chữ OCR giữa hai ảnh: <strong>${percent(match.ocr_score)}</strong></p>` : ''}${target.ocr_excerpt || source.ocr_excerpt ? `<details class="image-ocr-details"><summary>Xem chữ nhận diện trong hai ảnh</summary><div class="visual-pair"><p>${esc(target.ocr_excerpt || 'Chưa có chữ OCR riêng cho ảnh này.')}</p><p>${esc(source.ocr_excerpt || 'Chưa có chữ OCR riêng cho ảnh này.')}</p></div></details>` : ''}</details>`;
    }).join('')}</div>` : '<p class="visual-method">Không có cặp ảnh nào đạt ngưỡng gần giống trong các nguồn đã chọn.</p>'}
    ${visual.truncated ? '<p class="method-warning">Hiển thị tối đa 500 cặp ảnh. Độ phủ vẫn tính trên toàn bộ ảnh đã đối chiếu.</p>' : ''}</section>${warnings.map(w=>`<p class="method-warning">${esc(w)}</p>`).join('')}`;
}
