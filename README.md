# Công cụ tra cứu xếp hạng tổ hợp điểm thi by Duchii

Bản Vercel + Python Flask.

## Tính năng

- Nhập SBD để tự lấy điểm các môn.
- Tự nhận diện các môn thí sinh đã đăng ký và ghép ra toàn bộ tổ hợp xét tuyển có thể tạo được.
- Xếp hạng từng tổ hợp theo phạm vi so sánh: toàn quốc, từ Đà Nẵng trở vào, Đông Nam Bộ mới, Đồng Nai, TP.HCM, Tây Ninh.
- Nhập điểm thủ công để thử nhiều kịch bản.
- Vẽ biểu đồ phổ điểm cho tổ hợp đang chọn.

## Chạy local

```bash
pip install -r requirements.txt
python local_server.py
```

Mở: `http://localhost:5000`

## Tạo lại database từ CSV

Đặt CSV gốc vào `raw/diem_thi_tuoitre.csv`, sau đó chạy:

```bash
pip install -r scripts/requirements-preprocess.txt
python scripts/preprocess.py --csv raw/diem_thi_tuoitre.csv --out data/scores.db
```

Script sẽ đọc định nghĩa tổ hợp từ `api/index.py`, nên khi sửa tổ hợp chỉ cần sửa một nơi rồi chạy lại preprocess.

## API chính

- `/api/meta`
- `/api/analyze-all?sbd=75003040&region=east_south`
- `/api/analyze?sbd=75003040&combo=X78&region=east_south`
- `/api/manual-all` POST JSON
- `/api/rank?score=17.85&combo=X78&region=east_south`

## Lưu ý

- Các tổ hợp có Tiếng Anh yêu cầu `MON_NN = N1`.
- `data/scores.db` có thể chứa dữ liệu điểm thi, nên repo GitHub nên để private.


## Vùng Miền Nam

Vùng `south` = mã tỉnh mới `75, 79, 80, 82, 86, 91, 92, 96` gồm Đồng Nai, TP.HCM, Tây Ninh, Đồng Tháp, Vĩnh Long, An Giang, Cần Thơ, Cà Mau.

Khi thêm/sửa vùng trong `api/index.py`, cần chạy lại `scripts/preprocess.py` để tạo lại `data/scores.db`, vì bảng phổ điểm theo vùng được tính trước trong database.
