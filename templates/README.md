# Mẫu ngành

Mỗi mẫu là một thư mục, mỗi phiên bản là một file `<số>.json`, đánh số liên tục từ 1. Studio đưa file có số lớn nhất cho doanh nghiệp mới, và báo cho doanh nghiệp đang theo bản cũ.

**File đã ra thì không sửa.** Doanh nghiệp đang theo bản đó cần đúng nội dung ấy để biết mình đã sửa gì. Muốn đổi thì chép ra số mới. Test giữ mã băm của từng file.

| Ô | Nội dung |
|---|---|
| `name`, `description` | Tên và lời tả, hiện ở trang tạo doanh nghiệp |
| `origin` | Rút từ đâu, đã đối chiếu với khách thật chưa |
| `todo` | Việc mẫu không khai hộ được |
| `notes` | Bản này khác bản trước ở đâu, viết cho BA đọc. Bản 1 để trống |
| `locked` | Phần tử không cho doanh nghiệp sửa, dạng `rules/rule_credit_limit` hoặc `business/working_time` |
| `doc` | Bản thiết kế đầy đủ |

## Rút mẫu từ một doanh nghiệp

1. Tải file bản nháp hoặc bản phát hành trên Studio.
2. `uv run python -m control.templates <file> <khóa mẫu> "<tên mẫu>"`. Lệnh bỏ tên, mã số thuế, kết nối, bảng và cột của phần mềm nguồn, khai báo dữ liệu cá nhân, số điều khoản; ghi rõ con số vào từng kịch bản. Mẫu đã có thì lệnh viết ra số kế tiếp.
3. Đọc lại toàn bộ câu chữ: tên đơn vị, hướng dẫn cho agent, lời nhắc có thể còn chi tiết riêng của khách. Kho mã này công khai.
4. Điền các ô ở bảng trên.
5. `uv run pytest control/tests/test_templates.py`, rồi thêm mã băm vào `SHIPPED` trong file test đó.

Chỉ nên rút phần mà ít nhất hai doanh nghiệp cùng có. Phần khác mẫu mà nhiều hơn phần giống thì mẫu đang quá riêng.
