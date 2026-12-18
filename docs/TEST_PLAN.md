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
- E2E trên database tạm: bôi chọn có emoji, bật/tắt vùng, câu mẫu trước/sau kiểm tra, nhận xét chứa HTML được escape, danh sách đoạn không lọc theo đánh giá, nhật ký, mở lại sau xóa nguồn; chạy thật bộ 56 ca, tải JSON/CSV, hủy lượt và xác nhận không thêm tài liệu/lịch sử kiểm tra vào kho người dùng.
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


## Quản lý và duyệt tài liệu (13/12/2026)

- Kết quả cuối: 184/184 kiểm thử backend, 22/22 kiểm thử JavaScript và cả ba luồng E2E (đối chiếu/OCR, tài khoản, quản lý tài liệu) đạt.
- Thay đổi quyền theo yêu cầu: admin xem/quản lý mọi tài liệu qua `/api/admin/documents`, gồm tài liệu riêng tư. API cá nhân và lịch sử đối chiếu vẫn giữ phạm vi của tài khoản. Người dùng không vào được API quản trị.
- Tất cả tài liệu ghi người tải từ phiên đăng nhập và vai trò tại thời điểm tải. Kiểm tra tab admin/người dùng, tìm tên tài khoản, lọc trạng thái/phạm vi, phân trang 23 dòng và việc không đổi người tải khi sửa/thay tệp hoặc đổi vai trò tài khoản.
- Công khai: người dùng phải chờ duyệt; Admin công khai tài liệu của mình sau khi chọn kho chung và xác nhận, không cần tự duyệt. Kiểm tra hủy xác nhận không lưu dữ liệu. Với tài liệu người dùng, trước duyệt không có ở kho chung, không đọc/tải/chọn nguồn bằng ID giả mạo. Sau duyệt, nguồn dùng chung đối chiếu đúng. Từ chối cần lý do, chủ sở hữu có thể gửi lại; sửa/thay tệp làm hủy duyệt. Duyệt với phiên bản cũ bị chặn; không duyệt vào kho riêng hoặc tạo bản trùng trong cùng kho chung.
- Tải xuống giữ nguyên bytes gốc; thay tệp đổi nội dung/SHA và tệp tải cùng lúc. Tệp hỏng hoặc batch không hợp lệ không làm hỏng dữ liệu đã lưu. Xóa tài liệu xóa bytes gốc nhưng giữ snapshot/lịch sử. Nguồn dự phòng của lịch sử cũ không đọc nội dung riêng tư mới.
- E2E Edge: đăng nhập ba tài khoản độc lập; tải riêng tư/công khai qua giao diện; danh sách quản trị; xem trước tài liệu riêng tư của người dùng; tải đúng bytes; sửa; duyệt; đối chiếu nguồn chung; thay tệp, từ chối, gửi lại, duyệt lại; xóa; kiểm tra 390/768/1440 px. Chạy: `npm run test:documents:e2e`.
- E2E OCR/ảnh/PDF/rà soát và E2E tài khoản cũ đã chạy lại thành công. Kiểm thử dùng database tạm; không nạp tài khoản demo vào dữ liệu thật.
- Nâng cấp đã được thử hai lần trên bản sao database thật: giữ 2 kho, 4 tài liệu, 12 lượt kiểm tra, 15 đoạn khớp, 3 snapshot và các bảng nhận xét; không tự duyệt lại bản pending/rejected khi khởi động lại. Database thật được sao lưu trước khi khởi động bản cập nhật.
- Tài liệu cũ không có bytes gốc được ghi rõ và có bản chữ trích xuất để tải; tải lại tệp giống hệt hoặc Thay tệp để bổ sung. Chưa nghiệm thu PostgreSQL thực tế hoặc triển khai qua Internet trong lần cập nhật này.

## Thông báo, phiên bản, nhật ký và xuất danh sách (14/12/2026)

- Kết quả: 195/195 kiểm thử backend, 22/22 kiểm thử JavaScript; cả bốn luồng E2E (đối chiếu/OCR, tài khoản, quản lý tài liệu, thông báo/lịch sử/xuất danh sách) đạt trên Edge headless và SQLite.
- Thông báo: admin nhận tài liệu công khai chờ duyệt, chủ sở hữu nhận kết quả duyệt/từ chối và thay đổi của admin. Kiểm tra số chưa đọc, đọc từng mục/tất cả, làm mới, liên kết mở đúng tài liệu, giới hạn theo người nhận và thu hồi quyền admin. Giao dịch thất bại không tạo thông báo sai.
- Phiên bản: thay tệp tạo phiên bản mới; sửa metadata không nhân bản tệp. Xem nội dung và tải lại đúng bytes từng phiên bản; tài liệu cũ thiếu tệp gốc có bản TXT. Người đọc kho chung không xem phiên bản cũ hoặc nhật ký riêng. Xóa tài liệu xóa các bản tệp, giữ sự kiện nhật ký.
- Nhật ký: kiểm tra người thực hiện, vai trò, thời gian và thay đổi trước/sau; admin tìm/lọc toàn bộ sự kiện, gồm tài liệu đã xóa. Không có API sửa/xóa nhật ký.
- CSV/Excel: xuất toàn bộ kết quả theo bộ lọc, không chỉ trang hiện tại; kiểm tra tài khoản thường bị chặn, danh sách rỗng và ghi nhật ký xuất. CSV có BOM và vô hiệu hóa chuỗi công thức nguy hiểm; XLSX lưu văn bản bằng inlineStr. Tệp XLSX đã được đọc lại bằng openpyxl, xác nhận 16 cột, dữ liệu, cố định hàng đầu và bộ lọc.
- E2E mới kiểm tra thông báo đến màn hình duyệt, chủ sở hữu nhận kết quả, thay tệp v1/v2, tải bản gốc, nhật ký, xuất theo bộ lọc, xóa tài liệu và giao diện 390px. Chạy `npm run test:history:e2e` (cần Playwright và trình duyệt, tương tự các bộ E2E còn lại).
- Đã sao lưu database thật trước nâng cấp. Bản đang chạy giữ nguyên 2 tài khoản, 4 kho, 4 tài liệu, 12 lượt kiểm tra, 15 đoạn khớp và 3 snapshot nguồn; khóa ngoại hợp lệ, cả 4 tài liệu có phiên bản ban đầu. Khởi động lặp không nhân đôi phiên bản nền. Các tệp đã bị ghi đè trước nâng cấp không thể khôi phục; mốc ghi nhận dữ liệu cũ được hiển thị rõ.
- Phạm vi xác nhận: máy Windows cục bộ, SQLite và Edge. Chưa kiểm chứng PostgreSQL thực tế hoặc triển khai qua Internet trong lần bổ sung này.

## Chọn kho khi tải tài liệu (14/12/2026)

- Rút gọn lựa chọn phạm vi thành “Riêng tư” và “Công khai” ở form tải lên, sửa thông tin và quản trị; tài liệu công khai vẫn chờ quản trị viên duyệt.
- E2E quản lý tài liệu đã chạy lại thành công với các ca bổ sung: người dùng tạo kho CV ở trang thư viện rồi tải tệp; tự chọn kho vừa tạo; tải lại danh sách khi từ bước chọn tệp sang bước chọn kho; làm mới để nhận kho tạo ở tab khác mà giữ tệp, kho đã chọn và metadata; tạo kho trực tiếp trong form, báo tên trùng rồi thử lại; nút tạo kho được bật lại sau thành công. Kiểm tra tệp cuối cùng lưu đúng kho, kho riêng không hiện với tài khoản khác và giao diện 390px.
- `npm test`: 22/22 đạt. `npm run test:documents:e2e`: đạt toàn bộ luồng quản lý/duyệt cũ và các ca chọn kho mới, dùng database tạm. Bản localhost đang chạy đã phục vụ các tệp JavaScript cập nhật.

## Chuông thông báo và lịch sử đã xem (14/12/2026)

- Chuông mở danh sách thông báo chưa xem ngay trên trang hiện tại; chỉ mở chuông không đánh dấu đã xem. Chọn thông báo mới đánh dấu đã xem, cập nhật số trên chuông và mở tài liệu đúng theo quyền admin/người dùng. Thông báo đã xem không xuất hiện lại trong danh sách trên chuông nhưng vẫn nằm ở lịch sử.
- E2E thông báo đã chạy lại thành công: số 1 về 0 và ẩn badge; mở tài liệu cần duyệt từ danh sách chuông; lịch sử Tất cả/Chưa xem; xem lại thông báo cũ; đánh dấu tất cả; đóng bằng Escape (trả focus về chuông) và bấm ngoài; tài liệu đã xóa không dẫn đến màn hình lỗi. Chụp và soát giao diện desktop 1440px, mobile 390px; danh sách xổ xuống nằm trong khung màn hình.
- `npm test`: 22/22 đạt. `npm run test:history:e2e`: đạt, gồm cả phiên bản tệp, nhật ký, CSV/Excel và luồng thông báo cập nhật. Kiểm thử dùng database tạm; dữ liệu và trạng thái đã xem trong database người dùng được giữ nguyên.

## Rút gọn xuất danh sách, xem trước tệp và nguồn gốc kho chung (14/12/2026)

- Quản lý tài liệu chỉ còn Xuất Excel; đã bỏ nút, bộ tạo CSV và endpoint xuất CSV của danh sách quản lý. Kiểm thử xác nhận CSV trả 404, XLSX vẫn xuất đủ mọi trang theo bộ lọc, có nhật ký người xuất và giữ an toàn chuỗi công thức. Phần CSV/Excel trong các kết quả nghiệm thu phía trên mô tả trạng thái trước thay đổi này.
- API xem trước yêu cầu đăng nhập và CSRF, giới hạn 6 MB; trả trang PDF đã render, ảnh hoặc nội dung TXT/DOCX. Kiểm tra PDF có mật khẩu, tệp hỏng/rỗng/quá cỡ, UTF-16, DOCX có bảng/ảnh, giới hạn số trang/ký tự và không tạo tài liệu/lượt kiểm tra/phiên bản. Không chạy OCR khi xem trước.
- `npm run test:preview:e2e`: đạt với TXT/DOCX/PDF/PNG, nút Thay tệp mở trình chọn, kéo thả, đổi tệp nhanh không hiện nhầm bản xem trước cũ, lỗi tệp, giữ bản xem trước khi đổi trang, tiếp tục kiểm tra và không thực thi HTML trong nội dung. Đã soát ảnh desktop 1440px và mobile 390px; phần xem trước cuộn được và không tràn ngang.
- Kiểm tra tài khoản được tạo sau khi duyệt tài liệu: đọc kho chung thấy đúng kho gốc và tài khoản người tải; không đọc tài liệu riêng tư hoặc phiên bản riêng trong cùng kho gốc. Thông tin nguồn gốc được lưu cho cả lượt kiểm tra trực tiếp và qua hàng đợi. E2E quản lý tài liệu xác nhận nguồn gốc tại danh sách, hộp thoại và ghi chú nguồn trong kết quả.
- `npm test`: 22/22 đạt. E2E thông báo/lịch sử/Excel và E2E quản lý tài liệu đã chạy thành công sau thay đổi. Bản localhost đã khởi động lại với API xem trước và xuất Excel.

## Kiểm tra lại trong lượt hiện tại (cập nhật 15/12/2026)

- Bôi chọn và loại trừ một phần khớp; bấm Kiểm tra lại phải giữ nguyên URL/ID kết quả, vùng loại trừ, đánh giá và nguồn đã lưu. Không tải lại tệp về form hoặc tạo một bản ghi Check khác.
- Hiển thị lần kiểm tra lại và tỷ lệ sau loại trừ, số từ còn trùng trong từng đoạn; xem được các đoạn gốc. Loại trừ toàn bộ phần trùng phải có trạng thái không còn đoạn để chọn.
- Tải lại trang vẫn giữ trạng thái. Bật/tắt vùng hoặc đổi quy tắc sau đó phải báo kết quả lần trước đã có thay đổi; bấm kiểm tra lại lưu lần tiếp theo trong nhật ký. Chặn lưu với phiên bản cũ ở tab khác và tài khoản không sở hữu kết quả.
- Kiểm tra mới mở form trống; chọn tài liệu mới và chạy tạo ID riêng, kết quả trước vẫn còn trong lịch sử.
- Kiểm thử trình duyệt: `npm run test:preview:e2e`; backend: `pytest backend/tests/test_check_repeat.py backend/tests/test_exclusions_quality.py -q`.

## Thiết kế lại trang kết quả dùng chung (14/12/2026)

- Cả admin/người dùng dùng một bố cục kết quả: ba chỉ số văn bản; danh sách nguồn riêng; hai khung tài liệu; thông tin trích dẫn, đánh giá đoạn và quy tắc loại trừ thu gọn. Không tự mở danh sách vùng loại trừ dài ở đầu trang. Nút loại trừ vùng đã chọn nằm ngay dưới tài liệu kiểm tra; trạng thái mở các tùy chọn được giữ sau khi lưu.
- E2E tổng đạt: chọn nguồn/đoạn, ngữ cảnh, giữ dòng gốc, bôi chọn/khôi phục vùng loại trừ, quy tắc mẫu, đánh giá/nhận xét, nhật ký, OCR/ảnh, nguồn internet mô phỏng, báo cáo PDF và kho rỗng. E2E quản lý tài liệu cũng đạt với tài khoản người dùng xem nguồn gốc trong trang kết quả mới.
- Đã soát ảnh desktop 1440px và mobile 390px. Kiểm tra hình học 390/768/1024/1440px: hai khung bằng chiều rộng/chiều cao nội dung, cùng hàng tiêu đề trên desktop, xếp dọc ở màn hình nhỏ, không tràn ngang. JavaScript 22/22 ca đạt.
- Bản localhost phục vụ trực tiếp các tệp giao diện mới; tải lại trang để nhận cập nhật. Không thay đổi API hay công thức đối chiếu trong lần thiết kế này.

## Loại trừ trực tiếp và gom nhóm toàn ứng dụng (14/12/2026)

- Bôi vùng rồi bấm loại trừ áp dụng ngay; bỏ hộp thoại chọn loại/lý do. API chấp nhận thiếu lý do và dùng nhãn trung tính cho vùng thủ công. Nội dung đã lưu trước đây, lịch sử, làm tròn biên từ, kiểm tra phiên bản và khả năng khôi phục giữ nguyên. Bộ `test_exclusions_quality.py`: 25/25 đạt, gồm ca loại trừ không gửi lý do rồi khôi phục.
- Các nhóm giao diện dùng chung: Cài đặt nâng cao trên trang kiểm tra; mở/thu danh sách kho, cấp tài khoản, mô tả bộ mẫu và từng phần phương pháp; menu Thêm cho thao tác phụ của admin; bảng/danh sách thông báo/nhật ký cuộn trong khung, phân trang ở bên ngoài. Thanh bên tách nhóm Công cụ hỗ trợ và Quản trị theo quyền. Các nhóm đang mở được giữ khi cùng trang cập nhật nội dung.
- JavaScript 22/22 đạt. Cả năm E2E tổng, tài khoản, quản lý tài liệu, thông báo/lịch sử và xem trước/kiểm tra lại đều đạt. E2E tổng xác nhận loại trừ một lần bấm cập nhật tỷ lệ ngay, không có trường lý do, và vẫn bật/tắt vùng để khôi phục.
- E2E tài khoản soát thêm bảy trang (phương pháp, bộ đánh giá, thông báo, lịch sử, tài khoản, kiểm tra, kho) với cả admin/người dùng ở 1440px và 390px: không tràn ngang, nhóm phương pháp đủ bốn mục và nhóm quản trị ẩn với người dùng. Đã soát ảnh quản lý tài khoản, tài liệu, kiểm tra và phương pháp.
- Bản chạy localhost đã khởi động lại để nhận thay đổi API loại trừ. Kiểm thử dùng database tạm; không tạo hay sửa tài liệu/lượt kiểm tra trong database thật.
