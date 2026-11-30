# OCR, tương đồng ảnh và kho phân nhóm

## Sử dụng

1. Trong **Kho tài liệu**, bấm **Thêm tài liệu**, chọn tệp và bấm **Tiếp tục: chọn kho**.
2. Chọn kho bắt buộc. Nếu chưa có kho phù hợp, mở **Tạo kho mới**, nhập tên/mô tả rồi bấm **Tạo và chọn kho**. Không chọn kho thì nút lưu bị khóa và API cũng từ chối.
3. Có thể bổ sung tên hiển thị, tác giả, năm xuất bản, nhãn phân cách bằng dấu phẩy và mô tả cho từng tệp. Lưu cả lô vào kho đã chọn.
4. Thẻ kho cho biết số tài liệu/tổng từ; bấm thẻ để lọc. Tìm theo tên tệp, tên hiển thị, tác giả, mô tả hoặc nhãn. Nút sửa trên dòng tài liệu cho sửa thông tin và chuyển kho. Kho còn tài liệu không xóa được.
5. Trong **Kiểm tra tài liệu**, chọn TXT/DOCX/PDF/PNG/JPG. Nguồn có ba chế độ: toàn bộ thư viện, từng tài liệu hoặc theo kho. Theo kho đối chiếu mọi tài liệu của kho tại lúc bắt đầu, không chỉ trang danh sách đang nhìn thấy.
6. OCR báo trang/ảnh hiện tại bằng thanh chờ; so văn bản báo số nguồn đã xử lý; phần ảnh có trạng thái riêng. Có thể hủy hoặc tải lại trang để tiếp tục theo dõi. Hủy có hiệu lực ở điểm kiểm tra kế tiếp; một lời gọi OCR đang xử lý trang/ảnh cần chạy hết trước khi dừng. Lượt hủy không lưu check một phần.
7. Kết quả chữ và ảnh có phần riêng. Hai khung chữ tô đỏ đoạn trùng; bấm đoạn trong một khung để cuộn cả hai đến vị trí tương ứng. Dùng danh sách và nút trước/tiếp để chọn các đoạn chồng lấn.
8. Phần ảnh hiển thị cặp thumbnail và điểm gần giống. PDF xuất ra có tóm tắt chữ/OCR và kết quả ảnh; lịch sử giữ thumbnail dù tài liệu nguồn bị xóa.

## Nguyên lý

OCR dùng Tesseract tích hợp trong PyMuPDF, ngôn ngữ `vie+eng`. Mô hình tiếng Việt `tessdata_best`, tiếng Anh `tessdata_fast`. Mỗi trang PDF có ảnh hoặc không có chữ được nhận diện; partial OCR giữ lớp chữ có sẵn. Trang có lớp OCR ẩn/GlyphLessFont được tái sử dụng nội dung đã nhận diện để tránh đọc ảnh lần hai và nhân đôi từ. PDF scan dùng 300 DPI. PNG/JPG nhận diện trực tiếp; DOCX giữ phần chữ và bảng, bổ sung chữ OCR từ ảnh raster trong `word/media` (ảnh nhúng trùng byte được đọc một lần).

Chữ nhận diện đưa vào cùng n-gram chính xác, chuẩn Unicode NFC. Tỷ lệ chữ = vị trí từ trùng duy nhất / tổng từ trích xuất của tài liệu kiểm tra × 100. Không lấy tổng từ của kho làm mẫu số; không cộng thêm điểm ảnh vào tỷ lệ chữ. Tài liệu không có từ hợp lệ hiển thị “—” cho tỷ lệ chữ.

So ảnh lấy các ảnh raster nhúng PDF/DOCX; trang scan được biểu diễn bằng ảnh toàn trang; PNG/JPG là một ảnh. Đặc trưng được tính lúc thêm nguồn, lưu lại và dùng khi kiểm tra:

- Chuẩn hóa hướng EXIF và nền trong suốt thành nền trắng, chuyển RGB.
- SHA-256 của kích thước + pixel RGB nhận diện ảnh trùng điểm ảnh.
- pHash dùng ảnh xám 32×32, DCT 8×8 bỏ thành phần DC, tạo 63 bit quanh trung vị. Nhận ảnh gần giống nếu Hamming ≤ 6 bit, chênh lệch log tỷ lệ khung ≤ 0,12, sai khác màu RGB trung bình ≤ 35/255 và sai khác ảnh xám 16×16 trung bình ≤ 0,15. Ảnh có độ lệch chuẩn xám dưới 8 chỉ nhận trường hợp trùng pixel để hạn chế nhầm ảnh phẳng.
- Với phiên bản phash63_rgb_gray_ocr_v2, điểm gần giống = 100 × [0,8 × (1 − Hamming/63) + 0,2 × (1 − sai khác ảnh xám trung bình)], giới hạn dưới 100 nếu khác pixel; chỉ ảnh trùng pixel đạt 100. Nếu cả hai ảnh có ít nhất 30 ký tự OCR, thêm đối chiếu chuỗi chữ (bỏ khoảng trắng/dấu câu, tối đa 2.000 ký tự/ảnh); bỏ cặp ảnh có độ tương đồng OCR dưới 60%. Điểm OCR của cặp ảnh được hiển thị riêng. Đây là chỉ số của thuật toán, không phải xác suất sao chép hay độ giống về ý nghĩa.
- Độ phủ ảnh = số ảnh đích có ít nhất một nguồn gần giống / số ảnh đích × 100. Một ảnh khớp nhiều nguồn chỉ được tính một lần. Hiển thị tối đa 500 cặp, nhưng độ phủ vẫn tính toàn bộ cặp đã xét.

Không dùng mô hình nhận diện ngữ nghĩa. Cắt xén lớn, xoay, vẽ lại, thay bố cục hoặc cùng vật thể chụp góc khác có thể không khớp. Biểu đồ vector chưa được tách thành ảnh. Chữ trong ảnh có thể so với TXT, DOCX hoặc chữ OCR của nguồn khác, độc lập với điểm ảnh.

## Dữ liệu và vận hành

- Tệp tối đa 6 MB; lô tải kho tối đa 12 tệp, tổng 22 MB. PDF tối đa 200 trang, trong đó tối đa 30 trang cần OCR. DOCX tối đa 30 ảnh OCR. Tối đa 60 ảnh so khớp/tệp, ảnh ít nhất 32 pixel mỗi chiều; tối đa 20 triệu pixel/ảnh hoặc trang tại 300 DPI. Văn bản tối đa 250.000 ký tự. Vượt giới hạn trả lỗi để tách tài liệu, không lưu kết quả một phần.
- Hàng đợi một worker, tối đa bốn job đang chờ/chạy. MuPDF được khóa riêng trong extractor; OCR không giữ khóa ghi database suốt quá trình.
- Tệp kiểm tra chờ OCR lưu tạm ở `job_uploads`. Xóa payload khi trích xong/hủy/lỗi/khởi động lại. Không lưu tệp gốc lâu dài; nguồn giữ văn bản, đặc trưng và thumbnail. Job giữ bản nguồn lúc bắt đầu, nên xóa/chuyển nguồn không làm thay đổi phạm vi đã dùng.
- Mô hình tải lần đầu bằng `scripts/setup_ocr.py`; phiên bản và SHA-256 cố định, kiểm tra checksum trước khi cài. `instance/tessdata/manifest.json` ghi URL và hash từng tệp. Chạy `run.bat` tự chuẩn bị; đã cài đủ thì xử lý tài liệu không cần mạng. Mặc định không gửi nội dung ra ngoài. Nếu bật tìm nguồn internet, gửi tối đa ba đoạn ngắn tới Brave Search để tìm các URL công khai; không gửi tệp gốc.
- Có thể đặt `TESSDATA_PREFIX` tới thư mục chứa `vie.traineddata`, `eng.traineddata`. Windows ưu tiên đường dẫn ngắn 8.3 cho thư mục có dấu vì bộ nạp native Tesseract không mở được một số đường dẫn Unicode. Nếu hệ thống tắt 8.3, đặt thư mục tessdata ở đường dẫn không dấu.

## Tương thích dữ liệu cũ

Migration thêm cột/bảng và giữ tài liệu/check đã có. Tài liệu thiếu nhóm chuyển vào **Tài liệu trước phân nhóm**. Các lần tải mới vẫn phải chọn kho; cùng file SHA-256 được phép có trong các kho khác nhau, nhưng không được thêm/chuyển trùng vào cùng kho.

Tài liệu cũ chỉ có chữ chưa thể tự sinh ảnh/OCR vì không còn tệp gốc. Tải lại đúng tệp vào cùng kho để cập nhật nội dung OCR/ảnh khi thiếu phiên bản trích xuất mới. Lịch sử cũ không được tính lại tự động; lượt cũ có snapshot vẫn dùng snapshot, không có thì dùng nguồn còn tồn tại hoặc trích đoạn dự phòng. Lượt mới giữ thumbnail của các cặp ảnh cùng văn bản nguồn khớp.

## Cách thử chức năng

| Chức năng | Thao tác | Kết quả cần thấy |
| --- | --- | --- |
| Kho bắt buộc | Chọn TXT, sang bước 2, để trống kho | Không lưu được; POST thiếu `collection_id` trả 422 |
| Tạo/lọc kho | Tạo hai kho, tải tài liệu vào từng kho | Mỗi thẻ có đúng số tài liệu/từ; lọc không lẫn tài liệu kho khác |
| Metadata/chuyển kho | Sửa tác giả, nhãn tiếng Việt, chuyển tài liệu | Thông tin được giữ sau tải lại trang, thống kê hai kho cập nhật |
| PDF scan | Nguồn TXT chứa đoạn dài, kiểm tra PDF scan rõ chữ của đoạn đó | Có thông báo OCR và đoạn trùng được tô đỏ trong hai khung |
| Chữ trong ảnh | Thêm PNG có chữ hoặc DOCX chứa PNG, đối chiếu với TXT | Nội dung nhận diện có trong chi tiết nguồn và tham gia n-gram |
| So ảnh | Nguồn PNG hình minh họa, kiểm tra JPEG cùng ảnh đã thu nhỏ | Có cặp ảnh gần giống; ảnh khác cấu trúc/màu không khớp trong mẫu thử |
| Ảnh không có chữ | Tải hình hình học không chữ | Vẫn có kết quả ảnh, tỷ lệ chữ là “—” |
| Bấm đoạn đỏ | Cuộn nguồn về đầu rồi bấm đoạn ở đích; thử chiều ngược lại | Hai khung cuộn đến đúng đoạn tương ứng, không nhảy sai nguồn |
| Hủy OCR | Kiểm tra tệp scan nhiều trang, hủy khi đang OCR | Trạng thái hủy, không có check mới; không còn payload tạm |
| Giữ lịch sử ảnh | Kiểm tra ảnh rồi xóa tài liệu nguồn | Lịch sử vẫn xem được thumbnail và kết quả cố định |
| Layout | Thử 390/768/1024/1440 px và tên tệp/kho dài | Không tràn toàn trang, khung xếp dọc khi hẹp; bảng có cuộn riêng |

OCR không bảo đảm đúng toàn bộ chữ hoặc khoảng trắng. Ví dụ mẫu Arial trong kiểm thử có thể nhận “về văn” thành “vềvăn”; thuật toán giữ kết quả nhận diện, không tự sửa để nâng tỷ lệ. Chưa có tập chuẩn gán nhãn để công bố độ chính xác OCR hay pHash tổng quát. Bộ 36 ca trong EVALUATION kiểm chứng riêng thuật toán trùng nguyên văn, không phải chất lượng OCR.

## Tài liệu và mô hình tham khảo

- [PyMuPDF: OCR](https://pymupdf.readthedocs.io/en/latest/recipes-ocr.html) và [Page.get_textpage_ocr](https://pymupdf.readthedocs.io/en/latest/page.html#Page.get_textpage_ocr).
- [Tesseract: mô hình dữ liệu](https://tesseract-ocr.github.io/tessdoc/Data-Files.html).
- [Mô hình tiếng Việt — tessdata_best, commit e12c65a](https://github.com/tesseract-ocr/tessdata_best/tree/e12c65a915945e4c28e237a9b52bc4a8f39a0cec).
- [Mô hình tiếng Anh — tessdata_fast, commit 8741641](https://github.com/tesseract-ocr/tessdata_fast/tree/87416418657359cb625c412a48b6e1d6d41c29bd).
- Giấy phép mô hình Apache 2.0 được lưu tại `instance/tessdata/LICENSE`. Công thức so ảnh và các ngưỡng ở trên là lựa chọn triển khai của dự án, không phải thang đánh giá đạo văn tiêu chuẩn.

## Cảnh báo và dẫn vị trí

- Văn bản vẫn tính độ phủ từ duy nhất, không cộng điểm ảnh vào điểm chữ. Các ngưỡng mặc định 15/30% có thể thay đổi trước khi kiểm tra; ngưỡng được lưu cùng kết quả. Lịch sử cũ chưa có ngưỡng dùng giá trị mặc định để hiển thị cảnh báo.
- `extraction.layout` lưu vị trí theo Unicode code point cho từng trang PDF và từng đoạn trích. Match lưu bản ghi citation gồm tên/tác giả/năm, vị trí đích, vị trí nguồn, URL và thời điểm đọc nếu có.
- Trang là thứ tự trang vật lý trong PDF, có thể khác số trang in trên sách. DOCX không có phân trang cố định: dùng đoạn trích, không suy đoán trang. Tài liệu chỉ có ảnh thì kết quả hình ảnh vẫn dùng được, tỷ lệ chữ không áp dụng.
- Khi đọc, hai khung có giấy trang và số đoạn, giữ vị trí gốc khi đổi cách trình bày. Chế độ ngữ cảnh chỉ hiện trang/đoạn chứa match cùng đoạn lân cận; ghi chú trong ngoặc có thể bấm để đối chiếu và sao chép.
- Tài liệu cũ cần tái tải đúng tệp vào cùng kho để bổ sung layout và đặc trưng phiên bản mới; các check cũ không bị tính lại hoặc gán số trang giả.
