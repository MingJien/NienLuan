# Rà soát lỗi ngày 15/12/2026

Đã chạy kiểm thử backend, JavaScript và trình duyệt cho cả Admin/User; kiểm tra thêm dữ liệu đầu vào bất thường và database SQLite đang sử dụng.

## Lỗi đã tái hiện và sửa

| Lỗi | Cách xử lý |
| --- | --- |
| Năm xuất bản chứa ký tự như `²` hoặc chuỗi số quá dài gây lỗi máy chủ | Kiểm tra kiểu, độ dài và chữ số trước khi chuyển số. Trả lỗi 422, giữ nguyên tài liệu và phiên bản. |
| Số trang rất lớn gây tràn số khi truy vấn SQLite | Giới hạn trang tối đa 100.000 ở danh sách tài liệu, lịch sử kiểm tra và nhật ký rà soát, thống nhất với các danh sách quản trị. |
| Đường dẫn như `#/%` gây `URIError`, ngừng tải giao diện | Xử lý lỗi giải mã đường dẫn; hiển thị trang không tồn tại và cho phép quay về tổng quan. |

## Kết quả kiểm tra

- Bộ backend có sẵn: **203 đạt**. Sau khi sửa, nhóm liên quan API/kho tài liệu/OCR/rà soát và các trường hợp mới chạy lại: **66 đạt**.
- Thêm **5 kiểm thử hồi quy** cho năm xuất bản và phân trang; lượt chạy cuối **5/5 đạt**, gồm nhật ký rà soát.
- JavaScript: **22/22 đạt**. `pip check`: không có xung đột phụ thuộc. Kiểm tra cú pháp JavaScript và `git diff --check` đạt.
- **5 bộ trình duyệt đạt:** xác thực, quản lý tài liệu, thông báo/phiên bản/Excel, xem trước/kiểm tra lại, đối chiếu/OCR/ảnh/rà soát/báo cáo PDF/đánh giá.
- Bộ xác thực đã được bổ sung đăng nhập nhanh Admin/User trên máy tính và điện thoại, đăng xuất qua menu điện thoại, đường dẫn sai và quay lại tổng quan; lượt chạy cuối đạt.
- Kiểm thử trình duyệt dùng database tạm. Sau khi khởi động lại ứng dụng thật, cả hai tài khoản kiểm thử đều mở được các API cá nhân; User bị chặn API quản trị; phân trang lớn và khôi phục điều hướng hoạt động.
- SQLite hiện tại: `PRAGMA quick_check` trả `ok`; `PRAGMA foreign_key_check` không có vi phạm. Không sửa tài liệu hoặc mật khẩu trong database thật.

Ảnh kiểm tra giao diện lưu tại `instance/full-review-qa/` (được Git bỏ qua).

## Phạm vi chưa xác nhận

Lượt này kiểm tra trên Windows với SQLite. Chưa chạy nghiệm thu PostgreSQL, triển khai công khai hoặc tìm kiếm Brave bằng API thật; luồng internet trong kiểm thử dùng dịch vụ giả lập. Kết quả kiểm thử không phải cam kết ứng dụng không còn mọi lỗi có thể xảy ra.
