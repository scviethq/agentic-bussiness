# Theo dõi các doanh nghiệp đang chạy

Dành cho BA và người quản server. Có từ phiên bản 0.20.0.

## Trang Vận hành

Studio hỏi thăm từng doanh nghiệp năm phút một lần. Chỗ nào có chuyện thì hiện ở trang **Vận hành**, kèm việc cần làm. Con số đỏ cạnh tên trang là số việc đang chờ. BA thấy doanh nghiệp mình tham gia, quản trị thấy tất cả.

| Báo | Khi nào |
|---|---|
| Không hỏi thăm được bản chạy | Ba lần liền, tức khoảng 15 phút. Một lần thì có thể chỉ là đang khởi động lại |
| Bộ máy chạy luồng đang dừng | Worker của bản chạy hết nhịp |
| Hồ sơ đang kẹt | Có hồ sơ của người thật đang chờ chủ doanh nghiệp xử lý. Hồ sơ của tài khoản thử không tính |
| Lịch đứng, hoặc lần chạy bị bỏ | Đồng hồ đứng quá 30 phút; hoặc trong 24 giờ qua có lần bị bỏ vì server tắt, vì lỗi, hay vì chưa ai giữ vai trò |
| Không đọc được phần mềm nguồn | Lần thử gần nhất hỏng. Bản chạy tự thử lại mỗi giờ, đang hỏng thì mỗi 5 phút |
| AI không dùng được, sắp hết ngân sách | AI đang bật cho số liệu thật mà khóa hỏng; hoặc đã dùng từ 80% ngân sách tháng |
| Đăng nhập công ty hỏng | Khóa ứng dụng hết hạn, hoặc không gọi được trang đăng nhập của công ty |
| Sao lưu cũ | Bản hằng ngày gần nhất quá 26 giờ. Studio xem danh sách ba giờ một lần |
| Ổ đĩa, bản sao lưu đầy đủ | Chỉ với server của khách: còn dưới 5 GB, hoặc bản đầy đủ bị hỏng hay quá 26 giờ |

Bản chạy chỉ gửi về mã vấn đề, con số và tên phần mềm trong bản thiết kế. Không gửi tên người, tên khách, số tiền hay nội dung hồ sơ.

Doanh nghiệp từ 0.19.0 trở về trước chưa tự xét mình được: Studio chỉ biết nó còn chạy hay không. Nâng cấp để thấy đủ.

## Nhận tin ra ngoài

Muốn có tin khi không mở Studio thì khai một địa chỉ nhận tin (webhook) của nhóm chat. Slack, Mattermost và Google Chat nhận đúng dạng này. Trên server, trong thư mục cài Studio:

```bash
echo "ALERT_WEBHOOK_URL=<địa chỉ webhook>" >> .env
docker compose up -d --wait studio-worker
```

Mỗi vấn đề một tin lúc mới có và một tin lúc đã hết. Gửi không được thì lần sau gửi lại. Tin có tên doanh nghiệp, nên chọn nhóm chỉ có người của mình. Ai có địa chỉ webhook đều gửi tin vào nhóm được, nên giữ nó như mật khẩu.

Server chạy Studio mà tắt hẳn thì không ai đi hỏi, cũng không có tin nào. Nên dùng thêm một dịch vụ bên ngoài gọi `https://<tên miền của Studio>/api/health` vài phút một lần.

## Đổi khóa mã hóa của một doanh nghiệp

Mỗi bản chạy có một khóa riêng, nằm ngoài CSDL và ngoài bản sao lưu. Nó mã hóa khóa API của phần mềm nguồn, khóa đăng nhập công ty, xác thực hai bước và từ điển dữ liệu cá nhân.

Đổi khóa khi người từng vào được server nghỉ việc, hoặc khi nghi khóa bị lộ: **trang doanh nghiệp → Khóa mã hóa → Đổi khóa**. Hệ thống không dừng, không ai phải nhập lại gì.

- Khóa cũ được giữ lại trên server, chỉ để mở bản sao lưu lấy từ trước khi đổi. Khôi phục bản đó xong, bản chạy tự mã hóa lại bằng khóa mới.
- Khóa bị lộ mà kẻ lấy còn giữ bản sao lưu cũ thì họ vẫn mở được bản đó. Lúc này phải đổi cả khóa API ở phần mềm nguồn và khóa ứng dụng ở Google hay Microsoft.
- Khóa của nhà cung cấp AI nằm ở chỗ khác. Đổi nó ở trang AI của Workspace, hoặc ở trang Tài khoản của Studio.
