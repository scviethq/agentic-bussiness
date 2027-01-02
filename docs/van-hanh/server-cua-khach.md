# Cài lên server của khách

Dành cho bộ phận kỹ thuật của khách, và cho BA gửi lệnh cài. Có từ Studio 0.19.0.

## Server cần gì

| | |
|---|---|
| Hệ điều hành | Linux 64-bit, chip Intel hoặc AMD (`x86_64`), đặt tại Việt Nam |
| Phần mềm | Docker từ bản 25, kèm Docker Compose |
| RAM | Từ 4 GB |
| Ổ đĩa | Còn trống từ 20 GB |
| Mạng | Ra được Internet bằng HTTPS: địa chỉ Studio, `ghcr.io`, `docker.io`, nhà cung cấp AI và ERP mà doanh nghiệp dùng. **Không phải mở cổng nào từ Internet vào** |
| Tên miền | Một tên trỏ về server trong mạng công ty, ví dụ `viec.cong-ty.vn` |

## Cài

1. BA tạo doanh nghiệp trên Studio, chọn **Server của khách** và ghi địa chỉ trang, ví dụ `https://viec.cong-ty.vn`.
2. BA bấm **Lấy lệnh cài** rồi gửi riêng cho người cài. Lệnh dùng được một lần, trong 24 giờ.
3. Người cài chạy lệnh đó trên server:

   ```
   curl -fsSL https://studio.ceverp.io.vn/api/site/install.sh | sudo sh -s -- <mã cài>
   ```

4. **Màn hình hiện khóa khôi phục, một lần duy nhất.** Chép ra giấy hoặc két mật khẩu của công ty. Mất khóa này thì không mở được bản sao lưu đầy đủ.
5. Trang doanh nghiệp trên Studio đổi thành **Đang kết nối**. BA bấm **Phát hành**. Lần đầu mất vài phút để tải phần mềm.

Thêm vào cuối lệnh khi cần:

| Thêm | Để làm gì |
|---|---|
| `--sao-luu /duong/dan` | Nơi để bản sao lưu đầy đủ. Nên là ổ mạng hoặc một ổ khác, không cùng ổ với server |
| `--proxy 8080` | Công ty đã có proxy lo HTTPS. Trang chạy HTTP ở cổng này, proxy chuyển vào |

## Chứng chỉ HTTPS

| Cách | Làm gì |
|---|---|
| Công ty có chứng chỉ | Để `cert.pem` và `key.pem` vào `/opt/agentic/chung-chi`, rồi chạy lại lệnh cài với mã mới |
| Chưa có | Server tự cấp chứng chỉ nội bộ. Trình duyệt sẽ cảnh báo cho tới khi máy nhân viên tin chứng chỉ gốc. Lấy file gốc bằng lệnh dưới |
| Đã có proxy | Dùng `--proxy` |

```
cd /opt/agentic && docker compose cp front:/data/caddy/pki/authorities/local/root.crt .
```

## Lệnh dùng hằng ngày

| Lệnh | Để làm gì |
|---|---|
| `sudo agentic status` | Bản chạy còn chạy không, sao lưu đầy đủ lần gần nhất |
| `sudo agentic backups` | Các bản sao lưu dữ liệu đang giữ trên server |
| `sudo agentic restore <tên>` | Lùi dữ liệu về một bản. Dữ liệu hiện tại được sao lưu trước. Không cần Studio |
| `sudo agentic export` | Ghi ngay một bản sao lưu đầy đủ |

## Hai loại bản sao lưu

| | Bản dữ liệu | Bản đầy đủ |
|---|---|---|
| Ở đâu | Trong server | Thư mục chọn lúc cài |
| Có gì | Dữ liệu | Dữ liệu, khóa của bản chạy, cấu hình |
| Mã hóa | Không | Có, mở bằng khóa khôi phục |
| Giữ | 7 bản hằng ngày, 3 bản mỗi loại thao tác | 7 bản, mỗi ngày một bản |
| Dùng khi | Nhập nhầm, muốn lùi dữ liệu | Server hỏng, chuyển máy |

## Server hỏng, dựng lại trên máy mới

1. Tắt hẳn máy cũ nếu còn chạy.
2. BA bấm **Lấy lệnh cài** trên Studio. Chạy lệnh đó trên máy mới. Máy cũ hết nối được Studio từ lúc này.
3. Cất khóa khôi phục mới. Từ đây các bản sao lưu mới mở bằng khóa này, bản cũ vẫn mở bằng khóa cũ.
4. Chép file `.age` mới nhất vào thư mục sao lưu của máy mới, mặc định là `/opt/agentic/sao-luu`.
5. Chạy `sudo agentic import <tên file>` và nhập khóa khôi phục **cũ**.

**Chưa bấm Phát hành trên Studio trước khi xong bước 5**, vì như vậy máy mới sẽ có một bản chạy trống và lệnh `import` từ chối.

## Nâng cấp

- **Phần mềm của doanh nghiệp:** BA bấm **Nâng cấp** trên Studio. Server tự tải bản mới; hỏng thì tự lùi về bản cũ.
- **Trạm:** chạy lại lệnh cài với mã mới. Dữ liệu và khóa khôi phục giữ nguyên.

## Studio làm được gì trên server này

Trên server có một chương trình nhỏ gọi là trạm. Nó hỏi Studio có việc gì, khoảng 25 giây một lần.

- Chỉ làm việc có chữ ký của nền tảng, đúng server này, trong vòng 5 phút, và mỗi việc một lần.
- Chỉ làm được: tạo và nâng cấp bản chạy, tạm dừng, sao lưu, khôi phục, gỡ, gửi bản thiết kế, và các lệnh BA bấm trên Studio.
- Chỉ chạy image của nền tảng, PostgreSQL và Temporal. Không chạy được lệnh tùy ý, không đọc được thư mục khác trên server.
- Trạm tự báo về Studio: phiên bản, ổ đĩa và RAM còn trống, giờ sao lưu.
- Chỉ khi BA bấm xem hoặc chạy thử, Studio mới nhận thêm: các con số cấu hình và ngày nghỉ, lịch chạy, danh sách file Excel đã nạp, từng bước của lần chạy thử. Cơ sở dữ liệu và bản sao lưu không rời server.

Mất kết nối với Studio thì nhân viên vẫn làm việc bình thường, sao lưu vẫn chạy. Chỉ thao tác từ Studio là phải chờ.

## Nối ERP nằm trong mạng công ty

Quản trị của doanh nghiệp nhập địa chỉ ở trang **Kết nối**, ví dụ `http://192.168.1.20:8069`. Địa chỉ nội bộ chỉ dùng được khi chạy trên server của khách. Server phải mở được địa chỉ đó; tên miền nội bộ thì DNS của server phải biết.

## Gỡ hẳn

BA bấm **Gỡ** trên Studio trước, để có một bản sao lưu. Sau đó trên server:

```
cd /opt/agentic && sudo docker compose down -v
```

Dữ liệu của doanh nghiệp vẫn còn trong Docker cho tới khi BA bấm **Xóa hẳn**.

## Khi không chạy

| Thấy | Làm |
|---|---|
| Studio ghi **Mất kết nối** | `cd /opt/agentic && docker compose logs --tail 50 agent`. Thường do mạng, hoặc do đã lấy lệnh cài cho máy khác |
| "việc đã quá 5 phút, hoặc đồng hồ của server bị lệch" | Bật đồng bộ giờ: `timedatectl set-ntp true` |
| "Cần Docker từ bản 25" | Nâng Docker rồi chạy lại lệnh cài |
| Nhân viên không mở được trang | Kiểm tra tên miền trỏ đúng IP nội bộ của server |
