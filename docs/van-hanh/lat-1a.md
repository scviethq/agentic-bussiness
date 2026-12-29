# Chạy thử bộ máy chạy luồng (lát 1a)

Một đơn bán buôn của doanh nghiệp mẫu Minh Phát chạy trọn từ lúc nhập tới hóa đơn, qua ba phân hệ bán hàng, kho và kế toán. Phần mềm nguồn là giả, chưa có AI, chưa có màn hình.

Trang này dành cho người viết code, chạy bộ máy ngay trên máy mình. BA chạy thử trên Studio thì xem [lat-1b.md](lat-1b.md).

Mọi lệnh chạy từ thư mục gốc của kho.

## Chạy một đơn

```bash
uv sync
docker compose -f dev/compose.yaml up -d --wait     # PostgreSQL và Temporal
uv run python -m engine.demo --discount 8
```

Lệnh tạo một CSDL tạm, chạy đơn trong khoảng hai giây rồi xóa CSDL. Người duyệt và kho được bấm hộ. Thử ba mức chiết khấu để thấy ba đường đi:

| Chiết khấu | Chuyện gì xảy ra |
|---|---|
| `3` | Không ai phải duyệt |
| `8` | Trưởng phòng duyệt |
| `16` | Giám đốc duyệt chiết khấu, rồi duyệt thêm lần nữa vì bán dưới giá sàn |

## Đọc kết quả

```
16:52:25  Xét chiết khấu: Quy tắc “Thẩm quyền duyệt chiết khấu” (Quy chế bán hàng, mục 4.2), dòng 3, bản phát hành số 1: cần Trưởng phòng duyệt
16:52:25  Theo cấp của quy tắc: Bình duyệt: Đồng ý, chạy thử
```

Mỗi dòng là: giờ, tên bước như BA đặt, rồi chuyện đã xảy ra. Dòng quy tắc cho biết quy tắc nào, căn cứ ở văn bản nào, khớp dòng thứ mấy của bảng, theo bản phát hành số mấy. "Vướng" là quy tắc cứng chặn hoặc đòi duyệt.

Muốn xem bên trong Temporal thì mở `http://localhost:8233`, tìm luồng tên `run-<mã hồ sơ>`.

## Hồ sơ bị kẹt

Phần mềm nguồn ngừng, thiếu hàng, hoặc không có ai giữ vai trò cần duyệt thì hồ sơ dừng lại và ghi lý do. Chỉ chủ doanh nghiệp (vai trò ở `approval_policy.owner_role_id`) xử lý được, và luôn phải ghi lý do:

| Chọn | Khi nào |
|---|---|
| Thử lại | Đã sửa xong nguyên nhân. Lệnh nào đã ghi vào nguồn thì giữ nguyên, không ghi lần hai |
| Bỏ qua | Đã tự làm bước đó ở phần mềm nguồn. Phải nhập các số mà bước sau cần, ví dụ mã đơn. Sau này hồ sơ bị hủy thì chứng từ đó cũng được lùi |
| Hủy | Không làm nữa. Các lệnh đã ghi được lùi theo thứ tự ngược, kể cả lệnh bị mất câu trả lời: hệ thống tìm ở nguồn, không tìm được thì hỏi lại chủ; hóa đơn đã phát hành thì giao cho Kế toán trưởng |

Nếu báo "Phần mềm nguồn có thể đã ghi rồi" thì phải mở phần mềm nguồn xem trước. Chưa có chứng từ thì thử lại; có rồi thì bỏ qua và nhập số của chứng từ đó.

**"Lỗi trong hệ thống nên hồ sơ đang đứng"** là lỗi trong mã, không phải lỗi nghiệp vụ. Bấm gì cũng không gỡ được: người vận hành xem nhật ký của worker và luồng ở Temporal. Cập nhật bản đã sửa thì hồ sơ tự chạy tiếp. Worker kiểm việc này năm phút một lần.

## Thêm một tool

1. Khai tool trong gói phân hệ ở `schemas/module/v1/modules/`: tham số, kết quả, mức rủi ro, và `writes` nếu tool ghi dữ liệu.
2. Viết hàm trong `modules/src/modules/<phân hệ>.py` và thêm vào bảng `TOOLS`. Tool đọc là một hàm. Tool ghi là `WriteTool(prepare, result)`: `prepare` kiểm tra rồi trả dữ liệu sẽ ghi, `result` rút kết quả từ bản ghi đã tạo. Không gọi phần mềm nguồn trực tiếp; đọc qua `read`, còn ghi thì cổng tool lo.
3. Yêu cầu sai thì `raise ToolRefused("câu tiếng Việt")`. Không ghi gì mà vẫn là câu trả lời hợp lệ, như hết hàng, thì trả `NoWrite({...})`.
4. Thêm test vào `modules/tests/`.

Tool đã khai mà chưa có hàm thì hồ sơ gọi tới sẽ kẹt với lý do "đã khai nhưng chưa làm".

## Chạy test

```bash
uv run pytest services/engine core modules adapters -q -n 6    # khoảng 20 giây
uv run pytest services/engine -q -m slow -n 5                  # giết worker giữa chừng, khoảng 20 giây
```

`test_replay.py` hỏng nghĩa là bản cập nhật sẽ làm đứng những hồ sơ đang chạy dở của khách. Đừng ghi đè file trong `histories/`; hướng dẫn nằm ở đầu file test đó.
