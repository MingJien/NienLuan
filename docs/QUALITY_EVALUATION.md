# Đánh giá chất lượng Dấu Vết

Mẫu tổng hợp có đáp án xác định trước. Không phải tập chuẩn đại diện mọi tài liệu thực tế.

Phiên bản bộ mẫu: dauvet_quality_v1. SHA-256: 0de8e857bf7f5f9a21c77d8dfdd42fb91d09367f0ce8bbf974b06d411c148863.

Tổng số ca: 56; lỗi thực thi: 0.
- Văn bản: 36/36 ca đúng độ phủ.
- OCR: WER gộp 0.76%; CER gộp 0.14%; 0 ca lỗi thực thi.
- Ảnh: precision 100.00%; recall 75.00%; F1 85.71%.

Các lỗi OCR, trường hợp ảnh bỏ sót hoặc nhận nhầm được giữ nguyên trong JSON. Không dùng tỷ lệ trên mẫu tổng hợp để khẳng định độ chính xác cho mọi tài liệu.

| Ca | Nhóm | Kết quả | ms |
|---|---|---|---|
| Trùng toàn bộ · ngưỡng 4 | text | Đúng | 0.11 |
| Trùng toàn bộ · ngưỡng 8 | text | Đúng | 0.03 |
| Trùng toàn bộ · ngưỡng 12 | text | Đúng | 0.01 |
| Trùng toàn bộ · ngưỡng 24 | text | Đúng | 0.01 |
| Không có đoạn trùng · ngưỡng 4 | text | Đúng | 0.03 |
| Không có đoạn trùng · ngưỡng 8 | text | Đúng | 0.01 |
| Không có đoạn trùng · ngưỡng 12 | text | Đúng | 0.01 |
| Không có đoạn trùng · ngưỡng 24 | text | Đúng | 0.01 |
| Trùng một phần · ngưỡng 4 | text | Đúng | 0.03 |
| Trùng một phần · ngưỡng 8 | text | Đúng | 0.01 |
| Trùng một phần · ngưỡng 12 | text | Đúng | 0.01 |
| Trùng một phần · ngưỡng 24 | text | Đúng | 0.01 |
| Nhiều nguồn chồng lấn · ngưỡng 4 | text | Đúng | 0.04 |
| Nhiều nguồn chồng lấn · ngưỡng 8 | text | Đúng | 0.01 |
| Nhiều nguồn chồng lấn · ngưỡng 12 | text | Đúng | 0.01 |
| Nhiều nguồn chồng lấn · ngưỡng 24 | text | Đúng | 0.01 |
| Cùng nội dung ở hai nguồn · ngưỡng 4 | text | Đúng | 0.03 |
| Cùng nội dung ở hai nguồn · ngưỡng 8 | text | Đúng | 0.03 |
| Cùng nội dung ở hai nguồn · ngưỡng 12 | text | Đúng | 0.01 |
| Cùng nội dung ở hai nguồn · ngưỡng 24 | text | Đúng | 0.01 |
| Dấu câu và hoa thường · ngưỡng 4 | text | Đúng | 0.05 |
| Dấu câu và hoa thường · ngưỡng 8 | text | Đúng | 0.02 |
| Dấu câu và hoa thường · ngưỡng 12 | text | Đúng | 0.01 |
| Dấu câu và hoa thường · ngưỡng 24 | text | Đúng | 0.01 |
| Tiếng Việt dấu tổ hợp và emoji · ngưỡng 4 | text | Đúng | 0.10 |
| Tiếng Việt dấu tổ hợp và emoji · ngưỡng 8 | text | Đúng | 0.02 |
| Tiếng Việt dấu tổ hợp và emoji · ngưỡng 12 | text | Đúng | 0.01 |
| Tiếng Việt dấu tổ hợp và emoji · ngưỡng 24 | text | Đúng | 0.01 |
| Hai vị trí trùng trong tài liệu đích · ngưỡng 4 | text | Đúng | 0.04 |
| Hai vị trí trùng trong tài liệu đích · ngưỡng 8 | text | Đúng | 0.01 |
| Hai vị trí trùng trong tài liệu đích · ngưỡng 12 | text | Đúng | 0.01 |
| Hai vị trí trùng trong tài liệu đích · ngưỡng 24 | text | Đúng | 0.01 |
| Tài liệu dưới ngưỡng · ngưỡng 4 | text | Đúng | 0.02 |
| Tài liệu dưới ngưỡng · ngưỡng 8 | text | Đúng | 0.01 |
| Tài liệu dưới ngưỡng · ngưỡng 12 | text | Đúng | 0.01 |
| Tài liệu dưới ngưỡng · ngưỡng 24 | text | Đúng | 0.01 |
| PNG tiếng Việt rõ chữ | ocr | WER 0.00% | 204.48 |
| PNG tiếng Anh rõ chữ | ocr | WER 0.00% | 246.50 |
| Ảnh scan tiếng Việt bị mờ | ocr | WER 0.00% | 202.92 |
| Ảnh scan tiếng Việt nghiêng 2,5 độ | ocr | WER 0.00% | 188.76 |
| Ảnh tiếng Việt độ phân giải thấp | ocr | WER 6.25% | 141.67 |
| PDF scan tiếng Việt | ocr | WER 0.00% | 218.98 |
| PDF lớp chữ và chữ trong ảnh | ocr | WER 0.00% | 352.27 |
| DOCX có văn bản và ảnh chứa chữ | ocr | WER 0.00% | 221.50 |
| Ảnh nguyên bản | image | Đúng | 183.53 |
| Ảnh thu nhỏ | image | Đúng | 65.97 |
| Ảnh nén JPEG | image | Đúng | 81.98 |
| Ảnh tăng sáng nhẹ | image | Đúng | 89.44 |
| Ảnh mờ nhẹ | image | Đúng | 142.04 |
| Ảnh xoay 2 độ | image | Đúng | 126.48 |
| Ảnh cắt viền 10 phần trăm | image | Sai | 110.51 |
| Ảnh lật ngang | image | Sai | 106.12 |
| Hình độc lập khác cấu trúc | image | Đúng | 115.82 |
| Ảnh trắng không có nội dung | image | Đúng | 77.53 |
| Ảnh đen không có nội dung | image | Đúng | 71.93 |
| Cùng mẫu bố cục nhưng chữ khác nhau | image | Đúng | 639.87 |
