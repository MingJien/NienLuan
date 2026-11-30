# THIẾT KẾ HỆ THỐNG DẤU VẾT

## 1. Mục tiêu

Kiểm tra các đoạn văn bản trùng lặp chính xác giữa tệp đầu vào và kho tài liệu nội bộ, chỉ tính phủ duy nhất, có thể kiểm chứng đoạn nguồn và truy lại kết quả kiểm tra.

## 2. Tác nhân và ca sử dụng

**Người sử dụng:** quản lý kho (thêm/xóa/xem/tìm), kiểm tra tài liệu, xem đánh dấu/trích nguồn, truy lịch sử, xuất báo cáo, điều chỉnh ngưỡng.

Ứng dụng hướng đến **một người dùng trên máy local**; chưa có đăng nhập hoặc phân quyền.

## 3. Kiến trúc

```text
Trình duyệt 127.0.0.1:8000 (HTML/CSS/Vanilla JS)
            | HTTP JSON / multipart
            v
Waitress + Flask REST API và static frontend 127.0.0.1:8000
     +-- Extractor + local OCR (TXT, DOCX, PDF/scan, PNG/JPG)
     +-- Matcher (Token positions -> n-gram -> maximal exact matches)
     +-- Reports (Unicode PDF via ReportLab)
     +-- SQLAlchemy
            | SQLite (default) or PostgreSQL (optional)
            v
     documents / checks / matches
```

## 4. Lược đồ dữ liệu

### documents

`id` UUID PK; `filename`; `file_type`; `size_bytes`; `sha256` indexed; `content` TEXT; `word_count`; `collection_id` FK bắt buộc; `title`, `author`, `publication_year`, `description`, `tags`; `assets` JSON (pHash, thumbnail, đặc trưng); `extraction` JSON; `created_at` UTC.

### checks

`id` UUID PK; `filename`; `content` TEXT; `word_count`; `covered_words`; `similarity`; `source_count`; `match_count`; `options` JSON (min_words, method, normalization, offset_unit, corpus_count, elapsed_ms); `created_at` UTC.

### matches

`id` UUID PK; `check_id` FK CASCADE; `document_id` FK SET NULL; `source_name` snapshot; `source_key` immutable UUID of original source (for grouping after deletion); `start_token`,`end_token` (half-open offsets in target tokens); `start_char`,`end_char` (half-open offsets into target raw text); `source_start_char`,`source_end_char` (offsets into original source text); `source_excerpt` snapshot; `word_count`.

**Quan hệ:** documents 1:N matches, checks 1:N matches. Khi xóa source, `document_id` thành NULL, snapshot tên/trích đoạn vẫn được lưu. Khi xóa check, các matches liên quan bị xóa cùng.

## 5. Thuật toán (exact_word_ngram_union_v2_nfc)

1. Lấy từng từ qua Unicode regex có nhận diện dấu tổ hợp; lưu `value`, `start`, `end` trong văn bản gốc.
2. `value` được chuẩn hóa NFC và `casefold()`; dấu câu là dấu phân cách, dấu thanh tiếng Việt giữ nguyên.
3. Lập chỉ mục n-gram bằng độ dài `min_words` cho tài liệu kiểm tra.
4. Với từng tài liệu nguồn, duyệt n-gram và tra vị trí trong index. Mỗi ứng viên mở rộng so khớp về phía phải đến khi dừng. Chỉ mục nhóm các vị trí theo từ đứng trước, loại cả nhóm n-gram nội bộ để tránh duyệt lại các cặp đã nằm trong một đoạn dài.
5. Chỉ nhận đoạn >= `min_words`. Lưu tọa độ `start_token`,`end_token` và tọa độ ký tự của cả hai văn bản.
6. Gộp các đoạn `[start_token, end_token)` theo từng nguồn và toàn bộ các nguồn bằng **union**. Phủ duy nhất = tổng chiều dài các khoảng đã gộp. `similarity = 100 × covered_words / word_count`.
7. Lưu lịch sử/nguồn và excerpt trong DB; giao diện dựng highlighting theo tọa độ ký tự trên văn bản gốc, dùng sweep events khi có nhiều đoạn phủ chồng. Vị trí theo Unicode code point được dùng ở cả Python và JavaScript, gồm emoji. Người dùng chọn được từng đoạn qua danh sách hoặc nút trước/tiếp.

### Ví dụ tính 40%

```
Tài liệu: 1000 từ
Nguồn A: đoạn [0, 300) = 300 từ
Nguồn B: đoạn [200, 400) = 200 từ
Hợp nhất: [0, 400) = 400 từ
Tỷ lệ = 400/1000 = 40% (A=30%, B=20%)
```

### Độ phức tạp

Xấp xỉ O(T + tổng độ dài nguồn + số n-gram candidates × độ dài đoạn mở rộng). Với các tài liệu có rất nhiều chuỗi lặp, candidates có thể bùng nổ; phần mềm từ chối phép tính khi vượt ngưỡng an toàn và không lưu kết quả. Chưa có index toàn kho bền vững hoặc distributed worker.

### Điều KHÔNG làm

Không phát hiện ý nghĩa tương đồng, diễn đạt lại, tài liệu dịch, chú thích trích dẫn; không kết luận đạo văn. Kết quả văn bản phản ánh chuỗi từ liên tiếp trong phần nội dung được trích xuất/OCR. Kết quả ảnh dùng dấu vân tay pHash và được trình bày riêng.

## 6. API

| HTTP | Endpoint | Nội dung |
|---|---|---|
| GET | `/api/health` | Trạng thái, database |
| GET | `/api/overview` | Thống kê tổng quan, tài liệu/check mới |
| GET | `/api/documents?q=&page=&limit=` | Danh sách tài liệu trong kho |
| POST | `/api/documents` | `multipart/form-data`, `files` (1–12 tệp), `collection_id` bắt buộc, `metadata` JSON array theo thứ tự tệp |
| GET | `/api/documents/{id}` | Thông tin + nội dung đã trích xuất |
| DELETE | `/api/documents/{id}` | Xóa nguồn, giữ snapshot lịch sử |
| POST | `/api/checks` | `multipart/form-data`, `file`, `min_words=8` |
| GET | `/api/checks?q=&page=&limit=` | Danh sách lịch sử |
| GET | `/api/checks/{id}` | Kết quả, matches, nguồn, nội dung đã kiểm tra |
| DELETE | `/api/checks/{id}` | Xóa lịch sử và matches |
| GET | `/api/checks/{id}/report.pdf` | Xuất PDF tải về |

Lỗi API trả về `{"error":"mô tả"}` và HTTP 4xx hoặc 5xx. Trên localhost, không yêu cầu token vì đây là app demo đơn người dùng, không phù hợp triển khai ra mạng công khai.

## 7. Trường hợp biên

- Nhiều nguồn trùng cùng một vị trí: union tránh cộng lần hai.
- Trùng nội dung nhiều lần ở tài liệu kiểm tra: tính từng vị trí riêng.
- Khác dấu câu, hoa/thường: vẫn khớp, nhưng highlighting dùng tọa độ văn bản gốc.
- Khác dấu thanh tiếng Việt: không được xem là khớp nguyên văn.
- Tài liệu dưới ngưỡng số từ: điểm 0 vì chưa đủ đoạn khớp.
- Kho trống: hiển thị yêu cầu bổ sung nguồn, không ghi check.
- Xóa nguồn: Match giữ tên và excerpt; lượt mới còn giữ đầy đủ văn bản nguồn khớp cùng thumbnail các cặp ảnh. Lịch sử cũ thiếu snapshot dùng trích đoạn dự phòng.
- PDF scan và ảnh raster: OCR vie+eng; lỗi OCR làm sai từ/khoảng trắng có thể ảnh hưởng so khớp nguyên văn. Không tự sửa nội dung nhận diện.
- Tệp trùng SHA-256 trong cùng kho: bỏ qua; dữ liệu phiên bản cũ được tái trích xuất khi tải lại tệp vào cùng kho.
- Tệp quá lớn/nguồn có quá nhiều n-gram ứng viên: trả về lỗi có hướng dẫn.

## 8. Tối ưu và tương thích dữ liệu

Bộ nhớ đệm token bất biến giới hạn 64 mục và tổng 500.000 ký tự, được đồng bộ giữa các thread. Đọc kho theo lô 8 nguồn, danh sách chỉ truy vấn metadata, và bổ sung chỉ mục thời gian cho cả database hiện hữu. Các thao tác ghi được tuần tự hóa trong tiến trình Waitress để tránh nạp trùng đồng thời hoặc xóa nguồn khi đang lưu kết quả.

Mỗi lượt mới lưu phiên bản thuật toán, chuẩn NFC, ngưỡng, số nguồn và thời gian so khớp. Lịch sử phiên bản v1 vẫn mở và xuất báo cáo được theo kết quả đã lưu. Giới hạn tài nguyên trả lỗi trước khi ghi lịch sử.

## 9. Chọn nguồn, tiến trình và đối chiếu hai khung

- POST /api/checks tiếp tục phục vụ kiểm tra đồng bộ và nhận thêm source_ids dạng mảng JSON khi chọn riêng.
- POST /api/check-jobs tiếp nhận tệp, ngưỡng và source_ids tùy chọn, trả HTTP 202 cùng mã lượt xử lý.
- GET /api/check-jobs liệt kê các lượt chưa kết thúc. GET /api/check-jobs/{id} trả trạng thái và số nguồn đã xử lý. Tham số include_sources=1 trả thêm metadata để khôi phục phạm vi đã chọn khi tải lại trang.
- POST /api/check-jobs/{id}/cancel yêu cầu hủy có tính lặp lại an toàn.
- GET /api/checks/{check_id}/matches/{match_id}/source trả bản nguồn đầy đủ đã lưu, hoặc nguồn/trích đoạn phù hợp với dữ liệu cũ.

Bảng check_jobs lưu tên tệp, nội dung tạm, cấu hình, trạng thái queued/running/cancelling/completed/cancelled/failed, số nguồn, tiến độ và liên kết kết quả. Bảng check_sources lưu bản văn bản nguồn theo lượt xử lý hoặc kết quả. Hai bảng được tạo bổ sung khi khởi động, sử dụng khóa ngoại để giữ lịch sử và dọn dữ liệu theo quan hệ.

Worker lấy nguồn từ các bản sao đã chụp khi tiếp nhận yêu cầu. Bộ so khớp kiểm tra tín hiệu hủy trong quá trình lập chỉ mục, duyệt nguồn và mở rộng đoạn. Khóa ghi chung bảo đảm yêu cầu hủy và giao dịch ghi kết quả có thứ tự rõ ràng. Worker đọc nguồn ngoài giao dịch cập nhật tiến trình để tránh khóa SQLite kéo dài.

Kết quả hoàn tất lưu danh sách nguồn đã dùng, kể cả nguồn không có khớp. Những nguồn có khớp được giữ bản đầy đủ để đối chiếu lịch sử; bản tạm khác được dọn. Giao diện chỉ tải một nguồn đang xem và giữ tối đa tám nguồn trong bộ nhớ đệm.

## 10. Kho phân nhóm, OCR và hình ảnh

- `collections`: tên, khóa tên chuẩn NFC/casefold duy nhất, mô tả, ngày tạo. FK tài liệu dùng RESTRICT.
- `job_uploads`: tệp nhị phân tạm cho job OCR; xóa khi trích xuất xong, hủy, lỗi hoặc khởi động lại.
- `check_analysis`: kết quả ảnh và thumbnail cố định của lượt kiểm tra; CASCADE theo check.
- `check_sources.assets`: bản chụp đặc trưng ảnh nguồn lúc bắt đầu job, tránh thay đổi do chuyển/xóa nguồn.
- `migrations.upgrade`: thêm cột, backfill tài liệu cũ vào một kho hệ thống; SQLite dùng trigger chặn collection_id NULL, database mới dùng NOT NULL; PostgreSQL đặt NOT NULL sau backfill.
- `POST/PATCH/DELETE /api/collections[/{id}]`, `GET /api/collections`, `PATCH /api/documents/{id}`. Danh sách tài liệu có `collection_id`; tìm cả tên, tác giả, mô tả, nhãn.
- `POST /api/check-jobs`: thêm `source_collection_id` để giới hạn nguồn vào một kho. Phases: extract → compare → images → completed. Khi OCR, thanh tiến trình indeterminate, ghi trang/ảnh hiện tại; phần so khớp chữ báo số nguồn.
- OCR thực hiện ngoài khóa ghi DB, các lời gọi MuPDF trong extractor dùng khóa riêng. Hủy phối hợp tại biên trang/ảnh và trong vòng so khớp; không lưu kết quả dở dang.

Chi tiết thuật toán, tham số và giới hạn: [OCR_COLLECTIONS.md](OCR_COLLECTIONS.md).

## 11. Cảnh báo, vị trí và nguồn internet

`matches.reference` và `check_sources.reference` là JSON thêm bằng migration. Reference nguồn snapshot chứa title/author/year/collection/file_type/extraction.layout; mỗi Match lưu citation và hai vị trí. `check_analysis.data.target_layout` giữ bố cục đích, tách khỏi options metadata trả trong danh sách. Danh sách tài liệu không trả layout nặng; chi tiết nguồn mới trả nội dung/bản đồ vị trí.

Các phase job: extract → internet (khi opt-in) → compare → images → completed. Internet mặc định tắt; backend kiểm tra BRAVE_SEARCH_API_KEY trước khi nhận job. `select_sources(...allow_empty=True)` cho phép chỉ internet; chọn source_ids=[] không tự mở rộng thành toàn bộ kho. Nguồn web được chụp vào check_sources với document_id=NULL và UUID theo URL; đây không được hiểu là nguồn đã xóa.

`web_sources`: lấy tối đa ba đoạn mẫu 18 từ; Brave Web Search tối đa sáu URL; đọc đầy đủ nội dung công khai trong giới hạn 6 MB, 250.000 ký tự và 90 giây cho giai đoạn internet. Chặn URL riêng, tài khoản, cổng khác 80/443, IP nội bộ, IPv4-mapped IPv6; kiểm tra cả DNS hỗn hợp và từng chuyển hướng. Pin IP đã kiểm tra nhưng giữ Host/TLS SNI gốc; không chuyển header chứa API key qua redirect. Không thực thi JavaScript hoặc vượt CAPTCHA/đăng nhập.

Kết quả có trạng thái completed/partial/failed/no_results/no_queries cho internet, không coi trang bị chặn là nguồn không trùng. Nếu còn nguồn nội bộ có thể hoàn tất phần nội bộ và ghi rõ internet chưa đầy đủ; không có bất kỳ nguồn đọc được nào thì job lỗi, không lưu 0% giả. URL/thời gian đọc được lưu vào citation và báo cáo, khóa tìm kiếm không lưu trong kết quả.

`warnings.warning_for`: phân mức 0, thấp, cần xem lại, cao, chưa có chữ; ảnh có khớp tạo dấu hiệu review riêng. Policy tham khảo được lưu cùng check; không cộng các kênh vào một điểm ngữ nghĩa.

Nguồn kỹ thuật: [Brave Web Search](https://api-dashboard.search.brave.com/app/documentation/web-search), [PyMuPDF TextPage](https://pymupdf.readthedocs.io/en/latest/textpage.html).

## Rà soát và đánh giá chất lượng

Bảng bổ sung `check_reviews`, `match_reviews`, `review_revisions`, `quality_runs` được tạo tự động khi khởi động; không ghi đè các cột tỷ lệ/độ phủ gốc. `core/review.py` chuẩn hóa quy tắc, xác định vùng theo code point/biên token, hợp các khoảng và tính ba chỉ số. Giao dịch cập nhật yêu cầu phiên bản hiện tại; phiên bản cũ trả HTTP 409. Xóa lượt kiểm tra dọn dữ liệu rà soát qua khóa ngoại cascade.

API: GET/POST `/api/checks/<id>/review`, GET `/api/checks/<id>/review/history?page=1`; POST nhận `version`, `action` (`rules`, `add_exclusion`, `set_exclusion`, `match`) và dữ liệu tương ứng. GET kết quả có `review` cùng trạng thái/nhận xét trên từng match. PDF nhận snapshot rà soát hiện tại.

`core/quality.py` sinh fixture từ manifest có đáp án trước, dùng chính extractor/matcher/visual pipeline hiện hành và chạy một worker riêng có cancellation. GET `/api/evaluation`, GET `/api/evaluation/dataset.json`, POST `/api/evaluation/runs`, GET `/api/evaluation/runs/<id>`, POST `/api/evaluation/runs/<id>/cancel`, GET `/api/evaluation/runs/<id>/report.json` hoặc `.csv`. Chỉ xuất báo cáo đầy đủ khi completed; lượt bị gián đoạn do restart được đánh dấu failed. Bộ mẫu không dùng tài liệu người dùng, không gọi tìm kiếm internet và không sửa kho/lịch sử kiểm tra.

Frontend `review.js` quản lý chọn vùng/lưu phiên bản/lịch sử; `evaluation.js` theo dõi tiến trình và render số đo. Thông tin chi tiết: [REVIEW_QUALITY.md](REVIEW_QUALITY.md).
