# Đánh giá độc lập trước khi viết code

Tôi đã đọc hết tài liệu được giao, kiểm schema bằng 16 biến thể, thử một bảng duyệt trên ZEN Engine thật và xem bảy mockup (file Main đọc 398/478 dòng). Tôi không sửa file nào trong dự án.

Viết tắt: **CT** = `thiet-ke-chi-tiet.md`, **CĐ** = spec bộ chuyển đổi 2026-12-25, **KH** = kế hoạch lát 0, **Schema** = `blueprint.schema.json`, **SĐ** = `so-do-du-lieu-studio.html`, **VD** = `vi-du-du-lieu-business.html`. Số sau dấu hai chấm là số dòng. Mọi ước lượng thời gian là của tôi, tính theo người làm và chưa có số đo.

## 1. Kết luận

**Lát 0 chưa nên bắt đầu ngay, nhưng chỉ thiếu khoảng 2 đến 3 ngày sửa** (phát hiện 1 và 2). Hướng kiến trúc đúng: tách agent, quy tắc và workflow; mọi lệnh đi qua một cổng; bản phát hành bị khóa. Tôi không đề nghị đổi hướng.

**Lát 1 thì chưa sẵn sàng.** Quy tắc, tham số, workflow, quyền và agent chưa có trong schema, và đang được viết theo ba kiểu khác nhau. Rủi ro lớn nhất cho việc triển khai rộng ở Việt Nam không nằm ở lát 0. Đó là việc có nối được phần mềm khách đang dùng hay không, và BA mất bao lâu cho mỗi khách. Hai điều này nên được thử song song với lát 0.

## 2. Chấm điểm (1 đến 5)

### A. Triển khai rộng ở Việt Nam

| Tiêu chí | Điểm | Bằng chứng | Muốn được 5 |
|---|---|---|---|
| Nối phần mềm đang dùng | 2 | Có lớp adapter (CT:382), nhưng không tài liệu nào nhắc MISA, KiotViet, Fast, Bravo, Excel hay Zalo | Hai adapter thật và một adapter bảng tính đã chạy |
| Công sức BA mỗi khách | 2 | Luồng khảo sát 6 bước rõ, nhưng không có ước lượng giờ công | Có số đo từ hai khách thật |
| Mẫu và dùng lại | 2 | Có ý tưởng bốn tầng (CT:200-207), nhưng README xếp ở bước cuối (README:80) | Tạo khách thứ hai từ mẫu, chỉ khai phần khác |
| Hợp với dải quy mô | 3 | Có ba kiểu cơ cấu (Schema:88), nhưng công ty nhỏ bị kẹt ở luật duyệt (phát hiện 7) | Đi trọn cả hai ca ở mục 4 |
| Chi phí mỗi bản chạy | 2 | Riêng gói khung đã đặt giới hạn 896 MB (KH:24), chưa có Temporal và năm tiến trình khác | Có số đo RAM và giá vốn mỗi khách |
| Nâng cấp nhiều bản | 3 | Có sao lưu trước, nâng một bản trước (CT:179), nhưng chưa có kiểm tương thích giữa bản thiết kế và gói | Nâng 20 bản tự động, có dừng khi lỗi |
| Luật và thực tế trong nước | 3 | Phần dữ liệu cá nhân làm kỹ (CĐ mục 10, 11), thiếu Luật AI và hóa đơn điện tử | Có đủ cả ba |
| Thời gian tới giá trị đầu tiên | 2 | Adapter thật đầu tiên ở lát 2, mẫu ngành sau hai khách thật (CT:609) | Khách thấy một việc hữu ích trong tuần đầu |

### B. Cấu trúc dữ liệu, khai mô hình và quy tắc

| Tiêu chí | Điểm | Bằng chứng | Muốn được 5 |
|---|---|---|---|
| Chất lượng phần schema đã có | 4 | Ví dụ hợp lệ; khóa lạ bị chặn; định danh có tiền tố | Thêm bộ ví dụ sai để kiểm tự động |
| Đủ so với tài liệu hứa | 2 | `rules`, `params`, `workflows`, `agents` đều bị schema từ chối khi tôi thử | Đủ các phần ở CT mục 5.1 |
| Nhất quán tên gọi | 2 | CT:187-189 dùng `org`, `modules`, `clusters`; schema dùng `org_units`, `module_instances`, `systems`. SĐ có ghi nhận | Một bộ tên duy nhất |
| Tham chiếu và toàn vẹn | 3 | K01 đến K16 tốt nhưng chưa có code; schema cho qua `system_id` không tồn tại (đúng chủ ý ở README:18) | Bộ kiểm tra chạy được |
| Phiên bản bản phát hành | 4 | Khóa, ký, lùi bằng lần gửi mới (CT:217, 488) | Thêm kiểm tương thích |
| Phiên bản schema và bản nháp cũ | 1 | `schema_version` là hằng số; không có cách nâng bản nháp | Có hàm nâng và kiểm thử |
| Diễn đạt quy tắc thật | 3 | Ma trận duyệt làm được; cộng dồn, ủy quyền và ngoại lệ thì không (mục 5) | Mười quy tắc thật viết được mà không cần code |
| Tách quy tắc, tham số, quyền, workflow | 4 | CT:125-131, 242-248, 300 | Quy tắc cứng có chỗ rõ ràng |

### C. Hệ thống agentic

Khung tôi dùng: [OWASP Top 10 cho ứng dụng agentic 2026](https://genai.owasp.org/2025-12-09/owasp-top-10-for-agentic-applications-the-benchmark-for-agentic-security-in-the-age-of-autonomous-ai/) và [hướng dẫn đánh giá agent của Anthropic](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents), cộng các tiêu chí kỹ thuật thường dùng.

| Tiêu chí | Điểm | Bằng chứng | Muốn được 5 |
|---|---|---|---|
| Chạy bền, phục hồi lỗi | 4 | Khóa chống ghi trùng, hoàn tác, sự kiện đến sớm (CT:364-366, 401-407) | Kiểm thử tắt máy với nguồn thật |
| Thiết kế tool | 4 | Bốn mức rủi ro, adapter `fake`, hợp đồng semver (CT:376-393) | Khai cả giới hạn của nguồn |
| Con người giám sát | 3 | Có thẻ xác nhận, nhưng workflow lách được (phát hiện 4) | Bộ kiểm tra chặn đường lách |
| Danh tính và quyền | 4 | Danh tính do server xác định, quyền áp dụng ngay (CT:70, 72) | Có danh tính cho agent chạy nền |
| Chống cài lệnh và rò dữ liệu | 4 | Không dịch mã trong link; chặn mạng ra ngoài (CĐ:177, 227) | Có bộ thử tấn công |
| Bộ nhớ và ngữ cảnh | 2 | Skill nạp khi cần (CT:430); không nói cách rút gọn hay thời hạn giữ hội thoại | Có chính sách cụ thể |
| Đánh giá | 2 | Chỉ một đoạn ngắn (CT:438) | Xem phát hiện 14 |
| Theo dõi, truy vết | 2 | Có `tool_call`, `ai_call`; chưa có mã nối xuyên suốt; theo dõi vận hành ở lát 6 | Mở một hồ sơ là thấy cả chuỗi |
| Chi phí và độ trễ | 2 | Có giới hạn mỗi lượt (CT:434); không có ngân sách tháng, không có mục tiêu độ trễ | Có cả hai |
| Đổi model | 3 | Một cổng AI, đổi model phải qua bộ thử (CT:438) | Đã thử hai model |
| Giải thích và kiểm toán | 4 | Hồ sơ ghi cả bản phát hành và bản cấu hình (CT:270) | Có màn hình chạy thật |
| Dùng agent đúng chỗ | 4 | Agent hiểu ý; workflow giữ trình tự; quy tắc ra quyết định | Agent chạy nền có thiết kế |

Hệ thống có dùng agent ở chỗ có ích, không lạm dụng. Phần dễ thành nặng là số tiến trình trong mỗi bản chạy, không phải phần agent.

## 3. Phát hiện, nặng nhất trước

**1. [Chặn] Không có cách nâng bản nháp và bản phát hành khi schema đổi.**
- **Bằng chứng:** Schema:11-14 đặt `schema_version` là hằng số `1.2`. Tôi đổi ví dụ về `1.1` thì bị từ chối. README:73-80 còn tám bước mở rộng nữa. Không tài liệu nào nói cách nâng, cũng không nói bản chạy cũ gặp bản thiết kế mới thì sao.
- **Khi nào đau:** Lát 0 lưu bản nháp 1.2. Lát 1 ra 1.3 thì mọi bản nháp cũ không hợp lệ. Lùi về bản phát hành cũ cũng có thể hỏng.
- **Sửa nhỏ nhất:** Giữ nguyên từng file schema theo phiên bản. Viết hàm nâng từng bước cho bản nháp; bản phát hành thì giữ nguyên. `/api/health` báo các phiên bản schema mà gói đọc được, và bản chạy từ chối bản không đọc được.
- **Cỡ:** 1 đến 2 ngày.

**2. [Chặn] Kế hoạch lát 0 có năm chỗ sai hoặc thiếu.**
- KH:136 và KH:237 ghi schema 1.1, còn schema hiện là 1.2. Làm đúng chữ thì test ở KH:258 sẽ hỏng.
- KH:378 lưu trạng thái `provisioning` rồi mới gọi Temporal. Nếu lời gọi đó lỗi thì không có bước xử lý, và KH:347 trả 409 cho mọi lần bấm sau. Business kẹt vĩnh viễn.
- Nút "Thử lại" gọi `publish` (KH:407), mà `publish` luôn tăng số bản (KH:378). Docker lỗi ba lần sẽ sinh ba bản phát hành giống nhau.
- `design.release` trong KH:227 thiếu mã băm, số lần sửa nháp và người duyệt, dù SĐ có các cột đó. Bảng này cấm sửa nên không bổ sung được cho dòng cũ.
- Gói chỉ nhận một khóa công khai (KH:86, 178), nên không đổi khóa ký êm được dù đã có `key_id`.
- **Sửa nhỏ nhất:** Sửa kế hoạch theo từng ý trên; cho gói nhận danh sách khóa. Nên commit tài liệu trước, vì kho git hiện chưa có commit nào.
- **Cỡ:** nửa ngày đến 1 ngày.

**3. [Cần sửa, trước lát 1] Phần lõi của bản thiết kế có ba cách viết, và quyền không có trong lộ trình schema.**

| | CT mục 6, 7 | VD:130-139 | Mockup Rules, Flow, Roles |
|---|---|---|---|
| Trỏ tới quy tắc | `rule` | `rule` | `rule_id` |
| Chọn bản phân hệ | không có | `module` | `module_instance_id` |
| Người duyệt | `vai_tro@pham_vi` | `{approve: role_…}` | `[[role_…]]`, mất phạm vi |
| Bước người làm | không có trong chín khối | không có | `human_task` |

- Mockup Flow rẽ nhánh theo `needs_approval`, nhưng quy tắc trong mockup Rules chỉ trả `levels`.
- Quyền theo hệ thống và danh sách công việc chỉ có ở mockup Roles. SĐ tự ghi là "chưa có trong lộ trình".
- **Khi nào đau:** Người viết bộ thông dịch và người viết Studio làm theo hai định dạng khác nhau.
- **Sửa nhỏ nhất:** Chốt schema cho quyền, quy tắc, tham số và workflow trước khi viết bộ thông dịch. Thử bằng ba doanh nghiệp mẫu khác nhau.
- **Cỡ:** 1 đến 2 tuần.

**4. [Cần sửa, lát 1] Workflow có thể để AI ghi dữ liệu mà không ai xác nhận.**
- **Bằng chứng:** N6 (CT:71) đòi người xác nhận thao tác ghi do AI soạn. Bước `agent` không được ghi (CT:423), nhưng kết quả của nó đi thẳng vào bước `tool` chạy bằng `system` được. K01 đến K16 không kiểm việc này. Khối duyệt cũng không đủ, vì danh sách cấp rỗng nghĩa là tự duyệt (CT:294).
- **Khi nào đau:** Đại lý nhắn một câu có cài lệnh. Agent đọc ra chiết khấu 4%, quy tắc tự duyệt, đơn được tạo.
- **Sửa nhỏ nhất:** Thêm khối `human_task` và một mã kiểm tra: dữ liệu từ bước `agent` đi vào lệnh ghi phải qua một người. Cho ngoại lệ có ghi lý do.
- **Cỡ:** 2 đến 3 ngày.

**5. [Cần sửa, thiết kế ở lát 1, chạy ở lát 2] Khai báo chuyển đổi gắn với bảng nguồn, còn cổng tool chỉ thấy kết quả của tool.**
- **Bằng chứng:** BA khai `employee.full_name` (CĐ:114). Ví dụ của chính spec lại trả về trường `name` (CĐ:36). Không có bảng nối hai tên này.
- **Khi nào đau:** Adapter đổi tên trường. Hệ thống coi là "không khai" nên gửi tên thật ra ngoài, dù BA đã khai đúng. Đây là lỗi im lặng, vì mặc định là cho qua.
- **Sửa nhỏ nhất:** Mỗi trường kết quả trong gói module phải ghi nó lấy từ bảng và trường nào. Trường thiếu nguồn gốc thì chặn với AI. Cách này không đổi quyết định "không khai thì không chuyển".
- **Cỡ:** 2 đến 4 ngày.

**6. [Cần sửa, lát 1] Quy tắc cứng chưa được định nghĩa, và phép tính không có chỗ đặt.**
- **Bằng chứng:** CT:266 nhắc "quy tắc cứng" nhưng mục 6 không tả. Mockup dùng `$available` và `overdue_days` mà không nói ai lấy số. CT:360 bảo đặt phép tính ở quy tắc hoặc tool, còn CT:297 cấm biểu thức trong quy tắc. Ràng buộc giữa các tham số (CT:268) cũng không có chỗ khai.
- **Khi nào đau:** Quy tắc "nợ quá hạn thì không giao" cần số nợ từ hệ thống kế toán, trong khi lệnh giao nằm ở hệ thống kho.
- **Sửa nhỏ nhất:** Cho quy tắc khai `facts`, mỗi số liệu lấy từ một tool đọc. Quy định rõ khi không lấy được số thì chặn. Mở một danh sách ngắn phép tính: cộng, trừ, so hai trường, tổng theo kỳ.
- **Cỡ:** 1 tuần.

**7. [Cần sửa, lát 1 cho luật chọn người, lát 2 cho màn hình] Người duyệt đi vắng và công ty nhỏ đều làm hồ sơ kẹt.**
- **Bằng chứng:** Không tài liệu nào nói về ủy quyền. CT:295-296 luôn loại người yêu cầu, không còn ai thì vào hàng ngoại lệ, trong khi K07 (CT:229) cho phép ngoại lệ. `second_approval` cần hai người có quyền đặt luật (CT:269).
- **Khi nào đau:** Chủ công ty 15 người tự lập đề nghị chi thì hồ sơ nào cũng vào ngoại lệ. Trưởng phòng nghỉ một tuần thì đơn hết hạn và bị từ chối.
- **Sửa nhỏ nhất:** Thêm bảng ủy quyền ở bản chạy (từ ai, cho ai, vai trò, đơn vị, từ ngày, đến ngày). Thêm cài đặt "chủ sở hữu được tự duyệt, có ghi nhật ký".
- **Cỡ:** 3 đến 5 ngày.

**8. [Cần sửa, thử ngay song song lát 0] Khả năng nối phần mềm Việt Nam chưa được kiểm.** Kết quả tra của tôi:

| Phần mềm | Thấy gì |
|---|---|
| KiotViet | Có [API công khai](https://www.kiotviet.vn/huong-dan-su-dung-kiotviet/retail-ket-noi-api/public-api/) cho hàng, đơn, hóa đơn, khách. Giới hạn 5.000 lượt đọc mỗi giờ |
| MISA AMIS Kế toán | [Trang trợ giúp](https://helpact.misa.vn/kb/lap-chung-tu-hach-toan-tu-du-lieu-ket-noi-voi-cac-ung-dung-khac-qua-api/) tả chiều đẩy chứng từ vào. Chưa xác nhận được API đọc công nợ |
| Fast, Bravo | Bravo [nói có API và Web Service](https://www.bravo.com.vn/en/implementation-and-extension/implementation-and-expansion-integration/). Tôi không thấy tài liệu kỹ thuật công khai của cả hai |
| Odoo | API ngoài [chỉ có ở gói Custom](https://www.odoo.com/documentation/19.0/developer/reference/external_api.html); giao thức cũ XML-RPC và JSON-RPC sẽ bị bỏ |

- **Khi nào đau:** Xong lát 1 với adapter giả, tới khách đầu tiên mới biết không đọc được công nợ.
- **Sửa nhỏ nhất:** Thử 1 đến 2 tuần, chỉ đọc, với phần mềm của khách đầu tiên. Thêm vào khai báo adapter: đọc hay ghi được gì, sự kiện đẩy hay phải hỏi định kỳ, giới hạn lượt gọi, trường chống ghi trùng. Làm một adapter Excel/CSV.

**9. [Cần sửa, chốt cách ghi ở lát 1] Kế thừa mẫu ngành chưa có nghĩa rõ trong một tài liệu JSON.**
- **Bằng chứng:** SĐ có cột `template_key` ở bản nháp, KH:226 thì không. Chưa nói bản nháp giữ bản đầy đủ hay chỉ giữ phần khác. Schema không có `locked` và không có cách ghi "bỏ phần này của mẫu".
- **Khi nào đau:** Mẫu ra bản 2 mà không biết chỗ nào khách cố ý sửa, nên không cập nhật được 20 khách.
- **Sửa nhỏ nhất:** Chốt ngay: bản nháp chỉ giữ phần khác, có danh sách phần bỏ, và ghi khóa cùng phiên bản mẫu. Thêm cột vào bảng `draft` ngay từ lát 0.
- **Cỡ:** 2 đến 3 ngày thiết kế.

**10. [Cần sửa, lát 1] Nhiều pháp nhân chưa nối được với dữ liệu nguồn.**
- **Bằng chứng:** Pháp nhân không có mã số thuế (Schema:95-112). Không nơi nào khai "Công ty Thương mại" ứng với mã nào trong phần mềm nguồn. CT:248 chỉ nói mã vai trò; CT:413 chỉ nói khách, hàng, nhân viên. Trong khi đó cổng tool phải lọc theo phạm vi (CT:400). Tham số cũng chỉ có một giá trị cho cả bản chạy.
- **Khi nào đau:** Kế toán công ty A thấy số của công ty B, hoặc không thấy gì.
- **Sửa nhỏ nhất:** Thêm `tax_code` cho pháp nhân; thêm bảng nối đơn vị với mã nguồn ở bản chạy; cho tham số có giá trị riêng theo đơn vị.
- **Cỡ:** 3 đến 5 ngày.

**11. [Cần sửa, lát 1 cho định dạng, lát 2 cho chạy] Việc agent làm theo lịch không có chỗ khai và không có danh tính.**
- **Bằng chứng:** Mockup Roles có việc "Mỗi sáng 8:00" do agent làm, nhưng JSON lưu ra bỏ mất thời điểm. CT:323 chỉ có ví dụ bắt đầu bằng tay. CT:419-423 không có loại agent chạy nền.
- **Khi nào đau:** Báo cáo đơn trễ mỗi sáng là việc dễ thấy giá trị nhất, mà không chạy được. Cũng không rõ nó đọc dữ liệu bằng quyền của ai.
- **Sửa nhỏ nhất:** Thêm `start.schedule` và `start.event`. Việc nền chạy bằng quyền của vai trò được giao, chỉ đọc.
- **Cỡ:** 2 đến 4 ngày.

**12. [Cần sửa, lát 2] Kho bí mật và đăng nhập xếp quá muộn.**
- **Bằng chứng:** Cả hai nằm ở lát 6 (CT:582). Lát 2 đã dùng dữ liệu thật, adapter thật và khóa mã hóa từ điển "nằm ở kho bí mật" (CĐ:192).
- **Khi nào đau:** Khóa và mật khẩu nằm tạm trong file `.env`, rồi ở lại đó.
- **Sửa nhỏ nhất:** Đưa bản tối thiểu của cả hai lên đầu lát 2. Phần đăng nhập một lần của doanh nghiệp vẫn để lát 6.
- **Cỡ:** 1 tuần.

**13. [Cần sửa, đo đầu lát 1] Chi phí một bản chạy có thể quá lớn với khách nhỏ.**
- **Bằng chứng:** Gói khung 896 MB (KH:24). Sẽ thêm `gateway`, `worker`, `privacy`, `ai-gateway`, Temporal, và cả model tạo vector chạy trong từng bản (CĐ:220). Mỗi lần phát hành còn cần bản thử. Temporal cỡ nhỏ [ngừng khi nâng cấp và phải nâng lần lượt từng bản](https://docs.temporal.io/self-hosted-guide/small-deployment).
- **Khi nào đau:** Một khách 15 người có thể cần vài GB RAM. Đây là ước đoán, chưa đo.
- **Sửa nhỏ nhất, vẫn giữ mỗi khách một bản chạy và một CSDL:** Có "gói nhỏ" gộp tiến trình; dùng chung dịch vụ tạo vector (không lưu dữ liệu) trên cùng server trong nước; bản thử tự tắt sau khi dùng.
- **Cỡ:** đo 1 ngày, gói nhỏ 1 tuần.

**14. [Cần sửa, lát 2] Đánh giá, truy vết và chi phí AI còn sơ sài.**
- **Bằng chứng:** CT:438 chấm "đúng tool, đúng tham số". [Hướng dẫn của Anthropic](https://www.anthropic.com/engineering/demystifying-evals-for-ai-agents) khuyên chấm kết quả, chạy mỗi câu nhiều lần, và bắt đầu với 20 đến 50 việc thật. Thiết kế chưa có ngưỡng đạt, chưa có bộ thử tấn công, chưa có ngân sách tháng.
- **Khi nào đau:** Đổi model, bộ thử đạt một lần, tuần sau agent trả lời sai mà không ai biết.
- **Sửa nhỏ nhất:** 30 câu tiếng Việt, mỗi câu chạy 5 lần, có ngưỡng; 10 câu tấn công; một mã truy vết xuyên từ hội thoại tới tool; trần chi phí mỗi tháng cho mỗi business.
- **Cỡ:** 1 tuần.

**15. [Cần sửa, trước khách thật] Hai lỗ hổng tuân thủ.**
- **Luật Trí tuệ nhân tạo 134/2025/QH15** có hiệu lực từ 1/3/2026 mà không tài liệu nào nhắc. Theo [bản đăng lại](https://hethongphapluat.com/law-no-134-2025-qh15-dated-december-10-2025-on-artificial-intelligence.html), nhà cung cấp phải tự phân loại rủi ro trước khi đưa vào dùng, và người dùng phải biết mình đang làm việc với AI.
- **Quyền xóa dữ liệu:** `ai_call` cấm xóa (CT:509). Trường chưa khai và tên bị sót vẫn nằm trong đó dạng đọc được (CĐ:146, 163). CĐ:194 chỉ xóa từ điển nên không đủ.
- **Khi nào đau:** Một khách hàng cá nhân yêu cầu xóa dữ liệu, nhưng tên của họ còn trong nhật ký AI.
- **Sửa nhỏ nhất:** Hỏi luật sư cả hai điều cùng lúc; gắn nhãn AI; đặt thời hạn giữ `ai_call` và một thao tác che nội dung có ghi vết.
- **Cỡ:** 2 đến 3 ngày, chưa tính luật sư.

## 4. Đi thử hai khách hàng giả định

### Khách 1: chuỗi hai cửa hàng, 15 người, dùng KiotViet, MISA, Excel và Zalo

| Bước | Kết quả |
|---|---|
| Khảo sát | Trôi chảy. "Công ty nhỏ" không chia đơn vị nên phải chọn kiểu nhiều phòng ban để có hai cửa hàng |
| Kết nối | KiotViet khả thi. **Kẹt ở MISA** nếu cần đọc công nợ. **Kẹt ở Excel** vì không có adapter |
| Khai trường cá nhân | Làm được. Phải khai lại ở từng bảng |
| Vai trò, quy tắc | **Kẹt:** chủ tự lập, tự duyệt; `second_approval` không có người thứ hai |
| Dùng hằng ngày | **Kẹt một phần:** thông báo chưa nói đi qua kênh nào, trong khi khách quen duyệt qua Zalo |
| Chi phí | Chưa biết. Đây là nhóm nhạy giá nhất |

Nếu adapter đã có, tôi ước BA cần 3 đến 6 ngày. Mỗi adapter mới cần thêm khoảng 2 đến 4 tuần. **Với nhóm này, giá trị chỉ có khi adapter và mẫu ngành có sẵn.**

### Khách 2: nhóm ba pháp nhân, 300 người, kế toán Bravo hoặc Fast tại chỗ, nhân sự tự viết

| Bước | Kết quả |
|---|---|
| Khảo sát | Cây tổ chức và nhiều bản phân hệ hợp với khách này |
| Kết nối | **Kẹt:** cần nhà cung cấp phần mềm phối hợp. Máy chủ tại chỗ cần trình cài đặt của lát 6, hoặc đường mạng riêng chưa có trong thiết kế |
| Nhiều pháp nhân | **Kẹt** ở phát hiện 10. Một kế toán trưởng phụ trách hai công ty cũng chưa rõ cách khai, vì phạm vi chỉ có "công ty của người dùng" |
| Ma trận duyệt | Phần lớn viết được. K06 chỉ kiểm theo chi nhánh, nên phòng chưa có trưởng phòng sẽ lọt qua |
| Vận hành | **Kẹt:** không có ủy quyền. Thêm một phòng ban cũng phải chờ BA của nền tảng phát hành |
| Nhiều BA | Hai người sửa cùng một tài liệu JSON sẽ báo xung đột cả bản, dù sửa hai phần khác nhau |

## 5. Thử diễn đạt quy tắc và workflow

**Quy tắc 1, ma trận duyệt chi theo loại, số tiền và chi nhánh: viết được.**

```yaml
payment_approval:
  fills: accounting.payment_approval
  scope: company
  apply: on_start
  rows:
    - when: {expense_type: {in: [entertainment, gift]}, amount: {gt: 5000000}}
      then: {levels: [[dept_head@unit], [chief_accountant@company], [director@company]]}
    - when: {org_unit_id: {in: [ou_bd]}, amount: {gt: $params.pay_limit_bd}}
      then: {levels: [[branch_manager@branch], [director@company]]}
    - when: {}
      then: {levels: [[dept_head@unit]]}
```

Tôi đã chạy một bản rút gọn trên `zen-engine` 2.1.8: ba trường hợp đều ra đúng, kể cả danh sách cấp rỗng. Hạn chế: mỗi chi nhánh cần một tham số và một dòng riêng, và tên phạm vi (`unit`, `branch`) chưa có danh sách chính thức.

**Quy tắc 2, chặn chi tiền mặt từ 5 triệu, cộng dồn cùng người bán trong ngày: chỉ viết được một nửa.** Bối cảnh là [điều kiện khấu trừ thuế GTGT](https://luatvietnam.vn/tin-van-ban-moi/chinh-thuc-hang-hoa-mua-vao-tu-05-trieu-dong-phai-co-chung-tu-thanh-toan-khong-dung-tien-mat-186-102781-article.html). Luật không cấm chi, nên "chặn" là quy định nội bộ.

```yaml
rule_cash_limit:
  kind: hard
  on_tool: accounting.create_cash_payment
  when: {amount: {gte: 5000000}}
  effect: block
```

Không viết được phần cộng dồn theo ngày và người bán. Toán tử `gte` cũng chưa có trong tài liệu nào.

**Quy tắc 3, dư nợ cộng đơn mới vượt hạn mức của khách thì chặn, trừ khi giám đốc cho qua một lần: không viết được.** Thiếu bốn thứ: phép cộng hai số, so với hạn mức riêng của từng khách, nguồn lấy số nợ, và ngoại lệ một lần. Hiệu ứng `require_approval` trong mockup không nói ai duyệt.

**Quy tắc 4, nghỉ trên 3 ngày do giám đốc duyệt, trưởng phòng vắng thì phó phòng thay, dịp Tết áp mức khác: viết được phần đầu.** Không có ủy quyền. Quy tắc không có ngày bắt đầu và ngày kết thúc. Bản cấu hình có ngày bắt đầu, nhưng mockup Settings chỉ cho một bản chờ, nên không hẹn trước được ngày trả về mức cũ.

**Hai quy tắc chồng nhau:** CT:206 nói tầng cụ thể nhất thắng. Chưa nói gì khi một quy tắc theo chi nhánh và một quy tắc theo bản phân hệ cùng khớp, hoặc khi quy tắc cứng và quy tắc động đều đòi duyệt.

**Workflow liên hệ thống: đơn bán buôn, giữ hàng, giao, xuất hóa đơn điện tử.**

```yaml
wholesale_order:
  start: {manual: {input: {customer_id: string, items: list, discount: number, total: number}}}
  first: decide
  steps:
    decide:  {type: rule, rule: discount_approval, with: {discount: $start.discount, order_value: $start.total}, next: {field: action, cases: {auto: order}, default: approve}}
    approve: {type: approval, levels: $decide.levels, remind_every: 4h, expires_after: 2d, on: {approved: order, rejected: refused, expired: refused}}
    order:   {type: tool, tool: sales.create_order, as: requester, undo: sales.cancel_order, with: {items: $start.items}, next: reserve}
    reserve: {type: tool, tool: stock.reserve, as: system, undo: stock.release, with: {items: $start.items}, next: {field: reserved, cases: {true: deliver}, default: stuck}}
    deliver: {type: tool, tool: stock.deliver, as: system, with: {order_id: $order.order_id}, next: invoice}
    invoice: {type: tool, tool: accounting.issue_einvoice, as: system, with: {delivery_id: $deliver.delivery_id}, next: done}
  ends:
    done: {result: success}
    refused: {result: stopped, undo: true}
    stuck: {result: exception}
```

Khung chính viết được. Những gì không viết được:
- Chọn bản phân hệ, ví dụ KHO-01 hay KHO-02. Spec 2026-12-21:139 nhận là cần nhưng CT mục 7 chưa có.
- Xử lý từng dòng hàng, hoặc giao nhiều đợt, vì không có vòng lặp. Phải nhét vào tool.
- Bước người làm (`human_task`), và "trả lại để sửa" ngay trong hồ sơ.
- Hoàn tác hóa đơn đã phát hành. Từ 1/6/2025 hóa đơn sai phải [điều chỉnh hoặc thay thế, không hủy](https://www.sapo.vn/blog/dieu-kien-va-thu-tuc-huy-hoa-don-dien-tu). Vì vậy `undo` tự động không đúng ở bước này; cần một nhánh có người làm.

## 6. Điểm mạnh nên giữ

- **Không ép LangGraph giữ quy trình doanh nghiệp.** Lý do nêu đúng và cụ thể (CT:133-148).
- **Cổng tool duy nhất và cách chống ghi trùng,** kể cả trường hợp nguồn đã ghi mà nền tảng sập (CT:397-407).
- **Phát hành khóa cứng, lùi bằng lần gửi mới có số tăng dần.** Kế hoạch đã có test cho việc này (KH:157).
- **Giá trị tham số tách khỏi cấu trúc,** có khoảng cho phép và người thứ hai (CT:264-272).
- **Định danh theo khóa, có tiền tố, tách khỏi mã hiển thị** (README:27-30). Rất hợp cho agent đề xuất sửa.
- **Bộ chuyển đổi nghĩ kỹ về tấn công:** mã ngẫu nhiên, không dịch mã trong link, nơi ra ngoài không có khóa (CĐ:70, 78, 177). Tài liệu cũng nói thẳng giới hạn pháp lý và văn bản tự do.
- **Quy tắc không phụ thuộc bộ máy.** Tôi đã thử và cách biên dịch sang ZEN khả thi.
- **Kế hoạch lát 0 viết test trước,** có tình huống lỗi thật như cổng bị chiếm hay tắt worker giữa chừng.

### Thứ tự các lát

Giữ lát 0, vì nó nhỏ và là nền cho các lát sau. Tuy vậy nó không kiểm giả định rủi ro nhất. Lộ trình tính `CoolifyDriver` vào lát 0 (CT:576), còn kế hoạch thì loại ra (KH:13), nên xong kế hoạch này chưa phải là xong lát 0. Tôi đề nghị làm song song 1 đến 2 tuần ba phép thử:
1. Đọc dữ liệu thật từ phần mềm của khách đầu tiên.
2. Viết tay bản thiết kế cho một doanh nghiệp thật và tính giờ.
3. Cho model trả lời 30 câu tiếng Việt trên dữ liệu giả đã chuyển mã.

## 7. Câu hỏi chỉ chủ dự án trả lời được

1. Khách thật đầu tiên là ai và đang dùng phần mềm gì? Câu này quyết định adapter đầu tiên và mẫu ngành.
2. Có nhắm tới công ty 10 đến 20 người không, và giá mỗi tháng khoảng bao nhiêu? Câu này quyết định có cần "gói nhỏ" không.
3. Khách có được tự thêm phòng ban và ủy quyền duyệt trên Workspace không, hay luôn chờ BA phát hành?
4. Trong workflow, dữ liệu do AI đọc ra có luôn phải qua một người trước khi ghi không, hay cho ngoại lệ với số tiền nhỏ?
5. Ai sẽ làm việc với MISA, Fast, Bravo để lấy tài liệu kết nối, và ai là luật sư cho phần dữ liệu cá nhân và Luật AI?

## 8. Chưa kiểm hoặc chưa xác minh được

- Chưa đo RAM, chưa chạy Temporal, Coolify hay LangGraph. Chưa kiểm lại các phiên bản ghi ở CT mục 15.
- Chưa mở được tài liệu kỹ thuật của MISA; chưa có tài liệu của Fast và Bravo. Trang API KiotViet dài, tôi chỉ đọc phần đầu. Không tìm được nguồn chính thức của Zalo nên không kết luận về Zalo.
- Phần luật dựa trên bản đăng lại và bài tóm tắt, chưa đối chiếu Công báo. Tôi không kiểm lại các điều luật về dữ liệu cá nhân mà CĐ đã dẫn. Đây không phải ý kiến pháp lý.
- Gói `zen-engine` 2.1.8 trên PyPI không khai giấy phép trong metadata, khớp với lưu ý ở CT:559. Vẫn cần xác nhận.
- `thiet-ke-tong-quan.html` chỉ đọc phần chữ, không xem hình. Mockup đọc qua mã nguồn, không bấm thử.
