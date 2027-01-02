# Tiến độ

File này ghi việc đang làm, quyết định tự đưa ra và những thứ cần chủ dự án cung cấp. Cập nhật mỗi khi xong một phần.

## Đang chạy trên server

| | Phiên bản | Từ |
|---|---|---|
| Studio, "Minh Phát tập", `dnx` | 0.21.0 | 2/1/2027 |

## Các lát

| Lát | Trạng thái |
|---|---|
| 0a, 0b, 0c, 1a, 1b, 1c | Xong, đang chạy trên server |
| 2a. Đăng nhập, màn hình chỉ xem | Xong, đang chạy trên server. Còn thiếu tiêu chí "số khớp với Odoo của khách", chờ tài khoản Odoo. [Kế hoạch](superpowers/plans/2026-12-30-lat-2a-workspace-chi-doc.md) |
| 2b. Ghi, duyệt, chat với AI | Đang chạy trên server, AI trả lời bằng model giả. Còn thiếu: chạy với AI thật (chờ khóa), ghi vào Odoo của khách (chờ tài khoản), adapter NetSuite (chờ tài khoản). [Kế hoạch](superpowers/plans/2026-12-30-lat-2b-ghi-duyet-ai.md) |
| 3. Studio khai bằng màn hình | Xong, đang chạy trên server. [Kế hoạch](superpowers/plans/2026-12-30-lat-3-studio-khai-bang-man-hinh.md) |
| 4. Quy tắc, luồng, trợ lý thiết kế | Xong, đang chạy trên server, trợ lý trả lời bằng AI giả. Còn thiếu: chạy với AI thật (chờ khóa). [Kế hoạch](superpowers/plans/2026-12-31-lat-4-quy-tac-luong-tro-ly.md) |
| 5. Mẫu ngành, mô hình thứ hai | Xong, đang chạy trên server. Hai mẫu rút từ bản ví dụ; còn thiếu: đối chiếu với hai khách thật. [Kế hoạch](superpowers/plans/2026-12-31-lat-5-mau-nganh.md) |
| Giao diện Studio, thêm OpenAI và Gemini cho trợ lý | Xong, đang chạy trên server từ 2/1/2027 (0.18.0). Chưa gọi AI thật của bên nào |
| 6. Sẵn sàng cho khách | Xong, đang chạy trên server: server của khách, đăng nhập bằng tài khoản công ty, theo dõi vận hành, đổi khóa. Còn thiếu: thử trên server thật của khách và với Google, Microsoft thật. [Kế hoạch](superpowers/plans/2027-01-02-lat-6-san-sang-cho-khach.md) |
| 7. Xếp lịch sản xuất | Xong, đang chạy trên server, mới thử trên số liệu mẫu. Còn thiếu: đối chiếu với dữ liệu máy thật, và bộ nối đọc, ghi lệnh sản xuất trong phần mềm thật. [Kế hoạch](superpowers/plans/2027-01-02-lat-7-xep-lich-san-xuat.md) |

## Cần chủ dự án cung cấp

Việc vẫn chạy tiếp khi chưa có, chỉ phần liên quan phải dừng ở dữ liệu mẫu.

| Cần | Để làm gì | Chặn việc gì |
|---|---|---|
| Một địa chỉ Odoo 19 gói Custom và tài khoản chỉ đọc, do khách đồng ý | Thử với dữ liệu thật | Tiêu chí "số khớp với Odoo của khách" |
| Tài khoản NetSuite thử | Adapter NetSuite | Phần NetSuite của 2b |
| Khóa API của nhà cung cấp AI, và mức tiền tối đa mỗi tháng | Chat, agent và trợ lý thiết kế | Phần AI của 2b và lát 4 chạy bằng model giả cho tới khi có |
| Một nơi ở Việt Nam, ngoài tino2, để chép bản sao lưu | Server hỏng thì vẫn còn dữ liệu | Không được đưa dữ liệu khách thật lên khi chưa có |
| Ý kiến luật sư về dữ liệu cá nhân đã mã hóa thay thế | Gửi cho AI ở nước ngoài | Bật AI trên dữ liệu khách thật |
| Một Google Workspace hoặc Microsoft 365 thử, có quyền quản trị | Đăng nhập bằng tài khoản công ty với Google, Microsoft thật | Chưa chặn gì: đã thử với hệ thống đăng nhập giả. Nên thử thật trước khi hứa với khách |
| Danh sách máy và lệnh sản xuất thật của một xưởng, kèm lịch người kế hoạch đã xếp | So lịch máy đề xuất với lịch người xếp | Chưa nên cho xưởng nào dùng phần xếp lịch khi chưa so |
| Một server Linux ngoài tino2, từ 4 GB RAM | Cài thử bản "server của khách" trên máy thật | Chưa chặn gì: đã thử trên máy phát triển |

## Chờ chủ dự án quyết định

- **Nhận tin báo ở đâu khi một doanh nghiệp có vấn đề.** Hiện chỉ hiện ở trang Vận hành của Studio. Muốn nhận qua chat thì cần một địa chỉ webhook, cách đặt ở [theo-doi.md](van-hanh/theo-doi.md).
- **Bật xác thực hai bước cho Studio.** Đã có trong 0.7.0 nhưng đang tắt trên server. Bật lên thì mọi tài khoản Studio phải cài ứng dụng xác thực ở lần đăng nhập kế tiếp. Cách bật ở [studio.md](van-hanh/studio.md#xác-thực-hai-bước-cho-studio). Nên bật trước khi nối Odoo của khách thật.

## Nhật ký

- **2/1/2027, 0.21.0 lên server, cả Studio và hai doanh nghiệp:** xếp lịch sản xuất. [Hướng dẫn](van-hanh/xep-lich.md).
  - Người kế hoạch kéo lệnh sang giờ hay máy khác, hoặc bấm Đề xuất lịch để máy xếp lại cả lịch. Cả hai cách đều phải xem rồi đồng ý mới ghi.
  - BA thêm được nút chạy luồng và nút hỏi AI vào màn hình. Mẫu "Sản xuất và bán buôn" có bản 2 với luồng xếp lịch; doanh nghiệp cũ lấy ở trang So với mẫu.
  - Sửa một lỗi có từ trước ở mọi trang khai của Studio: lưu một mục rồi mở ngay mục khác khi lần lưu chưa xong thì lần lưu sau bị từ chối, báo nhầm là "vừa có người khác sửa", và phần vừa khai không được giữ. Giờ trang khóa tới khi lưu xong. Lỗi lộ ra vì bài test đi qua trang web lúc qua lúc hỏng.
  - Giới hạn: chưa có bộ nối nào ghi lệnh sản xuất vào phần mềm thật, bộ nối Odoo cũng chưa đọc lệnh sản xuất. Chưa đối chiếu với dữ liệu máy thật. Chưa tính nhiều công đoạn nối nhau, thay khuôn, thiếu nguyên liệu.
- **2/1/2027, 0.20.0 lên server, cả Studio và hai doanh nghiệp:** trang Vận hành trên Studio, và nút đổi khóa mã hóa của từng doanh nghiệp. [Hướng dẫn](van-hanh/theo-doi.md).
  - Cứ năm phút Studio hỏi từng doanh nghiệp đang có vấn đề gì: bộ máy dừng, hồ sơ kẹt, lỡ lịch, mất kết nối phần mềm nguồn, AI hỏng hay sắp hết ngân sách, đăng nhập công ty hỏng, sao lưu cũ, ổ đĩa sắp đầy. Mỗi vấn đề ghi bằng lời thường kèm việc cần làm.
  - Sau khi nâng, cả hai doanh nghiệp trả lời đủ, không có vấn đề nào.
  - Quyết định: chưa dùng Prometheus, Grafana, OpenBao. Lý do và lúc nào xét lại ở [kế hoạch lát 6](superpowers/plans/2027-01-02-lat-6-san-sang-cho-khach.md#quyết-định-6c).
  - Giới hạn: server của Studio hỏng thì không ai được báo, nên đặt thêm một dịch vụ bên ngoài hỏi thăm trang Studio. Chưa gửi thử tin báo tới dịch vụ chat thật. Chưa bấm đổi khóa trên doanh nghiệp đang chạy, mới thử trên máy phát triển.
  - Một test của 0.19.0 còn đợi kết quả cũ, đã sửa. Phần mềm chạy đúng.
- **2/1/2027, 0.19.0 lên server, cả Studio và hai doanh nghiệp:** doanh nghiệp chạy được trên server của chính khách ([hướng dẫn](van-hanh/server-cua-khach.md)), và nhân viên đăng nhập được bằng tài khoản công ty Google, Microsoft hay hệ thống OpenID Connect khác ([hướng dẫn](van-hanh/dang-nhap-cong-ty.md)).
  - Server của khách không phải mở cổng vào. Trạm trên đó tự hỏi Studio có việc gì, chỉ làm việc có chữ ký của worker, và kiểm gói trước khi chạy vì nó cầm quyền Docker.
  - Mỗi ngày trạm ghi một bản sao lưu đầy đủ đã mã hóa. Chỉ khách giữ khóa mở. Khôi phục không cần Studio.
  - Test đi trọn trên Docker: cài, phát hành, đăng nhập công ty bằng trình duyệt thật, nâng cấp hỏng thì lùi, máy "cháy" rồi dựng lại trên máy khác.
  - Giới hạn: chưa thử Google, Microsoft thật; chưa cài trên server thật của khách; trạm không tự nâng chính nó; mỗi server của khách một doanh nghiệp; chỉ chạy trên máy amd64.
  - Lúc thử, tôi chạy mọi test Docker cùng lúc làm hết RAM của Docker trên máy phát triển. Vài container khác trên máy (nhóm `hub-`, `odoo20`) tự khởi động lại, sau đó chạy bình thường. Từ nay chạy từng file một.
- **2/1/2027, 0.18.0 lên server, chỉ Studio:** giao diện mới và trợ lý thiết kế dùng được Anthropic, OpenAI hoặc Google Gemini. [Hướng dẫn](van-hanh/studio.md). Hai doanh nghiệp vẫn ở 0.13.0.
  - Giao diện: khối 3D vẽ bằng SVG, nền sáng, màu chính xanh ngọc, mỗi bước khai và mỗi loại bước trong luồng một màu. Chỉ có nền sáng. Workspace chưa đổi.
  - Mỗi bên AI một key riêng, chọn một bên để dùng. Xóa key của bên đang dùng thì trợ lý dừng, không tự chuyển sang bên khác, vì đổi bên là đổi nơi nhận dữ liệu.
  - Gemini phải dùng key trả tiền. Trang nhập key có cảnh báo việc này.
  - Phần OpenAI và Gemini viết theo tài liệu của hãng và thử với máy chủ giả. Chưa gọi thật bằng key thật.
  - Key AI riêng của từng doanh nghiệp, nhập ở Workspace, vẫn chỉ nhận Anthropic.
  - Trên server mới xem được trang đăng nhập. Các trang bên trong đã xem trên máy phát triển, chưa bấm trên bản thật.
  - Sửa một test chỉ tiêu KPI bị hỏng khi sang tháng 1. Lỗi ở test, phần mềm tính đúng.
- **31/12/2026, 0.17.0 lên server, chỉ Studio:** tạo doanh nghiệp từ mẫu ngành, trang So với mẫu, lên bản mẫu mới mà giữ phần đã sửa. [Hướng dẫn](van-hanh/khai-doanh-nghiep.md#bắt-đầu-từ-mẫu-ngành), [cách rút mẫu](../templates/README.md). Hai doanh nghiệp giữ 0.13.0.
  - Mô hình thứ hai là cửa hàng bán lẻ: tạo từ mẫu, phát hành, chạy thử đề nghị chi, mẫu ra bản mới, phát hành lại. Không phải thêm gì vào lõi, phân hệ hay schema cho ngành này.
  - Quyết định: bản nháp vẫn lưu đầy đủ, phần khác mẫu được tính ra khi cần. Mẫu không chứa phần mềm nguồn, mã số thuế, khai báo dữ liệu cá nhân. Kịch bản trong mẫu ghi rõ con số nó giả định, nên doanh nghiệp đổi mức tiền thì kịch bản không hỏng theo.
  - Chưa khóa phần nào của mẫu. Đội BA quyết phần nào doanh nghiệp không được sửa.
  - Lỗi có từ trước, đã sửa: danh sách khác biệt bị hỏng khi khai trường tên khách trong phần mềm nguồn.
  - Giới hạn: hai mẫu chưa đối chiếu với khách thật; bán lẻ chạy bằng số liệu mẫu vì chưa có bộ nối KiotViet; chưa bấm thử trên Studio thật vì cần tài khoản của BA.
- **31/12/2026, 0.14.0, 0.15.0, 0.16.0 lên server, chỉ Studio:** trang Quy tắc, trang Luồng (vẽ, chạy thử tình huống, agent, bản đồ doanh nghiệp), và trợ lý thiết kế. [Hướng dẫn](van-hanh/khai-doanh-nghiep.md). Hai doanh nghiệp giữ 0.13.0 vì ba bản này không đổi gì ở phần của họ.
  - Quyết định: trợ lý không có đường lưu hay phát hành. Nó đưa danh sách sửa, người bấm Nhận thì lưu bằng quyền của người đó. Bản nháp đổi sau khi trợ lý đọc thì phải hỏi lại.
  - Quyết định: Studio có dịch vụ `studio-ai` riêng, nơi duy nhất giữ khóa AI và được gọi ra ngoài. Trần 20.000 đồng một câu, 1.000.000 đồng một tháng. [Cách nhập khóa](van-hanh/studio.md#trợ-lý-thiết-kế-và-khóa-ai).
  - Test đi trọn trên trình duyệt: khai doanh nghiệp, đổi mức tự duyệt bằng một câu nói, xem khác biệt, nhận, phát hành. **Chưa gọi AI thật lần nào**, và chưa bấm thử trên Studio thật vì cần tài khoản của BA.
  - Lỗi có từ trước, sửa trong 0.16.0: bấm Lưu rồi mở ngay mục khác thì khung mới bị đóng, mất chữ đang gõ.
  - Giới hạn: tên người trong câu hỏi hay tài liệu dán vào không tự che được; chạy thử luồng chỉ hỏi bảng quyết định chung, chưa hỏi bảng riêng của chi nhánh.
- **31/12/2026, 0.13.0 lên server cho cả ba:** trang Màn hình trên Studio (mẫu, tự ghép khối, xem trước bằng số mẫu), khác biệt ghi rõ trước và sau, dùng lại bản cũ phải ghi lý do. Workspace có thêm so khớp tiền về, lịch máy, bảng lệnh sản xuất, báo cáo tài chính. [Hướng dẫn](van-hanh/khai-doanh-nghiep.md). Minh Phát tập nâng trong 52 giây.
  - Có test đi trọn trên trình duyệt thật: tạo doanh nghiệp mới chỉ bằng trang web, phát hành, thêm hai người, họ thấy đúng màn hình đã khai. Bài này chạy trên máy cá nhân. Chưa bấm thử trên Studio thật, vì cần tài khoản của BA.
  - Giới hạn: màn hình so khớp và lịch máy chỉ để xem, chưa ghép, kéo thả hay nhờ AI đề xuất được; quy tắc và luồng vẫn sửa bằng file.
  - Sự cố: các lần đóng gói image làm đầy ổ máy cá nhân, Docker trên máy đó tắt từ 23:13 đêm 30/12 tới 7:24 sáng 31/12, kéo theo container của các dự án khác. Đã xóa bộ đệm build, đọc thử toàn bộ các database PostgreSQL không thấy lỗi. Từ nay kiểm tra chỗ trống trước khi đóng gói.
- **31/12/2026:** luồng 7:30 sáng của Minh Phát tập tự chạy đủ 7 đơn vị, đều xong. Đây là việc cuối còn chờ của lát 1c, trừ một lượt `test_coolify.py` sau 6/1/2027.

- **30/12/2026, 0.12.0 lên server, chỉ Studio:** thêm ba trang Kết nối, Dữ liệu gửi AI, Vai trò; lỗi nào có trang sửa thì có đường dẫn tới trang đó. [Hướng dẫn](van-hanh/khai-doanh-nghiep.md). Hai doanh nghiệp giữ 0.10.1.
  - Đã thử trên trình duyệt với bản thiết kế mẫu Minh Phát và bộ kiểm thật của máy chủ: mở từng mục rồi lưu, không mục nào bị đổi ngầm. Chưa bấm thử trên Studio thật, vì cần tài khoản của BA.
  - Giới hạn: quy tắc, luồng và màn hình vẫn sửa bằng file. Người chỉ có quyền xem vẫn thấy nút Sửa, bấm Lưu thì bị từ chối.
- **30/12/2026, 0.11.0 lên server, chỉ Studio:** BA khai tổ chức và phần mềm bằng màn hình. [Hướng dẫn](van-hanh/khai-doanh-nghiep.md). Hai doanh nghiệp giữ 0.10.1 vì bản này không đổi gì ở phần của họ; Studio sẽ hiện "có bản mới", chưa cần bấm.
  - Chưa bấm thử trên Studio thật, vì cần tài khoản của BA. Đã thử trên trình duyệt với dữ liệu giả và chạy test Docker của Studio.
- **30/12/2026, 0.10.0 rồi 0.10.1 lên server:** Studio, Minh Phát tập 51 giây, dnx 34 giây. Có trang Hỏi AI, thẻ xác nhận, bước AI trong luồng, trang quản trị khóa và ngân sách. [Hướng dẫn](van-hanh/lat-2b-ai.md), [phiếu rủi ro](van-hanh/phieu-rui-ro-ai.md).
  - Đã thử trên Minh Phát tập: hỏi tồn kho, rồi nhờ AI lập đơn, bấm xác nhận, đơn chạy tới bước chờ giao. **Chưa gọi AI thật lần nào.**
  - 0.10.1 sửa: câu trả lời tồn kho ghi "(không gửi được)" thay cho tên hàng, vì bản khai NetSuite thiếu cột mã hàng và tên hàng.
  - Test Docker chạy hai nhánh làm máy cá nhân hết RAM: 3 test hỏng, Temporal của dự án bị tắt, vài container khác tự khởi động lại. Chạy riêng thì hai test đạt, test còn lại lộ một lỗi thật của AI giả, đã sửa. Từ nay test Docker chạy một nhánh.
- **30/12/2026, 0.9.0 lên server:** Studio, Minh Phát tập 47 giây, dnx 34 giây. Quản trị bật được ghi đơn vào Odoo cho từng kết nối. [Hướng dẫn](van-hanh/lat-2b.md#phần-4-cho-ghi-đơn-thật-vào-odoo).
  - Ghi đơn đã thử với Odoo 17, 18, 19 dựng tạm, **chưa thử với Odoo của khách**. Chưa doanh nghiệp nào trên server nối Odoo, nên công tắc chưa được bật ở đâu cả.
  - Test nâng cấp với worker chết bị quá giờ một lần khi máy nặng tải, chạy riêng thì đạt.
- **30/12/2026, 0.8.0 rồi 0.8.1 lên server:** Studio, Minh Phát tập 50 giây, dnx 29 giây. Hai tài khoản thử đã chạy trọn một đơn chiết khấu 10% trên Minh Phát tập: gửi, duyệt, giao, xong.
  - Lỗi của 0.8.0: tài khoản thử thấy "Chưa ghi được" ở biểu mẫu. Sửa trong 0.8.1, có test giữ.
  - Sai sót lúc nâng cấp: bản sao lưu Studio trước 0.8.0 hỏng mà lệnh vẫn chạy tiếp. Lần đó database Studio không đổi cấu trúc, dữ liệu đã kiểm còn đủ, và đã sao lưu lại ngay sau đó. Từ nay sao lưu hỏng thì dừng.
- **30/12/2026, 0.7.0 lên server:** Studio 20 giây, dnx 50 giây, Minh Phát tập 33 giây, mỗi trang mất khoảng 8 đến 11 giây. Trang Kết nối đọc được Odoo 17, 18, 19 (thử với Odoo dựng tạm). Luồng tự động vẫn dùng nguồn mẫu, đến 0.8.0 và 0.9.0 mới nối.
  - Test Docker chạy ba nhánh cùng lúc trên máy cá nhân thì có 4 test nâng cấp quá giờ; chạy lại hai nhánh thì qua. Từ nay chạy hai nhánh.
- **30/12/2026, 0.6.0 lên server:** Studio 33 giây, dnx 30 giây, Minh Phát tập khoảng 45 giây; trang của mỗi doanh nghiệp mất khoảng 8 giây lúc thay phần mềm. Mỗi doanh nghiệp tốn khoảng 350 MB RAM, server còn 7,3 GB. Minh Phát tập đã phát hành bản có màn hình "Đơn của tôi", có sẵn ba tài khoản tạo tự động (`quan-tri-thu`, `kinh-doanh-thu`, `ke-toan-thu`, đuôi `@example.vn`) không ai giữ mật khẩu. Muốn vào xem: Studio → Minh Phát tập → Mời quản trị, rồi cấp đường dẫn mới cho hai tài khoản kia.
- **30/12/2026, 0.6.0 viết xong:** đăng nhập, màn hình chỉ xem với số liệu mẫu, trang Người dùng, nút Mời quản trị. [Hướng dẫn](van-hanh/lat-2a.md).
  - Quyết định: xác thực hai bước cho tài khoản Studio dời sang 0.7.0, vì lúc đó mới có dữ liệu thật, và nó đổi cách đăng nhập nên phải báo trước.
  - Quyết định: thử adapter Odoo với Odoo thật dựng tạm trên GitHub Actions, không dựng trên máy cá nhân hay trên server.
  - Giới hạn đã biết: tồn kho và công nợ không chia theo người; ô "quá hạn tuần trước" luôn trống; các khung nhập liệu, so khớp, bảng việc và lịch sản xuất chưa có.
- **30/12/2026:** 0.5.0 lên server cho cả ba. Bắt đầu 2a.
