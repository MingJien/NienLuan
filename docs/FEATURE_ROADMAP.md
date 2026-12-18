# Đề xuất hoàn thiện Dấu Vết

Tài liệu này đề xuất phần mở rộng dựa trên phạm vi hiện có: kho tài liệu nội bộ, so khớp chuỗi từ chính xác, độ phủ hợp nhất, lịch sử và báo cáo. Các mức ưu tiên hướng tới một niên luận có thể trình bày rõ thiết kế, cài đặt và đánh giá.

Đã triển khai: phân kho bắt buộc, metadata và nhãn, tiến trình/hủy, hai khung đánh dấu đỏ, OCR scan/ảnh và so ảnh pHash. Chi tiết: [OCR_COLLECTIONS.md](OCR_COLLECTIONS.md). Các hàng dưới giữ lại định hướng ban đầu; quản lý phiên bản tài liệu và sửa tay nội dung OCR vẫn là phần mở rộng.

## 1. Ưu tiên cho phiên bản niên luận

| Ưu tiên | Chức năng | Giá trị và phạm vi |
|---|---|---|
| P1 | Bộ sưu tập/kho theo lớp học, học kỳ hoặc đề tài | Giới hạn nguồn trong đúng phạm vi, tránh so sánh với tài liệu không liên quan. |
| P1 | Gắn nhãn và phiên bản tài liệu | Lưu tác giả, năm, môn học, loại tài liệu, trạng thái và phiên bản; không ghi đè âm thầm bản cũ. |
| P1 | Tùy chọn loại trừ phần trích dẫn/tài liệu tham khảo | Giảm kết quả nhiễu; quy tắc trích dẫn cần hiển thị và lưu cùng lần kiểm tra. |
| P1 | Trang rà soát kết quả | Cho người dùng đánh dấu đoạn là trích dẫn hợp lệ, nội dung mẫu hoặc cần xem xét; không tự kết luận đạo văn. |
| P1 | Di trú schema có phiên bản | Dùng Alembic để cập nhật cấu trúc PostgreSQL/SQLite mà không phải xóa dữ liệu khi phát triển tiếp. |
| P1 | Sao lưu và phục hồi PostgreSQL | Sao lưu cả metadata và nội dung; kiểm tra phục hồi trên database mới. |
| P2 | Tiến trình và hàng đợi kiểm tra | Giữ giao diện phản hồi khi kho lớn; có trạng thái chờ, đang chạy, thành công, lỗi và nút hủy. |
| P2 | So sánh nhiều tài liệu/đợt nộp | Chạy một đợt, tổng hợp kết quả và phát hiện bản nộp trùng nhau. |
| P2 | Xuất CSV/XLSX và báo cáo có nguồn | Phục vụ giảng viên xem tổng quan; báo cáo vẫn giải thích phương pháp và giới hạn. |
| P3 | N-gram gần đúng hoặc tìm diễn đạt lại | Chỉ nên là chỉ báo tham khảo riêng, có ngưỡng và đánh giá precision/recall trên bộ dữ liệu gán nhãn. |
| P3 | OCR PDF scan | Có thể bổ sung Tesseract; phải thông báo chất lượng nhận dạng và cho xem/sửa văn bản trích xuất. |

Với thời gian niên luận giới hạn, nên ưu tiên P1 trước. Phát hiện diễn đạt lại và OCR có chi phí đánh giá cao, không nên gộp vào cùng một điểm “tỷ lệ trùng” với so khớp nguyên văn.

## 2. Logic nghiệp vụ đề xuất

### Quản lý kho và phiên bản

1. Người quản lý chọn một bộ sưu tập và tải một hoặc nhiều tệp lên.
2. Hệ thống kiểm tra phần mở rộng, dung lượng, nội dung trích xuất và SHA-256.
3. Nếu cùng SHA-256 đã có, báo tài liệu trùng và dẫn tới bản hiện hữu.
4. Nếu cùng tài liệu nhưng nội dung khác, đề nghị thêm phiên bản mới hoặc lưu thành tài liệu riêng; không xóa bản cũ.
5. Lưu metadata, người tải lên, thời điểm, phiên bản, kết quả trích xuất và trạng thái kiểm duyệt.
6. Tài liệu lỗi trích xuất vẫn được ghi nhận trạng thái lỗi cùng lý do để người dùng sửa nguồn.

### Tạo lượt kiểm tra

1. Người dùng chọn tệp cần kiểm tra, bộ sưu tập nguồn và các bộ lọc (môn học, năm, loại tài liệu).
2. Chọn phương pháp/phiên bản thuật toán, ngưỡng đoạn khớp, cách xử lý trích dẫn và tài liệu cần loại trừ.
3. Hệ thống xác thực đầu vào, cảnh báo văn bản quá ngắn, không trích xuất được hoặc kho nguồn trống.
4. Lưu một bản snapshot của cấu hình. Nếu kho lớn, tạo job ở trạng thái `queued`; nếu nhỏ, có thể chạy đồng bộ như hiện tại.
5. So khớp với từng nguồn, giữ tọa độ đoạn trong tài liệu đích và nguồn, sau đó lấy hợp các khoảng đích để tính tỷ lệ chung. Cùng một từ đích chỉ được tính một lần dù có nhiều nguồn.
6. Lưu kết quả, snapshot tên nguồn/trích đoạn và trạng thái `completed`; lỗi xử lý lưu `failed` cùng thông báo có thể hành động.

### Rà soát và kết luận của con người

1. Trang kết quả hiển thị tỷ lệ độ phủ nguyên văn, công thức, tham số, tập nguồn và thời điểm chạy.
2. Người dùng chọn từng đoạn để xem ngữ cảnh đích và đoạn nguồn tương ứng.
3. Người rà soát có thể ghi chú hoặc phân loại đoạn (trích dẫn, mẫu biểu, tên thuật ngữ, cần xem xét).
4. Nếu chạy lại với tham số khác, tạo lượt kiểm tra mới liên kết với lượt cũ; không sửa lịch sử cũ.
5. Báo cáo cuối tách “kết quả thuật toán” khỏi “nhận xét của người rà soát”.

## 3. Trạng thái và dữ liệu nên bổ sung

Đề xuất thêm `collections`, `document_versions`, `review_annotations`, `audit_events` và `check_jobs` khi có nhu cầu. Có thể thêm `collection_id`, `metadata`, `uploaded_by`, `status` vào tài liệu; thêm `algorithm_version`, bộ lọc, quy tắc loại trừ và `review_status` vào lượt kiểm tra. Luồng trạng thái job: `queued → running → completed | failed | cancelled`.

Các trạng thái kiểm duyệt nên độc lập với kết quả máy: `unreviewed`, `in_review`, `reviewed`. Tránh gán nhãn hệ thống như “đạo văn” chỉ từ một tỷ lệ phần trăm.

## 4. Phi chức năng và tiêu chí đánh giá

- **Phân quyền:** nếu nhiều người dùng, thêm đăng nhập, vai trò quản lý/người kiểm tra, và nhật ký tải/xóa/xem báo cáo.
- **Toàn vẹn:** giao dịch upload theo lô; phiên bản và cấu hình kiểm tra không bị sửa sau khi lưu.
- **Bảo vệ dữ liệu:** HTTPS khi không chạy localhost, quản lý bí mật ngoài Git, chính sách lưu/xóa và sao lưu.
- **Khả năng mở rộng:** chỉ mục theo bộ sưu tập; job queue trước khi mở rộng kích thước kho; giới hạn upload và rate limit.
- **Đánh giá thuật toán:** chuẩn bị tập văn bản có đoạn trùng đã biết; đo precision, recall, F1 và thời gian với nhiều kích thước kho/ngưỡng.
- **Tính tái lập:** lưu phiên bản thuật toán, ngưỡng, bộ lọc, tập nguồn và thời gian; báo cáo cần tái lập được kết quả.

## 5. Luồng trình diễn đề nghị

1. Tạo bộ sưu tập “Niên luận 2026”, nạp một vài tài liệu nguồn và xem hash/số từ/trạng thái trích xuất.
2. Tải lại một tệp giống hệt để minh họa chống nạp trùng; tải phiên bản chỉnh sửa để minh họa lịch sử phiên bản.
3. Chạy kiểm tra với bộ sưu tập và ngưỡng đã chọn; trình bày công thức hợp các khoảng bằng một ví dụ nhiều nguồn chồng lấn.
4. Mở một đoạn để đối chiếu hai ngữ cảnh; thêm ghi chú “cần xem xét” hoặc “trích dẫn hợp lệ”.
5. Tạo báo cáo, tải xuống và mở lại cùng lượt từ lịch sử.
6. Sao lưu database, xóa một dữ liệu thử, phục hồi vào database thử và xác nhận lịch sử còn nguyên.

## Trạng thái ngày 21/11/2026

Đã hoàn thành ba nâng cấp ưu tiên: loại trừ có thể khôi phục, bộ đánh giá văn bản/OCR/ảnh 56 ca có đáp án định trước, và rà soát từng đoạn với nhận xét/bộ lọc/nhật ký. Xem [REVIEW_QUALITY.md](REVIEW_QUALITY.md). Các phần đề xuất ở trên mô tả hướng phát triển ban đầu; trạng thái hiện tại được xác định tại mục này.

Tỷ lệ chữ/ảnh riêng, cảnh báo theo ngưỡng, hai khung chia trang/đoạn và ghi chú nguồn đã có. Nguồn web tích hợp Brave Search, chờ API key để nghiệm thu tìm kiếm thật.

Các phần còn là đề xuất, chưa triển khai:

1. Kiểm tra theo đợt và phát hiện trùng chéo nhiều bài nộp.
2. Phiên bản tài liệu, so sánh các lần chỉnh sửa và liên kết giữa các lượt kiểm tra.
3. Tập đánh giá tài liệu thực tế có quyền sử dụng, người gán nhãn độc lập; bộ tổng hợp hiện có chưa thay thế được bước này.
4. Chọn riêng đoạn để tìm nguồn internet, danh sách nguồn cho phép/loại trừ và hạn mức API.
5. Giao diện sao lưu/phục hồi và kiểm chứng trên database mới.
6. Đăng nhập/phân quyền kho riêng và kho chung đã triển khai trong bản bổ sung; cần đánh giá triển khai HTTPS và vận hành trước khi phục vụ qua mạng.
7. Di trú schema có phiên bản bằng Alembic khi phát triển tiếp các thay đổi không chỉ thêm bảng.
8. Xuất bảng tổng hợp nhiều lượt kiểm tra; CSV hiện tại chỉ dành cho bộ đánh giá chất lượng.


## Bổ sung ngày 14/12/2026

Đã có thông báo trong ứng dụng, lịch sử phiên bản tệp (xem/tải bản cũ), nhật ký quản lý tài liệu theo người thực hiện và xuất danh sách Excel theo bộ lọc. CSV của danh sách quản lý đã được bỏ theo yêu cầu. Có xem trước tệp ngay trong ô chọn tài liệu kiểm tra; tài liệu kho chung hiển thị kho gốc và tài khoản tải lên, kể cả với tài khoản mới. Phiên bản tệp và bản ghi khi nâng cấp không đại diện các lần sửa chưa từng được lưu trước đó. So sánh nội dung giữa hai phiên bản và khôi phục phiên bản chưa thuộc phần bổ sung này.
