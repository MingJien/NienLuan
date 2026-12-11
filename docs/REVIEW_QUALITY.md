# Loại trừ, đánh giá chất lượng và rà soát kết quả

Ba chức năng được triển khai ngày 21/11/2026. Chúng bổ sung vào kết quả kiểm tra hiện có; tỷ lệ gốc và nội dung nguồn đã lưu không bị ghi đè.

## 1. Loại trừ nội dung hợp lệ

Trước khi kiểm tra, mở tùy chọn loại trừ để bật nhận diện phần tài liệu tham khảo hoặc nhập các câu mẫu, mỗi dòng một câu có ít nhất bốn từ. Sau khi kiểm tra, có thể thay quy tắc tại trang kết quả hoặc bôi chọn văn bản trong **khung tài liệu kiểm tra**, bấm loại trừ rồi nhập lý do. Các vùng có thể tắt/bật lại và được lưu theo từng lượt kiểm tra.

Nhận diện tham khảo chỉ dùng tiêu đề độc lập như “TÀI LIỆU THAM KHẢO”, “References”, “Bibliography”. Hệ thống dùng tiêu đề cuối cùng và chỉ tự loại phần từ tiêu đề đến hết tệp khi tiêu đề nằm từ 40% nội dung trở đi, tránh nhận nhầm mục lục. Luôn xem lại vùng đã loại. Dấu ngoặc kép hoặc số trích dẫn không đủ để hệ thống tự kết luận một đoạn hợp lệ; người rà soát phải xác nhận.

Ba chỉ số tách riêng:

- **Gốc:** số vị trí từ thuộc ít nhất một đoạn khớp / tổng số từ.
- **Sau loại trừ:** số vị trí khớp nằm ngoài vùng loại / số từ nằm ngoài vùng loại.
- **Còn cần xem:** hợp các vị trí của những đoạn chưa được chấp nhận, nằm ngoài vùng loại / số từ nằm ngoài vùng loại.

Các vùng chồng nhau được hợp nhất trước khi đếm. Loại một đoạn không khớp có thể làm tỷ lệ tăng do mẫu số giảm. Khi loại toàn bộ từ, hai tỷ lệ điều chỉnh là “—”, không phải 0%. Xác nhận hợp lệ một nguồn không xóa phần trùng với nguồn khác còn chưa duyệt.

Tỷ lệ ảnh và cảnh báo của kết quả gốc vẫn là các chỉ báo riêng. Rà soát chữ không tự xác nhận ảnh hợp lệ. Lượt cũ không còn tương thích tọa độ thuật toán chỉ cho lưu nhận xét/trạng thái; muốn loại trừ cần kiểm tra lại để có tọa độ đúng.

## 2. Bộ đánh giá OCR, văn bản và hình ảnh

Mở **Đánh giá chất lượng → Chạy bộ đánh giá**. Cần mô hình OCR tiếng Việt và tiếng Anh đã cài. Có tiến trình, hủy, xem lại lượt đã hoàn tất và tải báo cáo JSON/CSV. Hệ thống chạy một lượt đánh giá mỗi lần và không thêm tài liệu mẫu vào kho hoặc lịch sử kiểm tra của người dùng.

Bộ mẫu `samples/quality_manifest.json` gồm 56 ca có đáp án định trước:

- 36 ca văn bản: chín tình huống tại ngưỡng 4, 8, 12, 24 từ, có chồng nguồn và Unicode.
- 8 ca OCR: chữ Việt/Anh, ảnh mờ/nghiêng/độ phân giải thấp, PDF scan, PDF hỗn hợp và DOCX chứa ảnh.
- 12 ca ảnh: tám biến thể từ cùng ảnh và bốn mẫu âm tính, gồm ảnh cùng bố cục nhưng khác chữ.

Precision/recall/F1 được đo theo vị trí từ đối với văn bản và phân loại khớp/không khớp đối với ảnh. WER = (thay + chèn + xóa từ) / số từ chuẩn; CER tương tự theo ký tự. Trang đánh giá cho xem chữ chuẩn/chữ OCR và số lỗi từng loại. OCR dùng chuẩn hóa NFC, không phân biệt hoa/thường; WER dùng từ Unicode, CER chuẩn hóa khoảng trắng.

Đây là **dữ liệu tổng hợp**, không phải dữ liệu đại diện mọi tài liệu. Ca bỏ sót và lỗi thực thi được giữ nguyên. Báo cáo lưu phiên bản bộ mẫu, hash dữ liệu, hash đầu vào từng ca, phiên bản môi trường, font, mô hình và thời gian để kiểm chứng. Không có ground truth lấy từ kết quả cần đo.

Chạy ngoài giao diện: `.venv\Scripts\python.exe backend\evaluate_quality.py`. Kết quả tại [QUALITY_EVALUATION.md](QUALITY_EVALUATION.md) và JSON cùng tên. Các số đo thời gian phụ thuộc máy, phiên bản thư viện và mô hình.

## 3. Rà soát từng đoạn khớp

Chọn đoạn trong hai khung, mở **Rà soát đoạn đang chọn**, chọn trạng thái và nhập nhận xét:

- Chưa rà soát.
- Trích dẫn hợp lệ.
- Nội dung mẫu.
- Cần chỉnh sửa.

Hai trạng thái hợp lệ/nội dung mẫu loại đóng góp của riêng đoạn đó khỏi chỉ số “Còn cần xem”. Muốn loại từ khỏi mẫu số, dùng chức năng bôi chọn loại trừ. Bộ lọc trạng thái kết hợp với bộ lọc nguồn; bấm một vùng đỏ ngoài bộ lọc sẽ mở lại đoạn đó.

Nhận xét và trạng thái gắn với đoạn của chính lượt kiểm tra, không chuyển sang lượt mới. Mỗi thay đổi có phiên bản và nhật ký trước/sau. Nếu hai tab sửa cùng lượt, tab cũ nhận thông báo xung đột và phải tải lại, không ghi đè âm thầm. Dữ liệu rà soát và snapshot còn đọc được sau khi xóa nguồn khỏi kho.

Báo cáo PDF bổ sung ba tỷ lệ, phiên bản rà soát, quy tắc, lý do loại trừ và nhận xét; giới hạn số dòng hiển thị được ghi trong báo cáo. Nhật ký đầy đủ và mọi vùng vẫn xem tại trang kết quả. Bản bổ sung tài khoản lưu ID người thực hiện cho các thay đổi mới và giới hạn truy cập theo chủ sở hữu lượt kiểm tra. Nhật ký cũ chưa có ID người dùng được giữ nguyên.

## Nghiệm thu

Backend kiểm tra hợp vùng, mẫu số rỗng, khôi phục, nhiều nguồn chồng lấn, trạng thái/nhận xét, phiên bản xung đột, rollback đầu vào lỗi, xóa nguồn, xuất PDF, WER/CER, hủy và chặn lượt đánh giá đồng thời. JavaScript kiểm tra giữ nguyên chữ, tọa độ code point, vùng loại trừ chồng nhau và escape nhận xét HTML.

E2E chạy trên cơ sở dữ liệu tạm: chọn nguồn → kiểm tra → duyệt → lọc → bôi chọn có emoji → loại/khôi phục → áp dụng câu mẫu → xuất PDF → mở lại sau xóa nguồn; sau đó chạy/hủy bộ đánh giá thật và xác nhận số tài liệu/lượt kiểm tra không đổi. Bố cục được kiểm tra ở 390, 768, 1024 và 1440 px.
