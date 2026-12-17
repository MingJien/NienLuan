# DẤU VẾT — Không gian đối chiếu tài liệu

**Ứng dụng web kiểm tra trùng lặp tài liệu trong kho nội bộ** — Python Flask API, HTML/CSS/JavaScript thuần, SQLAlchemy, PostgreSQL qua Docker Compose hoặc SQLite khi bỏ `DATABASE_URL`. OCR bằng Tesseract tại máy. Mặc định đối chiếu nội bộ; khi chủ động bật tìm nguồn internet, tối đa ba đoạn ngắn được gửi tới Brave Search, không tải tệp gốc lên dịch vụ tìm kiếm.

## Chạy trên Windows

Yêu cầu Python 3.11 trở lên và Internet trong lần cài thư viện đầu tiên.

1. Mở terminal tại thư mục có tệp `run.bat`.
2. Chạy `.\run.bat`.
3. Mở **http://127.0.0.1:8000**. Giữ terminal mở khi sử dụng. Dừng bằng Ctrl+C.

Lần đầu, script tạo môi trường Python, cài thư viện và tải mô hình OCR tiếng Việt/Anh chính thức (khoảng 16,6 MB). Script kiểm tra môi trường trước khi sử dụng và tự tạo lại nếu bản sao `.venv` trỏ đến một Python không còn tồn tại trên máy. Các lần sau kiểm tra thư viện và dùng môi trường đã cài.

Giao diện và API được phục vụ cùng địa chỉ bằng Waitress. SQLite lưu dữ liệu tại `instance/dauvet.sqlite3`. Chạy `run_backend.bat` cho kết quả tương đương. Các tệp `run_frontend.bat` và `frontend/serve.py` vẫn dùng được nếu muốn chạy giao diện riêng tại cổng 5173.

**Dữ liệu mẫu**. Thêm các tệp `samples/reference_*.txt` qua Kho tài liệu rồi kiểm tra bằng `samples/check_this.txt`. Có thể nạp bằng `.venv\Scripts\python.exe backend\seed_demo.py --username TEN_DANG_NHAP`. Dữ liệu ứng dụng được lưu sau khi đóng và mở lại.

## Tài khoản, quyền truy cập và dữ liệu cũ

Lần đầu mở ứng dụng, màn hình **Thiết lập tài khoản đầu tiên** yêu cầu tạo quản trị viên (tên đăng nhập 3–64 ký tự không dấu, mật khẩu 10–128 ký tự). Không có tài khoản hoặc mật khẩu mặc định. Dữ liệu trước khi có đăng nhập được giữ nguyên và gán riêng cho quản trị viên đầu tiên; không tự chuyển thành kho dùng chung.

- **Người dùng:** đăng nhập/đăng xuất, đổi mật khẩu, quản lý kho và lịch sử riêng; đọc/đối chiếu các tài liệu đã duyệt công khai. Không đọc tài liệu riêng tư hoặc lịch sử của người khác dù biết ID/đường dẫn. Tài liệu riêng tư được chủ sở hữu và quản trị viên truy cập; lịch sử đối chiếu vẫn thuộc tài khoản thực hiện.
- **Quản trị viên:** thêm tài khoản, sửa tên hiển thị/vai trò, khóa/mở khóa và đặt lại mật khẩu tại **Quản lý tài khoản**. Không tự khóa/hạ quyền tài khoản đang dùng. Tại **Quản lý tài liệu**, được xem trước, sửa metadata, thay tệp, tải xuống và xóa tài liệu của mọi tài khoản, kể cả riêng tư; không được xem lịch sử kiểm tra của người khác.
- **Kho dùng chung:** quản trị viên tạo kho chung. Khi tải lên hoặc sửa, chọn **Riêng tư** hoặc **Công khai**. Người dùng chọn công khai phải chờ admin duyệt. Admin công khai tài liệu của mình bằng cách chọn kho chung và xác nhận; tài liệu xuất hiện ngay với người khác, không cần tự duyệt. Tài liệu đã có trong kho chung trước nâng cấp được giữ nguyên; không tự duyệt tài liệu mới.
- **Phiên và mật khẩu:** mật khẩu băm scrypt; cookie phiên HttpOnly/SameSite=Strict, token chỉ lưu dạng băm trong database, thời hạn 12 giờ. Yêu cầu sửa dữ liệu cần CSRF token và được kiểm tra Origin. Đăng xuất thu hồi phiên hiện tại; đổi/đặt lại mật khẩu, đổi vai trò hoặc khóa tài khoản thu hồi các phiên cũ. Đăng nhập sai 8 lần cho cùng tài khoản/địa chỉ bị giới hạn 15 phút.
- **Nhật ký rà soát:** các thay đổi mới lưu ID tài khoản thực hiện. Nhật ký cũ được giữ nguyên.

Tài khoản do quản trị viên cấp; chưa có tự đăng ký hoặc khôi phục qua email. Ứng dụng mặc định chạy localhost. Khi triển khai qua mạng cần cấu hình HTTPS, cookie Secure, tên miền được tin cậy và sao lưu; có xác thực không đồng nghĩa đã nghiệm thu triển khai công khai.

**Đăng nhập nhanh khi trình diễn:** mục xổ dưới nút đăng nhập chỉ xuất hiện khi bật `DEMO_QUICK_LOGIN=true` trong `.env`, có tài khoản `admin_demo` / `user_demo` đang hoạt động đúng vai trò và đặt mật khẩu tương ứng qua `DEMO_ADMIN_PASSWORD` / `DEMO_USER_PASSWORD`. Máy chủ kiểm tra mật khẩu đã cấu hình trước khi tạo phiên bình thường; đổi mật khẩu hoặc khóa tài khoản sẽ chặn đăng nhập nhanh. Tính năng chỉ nhận yêu cầu từ localhost và mặc định tắt trong `.env.example`. Không đưa mật khẩu hoặc `.env` lên Git.

## Quản lý và duyệt tài liệu

Tài khoản mới thấy ngay tài liệu đã được duyệt vào kho chung. Mỗi tài liệu ghi rõ kho chung đích, tên kho gốc và người tải (tên hiển thị kèm tên đăng nhập) trong danh sách, phần xem tài liệu và danh sách chọn nguồn. Kết quả đối chiếu mới lưu thông tin nguồn gốc cùng bản nguồn tại thời điểm kiểm tra. Biết tên kho gốc không cấp quyền xem các tài liệu riêng tư hoặc lịch sử phiên bản của người khác.

Vào **Quản lý tài liệu** ở thanh bên bằng tài khoản admin. Trang này liệt kê mọi tài liệu của mọi tài khoản, phân tab **Admin tải lên / Người dùng tải lên**, ghi rõ tên tài khoản, vai trò khi tải, phạm vi và trạng thái. Có tìm kiếm, lọc trạng thái/phạm vi và phân trang; bấm **Làm mới** để nhận các lượt tải/gửi duyệt từ tài khoản khác.

Luồng công khai của User: **Tải lên → chọn Công khai → Chờ duyệt → admin xem trước → Duyệt + chọn kho chung hoặc Từ chối kèm lý do**. Tài liệu của chính Admin: **Chọn Công khai → chọn kho chung → xác nhận → xuất hiện ngay trong kho chung**; hủy xác nhận không lưu thay đổi. Chủ sở hữu vẫn giữ tài liệu trong kho cá nhân; bản được duyệt xuất hiện ở kho chung mà không sao chép/đổi người tải. Tài liệu riêng tư cũng có trong danh sách quản trị, không tự gửi vào hàng chờ công khai.

- **Sửa/Thay tệp:** admin được sửa thông tin, thay tệp gốc; người tải và vai trò khi tải không bị đổi. Sửa tài liệu công khai của người dùng làm hủy lần duyệt cũ và đưa về chờ duyệt; người khác không đọc/đối chiếu bản mới khi chưa duyệt lại. Admin sửa hoặc thay tệp công khai của mình xác nhận để cập nhật trực tiếp, giữ kho chung đích. Phiên bản được kiểm tra để chặn duyệt nhầm tài liệu vừa thay đổi.
- **Từ chối:** bắt buộc ghi lý do. Chủ sở hữu xem được lý do, sửa và chọn công khai để gửi lại. Chuyển sang riêng tư thu hồi công khai.
- **Tải xuống:** tệp mới giữ đúng bytes gốc, không đổi DOCX/PDF thành TXT. Các tài liệu cũ chưa từng lưu tệp gốc được ghi rõ và cho tải **chữ trích xuất (.txt)**; tải lại tệp giống hệt vào kho gốc hoặc dùng **Thay tệp** để bổ sung bản gốc.
- **Xóa:** xóa tài liệu và tệp gốc tương ứng; các snapshot và kết quả đối chiếu đã lưu vẫn còn trong lịch sử của người thực hiện. Kết quả cũ không được đọc nội dung riêng tư mới qua cơ chế nguồn dự phòng.
- **Dữ liệu nâng cấp:** giữ nguyên kho/tài liệu/lịch sử. Tài liệu cũ được gắn người tải theo chủ kho hiện có; vai trò cũ suy ra từ tài khoản đó khi nâng cấp. Tài liệu tải mới ghi người tải và vai trò trực tiếp từ phiên đăng nhập, không tin thông tin do giao diện tự gửi.

## Thông báo, phiên bản, nhật ký và xuất danh sách

**Xem trước tệp kiểm tra:** sau khi chọn/kéo thả tệp tại trang Kiểm tra tài liệu, ô chọn tệp hiển thị bản xem trước có thanh cuộn và nút **Thay tệp**. PDF hiển thị tối đa 3 trang đầu, PNG/JPG hiển thị ảnh, TXT/DOCX hiển thị tối đa 20.000 ký tự đầu; DOCX có tối đa 3 ảnh đính kèm và không bảo toàn toàn bộ định dạng Word. Xem trước không chạy OCR, không thêm vào kho và không tạo lượt kiểm tra. Khi bấm Bắt đầu kiểm tra, hệ thống xử lý toàn bộ tài liệu trong giới hạn hiện có.

**Thao tác vùng quét:** bôi chọn chữ trong khung Tài liệu kiểm tra để tự hiện thanh **Thêm · Loại bỏ** ngay cạnh vùng chọn. **Loại bỏ** đưa vùng đó ra khỏi phép tính; **Thêm** khôi phục đúng phần đã bôi chọn, kể cả một phần trong vùng đã loại. Bỏ chọn hoặc nhấn Escape để ẩn thanh.

**Kiểm tra lại và Kiểm tra mới:** sau khi bôi chọn vùng và loại trừ, bấm **Kiểm tra lại** ngay tại trang kết quả để tính lại phần còn lại bằng tài liệu và nguồn đã lưu của lượt hiện tại. Giữ nguyên vùng loại trừ, quy tắc, đánh giá và kết quả gốc; lưu số lần kiểm tra lại trong nhật ký, không tạo lượt kiểm tra mới. Các đoạn đã loại trừ hoàn toàn không còn trong danh sách phần còn lại; nút **Xem các đoạn gốc** cho phép đối chiếu lại. Tải lại trang vẫn giữ các lần kiểm tra và vùng đã loại. Nếu thay đổi vùng sau một lần kiểm tra lại, giao diện nhắc cập nhật lần tiếp theo. **Kiểm tra mới** mở form trống để chọn tài liệu và nguồn hiện tại trong kho, tạo kết quả riêng khi bấm Bắt đầu kiểm tra. Tệp gốc của các lượt hoàn tất mới được lưu riêng cho tài khoản thực hiện và được xóa cùng lượt kiểm tra.

**Đọc kết quả:** cả admin và người dùng dùng chung bố cục: ba chỉ số Tỷ lệ trùng gốc / Sau loại trừ / Còn cần xử lý ở đầu trang; nguồn đối chiếu bên cạnh hai khung tài liệu. Chọn nguồn hoặc đoạn trùng để đọc vị trí tương ứng. Nút **Loại trừ vùng đã chọn** nằm dưới tài liệu kiểm tra. **Thông tin nguồn & trích dẫn**, **Đánh giá đoạn đang chọn**, **Loại trừ & lịch sử** được thu gọn và mở khi cần. Trên màn hình nhỏ, danh sách nguồn và hai tài liệu xếp theo chiều dọc.

**Loại trừ nhanh:** bôi chọn chữ rồi bấm **Loại trừ vùng đã chọn**, hoặc chọn **Loại trừ cả đoạn này** trong phần đánh giá. Hệ thống áp dụng ngay, không hỏi loại vùng hoặc lý do. Tỷ lệ sau loại trừ tự cập nhật; mở **Loại trừ & lịch sử → Vùng đã loại trừ** để bỏ chọn và khôi phục nội dung vào phép tính.

**Các nhóm chức năng:** trang kiểm tra gom tùy chọn loại trừ, cảnh báo và Internet vào **Cài đặt nâng cao**. Kho tài liệu, form cấp tài khoản, thông tin bộ đánh giá và từng mục phương pháp có thể mở/thu gọn. Trong danh sách quản trị, nút **Thêm** chứa Sửa, Thay tệp, Phiên bản/nhật ký và Xóa; xem trước, tải xuống và duyệt vẫn hiện trực tiếp. Bảng, danh sách thông báo và nhật ký dài cuộn trong khung, giữ phân trang. Thanh bên tách Công cụ hỗ trợ và Quản trị hệ thống theo quyền tài khoản.

- **Thông báo:** bấm chuông ở góc trên để mở danh sách 10 thông báo chưa xem mới nhất; số trên chuông chỉ tính thông báo chưa xem, tự ẩn khi bằng 0. Bấm một thông báo để đánh dấu đã xem và mở tài liệu/chức năng liên quan. Cuối danh sách có **Xem tất cả thông báo** dẫn đến lịch sử phân trang với hai tab **Tất cả** và **Chưa xem**, nút Làm mới và Đánh dấu tất cả đã xem. Thông báo đã xem vẫn giữ trong lịch sử. Danh sách tự cập nhật khoảng 20 giây; đóng bằng bấm chuông lần nữa, bấm ngoài hoặc Escape. Admin nhận tài liệu gửi/cập nhật để duyệt; người tải nhận kết quả duyệt/từ chối kèm lý do và thông báo khi admin sửa/thay/xóa tài liệu. Tài liệu đã xóa chuyển về kho hoặc nhật ký phù hợp, không mở đường dẫn tài liệu không còn tồn tại. Thông báo chỉ thuộc người nhận; tài khoản bị hạ quyền không đọc được thông báo dành riêng cho admin.
- **Phiên bản tệp:** bấm biểu tượng lịch sử trong Kho tài liệu hoặc **Phiên bản / nhật ký** ở trang quản trị. Mỗi lần thay tệp giữ nguyên bản trước, lưu tên tệp, nội dung trích xuất, metadata tại thời điểm tạo, người thực hiện, thời gian và bytes gốc. Có xem lại, tải đúng tệp của từng phiên bản hoặc bản chữ. Sửa metadata/duyệt không tạo thêm một bản tệp giống hệt. Chỉ chủ tài liệu và admin được xem phiên bản, kể cả khi bản hiện tại đang công khai.
- **Nhật ký quản lý:** mục admin **Nhật ký tài liệu** có tìm kiếm/lọc thao tác, thời gian, tên và vai trò người thực hiện, chi tiết trước/sau. Ghi tải lên, sửa/gửi duyệt, thay tệp, duyệt, từ chối, xóa và xuất danh sách. Không có API sửa/xóa nhật ký. Xóa tài liệu xóa toàn bộ bytes/phiên bản thuộc tài liệu đó; bản ghi quản lý và các kết quả đối chiếu đã lưu vẫn được giữ. Nhật ký rà soát đoạn khớp tiếp tục là chức năng riêng.
- **Xuất Excel:** nút trên trang Quản lý tài liệu xuất toàn bộ dữ liệu theo bộ lọc hiện tại, không chỉ trang đang xem. Bao gồm tên tài liệu/tệp, người tải và vai trò, kho, phạm vi/trạng thái, phiên bản tệp, số từ, dung lượng, thời gian UTC và ghi chú duyệt. XLSX là workbook thật có tiêu đề, bộ lọc và cố định dòng đầu. Chuỗi do người dùng nhập không được thực thi như công thức. Mỗi lần tối đa 20.000 tài liệu; thu hẹp bộ lọc nếu vượt giới hạn. Xuất danh sách cũng có bản ghi người thực hiện.

Khi nâng cấp, mỗi tài liệu cũ được ghi nhận một **bản hiện có**, chỉ một lần, với nhãn hệ thống và thời điểm ghi nhận. Không suy đoán các phiên bản hoặc thao tác trước khi có chức năng này. Nếu trước đây không lưu bytes gốc thì bản ghi cũ chỉ tải được chữ trích xuất cho đến khi bổ sung tệp giống hệt. Thông báo là hộp thư trong ứng dụng, không cần cấu hình email.

## Cấu hình PostgreSQL

Cấu hình mặc định trong `.env.example` dùng SQLite. Để dùng PostgreSQL qua Docker, sao chép `.env.postgres.example` thành `.env`, đặt mật khẩu và cập nhật cùng giá trị trong `DATABASE_URL`, sau đó mở Docker Desktop và chạy `run.bat`.

Nếu dùng PostgreSQL đã cài riêng, đặt `POSTGRES_DOCKER=0` và cấu hình `DATABASE_URL` đến database đã tạo sẵn. Dữ liệu SQLite và PostgreSQL được lưu riêng theo cấu hình kết nối. `.env` được Git bỏ qua.

## Linux và macOS

Chạy `bash scripts/run_backend.sh` từ thư mục dự án rồi mở http://127.0.0.1:8000. Cần Python 3.11 trở lên cùng gói venv/ensurepip của bản phân phối.

## Chức năng đã có

- **Kho tài liệu:** upload nhiều tệp (tối đa 12/lượt), trích xuất TXT, DOCX, PDF có lớp văn bản hoặc scan, PNG/JPG; xem, tìm, phân trang, xóa. Bắt buộc chọn hoặc tạo kho trước khi lưu. Tránh nạp trùng SHA-256 trong cùng kho; cùng tệp có thể thuộc các kho khác nhau.
- **Kiểm tra:** tải tài liệu cần kiểm tra, chọn ngưỡng độ dài đoạn khớp 4–24 từ, chọn toàn bộ thư viện, một kho cụ thể hoặc đánh dấu các nguồn riêng. Danh sách hỗ trợ tìm kiếm và phân trang, hiển thị số nguồn cùng tổng số từ đã chọn.
- **Trường hợp biên:** văn bản hợp lệ ngắn hơn ngưỡng trả 0%. Kiểm tra nội bộ trên toàn bộ kho hoặc kho cụ thể đang rỗng trả 0% cho tài liệu có văn bản và ghi rõ 0 nguồn. Chế độ chọn tài liệu vẫn yêu cầu chọn ít nhất một nguồn nội bộ khi tắt tìm Internet.
- **Tiến trình:** theo dõi số nguồn đã xử lý, hủy lượt đang chờ/đang chạy, tiếp tục theo dõi sau khi tải lại trang. Lượt đã hủy được dừng trên máy chủ.
- **OCR và hình ảnh:** nhận diện chữ Việt/Anh trong scan, ảnh và ảnh nhúng DOCX; đối chiếu ảnh gần giống qua pHash, màu và cấu trúc. Kết quả ảnh tách riêng tỷ lệ trùng chữ.
- **Thông tin tài liệu:** sửa tên hiển thị, tác giả, năm, mô tả, nhãn; chuyển kho. Xóa kho chỉ khi đã trống.
- **Đối chiếu hai khung:** hiển thị tài liệu kiểm tra và văn bản nguồn cạnh nhau, tô đỏ đoạn trùng; bấm đoạn ở một trong hai khung để đưa cả hai đến vị trí tương ứng. Màn hình hẹp xếp hai khung theo chiều dọc.
- **Báo cáo:** tỷ lệ trùng chung, phần phủ cho từng nguồn, tô màu đoạn khớp, bấm đoạn hoặc chọn trong danh sách để xem từng vị trí nguồn, chuyển đoạn trước/tiếp, tải báo cáo PDF tiếng Việt. Báo cáo PDF tóm tắt tối đa 20 đoạn và thông báo số đoạn còn lại; mọi đoạn đều xem được trong lịch sử.
- **Lịch sử:** lưu nội dung tài liệu kiểm tra, tỷ lệ, tham số, nguồn và snapshot trích đoạn; kết quả còn xem được ngay cả khi xóa tài liệu nguồn trong kho (các lượt mới giữ bản đầy đủ của nguồn có khớp; lịch sử cũ dùng nguồn trong kho hoặc trích đoạn đã lưu).
- **Thống kê:** tổng tài liệu, số lượt kiểm tra, từ trong kho, tỷ lệ trung bình, hoạt động gần đây.
- **Responsive UI:** sidebar điều hướng, drag/drop, trạng thái tải lên, bảng và trình xem kết quả trên máy tính hoặc điện thoại.

## Công thức và giải thích thuật toán

Các đoạn trùng phải là **từ liên tiếp giống nhau** theo Unicode NFC sau khi nhận diện đầy đủ dấu tổ hợp; không phân biệt hoa/thường, bỏ qua dấu câu; dấu tiếng Việt vẫn được phân biệt. Thuật toán lập chỉ mục n-gram trên tài liệu kiểm tra, dò chuỗi trùng trong từng tài liệu nguồn, mở rộng đến đoạn dài nhất, lấy các đoạn đạt ngưỡng rồi hợp nhất các khoảng từ.

```
Tỷ lệ trùng chung = (số vị trí từ của tài liệu kiểm tra thuộc ít nhất một
                    đoạn trùng / tổng số từ của tài liệu kiểm tra) × 100
```

Ví dụ: A trùng 300 từ, B trùng 200 từ, 100 từ giao nhau trên tài liệu gồm 1.000 từ ⇒ **40%**, không phải 50%. Tỷ lệ theo từng nguồn được tính riêng nên tổng các nguồn có thể vượt tỷ lệ chung. Chỉ số không phải độ tin cậy của AI, không tự kết luận đạo văn, không nhận diện đoạn diễn đạt lại mà không dùng cùng từ.

**Ngưỡng mặc định: 8 từ.** Thay đổi ở màn hình kiểm tra hoặc phần phương pháp; giá trị được lưu trong localStorage của trình duyệt, mỗi lượt kiểm tra cũng lưu ngưỡng vào lịch sử để có thể tái kiểm chứng.

## Giới hạn xử lý

- Tệp đầu vào: TXT UTF-8/UTF-16, DOCX (văn bản, bảng và ảnh raster nhúng), PDF có lớp văn bản hoặc scan, PNG/JPG/JPEG. OCR tiếng Việt/Anh có thể nhận sai chữ và khoảng trắng; xem văn bản đã trích xuất để kiểm chứng. Không có chữ thì tỷ lệ trùng chữ hiển thị “—”, ảnh vẫn được đối chiếu.
- Tối đa 30 trang/ảnh cần OCR mỗi tệp; 60 ảnh so khớp; 20 triệu điểm ảnh/ảnh hoặc trang ở 300 DPI. Chỉ so ảnh gần giống về hình dạng/màu, chưa nhận diện cùng ý nghĩa, cắt xén lớn, xoay ảnh hoặc biểu đồ vector.
- 6 MB/tệp, tối đa 22 MB/tổng yêu cầu upload; nội dung trích xuất tối đa 250.000 ký tự/tệp; PDF tối đa 200 trang.
- Giới hạn một lượt gồm 160.000 cặp khởi đầu/nguồn, 15.000 đoạn khớp, 5.000.000 bước mở rộng và 8.000.000 ký tự trích đoạn. Khi chạm giới hạn, ứng dụng trả thông báo để chia nhỏ đầu vào và giữ nguyên lịch sử đã lưu.
- Backend và frontend mặc định chỉ lắng nghe trên **127.0.0.1**, không công khai trong mạng LAN. Ứng dụng phục vụ cùng origin và hỗ trợ giao diện phát triển tại cổng 5173/5500. Yêu cầu sửa dữ liệu từ origin khác bị từ chối. Có tài khoản và phân quyền kho riêng/kho chung; chưa có mã hóa dữ liệu ở trạng thái lưu trữ hoặc xử lý đồng thời quy mô lớn. Không triển khai ra Internet khi chưa cấu hình HTTPS, cookie Secure và hardening phù hợp.
- Mọi tài liệu và lịch sử đều lưu cục bộ trong cơ sở dữ liệu lựa chọn; dữ liệu có thể chứa thông tin nhạy cảm, cần sao lưu và kiểm soát máy tính sử dụng.
- Báo cáo PDF sử dụng font hỗ trợ Unicode có sẵn trong hệ điều hành (Arial/Tahoma/DejaVu). Nếu máy không có bất kỳ font được hỗ trợ nào, dấu tiếng Việt có thể không hiển thị đầy đủ trong PDF, dù giao diện vẫn đúng.

## Cấu trúc dự án

```text
DauVet/
├── run_backend.bat              # Chuẩn bị Python, chạy ứng dụng cổng 8000
├── run_frontend.bat             # Chạy máy chủ giao diện cổng 5173
├── run_postgres.bat             # Có thể khởi động riêng PostgreSQL Compose
├── docker-compose.yml           # PostgreSQL local, dữ liệu lưu trong volume
├── .env.example                 # Cấu hình mặc định SQLite
├── backend/
│   ├── run.py                   # Entrypoint
│   ├── requirements.txt
│   ├── seed_demo.py             # Nạp dữ liệu mẫu tùy chọn
│   ├── core/
│   │   ├── api.py               # REST endpoints
│   │   ├── database.py          # SQLAlchemy, SQLite/PostgreSQL
│   │   ├── models.py            # Document / Check / Match
│   │   ├── extractor.py         # TXT/DOCX/PDF
│   │   ├── matcher.py           # N-gram, mở rộng, hợp nhất độ phủ
│   │   └── reports.py           # PDF Unicode
│   └── tests/                   # Unit + integration tests
├── frontend/
│   ├── index.html
│   ├── assets/styles.css
│   ├── assets/favicon.svg
│   └── js/{api,ui,result,checker,catalog,visual-result,main}.js
├── samples/                    # 3 nguồn mẫu + 1 tệp kiểm tra
└── docs/                       # Tài liệu hệ thống / API / kiểm thử
```

Lộ trình chức năng tiếp theo, kèm logic và luồng thao tác đề xuất, nằm tại `docs/FEATURE_ROADMAP.md`.

## Kiểm thử

Sau khi cài dependencies bằng backend script:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest backend\tests -q
```

Có unit tests về độ phủ trùng, nhiều nguồn, tiếng Việt, TXT/DOCX/PDF, PDF report, và Flask API integration khi Flask được cài. Xem thêm `docs/TEST_PLAN.md`.

## Đánh giá và kiểm thử trình duyệt

Chạy `.venv\Scripts\python.exe backend\evaluate.py` để tái tạo bộ đánh giá có kết quả dự kiến. Dữ liệu và thời gian đo nằm trong `docs/EVALUATION.json`, phần tổng hợp ở `docs/EVALUATION.md`.

Để chạy kiểm thử JavaScript và trình duyệt, cài Node.js, chạy `npm install`, `npx playwright install chromium`, rồi `npm test` và `npm run test:e2e`. Các công cụ này phục vụ phát triển và kiểm thử.

E2E tạo database thử riêng và máy chủ ở cổng tạm, kiểm tra tải tệp, Unicode, đoạn khớp chồng lấn, xuất PDF, lịch sử và bố cục điện thoại. Đặt `BROWSER_EXECUTABLE` nếu muốn dùng Chrome hoặc Edge có sẵn. Đặt `E2E_OUTPUT_DIR` để giữ ảnh kiểm thử và PDF.

## Tham khảo thiết kế giao diện

Thiết kế Dấu Vết được xây dựng độc lập với nhận diện **workspace biên tập** (nền giấy ấm, graphite, copper, phông chữ tiếng Việt) và tham khảo các nguyên tắc tổ chức giao diện, không sao chép thương hiệu hoặc code của các sản phẩm sau:

- [Linear – A calmer interface for a product in motion (2026)](https://linear.app/now/behind-the-latest-design-refresh): sidebar yên tĩnh, ưu tiên vùng làm việc, hệ thống header thống nhất.
- [Vercel Geist – Typography](https://vercel.com/geist/typography): cấp độ nội dung, tương phản và nhịp điệu chữ.
- [Vercel Geist – Colors](https://vercel.com/geist/colors): dùng màu theo ngữ nghĩa và trạng thái thay cho trang trí.

© 2026 Dấu Vết — Dự án học tập/ứng dụng nội bộ.

## Cách dùng ba chức năng mới

1. Vào Kiểm tra tài liệu và tải tệp.
2. Trong Chọn nguồn đối chiếu, chọn Toàn bộ kho hoặc Chọn tài liệu. Dùng ô tìm kiếm, checkbox và nút phân trang để chọn nguồn. Phần tổng hợp ghi rõ số nguồn và số từ đã chọn.
3. Bấm Bắt đầu kiểm tra. Theo dõi số nguồn đã xử lý và tên nguồn hiện tại. Có thể tải lại trang hoặc rời trang rồi quay lại để tiếp tục theo dõi.
4. Bấm Hủy kiểm tra để yêu cầu dừng; đợi thông báo Đã hủy trước khi chạy lại. Nếu kết quả đã được ghi xong, ứng dụng trả về kết quả hoàn tất.
5. Trên trang kết quả, chọn nguồn và đoạn đối chiếu. Hai khung đưa đoạn được chọn vào vùng nhìn thấy. Mở Phạm vi đã dùng để xem cả các nguồn được chọn có hoặc không có đoạn khớp.

Ứng dụng lưu bản văn bản của những nguồn có khớp cùng kết quả, nên vẫn đối chiếu đầy đủ sau khi xóa nguồn khỏi kho. Với lịch sử cũ chỉ có trích đoạn và nguồn đã bị xóa, khung nguồn ghi rõ phạm vi trích đoạn đang hiển thị.

Hàng đợi cục bộ dùng một worker và nhận tối đa bốn lượt chưa kết thúc. Các lượt bị gián đoạn do khởi động lại máy chủ được đánh dấu lỗi để người dùng chạy lại. Bản sao nguồn tạm của lượt hủy hoặc lỗi được dọn tự động.

## OCR, phân kho và thông tin tài liệu

Xem [hướng dẫn và nguyên lý chi tiết](docs/OCR_COLLECTIONS.md), gồm giới hạn, nguồn mô hình có phiên bản/SHA-256, cách thử từng chức năng và chuyển dữ liệu cũ. Dữ liệu cũ được đưa vào kho “Tài liệu trước phân nhóm”; mọi lượt tải mới đều phải chọn kho.

## Kết quả, cảnh báo và dẫn nguồn (21/11/2026)

Trang kết quả tách tỷ lệ tương đồng văn bản, tỷ lệ ảnh có nguồn gần giống và mức cảnh báo. Hai khung chia trang/đoạn, tô đỏ và có ghi chú nguồn trong ngoặc. Bấm ghi chú hoặc vùng đỏ để đưa hai khung tới đoạn tương ứng; có chế độ chỉ xem đoạn liên quan và giữ dòng gốc. PDF dẫn số trang theo thứ tự tệp; DOCX/TXT dùng đoạn trích khi không có trang cố định. Có tên tài liệu, tác giả, năm nếu đã bổ sung metadata.

Ngưỡng mặc định: dưới 15% là thấp; từ 15% cần xem lại; từ 30% là cao. Không có đoạn trùng là trạng thái riêng; không có chữ thì không tính tỷ lệ chữ. Ảnh khớp tạo dấu hiệu cần xem lại riêng. Ngưỡng có thể sửa trước khi kiểm tra và được lưu trong lịch sử, báo cáo PDF. Đây là ngưỡng tham khảo của dự án, không phải tiêu chuẩn kết luận đạo văn.

Tệp cũ chưa có bản đồ trang/đoạn cần tải lại tệp gốc vào đúng kho để tái trích xuất, sau đó kiểm tra lại. Không đoán số trang và không tự tính lại lịch sử cũ.

## Bật tìm nguồn internet qua API

1. Tạo khóa Web Search theo [tài liệu Brave chính thức](https://api-dashboard.search.brave.com/app/documentation/web-search).
2. Đặt `BRAVE_SEARCH_API_KEY=...` trong `.env`, rồi khởi động lại `run.bat`. Khóa chỉ ở backend; không đưa vào JavaScript hoặc Git.
3. Trong Kiểm tra tài liệu, bật **Tìm thêm nguồn trên internet**. Có thể kết hợp kho nội bộ hoặc chọn chế độ Chọn tài liệu và không chọn nguồn nội bộ để chỉ tìm internet.
4. Hệ thống lấy tối đa ba cụm 18 từ từ đầu/giữa/cuối văn bản đã trích xuất, tìm tối đa sáu URL và đọc HTML/TXT/PDF/DOCX công khai. So khớp toàn bộ nội dung đọc được, không chấm tỷ lệ dựa riêng vào snippet tìm kiếm.
5. Kết quả lưu URL, thời điểm truy cập, phạm vi và lỗi từng nguồn. Trang bị chặn/đăng nhập/CAPTCHA/HTTP 403 không được vượt qua. Kết quả không bao phủ toàn bộ internet, không phải tìm kiếm ngược ảnh trên toàn mạng.

Hiện tích hợp đã kiểm thử với dịch vụ tìm kiếm mô phỏng; bộ tải nội dung công khai được kiểm chứng thật bằng trang Python.org và PDF mẫu `basicapi.pdf` của Mozilla. Cần cấu hình API key để nghiệm thu tìm kiếm Brave thật. Nếu bật tìm Internet mà không đọc được nguồn web nào và phạm vi không có nguồn nội bộ, lượt kiểm tra báo lỗi.

## Loại trừ, rà soát và đánh giá chất lượng (21/11/2026)

Đã bổ sung loại trừ tài liệu tham khảo/câu mẫu/vùng bôi chọn; trạng thái và nhận xét từng đoạn, nhật ký phiên bản; trang chạy/hủy bộ đánh giá 56 ca văn bản/OCR/ảnh có đáp án định trước và tải JSON/CSV. Tỷ lệ gốc, sau loại trừ và còn cần xem được hiển thị riêng, không ghi đè kết quả gốc.

Xem [hướng dẫn sử dụng, công thức và cách nghiệm thu](docs/REVIEW_QUALITY.md), [kết quả đánh giá thực đo](docs/QUALITY_EVALUATION.md). Bộ mẫu tổng hợp không đại diện mọi tài liệu thực tế; báo cáo giữ cả các trường hợp ảnh bỏ sót.
