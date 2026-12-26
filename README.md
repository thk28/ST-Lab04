# STLab04 – API & REST API Testing (EduCanteen API)

Kiểm thử tự động REST API đặt món **EduCanteen** (FastAPI) bằng `requests`, `pytest`, `jsonschema`, kèm xuất báo cáo (`Excel`, `HTML`, `CSV`, `JUnit XML`, biểu đồ) và đánh giá độ tin cậy bộ test bằng Mutation Testing.

## 1. Yêu cầu hệ thống & công nghệ

- **Ngôn ngữ:** Python 3.x
- **Thư viện:** `fastapi`, `uvicorn`, `requests`, `jsonschema`, `pytest`, `pytest-html`, `pandas`, `openpyxl`, `matplotlib`
- **Phạm vi kiểm thử (12 requirement):**
  - `REQ-01` – `REQ-03`: Endpoint công khai (`GET /dishes`, phân trang, lọc `category`/`available`, `GET /dishes/{id}`).
  - `REQ-04` – `REQ-07`: Đăng nhập & khóa sau 3 lần sai (`429`), phân quyền `STAFF` (`401`/`403`), tạo/sửa/xóa món và kiểm tra ràng buộc (`400`/`409`/`415`/`422`).
  - `REQ-08` – `REQ-12`: Đặt món, tính tiền, trừ kho nguyên tử, quyền sở hữu đơn (BOLA), hủy đơn hoàn kho, luồng chuyển trạng thái `PENDING → PREPARING → DONE` và hợp đồng chung (`JSON`, `< 500 ms`, không lộ traceback, never-`5xx`).

## 2. Cài đặt & chạy từ môi trường sạch

> **Lưu ý:** Bộ test không ghi cứng địa chỉ API, mật khẩu hay token. Toàn bộ cấu hình được đọc từ biến môi trường (sử dụng tài khoản test cục bộ của môn học, không đưa bí mật thật lên repository).

```bash
# 1. Cài đặt thư viện
pip install -r requirements.txt

# 2. Khai báo biến môi trường (Linux / macOS / Git Bash)
export API_BASE="[http://127.0.0.1:8000](http://127.0.0.1:8000)"
export STAFF_EMAIL="<staff_email>"
export STAFF_PASSWORD="<staff_password>"
export SV1_EMAIL="<sv1_email>"
export SV1_PASSWORD="<sv1_password>"
export SV2_EMAIL="<sv2_email>"
export SV2_PASSWORD="<sv2_password>"
export SV3_EMAIL="<sv3_email>"
export SV3_PASSWORD="<sv3_password>"

# (Trên Windows PowerShell dùng: $env:API_BASE="[http://127.0.0.1:8000](http://127.0.0.1:8000)", tương tự các biến còn lại)

# 3. Khởi động EduCanteen API (giữ terminal này chạy)
uvicorn canteen_api:app --host 127.0.0.1 --port 8000

# 4. Mở terminal khác và chạy toàn bộ bộ test
pytest test_dishes.py test_staff.py test_orders.py -v
```

> Khởi động lại server trước mỗi lượt chạy mới để đặt lại dữ liệu trong bộ nhớ (đặc biệt bộ đếm đăng nhập sai `429` của tài khoản `SV3`).

## 3. Tóm tắt kết quả

| Chỉ số | v1 (API gốc) | v2 (sau khi sửa) |
| --- | :---: | :---: |
| Executed | 127 | 127 |
| PASS | 113 | 127 |
| FAIL | 14 | 0 |
| BLOCKED | 0 | 0 |
| Pass rate | 89.0% | 100.0% |
| REQ covered | 12/12 | 12/12 |
| Avg / Max time | 5.2 ms / 19.0 ms | 5.5 ms / 29.0 ms |

- **Phân loại test:** 19 `positive`, 89 `negative`, 19 `edge`; 16 ca auth (`401`/`403`/BOLA); 15 hàm dùng `@pytest.mark.parametrize`.
- **Defect phát hiện:** 7 (`DEF-01` → `DEF-07`).
- **Mutation testing (v2, cổng 8200):** **6/6 KILLED**.

## 4. Danh sách 7 defect đã sửa (v1 → v2)

| Defect | REQ | Mô tả ngắn | Severity |
| --- | --- | --- | --- |
| `DEF-01` | REQ-03 | `available` dùng `stock >= 0` nên món hết hàng vẫn trả `true` | Medium |
| `DEF-02` | REQ-01, REQ-03 | `parse_id()` chấp nhận `"²"` gây `500 INTERNAL_ERROR` | Major |
| `DEF-03` | REQ-01, REQ-12 | `list_dishes()` ép `int(limit)` trực tiếp gây `500` khi `limit` không phải số | Major |
| `DEF-04` | REQ-05 | `DELETE /dishes/{id}` thiếu kiểm tra vai trò `"STAFF"` (`STUDENT` xóa được món) | Critical |
| `DEF-05` | REQ-09 | `create_order()` trừ kho ngay trong vòng lặp nên không nguyên tử khi đơn lỗi | Major |
| `DEF-06` | REQ-11 | `cancel_order()` thiếu kiểm tra chủ đơn (BOLA: `SV2`/`STAFF` hủy được đơn `SV1`) | Critical |
| `DEF-07` | REQ-12 | `PATCH /orders/{id}/status` gửi `{}` / `{"status": null}` lên đơn `DONE` gây `500` / ghi đè `None` | Major |

## 5. Báo cáo & kết quả chi tiết

- **Bản v1:** `reports/v1/dashboard.html`, `reports/v1/pytest_report.html`, `reports/v1/test_report.xlsx`
- **Bản v2:** `reports/v2/dashboard.html`, `reports/v2/pytest_report.html`, `reports/v2/test_report.xlsx`
- Giữ `chart.png` cùng thư mục với `dashboard.html` để hiển thị đầy đủ biểu đồ.