# Đánh giá độc lập lần 2, trước khi viết code

Ngày 26/12/2026. Tôi không tham gia thiết kế. Điểm và danh sách phát hiện được ghi xong trước khi mở báo cáo lần 1. Sau khi mở, tôi không đổi điểm nào, chỉ thử thêm hai cách lách mã K17.

Viết tắt: **CT** là `thiet-ke-chi-tiet.md`, **KN** là thiết kế kết nối, **CĐ** là thiết kế bộ chuyển đổi dữ liệu cá nhân, **VM** là thiết kế views và methods, **LB** là spec quản lý business (lát 0), **KH** là kế hoạch lát 0, **Schema** là `schemas/blueprint/v1/blueprint.schema.json`, **MP** là `examples/minh-phat.json`. Số sau dấu hai chấm là số dòng. Mockup không nằm trong kho mã; tôi đọc bản ở `/private/tmp/claude-501/s/161109526718/scratchpad/mockups/` (ví dụ `Rules.dc.html`).

## 1. Kết luận

**Lát 0a bắt đầu được, sau khi sửa kế hoạch ở phát hiện 3 và 4.** Các chỗ sửa đều nhỏ, và không chỗ nào đổi hướng thiết kế. **Lát 1 chưa nên bắt đầu** khi chưa xong phát hiện 1 và 2: ví dụ mẫu đang cho nhân viên kinh doanh lên đơn mà không qua duyệt chiết khấu, và cách khai hiện tại cấm hai công ty mỗi bên giữ công nợ của mình. So với lần 1, thiết kế tốt lên rõ: schema đủ phần, ví dụ chạy được, lát 0 đã sửa đúng năm lỗi cũ. Mọi thứ vẫn nằm trên giấy; chưa có phần mềm nào của khách được thử thật.

## 2. Bảng điểm

1 là thiếu hoặc sai, 3 là dùng được nhưng hở rõ, 5 là đã chứng minh. Chưa có code, nên tiêu chí nào cần số đo thì không thể được 5.

### A. Triển khai rộng rãi cho doanh nghiệp Việt Nam. Trung bình 2,6

| Tiêu chí | Điểm | Bằng chứng | Cần gì để được 5 |
|---|---|---|---|
| Nối phần mềm đang dùng | 3 | Năm bản khai năng lực, ghi rõ mức chắc chắn (KN:60-76). Chưa dòng nào thử thật (KN:64). Lịch thăm Odoo thiếu ô khách (phát hiện 12) | Hai adapter thật đạt mức `tested`, một khách dùng hằng ngày |
| Công sức BA | 2 | Ví dụ Minh Phát dài 1.337 dòng, khoảng 1.000 giá trị. BA viết tay tới lát 3 (CT:738). Chưa có số giờ | Số giờ đo ở hai khách thật |
| Mẫu và dùng lại | 3 | Cách ghi kế thừa đã rõ (CT:250). Gói phân hệ, nơi chứa mẫu, chưa có schema (phát hiện 10) | Khách thứ hai tạo từ mẫu, chỉ khai phần khác |
| Hợp dải quy mô | 3 | Công ty nhỏ hết kẹt ở khâu duyệt (CT:420). Nhóm nhiều công ty kẹt ở K23 (phát hiện 2) | Đi trọn cả hai khách ở mục 5 |
| Chi phí mỗi bản chạy | 2 | Riêng gói khung đã đặt giới hạn 896 MB (KH:28), chưa có Temporal. "Gói nhỏ" còn tùy số đo (CT:191) | Số đo RAM, giá vốn mỗi khách mỗi tháng |
| Nâng cấp nhiều bản | 3 | Nguyên tắc đúng (CT:189, 264-270). Việc nâng cấp, khôi phục chưa thuộc lát nào (phát hiện 13) | Nâng nhiều bản tự động, tự dừng khi lỗi |
| Luật và thực tế trong nước | 3 | Phần dữ liệu cá nhân kỹ (CĐ:200-228), có danh sách cho Luật AI (CT:684-691). Chưa nói vai trò pháp lý của chính nền tảng (mục 9). Không có lịch làm việc, ngày nghỉ | Ý kiến luật sư, lịch làm việc khai được |
| Thời gian tới giá trị đầu tiên | 2 | Khách chỉ thấy giá trị sau lát 2, mà lát 2 gộp hơn mười việc (CT:737) | Khách thấy một màn hình hữu ích trong tuần đầu |

### B. Cấu trúc dữ liệu, khai báo doanh nghiệp và quy tắc. Trung bình 3,4

| Tiêu chí | Điểm | Bằng chứng | Cần gì để được 5 |
|---|---|---|---|
| Chất lượng phần schema đã có | 4 | Khóa lạ bị chặn, định danh có tiền tố, 30 ca sai bị chặn đúng. Còn chỗ lỏng: `layout` không lưu được vị trí bước (Schema:108), mô tả cũ ở Schema:28 | Bộ thông dịch thật chạy được mà không phải sửa schema |
| Đủ so với tài liệu hứa | 3 | 15 phần đều có. Thiếu tuổi tối đa của số liệu (KN:163), mẫu thông báo, khuôn dữ liệu của bước người làm | Mọi câu "phải khai" trong tài liệu đều có chỗ khai |
| Nhất quán tên gọi | 3 | Tài liệu, schema và ví dụ đã chung một bộ tên. Mockup Quy tắc, Luồng và Sale còn lệch (phát hiện 14) | JSON trong mockup chạy qua được bộ kiểm |
| Tham chiếu và toàn vẹn | 3 | Danh sách K01 đến K25 tốt (CT:274-301). Script mới bắt 7 trong 33 lỗi tôi cố ý tạo | Bộ kiểm tra lát 1 bắt đủ 33 |
| Phiên bản bản phát hành | 4 | Khóa cứng, ký theo lần gửi, lùi bằng `seq` mới (KH:195-196, 223) | Chạy thật, có lùi bản ở khách thật |
| Phiên bản schema và bản nháp cũ | 4 | Có `versions/`, hàm nâng từng bước (KH:102). Tôi thử ba bản nháp 1.2, đổi số phiên bản là hợp lệ ở 1.3 | Có code và một lần nâng thật có đổi cấu trúc |
| Diễn đạt quy tắc thật | 3 | Bốn trong sáu quy tắc mới viết được, một trong đó phải lách. Hai quy tắc không viết được (mục 6) | Mười quy tắc thật của khách, không cần thêm code |
| Tách quy tắc/tham số/quyền/workflow | 3 | Ranh giới rõ (CT:133-141, 303-311). Quy tắc động chỉ có hiệu lực khi có luồng hỏi nó (phát hiện 1) | Có mã kiểm chặn đường ghi bỏ qua quy tắc |

### C. Tiêu chí cho hệ thống agentic. Trung bình 3,4

| Tiêu chí | Điểm | Bằng chứng | Cần gì để được 5 |
|---|---|---|---|
| Chạy bền | 4 | Khóa chống trùng, hoàn tác, sự kiện đến sớm (CT:476-480, 520) | Thử tắt máy giữa chừng với nguồn thật |
| Thiết kế tool | 3 | Bốn mức rủi ro (CT:498-507), kết quả có nguồn gốc. Tool không khai tham số vào, chưa có schema (phát hiện 10) | Schema cho gói phân hệ, tool thật dùng được |
| Con người giám sát | 3 | Có bước kiểm lại và K17. Chưa rõ duyệt phát sinh từ quy tắc cứng chờ ở đâu (phát hiện 9) | Không còn đường ghi nào bỏ qua người phải duyệt |
| Danh tính và quyền | 4 | Server xác định danh tính (CT:73), trình duyệt không gửi tên tool (VM:108), có ủy quyền (CT:419) | Thử xâm nhập, có số đo với tài khoản nguồn thật |
| Chống cài lệnh và rò dữ liệu | 3 | Thiết kế tốt (CĐ:172-180, 216-228). Khai báo trong ví dụ không nối tới bảng thật (phát hiện 5) | Bộ thử tấn công đạt trên hệ thống thật |
| Bộ nhớ và ngữ cảnh | 3 | Có cách tóm tắt, thời hạn lưu (CT:566). Chưa nói khi nào tóm tắt, ai kiểm | Đo chất lượng với hội thoại dài |
| Đánh giá | 3 | Có số câu, số lần, ngưỡng (CT:554-560). Chưa có dạng file cho bộ câu, chưa đo | Chạy đều, dùng để chặn phát hành |
| Theo dõi truy vết | 4 | Một `trace_id` xuyên suốt, có bảng và mức xem (VM:130-156) | Màn hình chạy thật |
| Chi phí và độ trễ | 3 | Có trần mỗi lượt, ngân sách tháng, mục tiêu (CT:564). Tài liệu tự ghi là chưa đo | Số đo thật |
| Đổi model | 3 | Một cổng AI, đổi model phải qua bộ thử (CT:552). Chưa có chỗ khai agent dùng model nào | Đã so hai model |
| Giải thích và kiểm toán | 4 | Hồ sơ ghi cả bản phát hành lẫn bản cấu hình (CT:333) | Người dùng thật tự tra được |
| Dùng agent đúng chỗ | 4 | Agent hiểu ý, luồng giữ trình tự, quy tắc quyết định (CT:71). AI không tự xếp lịch (VM:173) | Kết quả dùng thật |

## 3. So với lần trước

| Nhóm | Tiêu chí | Cũ | Mới | Lý do |
|---|---|---|---|---|
| A | Nối phần mềm đang dùng | 2 | 3 | Có bản khai năng lực và phép thử, chưa thử thật |
| A | Công sức BA | 2 | 2 | Có kế hoạch bấm giờ, chưa có số |
| A | Mẫu và dùng lại | 2 | 3 | Đã chốt bản nháp giữ phần khác so với mẫu |
| A | Hợp dải quy mô | 3 | 3 | Hết kẹt công ty nhỏ, lộ ra chỗ kẹt của nhóm nhiều công ty |
| A | Chi phí mỗi bản chạy | 2 | 2 | Có "gói nhỏ" trên giấy, chưa đo |
| A | Nâng cấp nhiều bản | 3 | 3 | Thêm kiểm tương thích, nhưng việc nâng cấp chưa có lát |
| A | Luật và thực tế trong nước | 3 | 3 | Thêm Luật AI, vẫn chờ luật sư |
| A | Thời gian tới giá trị đầu tiên | 2 | 2 | Thứ tự lát gần như cũ |
| | **Trung bình A** | **2,4** | **2,6** | |
| B | Chất lượng phần schema đã có | 4 | 4 | Rộng hơn nhiều mà vẫn chặt |
| B | Đủ so với tài liệu hứa | 2 | 3 | Bốn phần từng bị từ chối nay đã có |
| B | Nhất quán tên gọi | 2 | 3 | Một bộ tên; mockup còn lệch |
| B | Tham chiếu và toàn vẹn | 3 | 3 | Thêm mã kiểm; script bắt được ít |
| B | Phiên bản bản phát hành | 4 | 4 | Giữ nguyên |
| B | Phiên bản schema và bản nháp cũ | 1 | 4 | Có đường nâng, tôi đã thử cho 1.2 sang 1.3 |
| B | Diễn đạt quy tắc thật | 3 | 3 | Cộng dồn, hạn mức nợ, ngày hiệu lực đã được. Lộ ra "từ chối" và "từng dòng" |
| B | Tách quy tắc/tham số/quyền/workflow | 4 | 3 | Phần màn hình mới thêm mở ra đường ghi không hỏi quy tắc động |
| | **Trung bình B** | **2,9** | **3,4** | |
| C | Chạy bền | 4 | 4 | Giữ nguyên |
| C | Thiết kế tool | 4 | 3 | **Tôi cho rằng điểm cũ hơi cao:** tool chưa từng có schema và tham số vào |
| C | Con người giám sát | 3 | 3 | Đóng một đường lách, lộ ra đường khác |
| C | Danh tính và quyền | 4 | 4 | Thêm ủy quyền, danh tính cho agent chạy nền |
| C | Chống cài lệnh và rò dữ liệu | 4 | 3 | **Điểm cũ hơi cao:** chính lần 1 đã thấy tên trường không khớp (phát hiện 5 cũ). Ví dụ hiện vẫn lệch |
| C | Bộ nhớ và ngữ cảnh | 2 | 3 | Có chính sách ngắn |
| C | Đánh giá | 2 | 3 | Có số câu và ngưỡng |
| C | Theo dõi truy vết | 2 | 4 | Có mã xuyên suốt, bảng và màn hình |
| C | Chi phí và độ trễ | 2 | 3 | Có ngân sách và mục tiêu, chưa đo |
| C | Đổi model | 3 | 3 | Không đổi |
| C | Giải thích và kiểm toán | 4 | 4 | Không đổi |
| C | Dùng agent đúng chỗ | 4 | 4 | Không đổi |
| | **Trung bình C** | **3,2** | **3,4** | |

### 15 phát hiện cũ

"Đã đóng" ở đây nghĩa là tài liệu, schema hoặc kế hoạch đã nói đủ rõ để làm. Chưa có gì được chứng minh bằng code.

| # cũ | Nội dung | Tình trạng | Tôi kiểm thế nào |
|---|---|---|---|
| 1 | Nâng schema | Đã đóng | Thử ba bản nháp 1.2 ở schema 1.3, đều hợp lệ |
| 2 | Năm lỗi kế hoạch lát 0 | Đã đóng | Đọc từng chỗ: KH:100, 292-296, 413-414, 193. Kế hoạch có lỗi khác, xem phát hiện 3, 4 |
| 3 | Ba cách viết | Đóng một phần | Câu "mọi mockup đã đổi theo" chưa đúng: ba quy tắc cứng trong mockup bị bộ kiểm từ chối |
| 4 | AI ghi không ai xác nhận | Đóng một phần | Đường thẳng bị chặn. Hai cách lách khác lọt qua script (phát hiện 11) |
| 5 | Tên trường không khớp | Đóng một phần | Có chuỗi nối trên giấy. Ví dụ mẫu không nối được (phát hiện 5) |
| 6 | Quy tắc cứng, phép tính | Đóng một phần | `facts`, `calc` chạy được. Thiếu tuổi số liệu và chỗ chờ duyệt (phát hiện 6, 9) |
| 7 | Người duyệt vắng, công ty nhỏ | Đã đóng | CT:417-421, CT:338, Schema:143-153 |
| 8 | Phần mềm Việt Nam | Đóng một phần | Có bản khai. Chưa thử tài khoản nào |
| 9 | Kế thừa mẫu | Đã đóng phần cách ghi | CT:250, KH:294. Thử thật ở lát 5 |
| 10 | Nhiều pháp nhân | Đóng một phần | Có mã số thuế, bảng nối. K23 vẫn chặn (phát hiện 2) |
| 11 | Việc theo lịch | Đã đóng | Schema:539-603, CT:537 |
| 12 | Kho bí mật, đăng nhập | Đã đóng | KN:234-239, CT:737 |
| 13 | Chi phí bản chạy | Đóng một phần | Có hướng giảm, chưa có số |
| 14 | Đánh giá, truy vết, chi phí AI | Đóng một phần | Truy vết đủ. Ngưỡng và độ trễ chưa đo |
| 15 | Luật AI, quyền xóa | Đóng một phần | Có che `ai_call` (CT:653). Chưa có ý kiến luật sư |

Tổng: 6 đã đóng, 9 đóng một phần, không có mục nào bỏ ngỏ hoàn toàn.

## 4. Phát hiện

### Chặn

**1. [Chặn, trước lát 1] Nút "Gửi đơn" đi vòng qua duyệt chiết khấu và hạn mức nợ.**
- **Bằng chứng:** Nút gọi thẳng `sales.create_order` (MP:949-954). Quy tắc chiết khấu chỉ được hỏi trong luồng bán buôn (MP:634). Không quy tắc cứng nào gắn vào `sales.create_order`; quy tắc nợ gắn vào `inventory.reserve` (MP:486), mà nút này không giữ hàng. Tool ở mức `confirm`, nên đi qua chat cũng vậy. VM:112 chỉ bảo đảm quy tắc **cứng** vẫn chạy khi lên đơn nhanh; chiết khấu là quy tắc động nên không ai hỏi.
- **Khi nào đau:** Nhân viên kinh doanh nhập chiết khấu 40% rồi bấm Gửi đơn. Đơn vào Odoo, không ai duyệt. Mockup thì hứa "Gửi duyệt" khi trên 5% (WsSales:108-109). Đây là màn hình đầu tiên của khách đầu tiên.
- **Sửa nhỏ nhất:** Cho nút bắt đầu một luồng thay vì gọi tool. Tôi đã thử: schema viết được và bộ kiểm cho qua. Thêm một mã kiểm: tool ghi đã có quy tắc động trong một luồng thì không gắn thẳng vào nút, không cho chat gọi, trừ khi BA ghi lý do.
- **Cỡ:** nhỏ.

**2. [Chặn, trước lát 1] Hai công ty không thể mỗi bên giữ công nợ của mình.**
- **Bằng chứng:** K23 đòi mỗi loại dữ liệu có đúng một nơi giữ (CT:299, Schema:446). Tôi khai KT-01 cho Công ty Thương mại ở NetSuite, KT-02 cho Công ty Sản xuất ở Odoo: bị chặn, "receivable có 2 nơi giữ bản gốc". Bán buôn ở Odoo và bán lẻ ở KiotViet cùng có đơn hàng cũng bị chặn. Ví dụ né bằng cách gọi đơn bán lẻ là `invoice` (MP:127-136).
- **Khi nào đau:** Nhóm công ty có hai sổ kế toán là chuyện bình thường. BA hoặc bỏ đánh dấu bản gốc, hoặc khai sai tên dữ liệu.
- **Sửa nhỏ nhất:** Đổi K23 thành "mỗi loại dữ liệu, mỗi đơn vị có đúng một nơi giữ", tính theo `org_unit_ids` đã có. Riêng danh mục dùng chung như khách hàng, sản phẩm thì giữ luật cũ.
- **Cỡ:** nhỏ ở schema và mã kiểm, vừa ở cổng tool.

**3. [Chặn, lát 0 Task 8] Tắt worker giữa chừng thì phải đợi 10 phút, còn bài kiểm chỉ đợi 5 phút.**
- **Bằng chứng:** `create_instance` có hạn 10 phút và không có nhịp báo sống (KH:457). Bài kiểm tắt worker khi lệnh này đang chạy rồi đợi 300 giây (KH:523-527). Temporal chỉ biết worker chết khi hết hạn đó, trừ khi có heartbeat ([tài liệu Temporal](https://docs.temporal.io/encyclopedia/detecting-activity-failures)).
- **Khi nào đau:** Bài kiểm hỏng dù code đúng. Kế hoạch lại cấm nới tiêu chí (KH:531), nên kỹ sư đi tìm lỗi không có thật.
- **Sửa nhỏ nhất:** Thêm `heartbeat_timeout` 30 giây, và gửi nhịp trong lúc chờ `docker compose`.
- **Cỡ:** nhỏ.

### Cần sửa

**4. [Cần sửa, lát 0] Bảy lỗi nhỏ khác trong kế hoạch lát 0.**
- Bài kiểm sức khỏe so bằng tuyệt đối bốn trường (KH:160). Task 2 thêm `blueprint_versions` (KH:198) nên bài đó hỏng, mà Task 2 không nhắc sửa (KH:186).
- `destroy` luôn xóa thư mục chứa mật khẩu, kể cả khi giữ dữ liệu (KH:361-362). LB:82 đòi giữ volume 30 ngày. Dựng lại sẽ sinh mật khẩu mới, không khớp mật khẩu trong volume cũ.
- Dọn theo tên `biz-e2e-*` (KH:530), trong khi tên thật là `biz-biz-e2e-a-live` (KH:24, 515). Bản chạy thử nằm lại và giữ port.
- Test có `async def` (KH:423) nhưng danh sách công nghệ không có `pytest-asyncio` (KH:11). Tôi thử một workspace nhỏ: thiếu gói này thì test hỏng; và `uv run pytest` ở gốc không thấy thư viện con, trừ khi thêm `--all-packages` hoặc khai phụ thuộc ở gốc.
- Bản chạy đã có port thì luôn nhận lại port đó (KH:349). Port bị chương trình khác chiếm thì bấm Thử lại bao nhiêu lần cũng hỏng.
- Tên bắt đầu bằng số, như "3 Miền", cho ra slug `3-mien` (KH:474), nhưng slug phải bắt đầu bằng chữ (KH:25).
- `.env` chỉ ghi khi chưa có (KH:361), nên khóa công khai mới không tới được bản chạy đã tạo.
- **Khi nào đau:** Mỗi lỗi làm mất vài lần dò. Lỗi mật khẩu có thể làm khách không mở lại được dữ liệu.
- **Sửa nhỏ nhất:** Sửa bảy chỗ trên trong kế hoạch. Khi giữ dữ liệu thì giữ luôn `.env`.
- **Cỡ:** nhỏ.

**5. [Cần sửa, trước lát 2] Khai báo dữ liệu cá nhân trong ví dụ không nối tới bảng nào có thật.**
- **Bằng chứng:** Ví dụ khai bảng `sales_order`, trường `customer_name` cho KiotViet (MP:354-356). Bản khai KiotViet ghi `orders`, `customerName` (kiotviet.json:49). Đại lý ở NetSuite khai bảng `customer`, nhưng bản khai NetSuite chưa nối trường nào cho khách (netsuite.json:15). Khách ở Odoo, nơi giữ bản gốc, không khai gì, dù KN:114 đòi khai cả hai bên và agent đọc đơn gọi `crm.find_customer` (MP:571). Tôi đếm: 31 trong 42 trường có nguồn gốc của tool không nối được tới bản khai adapter. Trong đó 8 trường thuộc phần mềm sản xuất tự viết, chưa có bản khai.
- **Khi nào đau:** Nếu K13 chạy đúng thì ví dụ không phát hành được. Nếu không, cổng tool coi trường là "chưa khai" và gửi tên thật cho AI. BA sẽ chép theo ví dụ này.
- **Sửa nhỏ nhất:** Sửa tên theo bản khai adapter, khai thêm bảng khách ở Odoo, và cho `check.py` so `data_objects` với bản khai.
- **Cỡ:** nhỏ.

**6. [Cần sửa, trước lát 1] Quy tắc chặn nợ dùng số cũ tới một giờ, trái với quy định của chính thiết kế.**
- **Bằng chứng:** KN:163 nói chặn nợ phải hỏi trực tiếp, không được thì quy tắc phải ghi tuổi tối đa của số liệu. Ví dụ lấy công nợ đồng bộ mỗi giờ (MP:74). Schema không có chỗ ghi tuổi (Schema:754-768); tôi thêm `max_age` thì bị từ chối.
- **Khi nào đau:** Đại lý đặt hai đơn cách nhau 10 phút. Cả hai cùng qua, dư nợ vượt hạn mức.
- **Sửa nhỏ nhất:** Thêm `max_age` vào `facts`, bắt buộc khi nguồn là `synced`.
- **Cỡ:** nhỏ.

**7. [Cần sửa, trước lát 1] Bước giao cho người không khai được người đó phải nhập gì, và ví dụ có thể tạo hai đơn.**
- **Bằng chứng:** `human_task` không có khuôn dữ liệu (Schema:1103-1131), nên K03 không thể kiểm `$review.items`. Bước kiểm đơn mở màn hình Lên đơn nhanh (MP:622-632), mà nút của màn hình đó tạo đơn ngay. Sau đó luồng lại tạo đơn ở bước `order` (MP:655).
- **Khi nào đau:** Sale admin kiểm đơn, bấm Gửi đơn: một đơn vào Odoo. Luồng đi tiếp: đơn thứ hai. Hai lệnh có hai khóa khác nhau nên khóa chống trùng không cứu được.
- **Sửa nhỏ nhất:** Thêm `output` cho `human_task`, giống bước `agent`. Khi mở từ một việc, nút gửi chỉ trả dữ liệu về luồng.
- **Cỡ:** vừa.

**8. [Cần sửa, trước lát 1] Vài điều rất thường gặp chưa khai được.**
- **Từ chối thẳng:** mọi kết quả khác `auto` đều phải có cấp duyệt (Schema:852-858). Chính bảng bảo hành trên trang tổng quan có dòng "Báo giá sửa chữa, không cần duyệt" (thiet-ke-tong-quan.html:215) và bị schema từ chối.
- **Báo cho một vai trò hoặc cho khách:** `notify` chỉ gửi được cho người đã tham gia hồ sơ (Schema:1001-1004, 1210). Nội dung `order_ready` (MP:704) không được khai ở đâu.
- **Quy tắc trên từng dòng hàng,** như giá sàn: không viết được, phải viết tool mới.
- **Lịch:** không có ngày cuối tháng (Schema:580 tối đa 28), không có giờ làm việc. Hạn "4h" giao lúc 16:30 thứ Bảy sẽ hết trong đêm.
- **Sửa nhỏ nhất:** Chỉ bắt buộc cấp duyệt khi `action` là `approve`; cho `notify` nhận `role_id` và thêm phần `messages`; thêm `month_day: last` và một lịch làm việc chung. Giá sàn thì viết một tool đọc dùng chung.
- **Cỡ:** vừa.

**9. [Cần sửa, trước lát 1] Duyệt phát sinh từ quy tắc cứng không có chỗ để chờ.**
- **Bằng chứng:** Quy tắc cứng có `require_approval` và cho qua một lần (Schema:921-941). API của nút chỉ trả `result` hoặc `needs_confirm` (VM:120). Bước `tool` trong luồng không có nhánh "đang chờ duyệt" (Schema:1027-1040).
- **Khi nào đau:** Bước giữ hàng bị quy tắc nợ chặn, giám đốc muốn cho qua. Không tài liệu nào nói hồ sơ đứng ở đâu, ai thấy nó, duyệt xong thì chạy lại từ đâu.
- **Sửa nhỏ nhất:** Viết nửa trang: cổng tool trả `needs_approval` kèm mã hồ sơ duyệt; luồng dừng ngay tại bước đó; duyệt xong thì gọi lại với cùng khóa.
- **Cỡ:** vừa.

**10. [Cần sửa, đầu lát 1] Gói phân hệ và tool chưa có schema.**
- **Bằng chứng:** CT:488 hứa tool có tham số, kết quả, mức rủi ro. Danh mục mẫu chỉ có kết quả, không có tham số vào (tool-catalog.json:97, 144, 187). Biểu mẫu lại sinh ô nhập từ tham số của tool (Schema:1657). Nguyên tắc N9 nói schema có trước (CT:77).
- **Khi nào đau:** Bước giữ hàng gửi tham số tên `abc`, không ai phát hiện. Mỗi người viết gói phân hệ theo một kiểu.
- **Sửa nhỏ nhất:** Thêm `schemas/module/v1/module.schema.json` cho tool, sự kiện, mẫu màn hình; chuyển danh mục mẫu sang dạng đó.
- **Cỡ:** vừa.

**11. [Cần sửa, trước phép thử T] Bộ kiểm hiện tại để lọt phần lớn lỗi mà BA viết tay sẽ gặp.**
- **Bằng chứng:** Tôi tạo 33 lỗi, script bắt 7, lọt 26. Lọt cả: tool hoàn tác không có, sự kiện không có, `$params` không có trong luồng, trùng mã phân hệ, hai gốc cây tổ chức. Lọt hai cách lách K17: bước tạo đơn đọc `$read` thay vì `$review`; agent đưa dữ liệu vào luồng con có lệnh ghi. Script có tự ghi là chỉ kiểm một phần (check.py:5-6), nên đây là thiếu, không phải nói sai.
- **Khi nào đau:** Phép thử T cho BA viết tay cả một bản thiết kế (CT:735). Script báo "đạt", tới lát 1 mới vỡ.
- **Sửa nhỏ nhất:** Thêm kiểm tên tool, sự kiện, bước, `$params`, cây tổ chức, mã trùng; và K17 theo nguồn dữ liệu, không chỉ theo đường đi. Đưa 26 ca lọt vào `invalid-cases.json`.
- **Cỡ:** nhỏ.

**12. [Cần sửa, trong phép thử T] Lịch hẹn Odoo không có ô khách hàng, mà màn hình đầu tiên cần nó.**
- **Bằng chứng:** Màn hình lịch thăm lấy tên khách và mã khách từ lịch (MP:890 trở đi, tool-catalog.json:97). Bản khai Odoo không nối `customer_id` cho lịch thăm (odoo.json:65-77) và cũng không cảnh báo. Trong [mã nguồn Odoo 19](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/calendar/models/calendar_event.py), lịch hẹn chỉ có danh sách người dự và một liên kết tới tài liệu; [phân hệ CRM](https://raw.githubusercontent.com/odoo/odoo/19.0/addons/crm/models/calendar.py) thêm ô cơ hội bán hàng.
- **Khi nào đau:** Sale mở lịch, thấy cuộc hẹn mà không biết của đại lý nào. Nút "Lên đơn cho đại lý này" không có mã khách.
- **Sửa nhỏ nhất:** Ghi vào phần chưa hỗ trợ của bản khai. Cho `data.visit.fields.customer_id` khai trường riêng, giống `done_at`. Để bước Kiểm tra kết nối dò trường này.
- **Cỡ:** nhỏ.

**13. [Cần sửa, lộ trình] Nâng cấp và khôi phục không thuộc lát nào, còn lát 2 quá to.**
- **Bằng chứng:** Nâng cấp, tạm dừng, gỡ, khôi phục là bước 8 của spec (LB:100), nằm ngoài kế hoạch lát 0 (KH:17), ngoài cả 0a và 0b (LB:102). Khôi phục chỉ xuất hiện ở lát 6 (CT:741), mà lát 2 đã dùng dữ liệu thật. Lát 2 gộp đăng nhập, kho bí mật, bộ chuyển đổi, cổng AI, menu, màn hình, duyệt, ủy quyền, chat, nhật ký, đánh giá và hai adapter (CT:737).
- **Khi nào đau:** Khách đang dùng thì cần vá lỗi, mà chưa có đường nâng cấp hay khôi phục đã thử.
- **Sửa nhỏ nhất:** Đưa nâng cấp và khôi phục vào 0b. Tách lát 2 thành 2a (đăng nhập, màn hình sale chỉ đọc từ Odoo, chưa có AI) và 2b (chat, bộ chuyển đổi, ghi). Khách có thứ dùng được sớm hơn.
- **Cỡ:** nhỏ khi sửa lộ trình, vừa khi làm.

### Nên có

**14. [Nên có] Tài liệu, ví dụ và mockup còn nói khác nhau.**

| Điều | Chỗ thứ nhất | Chỗ thứ hai |
|---|---|---|
| Quy tắc cứng dùng `$available`, `$requester_id` và tool `inventory.deliver`, `approval.decide` | mockup Rules:113-115 | Các gốc `$` được phép: `schemas/blueprint/README.md:46`. Danh mục không có hai tool đó |
| Giữ hàng rẽ nhánh theo `reserved`, thiếu thì gọi luồng sản xuất | mockup Flow:83-84 | `all_reserved`, thiếu thì vào ngoại lệ (MP:677) |
| Kết quả của `for_each` là danh sách | Schema:1037 | Ví dụ đọc nó như một bản ghi (MP:668, 677) |
| Đơn trên 5% được gửi duyệt, đơn thường được giữ hàng | mockup WsSales:108-109 | Nút chỉ gọi `sales.create_order` (MP:952-954) |
| Phần mềm thật "không lưu ở đây" | Schema:28 | Có `connection.platform` (Schema:197-205) |
| 13 vai trò | mockup Map:103 | Ví dụ có 15 vai trò |
| Kế hoạch sản xuất xem "đơn vị được giao" | thiet-ke-tong-quan.html:242 | Phạm vi `company` (MP:294) |
| Trung tâm chuyển mật khẩu cho driver | LB:81 | Driver tự sinh, không đi qua trung tâm (KH:27) |
| Mọi bảng gắn với business có `business_id` | CT:650 | `design.deployment` không có cột đó (KH:296) |

- **Khi nào đau:** Người làm Studio theo mockup, người làm lõi theo schema, ghép lại thì lệch.
- **Sửa nhỏ nhất:** Lấy JSON trong mockup từ file ví dụ, và cho `check.py` kiểm luôn.
- **Cỡ:** nhỏ.

**15. [Nên có] Số đo RAM đầu tiên sẽ không có Temporal nên dễ gây hiểu lầm.**
- **Bằng chứng:** Kế hoạch đo gói khung ở cuối lát 0 (KH:532). Temporal và năm tiến trình khác thêm sau (CT:166-175). Quyết định làm gói nhỏ chờ tới lát 1 (CT:191).
- **Khi nào đau:** Báo giá cho khách nhỏ dựa trên số quá thấp.
- **Sửa nhỏ nhất:** Trong phép thử T, dựng PostgreSQL và Temporal với vài tiến trình rỗng rồi đo.
- **Cỡ:** nhỏ.

## 5. Hai lần đi thử setup khách

### Khách A: cửa hàng 15 người, KiotViet và Excel (giả định)

| Bước | Kết quả |
|---|---|
| Khảo sát, bản đồ, kết nối | Trôi chảy. File `cua-hang-nho.json` gần đúng khách này |
| Khai trường cá nhân | **Dễ sót:** tôi thêm khách hàng KiotViet mà không khai gì, script không cảnh báo. K12 mới có trên giấy |
| Quy tắc duyệt chi | Khai được. **Nhưng không ai hỏi quy tắc này:** ví dụ có `rule_spend` mà không có luồng hay màn hình nào dùng nó |
| Luồng đề nghị chi | Viết được: nhập, xét, chủ duyệt, thủ quỹ ghi vào Excel. **Kẹt nhẹ** vì không khai được thủ quỹ phải nhập lại những gì |
| Báo tin | Email trước, Zalo sau (KN:212). Cửa hàng nhỏ thường nhắn Zalo nên dễ bỏ qua email |
| Giá trị tuần đầu | **Yếu:** màn hình duy nhất là tra tồn, thứ KiotViet đã có. Nên chọn sẵn một việc KiotViet không làm, như duyệt chi hoặc báo cáo sáng gộp KiotViet với sổ quỹ |
| Chi phí | Chưa biết |

### Khách B: ba pháp nhân, 300 người, Odoo và NetSuite (giả định)

| Bước | Kết quả |
|---|---|
| Khảo sát, cây tổ chức | Hợp. Có mã số thuế để gợi ý nối đơn vị |
| Kết nối Odoo | **Có thể kẹt** nếu khách không dùng gói Custom hoặc dùng bản cũ. Thiết kế đã ghi rõ (KN:101), và Kiểm tra kết nối sẽ dò |
| Kết nối NetSuite | Gói Standard chỉ có 5 lượt gọi cùng lúc, mỗi giấy phép SuiteCloud Plus thêm 10 ([Oracle](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/bridgehead_1500275603.html)). Nên hỏi số giấy phép ngay lúc dò |
| Dữ liệu nào ở đâu | **Kẹt cứng:** hai công ty, hai sổ công nợ (phát hiện 2) |
| Lịch thăm | **Kẹt:** lịch Odoo không cho biết khách nào (phát hiện 12) |
| Lên đơn nhanh | **Sai mà không ai biết:** đơn không qua duyệt (phát hiện 1) |
| Quy tắc | Phần lớn ma trận duyệt viết được. **Kẹt** ở giá sàn từng dòng và "từ chối thẳng" |
| Người dùng phụ trách hai công ty | Làm được, hai dòng vai trò (KN:208) |
| Thêm phòng ban | Vẫn phải chờ BA phát hành. Đúng theo quyết định của chủ dự án, nhưng cần cam kết thời gian xử lý |

## 6. Thử diễn đạt quy tắc và luồng

Tôi viết sáu quy tắc không có trong ví dụ và một luồng qua hai hệ thống, rồi chạy bằng đúng hàm của `check.py`. Tool giả được thêm vào bản sao của danh mục. File thử nằm ở `/private/tmp/claude-501/s/161109526718/scratchpad/eval/`.

| Quy tắc | Kết quả |
|---|---|
| Q1. Đại lý nợ quá hạn trên 30 ngày thì không lên đơn mới, giám đốc cho qua một lần | **Viết được** |
| Q2. Đề nghị thanh toán từ 5 triệu thiếu hóa đơn GTGT thì trả lại | **Phải lách** |
| Q3. Hoa hồng theo bậc doanh số thu tiền | **Viết được, nhưng không kiểm được con số** |
| Q4. Làm thêm không quá 40 giờ mỗi tháng | **Viết được** |
| Q5. Không bán dòng hàng nào dưới giá sàn | **Không viết được**, trừ khi viết tool mới |
| Q6. Một quy tắc áp cho hai tool | **Không được**, phải chép thành hai |

Q1, viết được:

```json
"rule_overdue_order": {
  "name": "Đại lý nợ quá hạn trên 30 ngày không được lên đơn mới",
  "kind": "hard", "apply": "immediately", "module_instance_ids": ["mi_ban1"],
  "on_tool": "sales.create_order",
  "input": {"customer_id": {"type": "string", "required": true}},
  "facts": {"overdue": {"tool": "accounting.customer_overdue", "module_instance_id": "mi_kt1",
    "with": {"customer_id": "$input.customer_id"}, "field": "max_overdue_days", "on_missing": "block"}},
  "when": {"overdue": {"gt": "$params.overdue_block_days"}},
  "effect": "block", "message": "Đại lý đang nợ quá hạn. Cần thu nợ trước khi lên đơn mới.",
  "waiver": {"approvers": [{"role_id": "role_company_director", "at": "company"}], "uses": 1}
}
```

Q2, viết tự nhiên thì bị từ chối: `'levels' is a required property`.

```json
{"when": {"amount": {"gte": 5000000}, "has_vat_invoice": {"eq": false}}, "then": {"action": "reject"}}
```

Muốn qua thì phải ghi `{"action": "auto", "values": {"decision": "reject"}}`, tức là "tự duyệt" mang nghĩa "từ chối". Người đọc dễ hiểu nhầm.

Q3: tôi cố ý gõ nhầm 1,5% thành 15%, kịch bản mẫu vẫn "đạt", vì `expect` không nhận `values`.

**Luồng: đại lý trả hàng lỗi.** Tạo phiếu trả ở Odoo, nhập kho và giảm nợ ở NetSuite. Rút gọn:

```json
"wf_dealer_return": {
  "name": "Đại lý trả hàng lỗi", "first": "inspect",
  "steps": {
    "inspect": {"type": "human_task", "role_id": "role_storekeeper", "at": "company", "expires_after": "2d", "on": {"done": "decide", "expired": "stuck"}},
    "decide": {"type": "rule", "rule_id": "rule_return", "with": {"value": "$inspect.accepted_value", "days": "$inspect.days_since_delivery"}, "next": {"field": "action", "cases": {"auto": "odoo_return"}, "default": "approve"}},
    "approve": {"type": "approval", "levels": "$decide.levels", "expires_after": "48h", "on": {"approved": "odoo_return", "rejected": "stopped", "expired": "stopped"}},
    "odoo_return": {"type": "tool", "tool": "sales.create_return", "module_instance_id": "mi_ban1", "as": "requester", "undo": "sales.cancel_return", "next": "ns_receive"},
    "ns_receive": {"type": "tool", "tool": "inventory.receive_return", "module_instance_id": "mi_kho1", "as": "system", "undo": "inventory.undo_return", "next": "credit"},
    "credit": {"type": "tool", "tool": "accounting.create_credit_note", "module_instance_id": "mi_kt1", "as": "system", "undo": {"role_id": "role_chief_accountant", "instruction": "Lập bút toán điều chỉnh ngược."}, "next": "tell"},
    "tell": {"type": "notify", "to": "requester", "message": "return_done", "next": "done"}
  }
}
```

Bản đầy đủ hợp lệ và kịch bản mẫu chạy đúng. Những chỗ vướng:

| Tôi thử | Kết quả |
|---|---|
| Khai những ô thủ kho phải nhập | Schema từ chối |
| Báo cho kế toán trưởng, hoặc cho đại lý | Schema từ chối |
| Cho nhập kho và giảm nợ chạy song song | Schema nhận, nhưng kịch bản mẫu không chạy được khối `parallel` |
| Quy tắc động lấy số bằng `facts` trong luồng | Schema nhận, kịch bản mẫu của luồng không có chỗ ghi số giả |
| Gõ sai tên trường ở bước xét | Bắt được, nhờ kịch bản mẫu |
| Gõ sai tên trường ở bước gọi tool | **Lọt** |

## 7. Điểm mạnh nên giữ

- **Bản khai năng lực của phần mềm nguồn, có mức chắc chắn.** Tài liệu dám ghi "chưa tìm thấy", "đừng hứa đọc công nợ" (KN:69, 81).
- **Thiếu cấp duyệt là lỗi, không thành tự duyệt** (CT:408).
- **Kịch bản mẫu đi cùng bản thiết kế.** Khi tôi thử, chính kịch bản đã bắt 5 trong 7 lỗi bắt được.
- **Trình duyệt không gửi tên tool, giấu nút không phải là thu quyền** (VM:108-109).
- **LangGraph chỉ chạy agent, Temporal giữ quy trình** (CT:143-158).
- **Nơi gửi dữ liệu ra ngoài không có khóa dịch mã** (CĐ:65-70).
- **Mỗi lần gửi có số thứ tự riêng,** nên lùi bản đơn giản và kiểm được (KH:195-196).
- **Kế hoạch lát 0 viết test trước,** kể cả tình huống Temporal chết đúng lúc bấm phát hành (KH:447-452).

## 8. Câu hỏi chỉ chủ dự án trả lời được

1. Ngày nào khách đầu tiên cấp được tài khoản thử Odoo và NetSuite, và ai bên họ phụ trách? Phép thử T phụ thuộc vào ngày này.
2. Khách nhỏ trả được tối đa bao nhiêu mỗi tháng? Con số này quyết định có làm "gói nhỏ" không.
3. Luật sư nào sẽ trả lời ba câu: mã thay thế có phải dữ liệu cá nhân không, nền tảng có bị coi là bên kinh doanh dịch vụ xử lý dữ liệu cá nhân không, và ai tự phân loại rủi ro theo Luật AI?
4. Có đồng ý giao màn hình sale chỉ đọc cho khách trước, rồi mới tới chat AI (lát 2a, 2b ở phát hiện 13)?

## 9. Chưa kiểm được

- **Không chạy Docker.** Docker trên máy đang tắt và tôi không bật nó. Phát hiện 3 và phần lớn phát hiện 4 suy ra từ kế hoạch và tài liệu Temporal, chưa chạy thử.
- **Không thử tài khoản Odoo, NetSuite, KiotViet hay MISA nào.** Tìm lại trên mạng, tôi vẫn không thấy tài liệu đọc công nợ qua API của MISA.
- **Không chạy ZEN Engine, Temporal, LangGraph, Coolify.** Gói `zen-engine` 2.1.8 trên PyPI vẫn không ghi giấy phép, đúng như CT:712.
- **Phần luật dựa trên bản đăng lại, không phải Công báo, và không phải ý kiến pháp lý.**
  - [Luật 91/2025/QH15](https://ketoananpha.vn/luat-bao-ve-du-lieu-ca-nhan-nam-2025), Điều 38: doanh nghiệp nhỏ được chọn không làm một số nghĩa vụ trong 5 năm, trừ bên kinh doanh dịch vụ xử lý dữ liệu cá nhân. Thiết kế chưa nói nền tảng thuộc nhóm nào.
  - [Luật 134/2025/QH15](https://ketoananpha.vn/luat-tri-tue-nhan-tao), Điều 10: **nhà cung cấp** tự phân loại rủi ro trước khi đưa vào dùng. CT:689 đang giao phiếu phân loại cho từng business; có thể nền tảng cũng phải làm.
- **Mockup đọc qua mã nguồn,** không bấm thử. Ba trang HTML tôi đọc phần chữ, không xem hình.
- **Không ước lượng số giờ BA,** vì chưa có số đo nào để dựa vào.

### Đã chạy những gì

| Việc | Kết quả |
|---|---|
| `schemas/check.py` ở gốc kho | Tất cả đạt: 3 schema, 2 ví dụ, 15 kịch bản, 30 ca sai, 5 adapter |
| `mut.py`, `k17.py`: 33 lỗi cố ý | Bắt 7, lọt 26 |
| `express.py`: sáu quy tắc, bảng bảo hành, ba quy tắc trong mockup | Như mục 6. Bảng bảo hành và cả ba quy tắc mockup bị từ chối |
| `flow.py`: luồng trả hàng và các biến thể, hai công ty | Như mục 6 và phát hiện 2 |
| `links.py`: nối tool với bản khai adapter | 11 trường nối được, 31 không |
| `up.py`: bản nháp 1.2 sang 1.3 | Ba trên ba hợp lệ |
| Workspace `uv` nhỏ | Thiếu `--all-packages` thì không thấy thư viện con; thiếu `pytest-asyncio` thì test async hỏng |
