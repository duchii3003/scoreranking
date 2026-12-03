# ScoreRanking V4 — dữ liệu THPT 2026

Phiên bản xây lại từ `ketqua_diemthi.csv` do người dùng cung cấp. Giữ Python Flask + SQLite, frontend HTML/CSS/JavaScript. So sánh phổ điểm là màn hình mặc định; tra cứu xếp hạng là tab thứ hai.

## Dữ liệu
- 1.207.803 SBD duy nhất, 34 tỉnh/thành, 7 mã ngoại ngữ N1–N7; không có mã hội đồng 99.
- 56 tổ hợp đang có từ V3; 39 phạm vi (34 tỉnh/thành và 5 nhóm phạm vi). Tổ hợp dùng tiếng Anh chỉ lấy N1. Giữ điểm 0 khác NULL (không thi/không có điểm).
- GDCD của nguồn được ánh xạ KTPL theo mô tả schema của nguồn 2026. Cần đối chứng nếu có thêm dữ liệu chương trình khác.
- Dữ liệu tham khảo, chưa xác minh đầy đủ theo số liệu chính thức/phúc khảo. Không dùng như xác suất đỗ đại học. Số thí sinh các tổ hợp có thể chồng lặp.
- `data/manifest_2026.json`: SHA-256 nguồn, số bản ghi theo tỉnh/môn/ngoại ngữ, kích thước SQLite. `metadata` trong DB cũng chứa các trường nguồn và độ phủ.

## Chạy local
```bash
python -m pip install -r requirements.txt
python local_server.py
```
Mở http://127.0.0.1:5000 . Biểu đồ dùng Chart.js CDN (cần mạng).

## Build lại từ CSV nguyên gốc
```bash
python -m pip install -r scripts/requirements-preprocess.txt
python scripts/preprocess.py --csv /path/to/ketqua_diemthi.csv --out data/scores.db
python tests/verify_database.py
python -m unittest discover -s tests -p 'test_*.py'
```
`--expected-count` mặc định 1207803; khi cập nhật dataset cần xác nhận số lượng trước khi thay. `--split-dir raw/2026` xuất 34 CSV theo tỉnh để lưu cục bộ (không commit). Không mở/lưu file CSV toàn quốc bằng Excel. Pipeline từ chối thiếu tỉnh, sai schema, trùng SBD, điểm sai, ngoại ngữ thiếu hoặc sai mã và số bản ghi sai. DB được thay sau khi xây xong và kiểm tra integrity. Stats được kiểm chứng bằng SQL độc lập trong `tests/verify_database.py`.

## Deploy Vercel
Giữ project và repo riêng của ScoreRanking, không cần gộp với website chính. Backup source hiện tại; thử Preview trước khi production. Gói này chứa `data/scores.db` và cấu hình `vercel.json` yêu cầu bundle DB vào Python Function. Không đưa raw CSV vào repo/deployment. Dùng framework Other như trước; không cần package.json hay Speed Insights. Kiểm tra `/api/health`, `/api/meta`, các biểu đồ và tra cứu trước khi gắn domain. Xác minh không thể tải DB trực tiếp qua URL `/data/scores.db`. Không thay đổi DNS/production trong lần build này.

## Quyền dữ liệu — bắt buộc trước khi công khai
DB chứa SBD và điểm cá nhân. Gói chỉ dành cho kiểm thử nội bộ, không phải xác nhận quyền tái xuất bản. Nguồn ncthangtt mô tả dữ liệu phi thương mại; cần xác minh quyền sử dụng và nguồn chính thức trước khi phát hành. Repo nên private, không công khai DB; cần đánh giá lại quyền truy cập theo SBD, rate limiting và tránh thu thập hàng loạt. Repo private không bảo vệ API công khai. Nếu chưa xác nhận quyền dữ liệu, cân nhắc chỉ phát hành thống kê tổng hợp và nhập điểm thủ công.

## Các sửa lỗi
- So sánh là tab mặc định, tự tải A00/A01/D01 phạm vi toàn quốc; không tự truy vấn SBD mẫu.
- Giữ lựa chọn checkbox khi lọc, giới hạn 8 tổ hợp; không mất lựa chọn đã lọc khỏi màn hình.
- Xếp hạng theo tỷ lệ chưa làm tròn; khoảng đồng điểm; vị trí chèn giả định khi điểm không xuất hiện. Kiểm tra điểm tại backend.
- Cố định snapshot khi chuyển dòng kết quả; tách tổ hợp tốt nhất và tổ hợp đang xem.
- Đánh dấu đúng bin 0,25, tooltip ghi khoảng điểm; tiếng Anh ghi đúng tên; kiểm tra mã ngoại ngữ.
- SQLite chỉ đọc, bỏ index lặp; không lưu file CSV thô trong bundle.
