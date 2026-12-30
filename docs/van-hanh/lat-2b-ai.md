# Hỏi AI và bước AI trong luồng

Từ phiên bản 0.10.0, nhân viên hỏi số liệu bằng câu nói thường, và nhờ AI lập sẵn hồ sơ để mình bấm gửi. Luồng nghiệp vụ cũng có thể có một bước do AI làm.

**Chưa có khóa AI thì vẫn tập được.** Tài khoản thử được một "AI giả" trả lời trên số liệu mẫu. AI giả chỉ khớp chữ, không hiểu câu hỏi, nên đừng dùng nó để đánh giá AI thông minh tới đâu.

## Phần 1. Cho nhân viên

1. Mở **Hỏi AI** trong menu, gõ câu hỏi, ví dụ "Đại lý nào đang nợ quá hạn?".
2. Muốn nói tới một khách cụ thể thì gõ `@` rồi chọn tên. Gõ tên mà trùng nhiều khách, trang sẽ hỏi lại là ai.
3. Bấm **AI đã làm … bước** để xem AI lấy số từ phần mềm nào, lúc nào, bao nhiêu dòng.
4. Nhờ lập đơn thì AI đưa một thẻ. Xem lại từng dòng rồi bấm **Xác nhận gửi**. Không bấm thì không có gì được gửi. Thẻ để quá một ngày thì phải nhờ lập lại.

AI chỉ xem được những gì tài khoản của bạn được xem. Đơn lập qua AI đi đúng luồng duyệt như đơn tự nhập.

Hội thoại dài quá thì AI từ chối hỏi tiếp; bấm **Hội thoại mới**.

## Phần 2. Cho quản trị doanh nghiệp

Vào **AI** trong nhóm Quản trị.

1. **Nhập khóa API của Anthropic.** Khóa được thử rồi mới lưu, và không xem lại được. Từ lúc có khóa, tài khoản thử cũng dùng AI thật và tốn tiền thật.
2. **Bật cho số liệu thật.** Mặc định là tắt. Chỉ bật khi đã làm xong [phiếu rủi ro](phieu-rui-ro-ai.md).
3. **Xem tiền tháng này.** Số tiền là ước lượng theo bảng giá; hóa đơn của nhà cung cấp mới là số đúng. Quá 80% ngân sách thì trang báo. Hết ngân sách thì AI ngừng hoặc chạy tiếp, tùy BA khai. Màn hình và luồng không dùng AI vẫn chạy.

Mỗi câu hỏi dừng ở 12 bước hoặc 10.000 đ, cái nào tới trước.

## Phần 3. Dữ liệu cá nhân

- Trường BA đã khai là dữ liệu cá nhân thì được đổi thành mã trước khi gửi cho AI, rồi đổi lại thành tên thật khi hiện cho người có quyền xem. Bảng đối chiếu nằm trong database của doanh nghiệp, đã mã hóa.
- Trường **chưa khai** thì gửi nguyên. BA phải khai đủ trước khi bật cho số liệu thật.
- Số điện thoại, email, CCCD gõ trong câu hỏi được nhận ra theo dạng. Tên khách được nhận ra khi đã có trong phần mềm đang nối. **Tên lạ gõ trong câu hỏi thì gửi nguyên.**
- Không đổi được thành mã, ví dụ mất kết nối tới danh sách khách, thì hệ thống không gọi AI.
- Trang AI đếm số lần gọi còn chỗ trông giống số điện thoại, email hoặc CCCD. Số này khác 0 thì nhờ BA xem lại phần khai.
- Model đang dùng (Claude Opus 5.6) yêu cầu nhà cung cấp giữ nội dung 30 ngày. Nội dung đó đã đổi thành mã theo các mục trên.

## Phần 4. Cho đội kỹ thuật

Khóa AI chỉ nằm ở service `ai-gateway`, trong volume `ai-secrets`. Service này không có mật khẩu database.

Chạy bộ câu hỏi đánh giá trên máy phát triển, cần database phát triển đang chạy:

```bash
AI_SECRETS_DIR=.runtime/ai uv run uvicorn --factory ai_gateway.main:app --port 8010
uv run python -m engine.evals --gateway http://localhost:8010
```

Chưa có khóa thì lệnh này chỉ kiểm đường đi. **Có khóa thì tốn tiền thật.** Chạy lại mỗi khi đổi model, câu dặn hoặc tool.

Đổi model bằng biến `AI_MODEL_FAST`, `AI_MODEL_DEFAULT`, `AI_MODEL_STRONG`; đổi tỷ giá bằng `USD_VND`.

### Chưa làm được

- Trường nào bản khai phần mềm chưa ghi nằm ở cột nào thì AI chỉ thấy "(không gửi được)", vì chưa biết đó có phải dữ liệu cá nhân không. Hiện gặp ở đơn hàng của KiotViet, giá và sổ ngân hàng của NetSuite, và phần mềm sản xuất. Màn hình vẫn hiện đủ.
- Chưa chạy với model thật lần nào, nên chưa có số đo về chất lượng, tốc độ và chi phí.
- Chưa hỏi AI ngay từ một màn hình hay một hồ sơ đang mở.
- Chưa có agent tự chạy nền, ví dụ tự canh nợ quá hạn.
- Mạng chưa chặn `api` và `worker` ra ngoài Internet. Hai service này không có khóa AI, nhưng về đường mạng thì vẫn tới được nhà cung cấp.

## Khi có lỗi

| Thấy gì | Làm gì |
|---|---|
| "AI chưa được bật cho số liệu thật" | Quản trị bật ở trang AI, hoặc dùng tài khoản thử |
| "Đã dùng hết ngân sách AI của tháng này" | BA tăng ngân sách ở Studio rồi phát hành, hoặc chờ tháng sau |
| "Chưa nối được tới phần AI" | Thử lại sau ít phút. Vẫn vậy thì xem service `ai-gateway` |
| Bước AI trong luồng bị kẹt | Mở hồ sơ, đọc lý do, sửa xong bấm **Thử lại bước này** |
