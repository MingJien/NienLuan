# Kiểm thử và nghiệm thu Dấu Vết

Kết quả kiểm tra trên Windows ngày 21/11/2026 với Python 3.12.14, SQLite và Microsoft Edge headless.

| Nhóm kiểm tra | Kết quả |
| --- | --- |
| Unit và integration backend | 116 ca đạt |
| JavaScript hiển thị kết quả | 16 ca đạt |
| Bộ dữ liệu có độ phủ dự kiến | 36/36 trường hợp đạt |
| Bộ so khớp tối ưu đối chiếu thuật toán vét cạn | 150 bộ dữ liệu ngẫu nhiên có seed cố định đạt |
| Trình duyệt desktop 1440px và điện thoại 390px | Luồng nghiệm thu đạt |
| Thư viện Python | pip check đạt |

## Chạy lại

    .\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
    .\.venv\Scripts\python.exe -m pytest backend\tests -q
    .\.venv\Scripts\python.exe backend\evaluate.py
    npm install
    npx playwright install chromium
    npm test
    npm run test:e2e

Có thể đặt BROWSER_EXECUTABLE đến Chrome/Edge có sẵn. E2E tạo database thử và máy chủ riêng ở cổng tạm, tự đóng và dọn dữ liệu thử sau khi chạy.

## Nội dung đã kiểm tra

- Thêm, xem, xóa tài liệu và xử lý tải trùng, gồm nhiều yêu cầu đồng thời.
- TXT UTF-8, UTF-8 BOM, UTF-16, DOCX có bảng gộp và bảng lồng, PDF có lớp văn bản.
- TXT/DOCX/PDF qua API tải lên và đối chiếu.
- Tài liệu hỏng, tệp không hỗ trợ, quá dung lượng, kho trống, tài liệu ngắn và upload theo lô có một tệp lỗi.
- Tiếng Việt Unicode NFC/NFD, dấu câu, hoa thường, dấu thanh và emoji.
- Vị trí đoạn khớp, nhiều nguồn chồng lấn, nhiều vị trí trong cùng một nguồn và cùng tài liệu đích.
- Chọn đoạn bị che bởi đoạn dài hơn, lọc theo nguồn và điều hướng đoạn trước/tiếp.
- Tỷ lệ hợp các khoảng khớp, từ chối toàn bộ lượt khi vượt giới hạn tài nguyên.
- Lưu tham số, chuẩn hóa, phiên bản thuật toán, số nguồn và thời gian đối chiếu.
- Mở lại lịch sử sau khi xóa nguồn, sau khi khởi tạo lại ứng dụng và với cấu hình thuật toán v1.
- Xuất PDF, trích xuất lại chữ tiếng Việt để kiểm tra, soát trang PDF và giao diện bằng ảnh.
- Giao diện dùng chung origin với API, từ chối nguồn và Host không hợp lệ.
- Menu điện thoại, bố cục 390px và hoạt động khi font mạng bị chặn.
- Thẻ thống kê có số liệu và mô tả thẳng hàng, biểu tượng chọn tệp nằm giữa vùng tải lên ở các chiều rộng 390, 768, 1024 và 1440px.
- Phát hiện và tái tạo môi trường Python được sao chép từ máy khác.

## Đánh giá hiệu năng

Dữ liệu đầu vào, số vị trí dự kiến, số vị trí thực tế, tỷ lệ và thời gian theo các ngưỡng 4, 8, 12, 24 được lưu trong EVALUATION.json. EVALUATION.md trình bày các phép đo so sánh với matcher trước khi sửa.

Các phép đo dùng dữ liệu tổng hợp, lấy trung vị ba lần chạy liên tiếp trên cùng máy. Bộ nhớ đệm token được tái sử dụng giữa các lần chạy và có giới hạn dung lượng. Mỗi kết quả kiểm tra thực tế cũng lưu thời gian so khớp để có thể đánh giá với tài liệu của nhóm.

## Phạm vi triển khai đã xác minh

Bản chạy cục bộ dùng Waitress và SQLite tại http://127.0.0.1:8000. Nhánh cấu hình PostgreSQL cần một máy chủ PostgreSQL hoặc Docker Engine đang chạy để kiểm thử kết nối thực tế.

## Chọn nguồn và hàng đợi xử lý

Các ca kiểm thử bổ sung xác nhận nguồn chọn riêng cho đúng tỷ lệ, từ chối danh sách rỗng/sai định dạng/nguồn đã xóa, giữ cấu hình khi tải lại trang và chỉ so sánh bản nguồn tại thời điểm gửi.

Kiểm tra hủy khi đang chạy, khi còn trong hàng đợi và khi đã tính xong nhưng chưa ghi kết quả. Lượt đã hủy không tạo lịch sử kết quả hoặc bản nguồn dở dang. Hủy sau khi hoàn tất trả lại kết quả đã hoàn tất. Hàng đợi tối đa bốn lượt, dùng một worker; tiến trình cập nhật theo số nguồn đã xử lý.

E2E dùng một khoảng dừng có kiểm soát trong máy chủ thử để xác nhận trạng thái chạy, tải lại trang và hủy. Bản triển khai bình thường chạy trực tiếp theo tốc độ xử lý thực tế.

Hai khung có chiều rộng và chiều cao bằng nhau trên desktop, tiêu đề cùng hàng, chuyển thành xếp dọc ở chiều rộng tối đa 800px. Các kiểm tra hình học được thực hiện ở 390, 768, 1024 và 1440px. Có ca tên tệp dài, văn bản nguồn dài, Unicode và nguồn bị xóa.

## OCR, phân kho và hình ảnh

- API từ chối tải không chọn kho, kho không tồn tại, tên kho trùng sau chuẩn hóa Unicode, xóa kho còn tài liệu, chuyển tệp trùng vào kho đích.
- Sửa tên/tác giả/năm/mô tả/nhãn, tìm theo metadata tiếng Việt, thống kê theo kho và chọn kho nguồn.
- Ảnh PNG và PDF scan thực tế qua OCR vie+eng, DOCX có ảnh, PDF vừa có chữ vừa có ảnh, tái sử dụng lớp OCR ẩn để tránh nhân đôi nội dung. OCR có thể sai khoảng trắng; bài kiểm tra xác nhận đoạn nhận diện đúng vẫn đối chiếu được, không giả định độ chính xác tuyệt đối.
- Thiếu mô hình OCR phải trả thông báo cài đặt; hủy ngay giai đoạn OCR phải dọn payload, không ghi lịch sử.
- Hình không có chữ vẫn đối chiếu được; ảnh thay đổi kích thước/nén JPEG được nhận diện gần giống, ảnh khác màu/cấu trúc không bị nhận nhầm trong bộ mẫu.
- Di trú SQLite cũ hai lần vẫn giữ tài liệu và không tạo kho legacy trùng.
- Trình duyệt: wizard chọn tệp → chọn/tạo kho, sửa metadata; OCR PDF scan; nguồn theo kho; ảnh gần giống; giữ thumbnail sau xóa nguồn; báo cáo PDF có phần ảnh; tô đỏ và bấm đoạn nhảy về đúng nguồn.
- Các bố cục thư viện, hai khung và kết quả ảnh được kiểm tra tại 390, 768, 1024, 1440 px.

Đây là kiểm thử chức năng trên dữ liệu tổng hợp; chưa có tập dữ liệu gán nhãn đủ lớn để công bố precision/recall OCR hay độ chính xác tổng quát của so ảnh.

## Hiệu ứng loading OCR

Thanh tiến trình mảnh nền tối, viền tím và hai vệt cam chuyển động ở cả trang kiểm tra lẫn khi thêm tài liệu vào kho. OCR chưa có phần trăm dùng hoạt ảnh lặp; so khớp nguồn dùng phần trăm thật. Đã kiểm tra giữ nguyên phần tử hoạt ảnh qua các lần polling, trạng thái hủy/dừng, hỗ trợ prefers-reduced-motion và bố cục 390/768/1024/1440px. Luồng E2E tải kho, OCR scan, xem kết quả và hủy vẫn đạt sau thay đổi.

## Nghiệm thu dẫn nguồn và internet (21/11/2026)

- 39 ca bổ sung cho citation trang 7, đoạn Word, khoảng trùng qua hai trang, Unicode, ngưỡng cảnh báo tại biên 15/30%, nguồn ảnh không chữ, tham số cảnh báo lỗi.
- Khóa API không xuất hiện trong health/kết quả; thiếu key báo cấu hình. Tìm kiếm mặc định tắt; internet-only không vô tình gồm cả kho. Toàn bộ nguồn lỗi không lưu kết quả 0% giả; hủy ở phase internet dọn snapshot và payload.
- Chặn URL file/FTP, tài khoản, cổng riêng, loopback/private/link-local, IPv4-mapped IPv6, DNS public/private lẫn nhau và redirect vào mạng nội bộ. HTML bỏ script/menu, giữ metadata/đoạn nguồn, mẫu tìm kiếm không gửi toàn bộ tài liệu.
- Trình duyệt: đọc bố cục chia trang, bấm ghi chú trang 7, đổi kiểu đọc/ngữ cảnh, cảnh báo tùy chỉnh, internet provider mô phỏng, URL và trạng thái nguồn không bị đánh dấu nhầm là đã xóa. Desktop/mobile 390/768/1024/1440px và PDF có ghi chú.
- Kiểm chứng mạng thật: đọc HTML Python.org và PDF `basicapi.pdf` của Mozilla thành công; W3C trả 403 được từ chối đúng; PDF vượt 60 ảnh bị chặn theo giới hạn tài nguyên. Chưa nghiệm thu Brave Search thật do chưa có API key.
- Bộ 36 ca EVALUATION chỉ đo độ phủ n-gram dự kiến. Chưa có tập gán nhãn để công bố precision/recall OCR, tìm nguồn internet hoặc so ảnh tổng quát.

## Loại trừ, rà soát và bộ đánh giá (21/11/2026)

- Backend: 141 ca toàn bộ; JavaScript: 22 ca toàn bộ. Ca mới kiểm tra hợp vùng loại trừ, mẫu số rỗng, khôi phục, duyệt nhiều nguồn chồng nhau, rollback, xung đột phiên bản, Unicode, xóa nguồn, PDF, WER/CER, xuất báo cáo và hủy lượt đánh giá.
- E2E trên database tạm: bôi chọn có emoji, bật/tắt vùng, câu mẫu trước/sau kiểm tra, nhận xét chứa HTML được escape, lọc trạng thái, nhật ký, mở lại sau xóa nguồn; chạy thật bộ 56 ca, tải JSON/CSV, hủy lượt và xác nhận không thêm tài liệu/lịch sử kiểm tra vào kho người dùng.
- Kiểm tra hình học ở 390/768/1024/1440 px và soát báo cáo PDF.
- [Bộ đánh giá mới](QUALITY_EVALUATION.md) công bố WER/CER và precision/recall/F1 trên dữ liệu tổng hợp có đáp án trước. Đây chưa phải độ chính xác tổng quát trên tài liệu thực hoặc tìm nguồn internet. Các ghi chú trước đây về chưa có bộ đo OCR/ảnh được thay thế trong phạm vi mẫu tổng hợp này.
- Hướng dẫn tái hiện: [REVIEW_QUALITY.md](REVIEW_QUALITY.md).


## Tài khoản và phân quyền (11/12/2026)

- Backend: 169 ca đạt, gồm 22 ca xác thực/phân quyền mới. Các ca thuật toán/API cũ dùng cấu hình TESTING; bộ xác thực bật AUTH_ENABLED rõ ràng. Bản chạy thông thường luôn bật xác thực.
- JavaScript: 22 ca đạt. E2E cũ chạy với phiên đăng nhập quản trị và vẫn đạt luồng kho, OCR, ảnh, đối chiếu, Internet mô phỏng, loại trừ/rà soát, PDF, bộ đánh giá và kho rỗng.
- E2E tài khoản dùng database tạm và ba tài khoản độc lập: thiết lập quản trị đầu tiên; đăng nhập sai/đúng; cấp tài khoản; tạo kho chung; người dùng chỉ đọc kho chung; kho/lịch sử riêng; chặn ID và đường dẫn báo cáo của người khác; đổi mật khẩu thu hồi phiên khác; đăng xuất; khóa tài khoản; bố cục 390/768/1440 px. Đã soát ảnh giao diện và logo mới.
- Backend kiểm tra CSRF, Origin, cookie HttpOnly/SameSite, token phiên lưu dạng băm, scrypt, nguồn chọn giả mạo, chuyển kho trái quyền, hủy job của người khác, quyền lượt đánh giá và giới hạn đăng nhập sai.
- Di trú thử trên bản sao database thực: giữ nguyên 2 kho, 4 tài liệu, 12 lịch sử, 15 đoạn khớp và 3 snapshot nguồn; các bảng rà soát cũ cũng giữ nguyên. Dữ liệu cũ thuộc quản trị đầu tiên, không tự công bố thành kho chung. Database gốc đã được sao lưu.
- Chạy lại: `.venv\Scripts\python.exe -m pytest backend/tests -q`, `npm test`, `npm run test:e2e`, `npm run test:auth:e2e`. E2E cần Playwright và trình duyệt; có thể dùng PLAYWRIGHT_MODULE/BROWSER_EXECUTABLE.
- Phạm vi: Windows, SQLite, Edge headless. Chưa kiểm chứng triển khai HTTPS qua mạng hoặc PostgreSQL thực tế trong lần bổ sung này.
