# Chạy bản của khách trên server qua Coolify

Phần mềm trung tâm gọi API của Coolify để dựng, nâng cấp, sao lưu và gỡ bản chạy trên server. Người dùng vẫn bấm đúng các nút đã mô tả ở [lat-0.md](lat-0.md).

Trung tâm cài trên server theo [studio.md](studio.md). Trang này nói phần Coolify, và chỉ ra chỗ khác khi chạy trung tâm từ máy của người phát triển.

Mọi lệnh chạy từ thư mục gốc của kho, trừ khi ghi "trên server". Các chỗ `<…>` thay bằng giá trị của bạn.

## Server cần gì

- Đặt tại Việt Nam. Server ở nước khác thì không phát hành được.
- Linux, Docker từ bản 25 (bản chạy 0.5.0 cần), và Coolify **đúng phiên bản 4.7.13**, tắt tự cập nhật. Phiên bản khác thì phần mềm từ chối chạy, vì cách Coolify trả lời có thể đã đổi. Muốn lên bản Coolify mới thì chạy lại bộ test ở cuối trang trước.
- Tên miền wildcard, ví dụ `*.chay.example.vn`, trỏ về server.
- Khoảng 1,5 GB RAM là mức trần cho một bản chạy từ 0.4.0 (0.3.0 là 900 MB). Lúc rảnh dùng ít hơn nhiều, xem mục "RAM".
- Mỗi bản chạy dùng một mạng Docker. Docker cài mặc định chỉ tạo được khoảng 30 mạng, nên một server chứa **nhiều nhất khoảng 20 doanh nghiệp**, và ít hơn nếu đã có ứng dụng khác. RAM có thể hết trước, xem mục "RAM". Muốn nhiều hơn thì khai thêm `default-address-pools` trong `/etc/docker/daemon.json` và khởi động lại Docker, tức là mọi ứng dụng trên server bị ngắt trong lúc đó.

### Dọn dẹp tự động phải tắt

**Trong Server → Docker Cleanup → Advanced cleanup, "Unused volumes" phải luôn tắt.** Khách đang tạm dừng hoặc đã gỡ không có container nào chạy, nên Coolify coi dữ liệu của họ là không ai dùng và sẽ xóa.

Cũng ở trang đó, đặt "Cleanup trigger" là "Only above disk threshold" và "Disk threshold" là 99. Dọn tự động xóa container đã dừng và image, kể cả của ứng dụng khác trên server và image của phiên bản liền trước cần để lùi bản.

### Server đã có Traefik riêng

Trong Server → Proxy, chọn None, để Coolify không chiếm port 80 và 443 của Traefik đang chạy.

Bản chạy sẽ dùng Traefik có sẵn. Ghi lại ba tên trong cấu hình Traefik đó: mạng Docker, entrypoint của port 443, và cert resolver. Traefik đó phải tự chuyển `http` sang `https` cho mọi tên miền, vì bản chạy chỉ khai đường `https`.

## Chuẩn bị Coolify

Trang quản trị Coolify chỉ mở trong nội bộ server, nên vào bằng đường hầm SSH:

```bash
ssh -N -L 8000:127.0.0.1:8000 <server>
```

Để cửa sổ đó mở, vào http://localhost:8000 rồi làm lần lượt:

1. Tạo tài khoản quản trị, rồi bấm **Skip setup** ở màn hình chào. Đừng chọn "This machine": lựa chọn đó đổi proxy từ None sang Traefik của Coolify. Ai vào trang này đầu tiên sẽ là quản trị, nên làm ngay sau khi cài. Coolify chỉ cho tạo trong 10 phút sau khi khởi động; quá giờ thì chạy `docker restart coolify` trên server rồi vào lại.
2. Settings → Advanced: đặt **API access** thành Enabled.
3. Projects: tạo một dự án, ví dụ `agentic`. Môi trường `production` có sẵn.
4. Keys & Tokens → API Tokens: tạo token với đúng bốn quyền `read`, `write`, `deploy`, `delete`. **Không chọn `root` hay `read:sensitive`**: hai quyền này đọc được mật khẩu database của khách.

Lấy mã của server và dự án. Dán token rồi Enter (màn hình không hiện gì), để token không nằm trong lịch sử terminal:

```bash
read -rs TOKEN
for x in servers projects; do curl -s -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/api/v1/$x | jq -r '.[] | "\(.uuid)  \(.name)"'; done
unset TOKEN
```

## Kho image

GitHub tự đóng gói image mỗi khi có tag phiên bản, và cất ở `ghcr.io/scviethq/agentic-bussiness`. Kho code và image đều công khai, nên **server kéo về không cần đăng nhập**. Image chỉ chứa phần mềm. Không bao giờ đưa dữ liệu khách, mật khẩu hay token vào code hoặc image.

Ra một phiên bản mới:

```bash
git tag v<phiên bản> && git push origin v<phiên bản>
```

Theo dõi ở https://github.com/scviethq/agentic-bussiness/actions. Số phiên bản đã có trên kho thì bị từ chối; sửa thêm thì tăng số.

Lần đầu tiên, GitHub có thể để image ở chế độ riêng tư. Khi đó vào trang Packages của tài khoản, mở từng image `instance-api`, `instance-web`, `instance-backup`, `control-api`, `control-web` → Package settings → Change visibility → Public.

Muốn đổi sang kho riêng tư thì mỗi server phải đăng nhập bằng token classic chỉ có quyền `read:packages`, dưới tài khoản mà Coolify dùng để vào server (thường là `root`): `docker login ghcr.io -u <tài khoản>`.

## Thêm server vào phần mềm

Trung tâm nằm trên server thì chạy trong thư mục cài của nó:

```bash
docker compose exec studio-api python -m control.servers add <khóa> --name "<tên hiển thị>" --driver coolify --country VN \
  --base-domain chay.example.vn --image-prefix ghcr.io/scviethq/agentic-bussiness \
  --coolify-url <địa chỉ Coolify> --coolify-server-uuid <mã server> \
  --coolify-project-uuid <mã dự án> --coolify-environment production \
  --proxy-network <mạng> --proxy-entrypoint <entrypoint> --proxy-cert-resolver <resolver>
```

Bỏ ba tham số `--proxy-*` nếu server dùng proxy của chính Coolify. Địa chỉ Coolify tùy chỗ trung tâm chạy:

| Trung tâm chạy ở | Địa chỉ Coolify |
|---|---|
| Cùng server với Coolify | `http://coolify:8080`. Worker gọi thẳng qua mạng Docker `coolify`, không cần đường hầm |
| Server khác | Phải là `https`, vì token đi qua đó |
| Máy của người phát triển | `http://127.0.0.1:8000`, và đường hầm SSH ở trên phải luôn mở. Mất dưới hai phút thì phần mềm tự chờ, lâu hơn thì thao tác báo lỗi |

Lệnh in ra tên biến chứa token, ví dụ khóa `vn-1` là `COOLIFY_TOKEN_VN_1`. Thêm một dòng cho biến đó vào `coolify.env` theo [studio.md](studio.md#cài-lần-đầu), dùng `>>` thay cho `>` để không đè mất token của server khác, rồi `docker compose up -d --wait studio-worker`. Muốn doanh nghiệp tạo sau này đặt ở server mới thì sửa `DEFAULT_SERVER` trong `.env` rồi `docker compose up -d --wait`.

**Chạy trung tâm từ máy của người phát triển** thì thay phần đầu lệnh bằng `uv run python -m control.servers add`, và ghi cả hai biến vào `.env.control`. Ở đó giá trị token **phải nằm trong dấu nháy đơn**, vì token có dấu `|` mà terminal hiểu nhầm thành lệnh:

```bash
COOLIFY_TOKEN_VN_1='3|abc…'
```

Phần mềm không ghi token vào database, nhật ký hay thông báo lỗi. **Giữ token như giữ mật khẩu database của mọi khách:** token không đọc thẳng được mật khẩu, nhưng ai có nó thì chạy được lệnh trong container của bản chạy, tức là vẫn lấy được dữ liệu. Lộ thì xóa ngay trên Coolify và tạo cái mới.

Mỗi trung tâm dùng một Coolify riêng. Hai trung tâm dùng chung một Coolify mà có doanh nghiệp trùng tên miền con thì sẽ ghi đè lên nhau.

## Nâng cấp

Nâng cấp trung tâm trước, theo [studio.md](studio.md#nâng-cấp-trung-tâm). Sau đó bấm Nâng cấp ở một doanh nghiệp, hoặc Nâng cấp tất cả ở trang danh sách (chỉ quản trị).

Coolify luôn trả lời "đã nhận lệnh", kể cả khi việc sau đó hỏng. Vì vậy phần mềm không tin câu trả lời đó: nó hỏi thẳng bản chạy xem đã lên đúng phiên bản chưa, chờ tối đa 9 phút. Gõ sai số phiên bản, hoặc quên đẩy image, thì bản đang chạy không bị đụng tới và lý do ghi "Chưa nâng lên…".

Coolify chỉ kéo image chưa có trên server. Vì vậy kho image hỏng cũng không cản việc lùi bản hay chạy lại, miễn là image cũ còn trên server.

## Chứng chỉ https

Traefik xin chứng chỉ Let's Encrypt cho từng tên miền con, ngay lần đầu có bản chạy ở đó. Let's Encrypt giới hạn 50 chứng chỉ mới mỗi tuần cho một tên miền chính, và 5 lần xin hỏng mỗi giờ cho một địa chỉ. Đủ cho việc thêm khách bình thường. Mỗi lượt [test_coolify.py](../../tests/e2e/test_coolify.py) tạo khoảng 15 địa chỉ mới, nên **đừng chạy quá hai lượt một tuần trên tên miền đang có khách**. Muốn chạy nhiều hơn thì dùng một tên miền khác.

Một địa chỉ chỉ được cấp **5 chứng chỉ giống nhau mỗi tuần**, và lần cấp mà Traefik không tải về được cũng tính. Ngày 30/12/2026 trên server thật, Let's Encrypt cấp chứng chỉ rồi trả "Certificate not found" khi Traefik tới lấy, ba lần. Phải bấm Thử lại một lần, tới lần dựng thứ sáu mới được, sau 16 phút. Traefik không tự xin lại, chỉ xin khi dịch vụ được dựng lại, tức là khi bấm Thử lại. Xem lý do:

```bash
docker logs --since 1h <container Traefik> 2>&1 | grep "Unable to obtain ACME"
```

## Xem log

Trên Coolify: Projects → dự án → dịch vụ `biz-<tên miền con>-live` → Logs. Hoặc trên server:

```bash
docker ps -a --format '{{.Label "coolify.resourceName"}}  {{.Names}}  {{.Status}}' | grep ^biz-
docker logs --tail 100 <tên container>
```

Tên container là tên dịch vụ con kèm mã của Coolify, ví dụ `api-w4k0…`. Riêng container web mang tên doanh nghiệp, ví dụ `biz-duc-anh-live-w4k0…`, để không trùng tên với ứng dụng khác trên mạng chung của Traefik.

## RAM

Đo ngày 28/12/2026 bằng `docker stats` trên Coolify thử trong máy, ngay sau khi dựng: mỗi bản chạy dùng **110 đến 130 MB**, trong đó api 72 MB, db 29 đến 45 MB, web 9 MB, backup 1 MB. Số này gần bằng lúc chạy không qua Coolify.

Đo ngày 29/12/2026 trên server thật, lúc chạy bộ test: api 72 đến 89 MB, db 17 đến 47 MB, web 10 MB, backup 1 đến 3 MB. Khớp với số đo trong máy.

Hai số trên là của 0.3.0. Từ 0.4.0 có thêm bộ máy chạy luồng. Đo ngày 30/12/2026 trên server thật (12 nhân, 12 GB), một doanh nghiệp dùng mẫu Minh Phát:

| Lúc | RAM | CPU, tính theo một nhân |
|---|---|---|
| Vừa dựng xong, rảnh | 318 MB | 19% |
| Đang chạy 10 đơn liên tiếp | 374 MB | 61% |
| Sau 12 đơn, rảnh | **383 MB** | **20%** |
| So sánh: bản 0.3.0, rảnh sau 16 giờ | 108 MB | 15% |

Hơn nửa CPU lúc rảnh nằm ở api, nhiều khả năng do lệnh kiểm tra sức khỏe chạy 3 giây một lần. Từ 0.5.0 lệnh này chạy 30 giây một lần khi bản chạy đã lên, và Coolify giữ đúng cấu hình đó.

Đo lại cùng ngày, cùng doanh nghiệp, ngay trước và sau khi nâng lên 0.5.0:

| Lúc | RAM | CPU, tính theo một nhân |
|---|---|---|
| 0.4.0, rảnh sau 7 giờ | 319 MB | 19,5% |
| 0.5.0, rảnh, sau khi nạp file, 7 đơn thử và một lượt chạy theo lịch | **379 MB** | **8,1%** |

Nâng từ 0.4.0 lên 0.5.0 mất 43 giây, trang không mở được khoảng 13 giây, các ứng dụng khác không bị ảnh hưởng.

RAM ở bảng này đã trừ bộ nhớ đệm của Linux. `docker stats` không trừ: api của bản 0.3.0 chạy 16 giờ hiện 220 MB trên trần 256 MB, nhưng 150 MB trong đó là bộ nhớ đệm, hệ thống tự lấy lại khi cần. Muốn biết số thật thì cộng `anon` và `slab_unreclaimable` trong file `memory.stat` của container.

**Server này chứa khoảng 15 doanh nghiệp**, tính cả hai doanh nghiệp đang có, và chừa 1,5 GB cho các ứng dụng khác. Chưa đo sau nhiều ngày chạy.

Bản thân Coolify cần thêm khoảng 460 MB, đo trên server lúc chưa có bản chạy nào.

**Chưa dùng số này để báo giá.** Database còn trống và chưa có khách dùng.

## Không làm bằng tay trên Coolify

| Đừng | Vì |
|---|---|
| Bấm Delete ở một dịch vụ `biz-…` | Mất cả dữ liệu lẫn mật khẩu database. Muốn gỡ thì dùng nút Gỡ trên Studio |
| Đổi tên dịch vụ `biz-…` | Phần mềm tìm dịch vụ theo tên, đổi tên thì nó tưởng chưa có |
| Sửa Compose hay biến môi trường | Lần nâng cấp sau ghi đè |
| Bấm Force Cleanup Containers, hoặc bấm Stop mà để chọn ô dọn Docker | Dọn luôn image và container đã dừng của ứng dụng khác trên server |

## Khi có lỗi

| Lý do hiện trên Studio | Làm gì |
|---|---|
| `Worker chưa có biến môi trường COOLIFY_TOKEN_…` | Thêm biến vào `coolify.env`, chạy `docker compose up -d --wait studio-worker`, bấm Thử lại |
| `Không gọi được Coolify ở …` | Kiểm Coolify còn chạy: `docker ps --filter name=coolify` trên server. Chạy trung tâm từ máy mình thì mở lại đường hầm SSH |
| `Coolify từ chối …` kèm (401) hoặc (403) | Token sai, hết hạn hoặc thiếu quyền. Tạo token mới |
| `Coolify không đưa được phiên bản … lên` | Mở đường dẫn log ghi trong lý do. Hay gặp: số phiên bản chưa đẩy lên kho, hoặc image đang ở chế độ riêng tư |
| Studio báo "chưa có chứng chỉ https" | Chờ vài phút rồi bấm Thử lại một lần. Vẫn lỗi thì xem mục "Chứng chỉ https" trước khi bấm tiếp |
| Trình duyệt báo chứng chỉ không hợp lệ | Xem log Traefik. Thường do tên miền chưa trỏ về server hoặc đã chạm giới hạn Let's Encrypt |

## Điều đã kiểm trên Coolify 4.7.13

Kiểm ngày 28/12/2026 trên một Coolify thật dựng trong máy (`dev/coolify-lab`), và ngày 29/12/2026 trên server thật dùng chung với các ứng dụng khác.

| # | Điều cần biết | Kết quả |
|---|---|---|
| 1 | `GET /version` | Trả `4.7.13`, dạng chữ thường, không phải JSON |
| 2 | `POST /services` với Compose mã base64, `instant_deploy: false` | 201, có `uuid`. Trường mô tả không nhận dấu `:` |
| 3 | `${SERVICE_PASSWORD_64_DB}` | Coolify tự sinh, giữ nguyên qua sửa Compose, sửa biến, dừng, chạy lại |
| 4 | Token không có `read:sensitive` | Không thấy giá trị mật khẩu |
| 5 | Tên có `#`, `"`, `$`, `'`, `\n` gửi bằng `is_literal: true` | Tới bản chạy nguyên vẹn |
| 6 | `migrate` chạy xong rồi thoát | Không làm trạng thái thành lỗi |
| 7 | Đường vào | Tên miền tới đúng `web`, database không mở port, hai doanh nghiệp không nối được database của nhau |
| 8 | `restart` khi image không tồn tại | Coolify vẫn trả 200 và không báo gì. Bản đang chạy không bị đụng. Không kèm `latest=true` thì chỉ kéo image còn thiếu |
| 9 | Chạy lệnh trong container qua `scheduled-tasks` | **Khác dự kiến:** không có `read:sensitive` thì chỉ biết thành công hay hỏng, không đọc được kết quả |
| 10 | `stop?docker_cleanup=false` rồi `start` | Dữ liệu còn nguyên |
| 11 | `DELETE` kèm `delete_volumes=true` | Volume mất sau khoảng 2 giây. API không báo lúc nào xong |
| 12 | Gọi quá 200 lần mỗi phút | Trả 429. Phần mềm tự chờ rồi gọi tiếp |
| 13 | Lệnh trong `scheduled-tasks` dài quá 255 ký tự | Trả 500, không nói lý do. Phần mềm chặn trước khi gửi |
| 14 | Trạng thái dịch vụ | **Có thể cũ tới một phút.** Coolify từng báo "đã dừng" khi trang vẫn mở được. Phần mềm kiểm thêm bằng cách mở chính trang đó |
| 15 | Chứng chỉ cho tên miền con mới | Có sau khoảng 20 đến 30 giây. Trong lúc đó trang chưa mở được. Coolify có lúc còn báo `degraded` gần 40 giây sau khi trang đã chạy, nên phần mềm chờ tới 150 giây trước khi kết luận một bản mới bị hỏng |

Vì dòng 9, kết quả lệnh được ghi vào một file tên ngẫu nhiên 64 ký tự, đọc qua `https://<bản chạy>/internal/results/<tên>`. File chỉ có tên và dung lượng bản sao lưu hoặc mã lỗi, không có dữ liệu khách. File cũ hơn một giờ bị xóa ở lần chạy lệnh kế tiếp.

Coolify đưa mọi biến môi trường của một dịch vụ vào tất cả container của dịch vụ đó. Vì vậy container `web` cũng có mật khẩu database của chính doanh nghiệp ấy. Mật khẩu này không ra khỏi server và không dùng được cho doanh nghiệp khác.

## Chạy test trên Coolify

Trên máy này, không cần server:

```bash
dev/coolify-lab/lab.sh up
bundle/build.sh test && uv run python -c 'import runpy; runpy.run_path("bundle/tests/broken_images.py")["build"]()'
dev/coolify-lab/lab.sh images
. .runtime/coolify-lab/env.sh
uv run pytest -q -m coolify -n 3 --dist loadgroup tests/e2e/test_coolify.py
dev/coolify-lab/lab.sh down
```

Trên server thật thì đặt các biến `COOLIFY_TEST_*` ghi ở đầu [test_coolify.py](../../tests/e2e/test_coolify.py), và đẩy tag `thu-<số>` để GitHub đóng gói image `test`, `next`, `next-broken` trước. Coolify chỉ kéo image còn thiếu, nên chạy lại với code mới thì xóa ba image đó trên server. Test chỉ tạo và xóa dịch vụ có tên bắt đầu bằng `biz-e2e-`.
