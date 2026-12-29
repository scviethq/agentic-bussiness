# Lát 0c: Studio trên server, mỗi BA một tài khoản — kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Phạm vi:** lát 0c của [lộ trình](../../../thiet-ke-chi-tiet.md). Lát 0b đã xong, cả phần chạy trên server thật.

**Mục tiêu:** BA mở `https://studio.ceverp.io.vn` từ máy của mình, đăng nhập bằng tài khoản riêng, và làm trọn bài thực hành tạo doanh nghiệp thử. Tắt máy Mac không ảnh hưởng gì.

**Kiến trúc:** Trung tâm quản lý (api, worker, Temporal, database, trang Studio) thành một gói Docker Compose chạy trên tino2, đứng sau Traefik có sẵn. Worker gọi Coolify qua mạng Docker nội bộ của server, không còn đường hầm SSH. Token quản trị dùng chung được thay bằng tài khoản, phiên đăng nhập bằng cookie, và quyền theo từng doanh nghiệp.

**Công nghệ:** Như lát 0b. Thêm image `temporalio/server` và `temporalio/admin-tools` 1.33.0. Không thêm thư viện Python hay JavaScript nào: băm mật khẩu bằng `hashlib.scrypt` có sẵn.

**Spec:** [thiet-ke-chi-tiet.md](../../../thiet-ke-chi-tiet.md) dòng G2 (chỉ BA của đội dùng Studio, quyền cấp theo từng business), mục 12 (`identity`, `audit`), mục 13. Các quyết định dưới đây bổ sung cho spec.

## Quyết định cần bạn xem

1. **Đăng nhập bằng email và mật khẩu.** Quản trị tạo tài khoản, Studio đưa ra một đường dẫn đặt mật khẩu để gửi cho BA qua Zalo hoặc chat. Đường dẫn dùng một lần, hết hạn sau 72 giờ. Hệ thống không gửi email. Quên mật khẩu thì quản trị tạo đường dẫn mới.
2. **BA chỉ thấy doanh nghiệp do mình tạo hoặc được thêm vào.** Quản trị thấy tất cả. "Xóa hẳn" và "Nâng cấp tất cả" chỉ quản trị bấm được.
3. **Đợt này chưa có xác thực hai bước.** Phải có trước lát 2a, là lúc có dữ liệu thật của khách.
4. **Bỏ hẳn token quản trị chung,** cả khi chạy trên máy phát triển. Mỗi dòng nhật ký ghi đúng người làm.
5. **Trung tâm chạy bằng Docker Compose riêng, không đặt trong Coolify.** Nó điều khiển Coolify; nếu nằm trong đó thì Coolify hỏng là mất luôn chỗ để sửa.
6. **Sao lưu của trung tâm vẫn nằm trên tino2.** File cấu hình có khóa ký phải được bạn chép thêm một bản vào nơi giữ mật khẩu. Mất khóa này thì không gửi được bản phát hành mới tới các doanh nghiệp đang chạy.

**Ngoài kế hoạch này:** xác thực hai bước, đăng nhập bằng Google, gửi email, sao lưu ra ngoài server, chia quyền sửa / phát hành / vận hành trên giao diện (CSDL đã có ba cột, đợt này luôn cấp cả ba), hai BA cùng sửa một bản nháp.

## Điều đã kiểm chứng ngày 29/12/2026

| Điều | Kết quả |
|---|---|
| Container trên tino2, mạng `coolify`, gọi `http://coolify:8080/api/v1/version` | Tới được, 0,07 giây (401 vì không kèm token) |
| Cũng container đó gọi `https://ceverp.io.vn` | 200, 0,09 giây. Worker kiểm được trang của doanh nghiệp từ trong server |
| `temporalio/auto-setup` | Nhà phát hành đã ngừng. Cách được khuyên: `temporalio/server` kèm `temporalio/admin-tools` |
| Temporal 1.33.0 với PostgreSQL 17 | Chạy. Bắt buộc đặt `DYNAMIC_CONFIG_FILE_PATH=/dev/null`, thiếu thì server thoát ngay |
| Giết Temporal và database khi một workflow đang chạy, rồi `up` lại | Workflow còn nguyên sau 6 giây. Bước dựng schema chạy lại không hỏng dữ liệu |
| RAM lúc rảnh | Temporal 82 MB, PostgreSQL chứa cả ba database 99 MB |
| `scrypt` N=32768, r=8, p=3 | 320 ms trên tino2, 153 ms trên Mac. Dùng khoảng 32 MB trong lúc băm |
| `studio.ceverp.io.vn` | Đã trỏ về tino2 |

## Ràng buộc chung

- Giữ mọi ràng buộc của kế hoạch [0a](2026-12-22-lat-0-cap-phat.md) và [0b](2026-12-27-lat-0b-van-hanh-va-coolify.md), trừ quy định về `CONTROL_ADMIN_TOKEN`.
- Kho code công khai: không mật khẩu, token, địa chỉ email thật hay IP trong code, test, tài liệu và image.
- Không đụng tới các ứng dụng khác trên tino2, cấu hình Traefik và Coolify. Proxy và dọn dẹp của Coolify vẫn tắt.
- Mật khẩu: 12 đến 200 ký tự, chuẩn hóa NFC trước khi băm, không được chứa phần đứng trước `@` của email. Không đòi ký tự đặc biệt.
- Email: bỏ khoảng trắng hai đầu và đổi thành chữ thường trước khi lưu và khi so.
- Token phiên và token đường dẫn: 32 byte ngẫu nhiên. CSDL chỉ lưu SHA-256 của chúng.
- Phiên: hết hạn sau 12 giờ không dùng, tối đa 7 ngày. `last_seen_at` cập nhật nhiều nhất mỗi phút một lần.
- Cookie khi `STUDIO_ORIGIN` là https: `__Host-studio`, `HttpOnly; Secure; SameSite=Strict; Path=/`. Khi là `http://localhost…`: `studio`, bỏ `Secure`. Địa chỉ http khác bị từ chối lúc khởi động.
- **Mọi lệnh khác GET phải có header `Origin` đúng bằng `STUDIO_ORIGIN`,** sai hoặc thiếu thì 403. Các doanh nghiệp nằm ở `*.ceverp.io.vn` nên trình duyệt coi là cùng một site với Studio, `SameSite` không chặn được.
- Sai quá 5 lần cho một cặp email và IP, hoặc 30 lần cho một IP, trong 15 phút thì trả 429. Đếm trong bộ nhớ của api, vì api chỉ chạy một tiến trình.
- Mật khẩu, token phiên và token đường dẫn không vào log, nhật ký thao tác hay câu báo lỗi.

## Bảng quyền

| Việc | Người ngoài | BA không tham gia | BA tham gia | Quản trị |
|---|---|---|---|---|
| Đăng nhập, đặt mật khẩu, `/api/health` | được | được | được | được |
| Danh mục, danh sách server, tạo doanh nghiệp | 401 | được | được | được |
| Xem một doanh nghiệp | 401 | 404 | được | được |
| Phát hành, thử lại, tạm dừng, chạy lại, nâng cấp, sao lưu, khôi phục, gỡ, dựng lại | 401 | 404 | được | được |
| Sửa danh sách người tham gia | 401 | 404 | được | được |
| Xóa hẳn, nâng cấp tất cả, quản lý tài khoản | 401 | 403 (xóa hẳn: 404) | 403 | được |

404 dùng đúng câu "Không có doanh nghiệp này", giống hệt khi doanh nghiệp không tồn tại.

## Các file

| File | Trách nhiệm |
|---|---|
| `control/src/control/accounts.py` | Băm mật khẩu, đường dẫn đặt mật khẩu, phiên. Không biết gì về HTTP |
| `control/src/control/users.py` | Lệnh `python -m control.users`, để tạo quản trị đầu tiên và cứu khi mất đường vào |
| `control/src/control/auth_api.py` | Đăng nhập, đăng xuất, `me`, đặt mật khẩu, tài khoản. Chặn thử mật khẩu |
| `control/src/control/api_common.py` | `require_user`, `require_admin`, kiểm `Origin`, `load_business` có kiểm quyền |
| `control/src/control/migrate.py`, `new_env.py` | Đưa CSDL lên bản mới; sinh file cấu hình lần đầu |
| `control/Dockerfile`, `web/studio/Dockerfile`, `web/studio/nginx.conf` | Image `control-api` (api, worker, migrate, các lệnh) và `control-web` |
| `deploy/studio/compose.yaml`, `deploy/studio/build.sh` | Gói chạy trên server |
| `web/studio/src/pages/{Login,SetPassword,Accounts,Members}.tsx` | Bốn màn hình mới. Bỏ `TokenGate` |
| `docs/van-hanh/studio.md` | Cài, nâng cấp, lùi, khôi phục, thêm người |

## Review Focus

- Trang của một doanh nghiệp gửi lệnh sang Studio bằng cookie của BA đang đăng nhập → 403, không có gì thay đổi. (Task 2)
- Mật khẩu có dấu gõ trên Mac (NFD) rồi đăng nhập trên Windows (NFC) → vào được. (Task 1)
- Ứng dụng chat tự mở đường dẫn đặt mật khẩu để xem trước → đường dẫn vẫn dùng được; chỉ lúc bấm nút mới tính là đã dùng. (Task 2 và 4)
- BA bị khóa tài khoản khi đang mở trang → lần gọi kế tiếp trả 401 và về màn hình đăng nhập. (Task 3 và 4)
- Trung tâm khởi động lại đúng lúc đang tạo doanh nghiệp → việc làm tiếp tới xong, không kẹt ở "Đang tạo". (Task 6)

---

### Task 1: Tài khoản, mật khẩu và phiên

**Files:**
- Create: `control/src/control/accounts.py`, `control/src/control/users.py`, `control/migrations/versions/0004_accounts.py`
- Modify: `control/src/control/models.py`, `control/tests/conftest.py` (dọn bảng mới)
- Test: `control/tests/test_accounts.py`, `control/tests/test_users_cli.py`

**Interfaces — Produces:**
- `identity.user` thêm `password_hash text`, `is_admin bool NOT NULL DEFAULT false`, `created_at timestamptz NOT NULL DEFAULT now()`; CHECK `email = lower(email)`. Migration đổi email cũ thành chữ thường.
- `identity.session(token_hash text PK, user_id uuid FK, created_at, last_seen_at)`, `identity.password_link(token_hash text PK, user_id uuid FK, expires_at, used_at)`.
- `clean_email(raw: str) -> str`, raise `ValueError` câu tiếng Việt khi sai dạng
- `check_password_rules(password: str, email: str) -> None`, raise `ValueError`
- `hash_password(password: str) -> str`, dạng `scrypt$32768$8$3$<muối b64>$<băm b64>`
- `verify_password(password: str, stored: str | None) -> bool`; `stored=None` vẫn băm một lần để thời gian như nhau
- `issue_link(session, user, *, hours: int = 72) -> str`, hủy các đường dẫn chưa dùng trước đó của người này
- `redeem_link(session, token: str, password: str) -> User | None`, đặt mật khẩu, đánh dấu đã dùng, xóa mọi phiên cũ
- `open_session(session, user) -> str`, `session_user(session, token: str, now: datetime) -> User | None`, `close_sessions(session, *, user=None, token=None) -> None`
- Lệnh: `python -m control.users invite <email> [--name TÊN] [--admin]` in đường dẫn `<STUDIO_ORIGIN>/#/dat-mat-khau/<token>`; `list`; `disable <email>`

- [ ] **Bước 1: Viết test chưa đạt.** Hàm nhận `now` làm tham số nên test không phải chờ.

```python
def test_password_is_the_same_on_mac_and_windows():
    stored = hash_password(unicodedata.normalize("NFD", "Đường vào Studio"))
    assert verify_password(unicodedata.normalize("NFC", "Đường vào Studio"), stored)

def test_wrong_or_missing_password():
    assert not verify_password("sai mật khẩu rồi", hash_password("mật khẩu đúng đây"))
    assert not verify_password("gì cũng được", None)

@pytest.mark.parametrize("password", ["ngắn quá", "a" * 201, "lan.nguyen-2026!"])
def test_weak_passwords_refused(password):
    with pytest.raises(ValueError):
        check_password_rules(password, "lan.nguyen@example.vn")

def test_link_works_once_and_closes_old_sessions(session, user):
    old, token = open_session(session, user), issue_link(session, user)
    assert redeem_link(session, token, "mật khẩu mới của Lan") == user
    assert redeem_link(session, token, "kẻ khác đặt lại nhé") is None
    assert session_user(session, old, NOW) is None

def test_new_link_cancels_the_previous_one(session, user):
    first = issue_link(session, user); issue_link(session, user)
    assert redeem_link(session, first, "mật khẩu mới của Lan") is None

def test_link_expires_after_72_hours(session, user, age_links): ...      # age_links(73) -> None
def test_session_expires_idle_12h_and_absolute_7d(session, user): ...    # ba mốc: 11h59 còn, 12h01 hết, dùng đều vẫn hết ở 7 ngày
def test_disabled_user_has_no_session(session, user): ...
def test_tokens_are_not_stored_in_clear(session, user): ...              # không cột nào chứa token đã trả
def test_same_person_with_capital_letters(cli): ...                      # invite "Lan@Example.VN " rồi "lan@example.vn" -> một tài khoản
def test_invite_again_gives_a_new_link_and_keeps_admin(cli): ...
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest control/tests/test_accounts.py control/tests/test_users_cli.py -q`
- [ ] **Bước 3: Viết migration, `accounts.py`, `users.py`.** So băm bằng `secrets.compare_digest`. `hashlib.scrypt` cần `maxmem=2**26`. `redeem_link` khóa dòng bằng `SELECT … FOR UPDATE` để hai lần bấm cùng lúc chỉ một lần được.
- [ ] **Bước 4: Chạy lại, thấy PASS.** Thêm test migration trên database rỗng và database đang ở 0003 có sẵn một dòng `user`.
- [ ] **Bước 5: Commit.** `feat(control): accounts, password links and sessions`

### Task 2: Đăng nhập thay cho token chung

**Files:**
- Create: `control/src/control/auth_api.py`
- Modify: `control/src/control/{api,api_common,lifecycle_api,settings}.py`, `control/tests/conftest.py`, `tests/e2e/conftest.py`, `control/tests/test_{settings,businesses_api,publish_api}.py`
- Test: `control/tests/test_auth_api.py`

**Interfaces:**
- Consumes: mọi hàm của Task 1.
- Produces:
  - `Settings.studio_origin: str = "http://localhost:5173"`. Bỏ `control_admin_token`, `bootstrap_admin_email` và `ensure_bootstrap_admin`.
  - `CurrentUser = Annotated[User, Depends(require_user)]`, `Admin = Annotated[User, Depends(require_admin)]`; `Actor` vẫn là `str`, bằng `user.email`.
  - `POST /api/login {email, password}` → 200 `{email, name, is_admin}` kèm cookie; sai thì 401 "Email hoặc mật khẩu không đúng", cùng một câu cho email lạ, tài khoản khóa và chưa đặt mật khẩu.
  - `POST /api/logout` → 204; `GET /api/me`; `POST /api/password {token, password}` → 200 và đăng nhập luôn, đường dẫn hỏng → 410 "Đường dẫn đã dùng hoặc hết hạn, hãy xin quản trị đường dẫn mới".
  - `GET /api/health` → `{"status": "ok"}`, có hỏi CSDL, không cần đăng nhập.
  - Nhật ký: `user.login`, `user.login_failed` (chỉ có email, không có mật khẩu), `user.password_set`.
  - Fixture test: `client` là quản trị đã đăng nhập, `login_as(email, admin=False) -> TestClient`.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_login_sets_a_locked_down_cookie(raw_client_https, user_with_password):
    r = raw_client_https.post("/api/login", json={"email": " LAN@example.vn", "password": PASSWORD}, headers=ORIGIN)
    cookie = r.headers["set-cookie"].lower()
    assert r.status_code == 200 and cookie.startswith("__host-studio=")
    assert all(x in cookie for x in ("httponly", "secure", "samesite=strict", "path=/")) and "domain=" not in cookie

@pytest.mark.parametrize("origin", [None, "https://thu-lan.ceverp.example", "null"])
def test_orders_from_another_site_are_refused(client, business, origin, starter):
    r = client.post(f"/api/businesses/{business['slug']}/publish", headers={"Origin": origin} if origin else {})
    assert r.status_code == 403 and starter.started == []

def test_every_route_needs_login_except_the_open_ones(raw_client):
    OPEN = {("POST", "/api/login"), ("POST", "/api/password"), ("GET", "/api/health")}
    for route in raw_client.app.routes: ...   # mọi route /api còn lại trả 401 khi không có cookie

def test_same_answer_for_unknown_locked_and_unset(raw_client): ...
def test_sixth_wrong_password_is_429_even_if_right(raw_client): ...      # và 429 không áp cho IP khác
def test_opening_the_link_does_not_use_it(raw_client, link): ...         # GET mọi đường dẫn /api với token không làm mất hiệu lực
def test_password_never_in_log_or_audit(raw_client, caplog, session): ...
def test_no_api_docs_pages(raw_client): ...                              # /docs, /redoc, /openapi.json -> 404
@pytest.mark.parametrize("bad", ["http://studio.example.vn", "https://studio.example.vn/", ""])
def test_unsafe_origin_setting_refused(bad): ...
```

- [ ] **Bước 2: Chạy, thấy FAIL. Bước 3: Viết code.** Địa chỉ người gọi lấy từ `X-Real-IP` vì api chỉ nghe trong mạng riêng sau nginx. Kiểm `Origin` ở một dependency chung của mọi router, trước khi đọc CSDL.
- [ ] **Bước 4: PASS, cả bộ nhanh và `uv run pytest -m e2e`.** Test e2e tạo người dùng thẳng trong CSDL rồi đăng nhập qua HTTP như BA.
- [ ] **Bước 5: Commit.** `feat(control)!: personal logins replace the shared admin token`

### Task 3: Quyền theo doanh nghiệp, quản lý tài khoản

**Files:**
- Modify: `control/src/control/{api_common,api,lifecycle_api,auth_api}.py`
- Test: `control/tests/test_permissions.py`

**Interfaces — Produces:**
- `load_business(session, slug, user: User, right: Literal["edit", "publish", "operate"] | None = None) -> Business`
- `GET /api/users` → `[{id, email, name, is_admin, active, has_password}]`; `POST /api/users {email, name, is_admin}` → 201 `{user, link}`; `POST /api/users/{id}/link` → `{link}`; `PATCH /api/users/{id} {active}`. Chỉ quản trị.
- `GET /api/businesses/{slug}/members` → `[{email, name}]`; `PUT /api/businesses/{slug}/members {emails}` → danh sách mới, cấp đủ ba quyền. Email chưa có tài khoản → 422 nêu rõ email nào.
- `BusinessOut` thêm `can_purge: bool`.

- [ ] **Bước 1: Viết test chưa đạt.** Một test chạy hết Bảng quyền ở trên: tham số là (việc, vai) → mã trả về. Danh sách việc lấy từ `app.routes`, nên thêm route mới mà quên khai quyền thì test hỏng.

```python
def test_ba_sees_only_own_businesses(login_as):
    lan, minh = login_as("lan@example.vn"), login_as("minh@example.vn")
    create(lan, "thu-lan")
    assert [b["slug"] for b in minh.get("/api/businesses").json()] == []
    assert minh.get("/api/businesses/thu-lan").json() == minh.get("/api/businesses/khong-co").json()

def test_added_member_can_work_and_removed_member_cannot(login_as): ...
def test_cannot_remove_everyone(login_as): ...                # danh sách rỗng -> 422
def test_disabled_user_is_out_at_once(client, login_as): ...  # phiên đang mở trả 401 ngay lần gọi sau
def test_last_admin_cannot_be_disabled(client): ...           # 409
def test_audit_names_the_person(login_as, session): ...
```

- [ ] **Bước 2: FAIL. Bước 3: Viết code. Bước 4: PASS. Commit.** `feat(control): rights per business and account management`

### Task 4: Màn hình đăng nhập, tài khoản, người tham gia

**Files:**
- Create: `web/studio/src/pages/{Login,SetPassword,Accounts,Members}.tsx` và test đi kèm
- Modify: `web/studio/src/{App,api,testing}.ts*`, `pages/{BusinessList,BusinessDetail,InstanceActions}.tsx`
- Delete: `web/studio/src/pages/TokenGate.tsx`, `TokenGate.test.tsx`

**Interfaces:**
- Consumes: API của Task 2 và 3. Cookie tự đi kèm, giao diện không giữ token nào.
- Produces: đường dẫn `#/dat-mat-khau/<token>`, `#/tai-khoan`. Token nằm sau dấu `#` nên không tới server và không vào log của Traefik.

Chữ trên màn hình:

| Chỗ | Chữ |
|---|---|
| Đăng nhập | "Studio", "Email", "Mật khẩu", nút "Đăng nhập", dòng "Quên mật khẩu? Nhắn quản trị để nhận đường dẫn mới." |
| Đặt mật khẩu | "Đặt mật khẩu", "Mật khẩu mới", "Gõ lại mật khẩu", "Ít nhất 12 ký tự. Một câu dễ nhớ là tốt nhất.", nút "Lưu và vào Studio" |
| Đầu mọi trang | Tên hoặc email, "Tài khoản" (chỉ quản trị), "Đăng xuất" |
| Tài khoản | "Thêm người", cột Tên, Email, Vai trò (Quản trị, BA), Trạng thái (Đang dùng, Chưa đặt mật khẩu, Đã khóa), nút "Đường dẫn mới", "Khóa", "Mở khóa" |
| Sau khi thêm | "Gửi đường dẫn này cho Lan. Dùng một lần, hết hạn sau 72 giờ.", nút "Chép" |
| Chi tiết doanh nghiệp | "Người tham gia", ô email, "Thêm", "Bỏ" |
| Hết phiên | "Phiên đã hết, hãy đăng nhập lại." rồi quay về đúng trang đang xem |

- [ ] **Bước 1: Viết test chưa đạt.** Đăng nhập đúng, sai và 429; hai mật khẩu không khớp thì không gửi; mở `#/dat-mat-khau/x` **không gọi API nào** cho tới khi bấm nút; 401 giữa chừng về đăng nhập rồi trở lại `#/b/thu-lan`; BA không thấy "Tài khoản", "Xóa hẳn", "Nâng cấp tất cả"; sau khi đặt mật khẩu, địa chỉ trên trình duyệt không còn token.
- [ ] **Bước 2: FAIL. Bước 3: Viết code.** Ô mật khẩu đặt `autocomplete` là `current-password` hoặc `new-password`, ô email là `username`, để trình duyệt nhớ giúp.
- [ ] **Bước 4: PASS.** `pnpm -C web/studio test --run` và `build`, rồi mở Studio thật trên máy, đi hết các màn hình bằng hai tài khoản.
- [ ] **Bước 5: Commit.** `feat(studio): login, accounts and members`

### Task 5: Worker nói chuyện với Coolify từ trong server

**Files:**
- Modify: `control/src/control/servers.py`, `control/src/control/api.py` (`RESERVED_SLUGS`)
- Test: `control/tests/test_servers.py`, `control/tests/test_businesses_api.py`

**Interfaces — Produces:**
- `--coolify-url` nhận thêm `http://<tên>:<port>` khi tên không có dấu chấm, vì đó là tên trong mạng Docker, token không ra khỏi server. `http://` kèm tên miền hoặc IP khác vẫn bị từ chối.
- `python -m control.servers remove <khóa>`: từ chối khi còn doanh nghiệp trên đó. Dùng để bỏ `local` trên server, để BA không phải chọn server.
- `RESERVED_SLUGS` thêm `coolify`, `traefik`. `coolify.ceverp.io.vn` đang có thật; một doanh nghiệp mang tên đó sẽ giành đường vào.

- [ ] **Bước 1: Test.** `http://coolify:8080` được; `http://coolify.example.vn`, `http://10.0.0.5:8080`, `http://user@coolify:8080` bị từ chối; xóa server còn doanh nghiệp bị từ chối; slug `coolify` trả 422.
- [ ] **Bước 2: FAIL. Bước 3: Viết code. Bước 4: PASS. Commit.** `feat(control): reach Coolify over the server's own network`

### Task 6: Gói chạy trên server

**Files:**
- Create: `control/Dockerfile`, `control/Dockerfile.dockerignore`, `control/src/control/migrate.py`, `control/src/control/new_env.py`, `web/studio/{Dockerfile,nginx.conf}`, `deploy/studio/{compose.yaml,build.sh}`
- Modify: `.github/workflows/images.yml`
- Test: `control/tests/test_migrate.py`, `tests/e2e/test_studio_stack.py`

**Interfaces — Produces:**
- Image `{prefix}/control-api:{version}` và `control-web:{version}`. `BUNDLE_VERSION` nằm sẵn trong `control-api` và bằng chính `{version}`, nên nâng trung tâm là nút "Nâng cấp" của các doanh nghiệp bật lên.
- Tag `v*` đóng gói image của bản chạy trước, trung tâm sau: có `control-api` trên kho nghĩa là đủ hết.
- `python -m control.new_env --origin https://…` in ra nội dung `.env`: `STUDIO_VERSION`, `STUDIO_ORIGIN`, `STUDIO_HOST`, `DB_PASSWORD`, cặp khóa ký, `DEFAULT_SERVER`, ba tên của Traefik.
- `control.migrate`: như `instance_api.migrate`, gặp phiên bản CSDL mới hơn image thì giữ nguyên và thoát 0, nhờ vậy lùi bản được.

Dịch vụ trong `deploy/studio/compose.yaml`, dự án tên `studio`:

| Dịch vụ | Mạng | Ghi chú |
|---|---|---|
| `studio-web` | `traefik_web`, `inner` | Nhãn Traefik cho `STUDIO_HOST`. Không đặt tên `web`, vì tên dịch vụ là bí danh trên mạng chung |
| `api` | `inner` | Một tiến trình uvicorn, không mở port ra ngoài |
| `worker` | `inner`, `coolify` | Chỉ dịch vụ này có `COOLIFY_TOKEN_TINO2`. Cả hai mạng ngoài đều khai `external` |
| `migrate` | `inner` | Chạy một lần rồi thoát |
| `db` | `inner` | PostgreSQL 17, ba database: `control`, `temporal`, `temporal_visibility` |
| `temporal-setup`, `temporal`, `temporal-namespace` | `inner` | 1.33.0, như đã kiểm chứng. Giữ lịch sử 72 giờ. Không mở giao diện Temporal ra ngoài |
| `backup` | `inner` | Dùng lại image `instance-backup`, sao lưu database `control` hằng ngày |

nginx: chỉ chuyển `/api/`; file có mã băm trong tên thì lưu lâu, `index.html` thì `no-cache`; header `Content-Security-Policy: default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`, `Strict-Transport-Security: max-age=31536000` (không `includeSubDomains`, vì tên miền gốc còn ứng dụng khác), `X-Content-Type-Options`, `Referrer-Policy: no-referrer`. `X-Real-IP` lấy từ Traefik.

- [ ] **Bước 1: Viết test chưa đạt.** `test_studio_stack.py` dựng đúng gói này trên máy bằng một file ghi đè (bỏ hai mạng ngoài, mở port nội bộ), marker `e2e`:
  - Đăng nhập qua nginx bằng đường dẫn do `control.users invite` in ra.
  - `docker exec` vào `studio-web`: không nối được `db:5432` bằng tên từ mạng `traefik_web`; `api` không có nhãn Traefik.
  - Giết `temporal`, `worker` và `db` khi có một workflow đang chờ, `up` lại: workflow còn đó và chạy tới xong.
  - Trong image `control-api` không có `.env`, `.git`, `tests`; `docker inspect` không thấy token hay khóa ở `api` và `studio-web` ngoài những biến chúng cần.
- [ ] **Bước 2: FAIL. Bước 3: Viết code. Bước 4: PASS.**
- [ ] **Bước 5: Đo RAM cả gói lúc rảnh,** ghi vào `studio.md`. Đặt `mem_limit` gấp ba số đo.
- [ ] **Bước 6: Commit.** `feat(deploy): Studio as one Compose package`

### Task 7: Đưa lên tino2

Cần bạn trước khi làm: email của quản trị đầu tiên. Mọi thứ khác đã có.

- [ ] **Bước 1: Phát hành.** Đẩy tag `v0.3.0`, chờ GitHub đóng gói, kiểm năm image tải được mà không cần đăng nhập.
- [ ] **Bước 2: Ghi lại hiện trạng server.** Thời điểm khởi động của mọi container và mã trả về của các trang đang có, để so ở Bước 6.
- [ ] **Bước 3: Cài.** Thư mục `/opt/agentic-studio`, quyền 700. Sinh `.env` ngay trên server bằng `control.new_env`, quyền 600. Token Coolify chép từ `.env.coolify` trên Mac qua đường ống SSH, không hiện lên màn hình. `docker compose up -d --wait`.
- [ ] **Bước 4: Khai server.** `control.servers add tino2 …` với `--coolify-url http://coolify:8080` và ba tên của Traefik, đặt `DEFAULT_SERVER=tino2`, rồi `control.servers remove local`.
- [ ] **Bước 5: Thử như một BA** bằng Playwright trên `https://studio.ceverp.io.vn`, với hai tài khoản thử: làm trọn 9 bước của bài hướng dẫn; tài khoản thứ hai không thấy doanh nghiệp của tài khoản thứ nhất; `docker restart` worker giữa lúc "Đang tạo" thì vẫn tạo xong. Kiểm IP trong log của api là IP thật của người gọi, không phải IP của Docker; nếu không, giới hạn theo IP sẽ khóa nhầm cả đội.
- [ ] **Bước 6: Kiểm phần còn lại của server.** Không container cũ nào bị khởi động lại, các trang cũ trả lời như trước, RAM còn trống được ghi lại.
- [ ] **Bước 7: Tập khôi phục.** Lấy một bản sao lưu của trung tâm, dựng vào một database tạm, đếm số doanh nghiệp khớp.
- [ ] **Bước 8: Dọn dữ liệu thử,** để BA bắt đầu với danh sách trống. Xóa dịch vụ của doanh nghiệp thử bằng `destroy(remove_data=True)` của driver, rồi dựng lại database `control` từ đầu và khai lại server, vì bảng nhật ký không cho xóa từng dòng. Chỉ làm khi trong đó chưa có gì ngoài dữ liệu thử. Tạo đường dẫn cho quản trị thật và đưa cho bạn.

### Task 8: Tài liệu

**Files:**
- Create: `docs/van-hanh/studio.md`
- Modify: `docs/van-hanh/lat-0.md`, `docs/van-hanh/coolify.md`, `thiet-ke-chi-tiet.md` (mục 12 và 16)

- [ ] **Bước 1: `studio.md`.** Thêm và khóa người, quên mật khẩu, cứu khi mất mọi tài khoản quản trị (`control.users invite … --admin` trên server), nâng cấp, lùi bản, khôi phục, đổi token Coolify. Mọi lệnh trong đó đã chạy thật ở Task 7.
- [ ] **Bước 2: Sửa tài liệu cho BA** ("Hướng dẫn BA: tạo doanh nghiệp thử trên Studio", nằm ngoài kho code): địa chỉ thật, đăng nhập bằng email thay cho token, bỏ cảnh báo "ai cũng thấy và gỡ được mọi doanh nghiệp", thay ảnh màn hình đăng nhập.
- [ ] **Bước 3: Chạy toàn bộ test. Commit.** `docs: running Studio on the server`

---

## Xong khi

| Điều kiện | Kiểm ở |
|---|---|
| BA mở được Studio từ máy của mình bằng tài khoản riêng | Task 7, bước 5 |
| Tắt máy Mac, Studio và mọi thao tác vẫn chạy | Task 7, bước 5: không còn tiến trình nào trên Mac tham gia |
| BA này không thấy doanh nghiệp của BA kia | Task 3 và Task 7 |
| Khởi động lại giữa chừng không làm kẹt việc | Task 6 và Task 7 |
| Khôi phục được database của trung tâm | Task 7, bước 7 |
| Các ứng dụng khác trên tino2 không bị ảnh hưởng | Task 7, bước 6 |
