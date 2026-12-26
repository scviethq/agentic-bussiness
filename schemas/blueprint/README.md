# Schema bản thiết kế doanh nghiệp (blueprint)

Bản thiết kế là **một tài liệu JSON** mô tả toàn bộ cấu trúc của một business. Studio ghi nó, agent đọc và đề xuất sửa nó, bản chạy nhận bản đã phát hành của nó.

Nền tảng luôn hướng schema: phần nào của bản thiết kế cũng có schema ở đây trước, rồi mới có màn hình Studio và code đọc nó (xem "Tinh thần dự án" trong [thiet-ke-chi-tiet.md](../../thiet-ke-chi-tiet.md)).

| File | Nội dung |
|---|---|
| [v1/blueprint.schema.json](v1/blueprint.schema.json) | Schema hiện hành (1.3), theo JSON Schema 2020-12 |
| [v1/versions/](v1/versions/) | Các phiên bản cũ, giữ nguyên để đọc và nâng bản nháp cũ |
| [v1/examples/minh-phat.json](v1/examples/minh-phat.json) | Ví dụ đầy đủ: nhóm hai công ty, có màn hình cho kế toán, sale, kế hoạch sản xuất |
| [v1/examples/cua-hang-nho.json](v1/examples/cua-hang-nho.json) | Ví dụ nhỏ: hai cửa hàng, 15 người, KiotViet và bảng tính. Có đề nghị chi do chủ duyệt và báo cáo sáng do agent viết |
| [v1/examples/invalid-cases.json](v1/examples/invalid-cases.json) | Các ca sai, mỗi ca phải bị chặn đúng mã |
| [v1/examples/valid-cases.json](v1/examples/valid-cases.json) | Những khai báo hay gặp mà ví dụ chính không có, phải cho qua: hai sổ kế toán, chi nhánh có quy tắc riêng, từ chối thẳng, chạy song song |
| [v1/examples/notice-cases.json](v1/examples/notice-cases.json) | Các ca phải cảnh báo nhưng không chặn |
| [../module/v1/](../module/v1/module.schema.json) | Schema của gói phân hệ và sáu bản khai: kế toán, CRM, bán hàng, kho, sản xuất, nhân sự |
| [../adapter/v1/](../adapter/v1/adapter.schema.json) | Schema khai năng lực của adapter và năm khai báo: Odoo, NetSuite, KiotViet, MISA, bảng tính |
| [../eval/v1/](../eval/v1/eval.schema.json) | Schema của bộ câu hỏi đánh giá agent, kèm sáu câu mẫu |
| [../check.py](../check.py) | Kiểm tất cả các file trên và chạy các kịch bản mẫu |

Kiểm tất cả, chạy ở gốc kho:

```bash
uv run --no-project --with 'jsonschema>=4.21' python schemas/check.py

# kiểm một bản thiết kế viết tay
uv run --no-project --with 'jsonschema>=4.21' python schemas/check.py khach-a.json
```

Schema chỉ kiểm **hình dạng** của tài liệu. Nội dung do các mã K01 đến K28 kiểm, danh sách ở [thiet-ke-chi-tiet.md](../../thiet-ke-chi-tiet.md) mục 5.4. `check.py` làm những mã chỉ cần đọc bản thiết kế là biết:

- **Chặn:** K01 đến K05, K13, K15 đến K20, K23 đến K26, K28.
- **Cảnh báo:** K08, K10, K12, K19b, K20 (tool mà agent không dùng), K21, K27.
- **Chưa làm,** vì cần người dùng hoặc bản chạy thật: K06, K07, K09, K11, K14, K22.

Bộ kiểm tra của sản phẩm nằm ở lát 1. `check.py` là bản mẫu và là bộ ca để đối chiếu.

## Quy ước

1. **Mỗi phần tử nằm trong một map có khóa là định danh,** không nằm trong mảng. Nhờ vậy đề xuất của agent và thay đổi của người dùng không đè nhầm lên nhau khi thứ tự thay đổi.
2. **Định danh có tiền tố cho biết loại phần tử:** `ou_` (đơn vị tổ chức), `sys_` (component system), `mi_` (bản phân hệ), `role_` (vai trò), `obj_` (bảng dữ liệu), `xr_` (vai trò trong phần mềm nguồn), `duty_` (công việc), `rule_`, `chk_` (ràng buộc giữa tham số), `wf_` (luồng), `agent_`, `view_` (màn hình), `test_` (kịch bản mẫu), `q_` (câu hỏi đánh giá). Sau tiền tố là chữ thường, số và `_`. Nhìn vào định danh là agent biết nó trỏ tới loại gì.
3. **Trường tham chiếu kết thúc bằng `_id` hoặc `_ids`.** Tên tool là ngoại lệ, dạng `loai_phan_he.hanh_dong`, ví dụ `inventory.reserve`.
4. **Định danh và mã là hai thứ khác nhau.** Định danh dùng để tham chiếu và không bao giờ đổi. Mã (`BAN-02`) dùng để hiển thị và mô tả: không trùng, và không dùng lại sau khi xoá.
5. **Khóa danh mục viết bằng tiếng Anh, chữ thường, nối bằng `_`.** Tên hiển thị viết bằng tiếng Việt và nằm trong danh mục, không nằm trong bản thiết kế. Schema không liệt kê sẵn danh mục, để thêm ngành hay phân hệ mới không phải sửa schema.
6. **Phần tử nào cũng có trường `description` tùy chọn.** Đây là chỗ ghi bằng lời phần tử để làm gì, để agent hiểu đúng ý người thiết kế.
7. **Chỉ lưu quyết định, không lưu gợi ý.** Gợi ý như phân hệ đề xuất theo mảng kinh doanh được tính lại từ danh mục mỗi khi cần.
8. **Không lưu địa chỉ, tài khoản hay mật khẩu.** Những thứ đó thuộc về môi trường (xem `thiet-ke-chi-tiet.md` mục 3).
9. **Không lưu tên miền con và email quản trị.** Hai thứ này nằm ở `registry.business` của trung tâm quản lý (từ schema 1.1).
10. **Không lưu dữ liệu của người thật.** Ví dụ và mô tả chỉ dùng dữ liệu giả.
11. **Trường nào phải chuyển đổi trước khi gửi cho AI thì khai trong `data_objects`.** Không khai thì giữ nguyên. Trường `ai: token` phải ghi là thông tin gì (`part`) của ai (`person`), và người đó khai trong `people` của bảng.
12. **Trường `layout` chỉ phục vụ canvas.** Bộ máy chạy bỏ qua trường này. Vị trí một bước luồng ghi bằng khóa `wf_ten.ten_buoc`.
13. **`$` là đường dẫn, không phải biểu thức.** Các gốc được dùng: `$params`; trong quy tắc `$input`, `$facts`; trong luồng `$start`, `$<tên bước>`, `$item`; trên màn hình `$filters`, `$row`, `$left`, `$right`, `$event`.
14. **Dữ liệu nằm ở phần mềm khác với phân hệ thì ghi `system_id` ngay tại loại dữ liệu đó** (`module_instances.*.data.*`). Trường riêng của công ty ghi ở `fields`. Không ghi thì dùng mặc định của adapter.
15. **`views` và `methods` chỉ nói về giao diện.** Chúng không thêm quyền và không chứa logic nghiệp vụ. Quyền nằm ở `roles.*.system_access`, logic nằm ở quy tắc, luồng và tool.
16. **Thời hạn có hai loại.** `4h`, `2d` tính theo đồng hồ; `4wh`, `2wd` tính theo giờ làm việc ở `business.working_time`. Chu kỳ đồng bộ và tuổi số liệu chỉ dùng loại đầu.
17. **Giá trị đơn, tổng tiền do tool tính,** không lấy số người dùng gõ hay số agent đọc.
18. **Tăng phiên bản schema thì** chép bản hiện hành vào `versions/`, viết hàm nâng từ bản liền trước, và thêm ca kiểm. Bản phát hành cũ không bao giờ nâng.

## Danh mục bản đầu (sẽ chuyển thành dữ liệu của `catalog`)

**Loại phân hệ (`module_type`)**

| Khóa | Tiền tố mã | Tên |
|---|---|---|
| `crm` | CRM | Khách hàng & CRM |
| `sales` | BAN | Bán hàng |
| `purchasing` | MUA | Mua hàng |
| `inventory` | KHO | Kho |
| `manufacturing` | SX | Sản xuất |
| `warranty` | BHS | Bảo hành & sửa chữa (cần `sales`) |
| `projects` | DA | Dự án & dịch vụ |
| `accounting` | KT | Kế toán |
| `hr` | NS | Nhân sự |
| `assets` | TS | Tài sản |

**Loại hình kinh doanh (`business_type`)**

| Nhóm | Khóa |
|---|---|
| Sản xuất | `mfg_mass` (hàng loạt), `mfg_make_to_order` (theo đơn hàng), `mfg_assembly` (lắp ráp, gia công) |
| Thương mại | `wholesale` (bán buôn), `retail` (bán lẻ), `ecommerce` (thương mại điện tử), `import_export` (xuất nhập khẩu) |
| Dịch vụ | `services_project` (theo dự án), `services_recurring` (định kỳ), `warranty_repair` (bảo hành, sửa chữa), `logistics` (vận tải) |

## Lộ trình xây schema

Mỗi bước mở rộng schema, cập nhật ví dụ, và sửa mockup Studio nếu cần.

| Bước | Thêm vào schema | Trạng thái |
|---|---|---|
| 1 | Khung chung, `business`, `org_units`, `systems`, `module_instances`, `roles`, `layout` | Xong (v1.1) |
| 1b | `data_objects`: bảng, trường phải chuyển đổi trước khi gửi cho AI | Xong (v1.2) |
| 2 | Phục vụ đơn vị nào (`org_unit_ids`), dữ liệu đọc trực tiếp hay đồng bộ, nơi giữ bản gốc, lấy từ hệ thống khác bằng `system_id`, trường riêng bằng `fields` (`module_instances.*.data`) | Xong (v1.3) |
| 3 | Kết nối: phần mềm thật, cách nối, vai trò trong phần mềm nguồn (không chứa bí mật) | Xong (v1.3) |
| 4 | Quyền theo hệ thống và phân hệ, công việc của vai trò | Xong (v1.3) |
| 5 | Tham số, quy tắc động, quy tắc cứng | Xong (v1.3) |
| 6 | Luồng nghiệp vụ, mười loại khối | Xong (v1.3) |
| 7 | Agent trong luồng, agent chạy nền, ngân sách và thời hạn lưu | Xong (v1.3) |
| 8 | Màn hình, thao tác, menu và trang chủ theo vai trò | Xong (v1.3) |
| 9 | Kịch bản mẫu cho quy tắc và luồng (`tests`) | Xong (v1.3) |
| 9b | Gói phân hệ (`schemas/module/`), bộ câu hỏi đánh giá agent (`schemas/eval/`) | Xong bản đầu |
| 10 | Mẫu ngành: phần khóa (`locked`), phần đã bỏ. Nằm ở CSDL quản lý và ở mẫu, không nằm trong bản thiết kế đầy đủ | Lát 1 chốt cách ghi, lát 5 dùng thật |
| 11 | Liên kết dữ liệu trực tiếp giữa hai bản phân hệ, nếu `data` và sự kiện chưa đủ | Chờ có nhu cầu thật |

"Xong" nghĩa là đã có schema và ví dụ. Lát 1 vẫn có thể phải sửa khi bộ thông dịch chạy thật; lúc đó tăng lên 1.4 theo quy ước 18. Bản 1.3 chưa có ai dùng thật nên các sửa đổi sau hai lần đánh giá (26/12/2026) được ghi thẳng vào bản này.
