# Kết quả đánh giá Dấu Vết

Môi trường Python 3.12.14 trên Windows-11-10.0.26300-SP0. Đo lúc 2026-11-21T01:54:46.035308+00:00.

Dữ liệu tổng hợp trong `samples/evaluation_cases.json` có số vị trí trùng được xác định trước. Kết quả phản ánh độ phủ theo quy tắc so khớp nguyên văn của ứng dụng.

Đã đạt 36/36 trường hợp với các ngưỡng 4, 8, 12 và 24. Có trùng toàn bộ, trùng một phần, không trùng, nhiều nguồn chồng lấn, hoa thường, dấu tổ hợp và emoji.

Chi tiết số vị trí dự kiến, thực tế, tỷ lệ và thời gian của từng trường hợp nằm trong `EVALUATION.json`.

| Kịch bản | Hiện tại (ms) | Phiên bản trước (ms hoặc lỗi) |
| --- | ---: | --- |
| 2.000 từ, 30 nguồn trùng toàn bộ | 40.386 | Chưa đo |
| 10.000 từ, 10 nguồn trùng toàn bộ | 79.138 | Chưa đo |
| 500 từ lặp, một nguồn | 42.415 | Chưa đo |
| Cụm 5 từ lặp, ngưỡng 24 | 4.253 | Chưa đo |

Mỗi phép đo hiệu năng lấy trung vị của ba lần chạy trên cùng máy. Thời gian gồm tách từ, lập chỉ mục, so khớp và tạo các trích đoạn. Dữ liệu sinh có cấu trúc lặp rõ để tái lập phép đo.

Chạy lại bằng `.venv\Scripts\python.exe backend\evaluate.py`. Tham số `--baseline` nhận đường dẫn đến mã matcher phiên bản trước nếu cần so sánh.
