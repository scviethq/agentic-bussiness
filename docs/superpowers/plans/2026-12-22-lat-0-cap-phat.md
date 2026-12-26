# Lát 0: cấp phát bản chạy cho từng business — kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Phạm vi:** lát 0a của [lộ trình](../../../thiet-ke-chi-tiet.md).

**Mục tiêu:** Tạo một business trên Studio, bấm phát hành. Trên máy phát triển sẽ có một bản chạy riêng gồm web, api, PostgreSQL và sao lưu, có port riêng và CSDL riêng.

**Kiến trúc:** Trung tâm quản lý (`control`) gồm FastAPI, CSDL quản lý và một worker Temporal chạy workflow cấp phát. Workflow gọi driver `LocalComposeDriver` để dựng gói `bundle/`, một dự án Docker Compose cho mỗi bản chạy. Trung tâm ký bản phát hành bằng Ed25519 rồi đẩy sang bản chạy; mỗi lần gửi có chữ ký và số thứ tự `seq` riêng; bản chạy kiểm chữ ký và lưu bản sao. Trung tâm không đọc CSDL bản chạy và không giữ mật khẩu của nó.

**Công nghệ:** Python 3.12, uv workspace, FastAPI, SQLAlchemy 2, Alembic, psycopg 3, temporalio, cryptography, httpx, pytest, pytest-asyncio. PostgreSQL 17, nginx, Docker Compose v2. React, TypeScript, Vite, pnpm, react-router, Vitest, Testing Library.

**Spec:** `docs/superpowers/specs/2026-12-21-quan-ly-business-design.md`. Bối cảnh rộng hơn ở `thiet-ke-chi-tiet.md` mục 4.4, 12, 13.

**Sửa 26/12/2026** theo [đánh giá độc lập](../../reviews/2026-12-26-danh-gia-doc-lap.md): thêm Task 0, tách "Thử lại" khỏi "Phát hành", chống kẹt khi không gọi được Temporal, nhiều khóa ký, đủ cột cho bản phát hành.

**Sửa lần hai 26/12/2026** theo [đánh giá lần 2](../../reviews/2026-12-26-danh-gia-doc-lap-lan-2.md): nhịp báo sống cho bước tạo bản chạy, giữ `.env` khi giữ dữ liệu, cập nhật khóa công khai cho bản chạy đã có, đổi port khi bị chiếm, slug cho tên bắt đầu bằng số, tên dự án khi dọn test, cách cài phụ thuộc cho test.

**Ngoài kế hoạch này:** `CoolifyDriver` và các thao tác nâng cấp, tạm dừng, gỡ, sao lưu, khôi phục (bước 7 và 8 của spec, là lát 0b, cần server thật và có kế hoạch riêng), khảo sát 6 bước (lát 3), trình cài đặt cho khách.

## Ràng buộc chung

- Python `>=3.12,<3.13`. Mỗi gói Python là một thành viên của uv workspace ở gốc kho.
- `pyproject.toml` ở gốc khai mọi thư viện con trong `[tool.uv.sources]` với `workspace = true` và trong nhóm `dev`, cùng `pytest-asyncio` với `asyncio_mode = "auto"`. Nhờ vậy `uv sync` rồi `uv run pytest` ở gốc chạy được ngay, không cần nhớ `--all-packages`.
- PostgreSQL `postgres:17-alpine`. Dịch vụ `db` của gói **không bao giờ** có `ports:`.
- Port cấp cho bản chạy trên máy: khoảng `20000–20999`, chỉ bind `127.0.0.1`.
- Tên dự án Compose: `biz-{slug}-{environment}`. Môi trường: `live` hoặc `test`. Lát 0 chỉ tạo `live`.
- Slug: `^[a-z][a-z0-9-]{1,30}[a-z0-9]$`. Cấm các slug `www`, `api`, `admin`, `studio`, `control`, `app`.
- Trạng thái bản chạy: `draft`, `provisioning`, `running`, `upgrading`, `paused`, `removed`, `error`. Lát 0 dùng bốn trạng thái đầu và `error`.
- Mật khẩu CSDL bản chạy do driver sinh bên trong `create()`. Không đi qua tham số activity, không vào CSDL quản lý, không vào log.
- Giới hạn RAM ban đầu: `db` 512m, `api` 256m, `web` 64m, `backup` 64m.
- Giao diện và thông báo lỗi trả cho người dùng viết bằng tiếng Việt. Tên trong code, khóa JSON và giá trị trạng thái viết bằng tiếng Anh.
- API của trung tâm đòi header `Authorization: Bearer <CONTROL_ADMIN_TOKEN>`, so sánh bằng `secrets.compare_digest`. Không có đường vào nào không cần token. Đăng nhập thật làm ở lát 6.
- Port khi phát triển: control api `8100`, Studio `5173`, Temporal `7233`, PostgreSQL phát triển `55432`.

## Điểm cần soát khi review

Các tình huống dưới đây spec không nhắc, nhưng dễ gặp nhất khi dùng thật. Test cho từng mục nằm trong task tương ứng.

1. **Tên có dấu, slug sai hoặc đã có người dùng.** Tên "Công ty Đức Anh" hợp lệ. Slug "Cong Ty" trả 422. Slug trùng trả 409 kèm thông báo tiếng Việt. Studio tự gợi ý `cong-ty-duc-anh`. (Task 4, Task 7)
2. **Bấm "Phát hành" hai lần liên tiếp.** Chỉ một workflow được chạy, lần thứ hai trả 409. (Task 6)
3. **Port trong khoảng cấp đã bị chương trình khác chiếm.** Bộ cấp port bỏ qua port đó. (Task 5)
4. **Docker không chạy hoặc `compose up` lỗi.** Bản chạy chuyển sang `error`, có lý do đọc được. Bấm thử lại thì chạy tiếp được, không tạo bản phát hành mới. (Task 6)
5. **CSDL của bản chạy này bị gắn nhầm vào bản chạy khác, hoặc bản phát hành của business A bị đẩy sang B.** Api từ chối khởi động hoặc từ chối nhận, không ghi đè. (Task 1, Task 2)
6. **Lưu xong trạng thái "đang tạo" rồi mới hỏng lúc gọi Temporal.** Business không được kẹt: bộ quét gọi lại trong vòng một phút. (Task 6)
7. **Docker lỗi ba lần, bấm thử lại ba lần.** Vẫn chỉ có một bản phát hành. (Task 6)
8. **Bản nháp cũ hơn schema hiện hành, hoặc bản chạy cũ hơn bản thiết kế.** Bản nháp được nâng từng bước; bản chạy từ chối bản nó không đọc được. (Task 0, Task 2)
9. **Port đã cấp cho một bản chạy bị chương trình khác chiếm lúc bản chạy đang tắt.** Bấm Thử lại thì được cấp port mới, không hỏng mãi. (Task 5)
10. **Gỡ bản chạy nhưng giữ dữ liệu, rồi dựng lại.** Mở được dữ liệu cũ bằng đúng mật khẩu cũ. (Task 5)
11. **Thêm khóa ký mới khi đã có bản chạy.** Lần `create` sau, bản chạy nhận khóa mới. (Task 5)
12. **Worker chết khi `docker compose` đang chạy dở.** Lần sau không chạy chồng lên lệnh cũ, và không phải đợi 10 phút. (Task 5, Task 6)

---

## Cấu trúc file

```
pyproject.toml                  uv workspace: libs/blueprint, libs/release, bundle/api, control
schemas/                        đã có: schema theo phiên bản, ví dụ, ca sai
libs/blueprint/                 kiểm và nâng bản thiết kế, kèm lệnh agb
  src/blueprint/{__init__,schemas,upgrade,cli}.py
  tests/
dev/compose.yaml                PostgreSQL 55432 + Temporal dev server 7233, chỉ cho phát triển
libs/release/                   ký và kiểm bản phát hành (dùng chung)
  src/release_signing/__init__.py
  tests/test_signing.py
bundle/                         gói của một bản chạy
  compose.yaml                  db, migrate, api, web, backup
  compose.local.yaml            chỉ thêm ports cho web khi chạy trên máy
  api/                          ứng dụng api của bản chạy (package instance_api)
    Dockerfile                  build context = gốc kho
    alembic.ini, migrations/
    src/instance_api/{settings,db,identity,release,main}.py
    tests/
  web/{Dockerfile,nginx.conf,index.html}
  backup/backup.sh
  tests/test_compose.py         chạy thật bằng docker (marker docker)
control/                        trung tâm quản lý (package control)
  alembic.ini, migrations/
  src/control/
    settings.py, db.py, models.py, catalog.py, audit.py
    api.py                      FastAPI app
    ports.py                    cấp port trên máy
    drivers/{base,local_compose}.py
    provisioning/{activities,workflow,starter}.py
    worker.py
  tests/
web/studio/                     Studio React
tests/e2e/test_two_businesses.py   kiểm tra toàn bộ (marker e2e)
docs/van-hanh/lat-0.md          cách chạy, số đo RAM
```

Marker pytest: `docker` cho test cần Docker, `e2e` cho kiểm tra toàn bộ. `uv run pytest` mặc định bỏ qua cả hai (`-m "not docker and not e2e"`), còn CI chạy đủ.

---

### Task 0: Thư viện blueprint và lệnh `agb`

Làm trước vì API, bản chạy và Studio đều dựa vào nó. Trước khi bắt đầu, commit toàn bộ tài liệu hiện có và mở nhánh riêng; kho chưa có commit nào.

**Files:**
- Create: `pyproject.toml` (uv workspace), `libs/blueprint/pyproject.toml`, `libs/blueprint/src/blueprint/{__init__,schemas,upgrade,cli}.py`
- Test: `libs/blueprint/tests/{test_validate,test_upgrade,test_cli}.py`

**Interfaces:**
- Consumes: `schemas/blueprint/v1/` đã có. Gói đóng kèm các file schema này khi build.
- Produces: `CURRENT_VERSION: str = "1.3"`, `READABLE_VERSIONS: list[str] = ["1.2", "1.3"]`.
- Produces: `validate(doc: dict) -> list[Problem]`, với `Problem = {path: str, message: str}`. Kiểm theo schema của chính `doc["schema_version"]`. Phiên bản lạ trả một `Problem`, không raise.
- Produces: `upgrade(doc: dict, to: str = CURRENT_VERSION) -> dict`. Trả bản sao đã nâng, không sửa bản gốc. Raise `CannotUpgrade` khi không có đường nâng hoặc khi `to` thấp hơn. Các bước nằm trong `STEPS: dict[tuple[str, str], Callable]`. Bước `("1.2", "1.3")` chỉ đổi `schema_version`, vì mọi phần mới đều tùy chọn.
- Produces: `content_hash(doc: dict) -> str`, sha256 dạng hex của JSON đã chuẩn hóa. `libs/release` dùng lại cách chuẩn hóa này.
- Produces: lệnh `agb blueprint validate <file> [--json]` thoát 0 khi hợp lệ, 1 khi có lỗi; `agb blueprint upgrade <file> [--out <file>]`, mặc định in ra stdout, không ghi đè.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_examples_valid(example):  # minh-phat.json, cua-hang-nho.json
    assert validate(example) == []

def test_schema_level_invalid_cases(case):  # các ca expect == "schema" trong invalid-cases.json; dựng tài liệu như patched() trong schemas/check.py
    assert validate(case) != []

def test_upgrade_1_2_draft():                                             # Điểm soát 8
    old = minimal_doc(schema_version="1.2")
    new = upgrade(old)
    assert old["schema_version"] == "1.2" and new["schema_version"] == "1.3" and validate(new) == []

def test_every_old_version_has_a_path():
    for v in READABLE_VERSIONS: assert upgrade(minimal_doc(schema_version=v))["schema_version"] == CURRENT_VERSION

def test_unknown_version_is_a_problem_not_a_crash():
    assert "9.9" in validate(minimal_doc(schema_version="9.9"))[0].message

def test_downgrade_refused():
    with pytest.raises(CannotUpgrade): upgrade(minimal_doc(schema_version="1.3"), to="1.2")

def test_cli_exit_codes_and_json(runner, tmp_path): ...  # 0, 1, và --json đọc lại được
```

- [ ] **Bước 2: Chạy `uv run pytest libs/blueprint -q`.** Kết quả mong đợi: FAIL.
- [ ] **Bước 3: Viết code.** Dùng `jsonschema` (Draft 2020-12) và Typer. Thư viện không gọi mạng và không đọc CSDL.
- [ ] **Bước 4: Chạy lại test, rồi `uv run python schemas/check.py`.** Kết quả mong đợi: tất cả đạt.
- [ ] **Bước 5: Commit.** `git commit -m "feat(blueprint): versioned validation, stepwise upgrade, agb cli"`

### Task 1: Api của bản chạy — định danh, `/api/health`, migration

**Files:**
- Modify: `pyproject.toml`, thêm `bundle/api` vào workspace
- Create: `dev/compose.yaml`, `bundle/api/pyproject.toml`, `bundle/api/alembic.ini`, `bundle/api/migrations/versions/0001_init.py`, `bundle/api/src/instance_api/{settings,db,identity,main}.py`
- Test: `bundle/api/tests/conftest.py`, `bundle/api/tests/test_health.py`, `bundle/api/tests/test_identity.py`

**Interfaces:**
- Produces: `instance_api.main:create_app(settings: Settings) -> FastAPI`. `Settings` gồm `database_url`, `instance_id`, `business_name`, `release_public_keys: list[str]` và đọc từ biến môi trường cùng tên viết hoa, các khóa cách nhau bằng dấu phẩy.
- Produces: bảng `registry.instance_identity(id text primary key, business_name text, created_at timestamptz)` và `design.release(seq int primary key, version int, payload jsonb, signature text, key_id text, received_at timestamptz)`. Bản đang dùng là dòng có `seq` lớn nhất.
- Produces: `GET /api/health` trả `{"status": "ok", "instance_id": str, "business_name": str, "release_version": int | null}`.

- [ ] **Bước 1: Dựng `dev/compose.yaml` và uv workspace.** `dev/compose.yaml` gồm:
  - `postgres:17-alpine` publish `127.0.0.1:55432:5432`, user và mật khẩu `dev`.
  - `temporalio/temporal` chạy lệnh `server start-dev --ip 0.0.0.0`, publish `127.0.0.1:7233:7233` và `127.0.0.1:8233:8233`.

  Chạy `docker compose -f dev/compose.yaml up -d --wait`, kết quả mong đợi là cả hai dịch vụ healthy hoặc started.
- [ ] **Bước 2: Viết test chưa đạt.** `conftest.py` tạo database `test_instance_<hex>` trên `localhost:55432`, chạy `alembic upgrade head`, rồi xóa database khi xong phiên test.

```python
def test_health_reports_identity(client, settings):
    r = client.get("/api/health")
    assert r.status_code == 200
    # So từng trường, không so cả đối tượng: Task 2 thêm blueprint_versions vào đây.
    assert r.json().items() >= {"status": "ok", "instance_id": settings.instance_id,
                                "business_name": settings.business_name, "release_version": None}.items()

def test_identity_row_created_once(settings, engine):
    ensure_identity(engine, settings); ensure_identity(engine, settings)
    assert count_rows(engine, "registry.instance_identity") == 1

def test_refuses_db_of_another_instance(settings, engine):          # Điểm soát 5
    ensure_identity(engine, settings)
    with pytest.raises(IdentityMismatch):
        ensure_identity(engine, settings.model_copy(update={"instance_id": "other"}))
```

- [ ] **Bước 3: Chạy `uv run pytest bundle/api -q`.** Kết quả mong đợi: FAIL vì chưa có module `instance_api`.
- [ ] **Bước 4: Viết code.**
  - Migration `0001_init` tạo schema `registry` và `design` cùng hai bảng trên.
  - `identity.ensure_identity(engine, settings) -> None` chạy `INSERT ... ON CONFLICT DO NOTHING`. Sau đó đọc lại; nếu `id` trong bảng khác `settings.instance_id` thì raise `IdentityMismatch`.
  - `create_app` gọi `ensure_identity` trong lifespan, nên lệch định danh thì app không khởi động.
- [ ] **Bước 5: Chạy `uv run pytest bundle/api -q`.** Kết quả mong đợi: PASS.
- [ ] **Bước 6: Commit.** `git commit -m "feat(bundle): instance api with identity guard and health"`

### Task 2: Ký và nhận bản phát hành

**Files:**
- Create: `libs/release/pyproject.toml`, `libs/release/src/release_signing/__init__.py`, `bundle/api/src/instance_api/release.py`
- Modify: `bundle/api/src/instance_api/main.py`, để gắn router và thêm `release_version` vào health
- Test: `libs/release/tests/test_signing.py`, `bundle/api/tests/test_release.py`

**Interfaces:**
- Produces trong `release_signing`:
  - `generate_keypair() -> tuple[str, str]` trả `(private_b64, public_b64)`, khóa Ed25519 dạng raw mã hóa base64.
  - `canonical_json(payload: dict) -> bytes`, với `sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=False`, mã hóa UTF-8.
  - `sign(payload: dict, private_b64: str) -> SignedRelease`.
  - `verify(signed: SignedRelease, public_keys: list[str]) -> dict`. Chọn khóa theo `key_id`. Raise `InvalidReleaseSignature` khi chữ ký sai hoặc không có khóa nào khớp.
  - `SignedRelease` là pydantic model `{payload: dict, signature: str, key_id: str}`. `key_id` là 16 ký tự hex đầu của sha256 khóa công khai raw.
- Produces: nội dung bản phát hành `{"seq": int, "version": int, "instance_id": str, "issued_at": str (ISO 8601), "slug": str, "blueprint": dict}`. `seq` tăng theo từng lần gửi tới một bản chạy; `version` là số bản phát hành; `blueprint` theo schema ghi trong `blueprint.schema_version`.
- Produces: `POST /internal/release` nhận body `SignedRelease`. Trả 200 kèm `{"version": int}`, 401 khi chữ ký sai, 403 khi `instance_id` khác, 422 kèm danh sách phiên bản đọc được khi `blueprint.schema_version` không nằm trong đó, 409 khi `seq` nhỏ hơn `seq` đang giữ. `version` nhỏ hơn vẫn nhận, vì đó là lùi bản.

- Produces: `GET /api/health` thêm `blueprint_versions: list[str]`, lấy từ `blueprint.READABLE_VERSIONS`.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
# libs/release/tests/test_signing.py
def test_roundtrip_with_vietnamese_text():
    priv, pub = generate_keypair()
    s = sign({"business": {"name": "Công ty Đức Anh"}, "version": 1}, priv)
    assert verify(s, [pub])["business"]["name"] == "Công ty Đức Anh"

def test_tampered_payload_rejected():
    priv, pub = generate_keypair(); s = sign({"version": 1}, priv)
    s.payload["version"] = 2
    with pytest.raises(InvalidReleaseSignature): verify(s, [pub])

def test_key_rotation():
    old_priv, old_pub = generate_keypair(); new_priv, new_pub = generate_keypair()
    assert verify(sign({"version": 1}, old_priv), [new_pub, old_pub]) == {"version": 1}
    with pytest.raises(InvalidReleaseSignature): verify(sign({"version": 1}, old_priv), [new_pub])

# bundle/api/tests/test_release.py, dùng cặp khóa của fixture và settings.release_public_keys
def test_accepts_signed_release(client, signer):  -> 200, health.release_version == 1
def test_health_lists_readable_versions(client):  -> health.blueprint_versions == blueprint.READABLE_VERSIONS
def test_same_release_twice_is_ok(client, signer):  -> cả hai lần 200, design.release có 1 dòng
def test_older_seq_rejected(client, signer):  -> gửi seq 2 rồi seq 1, lần sau trả 409
def test_rollback_accepted(client, signer):  -> gửi (seq 1, v1), (seq 2, v2), (seq 3, v1): cả ba 200, health.release_version == 1
def test_bad_signature_401(client, other_signer):  -> 401
def test_release_for_other_instance_403(client, signer):   # Điểm soát 5
    -> payload.instance_id = "other" trả 403, không ghi dòng nào
def test_unreadable_schema_version_422(client, signer):   # Điểm soát 8
    -> blueprint.schema_version = "9.9" trả 422, detail có danh sách phiên bản đọc được, không ghi dòng nào
```

- [ ] **Bước 2: Chạy `uv run pytest libs/release bundle/api -q`.** Kết quả mong đợi: FAIL.
- [ ] **Bước 3: Viết code.**
  - Viết `release_signing` bằng `cryptography.hazmat.primitives.asymmetric.ed25519`.
  - `release.py` kiểm theo thứ tự: chữ ký, rồi `instance_id`, rồi phiên bản schema, rồi `seq`. Gửi lại cùng `seq` và cùng chữ ký thì trả 200 mà không ghi. Cùng `seq` nhưng chữ ký khác thì trả 409.
- [ ] **Bước 4: Chạy lại test.** Kết quả mong đợi: PASS.
- [ ] **Bước 5: Commit.** `git commit -m "feat: signed releases, instance accepts and stores them"`

### Task 3: Gói Docker Compose của bản chạy

**Files:**
- Create: `bundle/compose.yaml`, `bundle/compose.local.yaml`, `bundle/api/Dockerfile`, `bundle/web/{Dockerfile,nginx.conf,index.html}`, `bundle/backup/backup.sh`, `bundle/.env.example`
- Test: `bundle/tests/test_compose.py` (marker `docker`)

**Interfaces:**
- Consumes: `instance_api` từ Task 1 và 2.
- Produces: biến môi trường của gói gồm `INSTANCE_ID`, `BUSINESS_NAME`, `DB_PASSWORD`, `RELEASE_PUBLIC_KEYS` (nhiều khóa cách nhau bằng dấu phẩy), `BUNDLE_VERSION`. File `compose.local.yaml` thêm `WEB_PORT`.
- Produces: điểm vào duy nhất là dịch vụ `web` port 80. nginx phục vụ `index.html`, chuyển `/api/` và `/internal/` sang `api:8000`.
- Produces: `docker compose exec backup backup.sh now` ghi `/backups/<UTC yyyymmddTHHMMSSZ>.sql.gz` và in đường dẫn ra stdout.

- [ ] **Bước 1: Viết test chưa đạt.** Fixture dựng dự án `test-bundle-<hex>` bằng `up -d --build --wait`, dùng một port trống, và chạy `down -v` khi xong.

```python
def test_health_through_web(stack):
    assert httpx.get(f"http://127.0.0.1:{stack.port}/api/health").json()["instance_id"] == stack.instance_id

def test_db_not_published(stack):
    assert stack.compose("port", "db", "5432", check=False).stdout.strip() == ""

def test_backup_now_writes_dump(stack):
    out = stack.compose("exec", "-T", "backup", "backup.sh", "now").stdout.strip()
    assert out.endswith(".sql.gz")
    assert stack.compose("exec", "-T", "backup", "test", "-s", out, check=False).returncode == 0

def test_page_shows_business_name(stack):   # stack.business_name = "Công ty Thử"
    assert f"<title>{stack.business_name}</title>" in httpx.get(f"http://127.0.0.1:{stack.port}/").text
```

- [ ] **Bước 2: Chạy `uv run pytest bundle/tests -m docker -q`.** Kết quả mong đợi: FAIL vì chưa có file compose.
- [ ] **Bước 3: Viết gói.**
  - **Thứ tự khởi động:** `migrate` dùng image api, chạy `alembic upgrade head`, và chỉ chạy sau khi `db` healthy. `api` chờ `migrate` chạy xong thành công (`service_completed_successfully`).
  - **Image:** `api` có `build:` (context là gốc kho, dockerfile `bundle/api/Dockerfile`) và `image: agentic/instance-api:${BUNDLE_VERSION}`.
  - **Healthcheck:** `db` dùng `pg_isready`, `api` gọi `/api/health`, `web` gọi `wget` vào `/`.
  - **Dữ liệu:** volume `pgdata` và `backups`, mạng `default` riêng của dự án. Áp giới hạn RAM theo phần ràng buộc chung.
  - **Trang web:** image `web` là `nginx:alpine` dùng template, thay `${BUSINESS_NAME}` vào `<title>` và `<h1>`, rồi JS gọi `/api/health` để hiện trạng thái và version.
  - **Sao lưu:** `backup.sh` chạy vòng lặp mỗi `BACKUP_INTERVAL_SECONDS` (mặc định 86400) và giữ 7 bản mới nhất. Tham số `now` chỉ chạy một lần.
- [ ] **Bước 4: Chạy lại test.** Kết quả mong đợi: PASS.
- [ ] **Bước 5: Commit.** `git commit -m "feat(bundle): compose package with web entry, migrate step and backups"`

### Task 4: CSDL quản lý và API business

**Files:**
- Create: `control/pyproject.toml`, `control/alembic.ini`, `control/migrations/versions/0001_init.py`, `control/src/control/{settings,db,models,catalog,audit,api}.py`
- Test: `control/tests/conftest.py`, `control/tests/test_businesses_api.py`, `control/tests/test_audit.py`

**Interfaces:**
- Produces: `control.settings.Settings` gồm các trường:
  - `database_url`, `temporal_address="localhost:7233"`, `control_admin_token`, `bootstrap_admin_email`
  - `signing_private_key`, `signing_public_keys: list[str]` (khóa đang dùng và các khóa còn chấp nhận)
  - `driver="local"`, `bundle_dir=Path("bundle")`, `runtime_dir=Path(".runtime/instances")`
  - `port_range=(20000, 20999)`, `bundle_version="0.1.0"`
- Produces: các bảng.
  - `registry.business(id uuid pk, slug text unique, name text, admin_email text null, release_version int default 0, created_at)`.
  - `catalog.business_type(key text pk, label text, sort int)` và `catalog.module_type(key text pk, code_prefix text, label text, sort int)`, nạp sẵn trong migration.
  - `design.draft(business_id uuid pk fk, doc jsonb, schema_version text, revision int, template_key text null, template_version text null, removed jsonb default '[]', updated_at)`: một dòng cho mỗi business. Lát 0 để trống ba cột về mẫu; có sẵn cột để sau này không phải đổi cách ghi.
  - `design.release(id uuid pk, business_id fk, version int, doc jsonb, schema_version text, content_hash text, draft_revision int, template_key text null, template_version text null, created_by, approved_by text null, created_at, unique(business_id, version))`, có trigger chặn UPDATE và DELETE.
  - `design.deployment(id uuid pk, instance_id fk, release_id fk, seq int, payload jsonb, signature text, key_id text, result text null, created_at, unique(instance_id, seq))`.
  - `identity.user(id uuid pk, email text unique, name text, active bool)` và `identity.business_member(user_id fk, business_id fk, can_edit bool, can_publish bool, can_operate bool, pk(user_id, business_id))`; có dòng là được xem, `can_operate` là quản trị bản chạy. Lát 0 vẫn dùng một token quản trị; token này ứng với một người dùng tạo sẵn từ `bootstrap_admin_email`, và người đó là `actor` trong nhật ký.
  - `registry.instance(id uuid pk, business_id fk, environment text check in ('live','test'), status text check in (danh sách trạng thái), status_reason text null, driver text, port int unique null, url text null, bundle_version text, created_at, updated_at, unique(business_id, environment))`.
  - `audit.entry(id bigserial, at timestamptz default now(), actor text, action text, business_id uuid null, data jsonb)`, có trigger chặn UPDATE và DELETE.
- Produces: `GET /api/catalog` trả `{business_types, module_types}` đọc từ bảng, mỗi phần tử có `{key, label}`. Dữ liệu nạp sẵn lấy đúng khóa ở `schemas/blueprint/README.md`:
  - Loại hình kinh doanh: `mfg_make_to_order`, `wholesale`, `retail`, `warranty_repair` và các khóa còn lại trong danh mục.
  - Phân hệ: `sales` (BAN), `inventory` (KHO), `manufacturing` (SX), `warranty` (BHS), `accounting` (KT), `hr` (NS), `assets` (TS) và các khóa còn lại.
- Produces: `control.api:create_app(settings, starter: ProvisionStarter) -> FastAPI` với các endpoint:
  - `GET /api/catalog`
  - `POST /api/businesses` nhận `{name, slug, admin_email?, business_types, modules}` và trả 201 kèm `BusinessOut`. API dựng bản nháp hợp lệ với schema hiện hành (`blueprint.CURRENT_VERSION`): một đơn vị gốc `ou_root`, một hệ thống `sys_1`, mỗi phân hệ một bản mang mã `<tiền tố>-01`, `structure` là `small_company`, `roles` rỗng. Business mới có kèm một instance `live` ở trạng thái `draft`.
  - `GET /api/businesses` trả `list[BusinessOut]`.
  - `GET /api/businesses/{slug}` trả `BusinessOut`.
  - `BusinessOut = {slug, name, business_types, modules, release_version, instance: {status, status_reason, url}}`.
- Produces: `audit.record(session, actor: str, action: str, business_id: UUID | None, data: dict) -> None`.

- [ ] **Bước 1: Viết test chưa đạt.** `conftest.py` tạo database `test_control_<hex>` và chạy migration. Fixture `client` có sẵn token, `starter` là `FakeStarter` ghi lại các lần gọi.

```python
def test_create_business_with_vietnamese_name(client):                    # Điểm soát 1
    r = client.post("/api/businesses", json={"name": "Công ty Đức Anh", "slug": "duc-anh",
                                             "business_types": ["wholesale"], "modules": ["sales", "inventory"]})
    assert r.status_code == 201 and r.json()["instance"]["status"] == "draft"

@pytest.mark.parametrize("slug", ["Cong Ty", "a", "-abc", "abc-", "api", "đức-anh"])
def test_invalid_or_reserved_slug_422(client, slug): ...                  # Điểm soát 1

def test_duplicate_slug_409_message(client):                              # Điểm soát 1
    ... assert r.status_code == 409 and r.json()["detail"] == "Tên miền con này đã được dùng"

def test_unknown_module_or_empty_modules_422(client): ...
def test_draft_matches_blueprint_schema(client, session): ...  # blueprint.validate(doc) == [], revision == 1
def test_missing_or_wrong_token_401(raw_client): ...
def test_audit_entry_written_and_immutable(client, engine):
    ... assert action == "business.created"; UPDATE audit.entry -> raise
```

- [ ] **Bước 2: Chạy `uv run pytest control -q`.** Kết quả mong đợi: FAIL.
- [ ] **Bước 3: Viết code.**
  - Kiểm dữ liệu vào bằng pydantic. `name` bỏ khoảng trắng hai đầu, dài 1–120 ký tự.
  - Bắt lỗi trùng `slug` (unique violation) và trả 409 kèm câu tiếng Việt như trong test.
  - `ProvisionStarter` là Protocol khai ở `provisioning/starter.py`, chỉ cần chữ ký ở task này.
- [ ] **Bước 4: Chạy lại test.** Kết quả mong đợi: PASS.
- [ ] **Bước 5: Commit.** `git commit -m "feat(control): registry schema, append-only audit, business API"`

### Task 5: Cấp port và `LocalComposeDriver`

**Files:**
- Create: `control/src/control/ports.py`, `control/src/control/drivers/{__init__,base,local_compose}.py`
- Test: `control/tests/test_ports.py`, `control/tests/test_local_compose_driver.py` (marker `docker`)

**Interfaces:**
- Consumes: gói `bundle/` từ Task 3, bảng `registry.instance` từ Task 4.
- Produces: `ports.allocate_port(session, instance_id: UUID, port_range: tuple[int, int], *, own_running: bool = False) -> int`. Bên gọi truyền `own_running = driver.status(project) in ("running", "unhealthy")`.
  - Instance đã có port thì trả lại port đó, **trừ khi** port đang bị chiếm mà bản chạy này không chạy (`driver.status(project)` là `missing` hoặc `stopped`). Khi đó cấp port mới và cập nhật dòng instance.
  - Nếu chưa, chọn port nhỏ nhất trong khoảng mà chưa có trong DB và `is_port_free(port)` đúng, rồi lưu lại.
  - Gặp lỗi unique thì thử port kế tiếp.
- Produces: `ports.is_port_free(port: int) -> bool`, kiểm bằng cách bind thử `127.0.0.1`.
- Produces trong `drivers/base.py`:
  - `InstanceSpec(project: str, instance_id: str, business_name: str, port: int | None, bundle_version: str, release_public_keys: tuple[str, ...])`, là dataclass frozen.
  - `class DeployDriver(Protocol)` với ba phương thức:
    - `create(spec, beat: Callable[[], None] = lambda: None) -> None`: chạy lại được nhiều lần, tự sinh bí mật. Trong lúc chờ lệnh ngoài thì gọi `beat()` ít nhất mỗi 5 giây.
    - `status(project) -> Literal["running", "unhealthy", "stopped", "missing"]`.
    - `destroy(project, *, remove_data: bool) -> None`.
  - `DriverError(Exception)` có thuộc tính `reason: str`, chứa tối đa 500 ký tự cuối của stderr.
- Produces: `LocalComposeDriver(bundle_dir: Path, runtime_dir: Path)`.
  - `create` ghi `runtime_dir/<project>/.env` (chmod 600) ở mọi lần gọi: **`DB_PASSWORD` giữ nguyên nếu đã có**, chưa có thì sinh bằng `secrets.token_urlsafe(32)`; các biến còn lại (`RELEASE_PUBLIC_KEYS`, `BUNDLE_VERSION`, `BUSINESS_NAME`, `WEB_PORT`) luôn lấy từ `spec`. Ghi ra file tạm rồi đổi tên, để đứt giữa chừng không mất mật khẩu.
  - Trước khi chạy lệnh, `create` giữ khóa file `runtime_dir/<project>/.lock` bằng `flock`, và cho tiến trình `docker compose` thừa hưởng khóa đó (`pass_fds`). Worker chết mà lệnh cũ còn chạy thì khóa còn, lần gọi sau đợi (vẫn gọi `beat()`) chứ không chạy chồng.
  - Lệnh chạy bằng `subprocess.Popen`, vòng lặp `poll()` mỗi giây và gọi `beat()`: `docker compose -p <project> -f compose.yaml -f compose.local.yaml --env-file <env> up -d --build --wait --wait-timeout 180`.
  - `destroy` chạy `down`. Với `remove_data=True` thì thêm `-v` và xóa thư mục của dự án. Với `remove_data=False` thì **giữ nguyên `.env`**, vì mật khẩu trong đó là thứ duy nhất mở được volume còn lại.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_allocate_is_stable(session, instance): assert allocate_port(...) == allocate_port(...)
def test_port_kept_while_own_instance_runs(session, instance): ...        # port đang bận vì chính nó chạy, own_running=True -> giữ port
def test_port_replaced_when_taken_by_other(session, instance):            # Điểm soát 9
    p = allocate_port(session, instance.id, RANGE)
    with listening(p): assert allocate_port(session, instance.id, RANGE, own_running=False) != p
def test_two_instances_get_different_ports(session, a, b): ...
def test_skips_port_taken_by_other_process(session, instance):            # Điểm soát 3
    with socket.socket() as s:
        s.bind(("127.0.0.1", 20000)); s.listen()
        assert allocate_port(session, instance.id, (20000, 20001)) == 20001
def test_range_exhausted_raises(session, ...): -> NoFreePort

@pytest.mark.docker
def test_create_twice_keeps_secret_and_one_db(driver, spec):
    driver.create(spec); pw1 = read_env(spec)["DB_PASSWORD"]; driver.create(spec)
    assert read_env(spec)["DB_PASSWORD"] == pw1
    assert count_containers(spec.project, "db") == 1 and driver.status(spec.project) == "running"
@pytest.mark.docker
def test_compose_failure_raises_driver_error(driver, bad_spec): -> DriverError, reason không rỗng
@pytest.mark.docker
def test_destroy_keep_data_then_create_again(driver, spec):               # Điểm soát 10
    driver.create(spec); write_row(spec); driver.destroy(spec.project, remove_data=False)
    driver.create(spec); assert read_row(spec) and driver.status(spec.project) == "running"
@pytest.mark.docker
def test_new_public_key_reaches_existing_instance(driver, spec):          # Điểm soát 11
    driver.create(spec); pw = read_env(spec)["DB_PASSWORD"]
    driver.create(replace(spec, release_public_keys=(*spec.release_public_keys, "khoa-moi")))
    assert "khoa-moi" in api_container_env(spec)["RELEASE_PUBLIC_KEYS"] and read_env(spec)["DB_PASSWORD"] == pw
def test_beat_called_while_waiting(driver_with_slow_command): ...         # lệnh giả ngủ 12 giây -> beat() được gọi ít nhất 2 lần
def test_second_create_waits_for_lock(driver_with_slow_command): ...      # Điểm soát 12: hai lệnh không chạy cùng lúc
@pytest.mark.docker
def test_destroy_then_status_missing(driver, spec): ...
```

- [ ] **Bước 2: Chạy `uv run pytest control -m "docker or not docker" -q -k "port or driver"`.** Kết quả mong đợi: FAIL.
- [ ] **Bước 3: Viết code.** `status` đọc `docker compose -p <project> ps --all --format json`:
  - Không có container nào thì trả `missing`.
  - Mọi dịch vụ chạy lâu dài đều `running` và `healthy` thì trả `running`.
  - Có container đang chạy mà chưa healthy thì trả `unhealthy`.
  - Còn lại trả `stopped`.
- [ ] **Bước 4: Chạy lại test.** Kết quả mong đợi: PASS.
- [ ] **Bước 5: Commit.** `git commit -m "feat(control): port allocation and local compose driver"`

### Task 6: Workflow cấp phát, phát hành và thử lại

**Files:**
- Create: `control/src/control/provisioning/{__init__,activities,workflow,starter}.py`, `control/src/control/worker.py`
- Modify: `control/src/control/api.py`, thêm `publish`
- Test: `control/tests/test_provision_workflow.py`, `control/tests/test_publish_api.py`

**Interfaces:**
- Consumes: `allocate_port`, `DeployDriver`, `InstanceSpec`, `DriverError` (Task 5); `release_signing.sign` (Task 2); `audit.record` (Task 4).
- Produces: `ProvisionActivities(session_factory, driver: DeployDriver, settings)` gồm các activity sau. Tham số chỉ là id, không bao giờ là bí mật.
  - `reserve_endpoint(instance_id: str) -> str` trả URL dạng `http://127.0.0.1:{port}`.
  - `create_instance(instance_id: str) -> None`. Truyền `activity.heartbeat` vào `driver.create` làm `beat`. Nếu driver raise `DriverError` thì activity raise `ApplicationError(reason)`.
  - `wait_healthy(instance_id: str) -> None`. Health chưa ok, hoặc `instance_id` trả về khác, thì raise để Temporal thử lại.
  - `push_release(instance_id: str) -> int`. Đọc `blueprint_versions` từ health trước; bản chạy không đọc được phiên bản schema này thì raise lỗi không thử lại. Lấy dòng `design.deployment` của lần gửi này (tạo khi bấm phát hành), ký nội dung theo Task 2 rồi ghi chữ ký và kết quả vào dòng đó. Thử lại dùng cùng `seq` và cùng chữ ký, nên `issued_at` lấy từ `created_at` của dòng.
  - `mark_status(instance_id: str, status: str, reason: str | None) -> None`. Ghi audit `instance.<status>`.
- Produces: workflow `ProvisionInstance.run(instance_id: str) -> str`, trả trạng thái cuối. Task queue là `"provisioning"`. Workflow id là `f"provision-{instance_id}"` với `id_reuse_policy=ALLOW_DUPLICATE`.
- Produces: `TemporalStarter(client).start_provision(instance_id: str) -> None`. Workflow đang chạy thì raise `AlreadyRunning`.
- Produces: `control.api:build_app() -> FastAPI`, dùng với `uvicorn --factory`. Hàm đọc `Settings()` từ biến môi trường, nối Temporal ở `settings.temporal_address` trong lifespan và truyền `TemporalStarter` vào `create_app`.
- Produces: `control.provisioning.reconcile.run_once(session_factory, starter) -> int`. Tìm bản chạy ở `provisioning` quá 60 giây, gọi lại `start_provision`; `AlreadyRunning` là bình thường và bỏ qua. Trả số lần đã gọi lại. `build_app` chạy hàm này lúc khởi động và mỗi 60 giây.
- Produces: `POST /api/businesses/{slug}/retry` trả 202 kèm `BusinessOut`. Chỉ nhận khi trạng thái là `error`. **Không tạo bản phát hành mới:** dùng lại `design.deployment` gần nhất, cùng `seq`.
- Produces: `POST /api/businesses/{slug}/publish` trả 202 kèm `BusinessOut`.
  - Chỉ nhận khi trạng thái là `draft`. Phát hành bản mới lên bản chạy đang chạy thuộc lát 1.
  - `error` trả 409 kèm câu "Lần tạo trước bị lỗi, hãy bấm Thử lại".
  - `provisioning` và `running` trả 409 kèm câu "Bản chạy đang được tạo hoặc đã chạy".

- [ ] **Bước 1: Viết test chưa đạt.** Test workflow dùng `WorkflowEnvironment.start_time_skipping()` với activity giả.

```python
async def test_happy_path_order(env):
    calls = await run_with_fakes(env)
    assert calls == ["reserve_endpoint", "create_instance", "wait_healthy", "push_release",
                     ("mark_status", "running", None)]

async def test_driver_failure_marks_error_with_reason(env):               # Điểm soát 4
    calls = await run_with_fakes(env, create_raises=ApplicationError("Cannot connect to the Docker daemon"))
    assert calls[-1][:2] == ("mark_status", "error") and "Docker" in calls[-1][2]

async def test_retry_after_error_completes(env): ...   # chạy lần 2 với cùng workflow id, kết quả "running"
async def test_lost_worker_detected_by_heartbeat(dev_server): ...  # server dev thật, không tua thời gian: activity ngừng gửi nhịp -> lần thử 2 bắt đầu trong vòng 60 giây

# test_publish_api.py
def test_publish_sets_provisioning_and_starts_once(client, starter):
    r = client.post("/api/businesses/duc-anh/publish")
    assert r.status_code == 202 and r.json()["instance"]["status"] == "provisioning"
    assert starter.calls == [instance_id] and business.release_version == 1
def test_second_publish_409(client, starter):                              # Điểm soát 2
    client.post(".../publish"); r = client.post(".../publish")
    assert r.status_code == 409 and len(starter.calls) == 1
def test_retry_reuses_release(client, starter, set_status_error):            # Điểm soát 7
    # publish, rồi ba vòng: đặt error, POST /retry -> 202
    assert business.release_version == 1 and count(release) == 1 and count(deployment) == 1
def test_retry_only_from_error_409(client): ...        # draft, provisioning, running
def test_publish_from_error_409(client, set_status_error): ...
def test_starter_down_then_reconcile_recovers(client, starter):              # Điểm soát 6
    starter.fail_with(ConnectionError("temporal down"))
    r = client.post("/api/businesses/duc-anh/publish")
    assert r.status_code == 202 and r.json()["instance"]["status"] == "provisioning"
    starter.fail_with(None); age_instance(seconds=61)
    assert reconcile.run_once(session_factory, starter) == 1 and len(starter.calls) == 1
```

- [ ] **Bước 2: Chạy `uv run pytest control -q -k "provision or publish"`.** Kết quả mong đợi: FAIL.
- [ ] **Bước 3: Viết code.**
  - **Chọn activity:** `create_instance` dùng `start_to_close_timeout=10 phút`, **`heartbeat_timeout=30 giây`**, `RetryPolicy(maximum_attempts=3)`. Không có heartbeat thì Temporal chỉ biết worker chết khi hết 10 phút ([tài liệu](https://docs.temporal.io/encyclopedia/detecting-activity-failures)). Activity chạy đồng bộ trên luồng riêng, nên phải thử thật rằng `activity.heartbeat` gọi được từ luồng đó, không chỉ thử bằng hàm giả. `wait_healthy` dùng `schedule_to_close_timeout=5 phút`, retry từ 2 giây, tối đa 10 giây giữa hai lần. Các activity còn lại dùng `start_to_close_timeout=30 giây`, tối đa 5 lần.
  - **Lỗi:** workflow bắt `ActivityError` rồi gọi `mark_status("error", <thông điệp gốc, cắt 500 ký tự>)`.
  - **Phát hành:** chạy trong một transaction, gồm `SELECT ... FOR UPDATE` dòng instance, kiểm trạng thái, chuyển sang `provisioning`, tăng `release_version`, chụp `design.draft` thành một dòng `design.release`, thêm một dòng `design.deployment` với `seq` kế tiếp, ghi audit `business.published`, commit, rồi mới gọi `starter`. Lời gọi `starter` lỗi thì ghi log và vẫn trả 202, vì bộ quét sẽ gọi lại; người dùng chỉ thấy "Đang tạo" lâu hơn. Hai lần bấm liên tiếp đã được chặn bởi trạng thái trong transaction.
  - **Thử lại:** cùng cách khóa dòng, chuyển `error` sang `provisioning`, xóa lý do cũ, ghi audit `instance.retried`.
  - **Worker:** `worker.py` chạy activity đồng bộ trên `ThreadPoolExecutor(max_workers=4)`.
- [ ] **Bước 4: Chạy lại test.** Kết quả mong đợi: PASS.
- [ ] **Bước 5: Commit.** `git commit -m "feat(control): provisioning workflow, publish, retry and reconcile"`

### Task 7: Studio tối thiểu

**Files:**
- Create: `web/studio/` (dự án Vite React TS, dùng pnpm), cụ thể `src/{api.ts,slugify.ts,status.ts,App.tsx}`, `src/pages/{BusinessList,CreateBusiness,BusinessDetail,TokenGate}.tsx`, `vite.config.ts` (proxy `/api` sang `http://127.0.0.1:8100`)
- Test: `web/studio/src/slugify.test.ts`, `web/studio/src/pages/CreateBusiness.test.tsx`, `web/studio/src/pages/BusinessDetail.test.tsx`

**Interfaces:**
- Consumes: các endpoint của Task 4 và 6 (gồm `/publish` và `/retry`), kiểu `BusinessOut`.
- Produces:
  - `slugify(name: string): string` bỏ dấu (gồm cả `đ` thành `d`), chuyển chữ thường, đổi ký tự khác `[a-z0-9]` thành `-`, gộp dấu `-` liền nhau và cắt `-` ở hai đầu. Kết quả bắt đầu bằng số thì thêm `b-` ở trước, vì slug phải bắt đầu bằng chữ. Cắt còn tối đa 32 ký tự, rồi cắt `-` ở cuối lần nữa.
  - `STATUS_LABEL` ánh xạ `draft` "Nháp", `provisioning` "Đang tạo", `running` "Đang chạy", `error` "Lỗi".
  - Token nằm ở `sessionStorage["controlToken"]`. Màn `TokenGate` hỏi token khi chưa có hoặc khi API trả 401.

- [ ] **Bước 1: Viết test chưa đạt.**

```ts
test("slugify Vietnamese", () => {                                         // Điểm soát 1
  expect(slugify("Công ty Đức Anh")).toBe("cong-ty-duc-anh");
  expect(slugify("  Xưởng #1 -- Bình Dương ")).toBe("xuong-1-binh-duong");
  expect(slugify("3 Miền")).toBe("b-3-mien");
  expect(slugify("Công ty Cổ phần Thương mại và Dịch vụ")).toMatch(/^[a-z][a-z0-9-]{1,30}[a-z0-9]$/);
});
test("create form suggests slug and shows 409 message", async () => {
  // gõ tên -> ô slug hiện "cong-ty-duc-anh"; mock fetch trả 409 {detail:"Tên miền con này đã được dùng"} -> chữ đó hiện trên form
});
test("detail shows error reason and retry calls /retry", async () => {
  // instance {status:"error", status_reason:"Cannot connect..."} -> hiện "Lỗi", lý do, nút "Thử lại"; bấm -> POST /retry
});
test("detail polls every 2s while provisioning and shows link when running", ...)  // dùng fake timers
```

- [ ] **Bước 2: Chạy `pnpm -C web/studio test --run`.** Kết quả mong đợi: FAIL.
- [ ] **Bước 3: Viết code.** Đây là form tối thiểu để có business mà thử cấp phát. Lát 3 thay trang Tạo mới bằng khảo sát 6 bước. Cần ba trang:
  - **Danh sách:** tên, slug, trạng thái, link.
  - **Tạo mới:** tên, slug sửa được, email quản trị, loại hình kinh doanh (chọn nhiều), phân hệ (checkbox), lấy từ `/api/catalog`.
  - **Chi tiết:** trạng thái, lý do lỗi, nút "Phát hành" khi đang `draft`, nút "Thử lại" khi `error`, link "Mở bản chạy" khi `running`.
- [ ] **Bước 4: Chạy test, rồi `pnpm -C web/studio build`.** Kết quả mong đợi: PASS, build không lỗi kiểu.
- [ ] **Bước 5: Commit.** `git commit -m "feat(studio): list, create, detail with publish and retry"`

### Task 8: Kiểm tra toàn bộ và hướng dẫn chạy

**Files:**
- Create: `tests/e2e/test_two_businesses.py` (marker `e2e`), `docs/van-hanh/lat-0.md`
- Modify: `pyproject.toml` (khai marker và tham số pytest mặc định)

**Interfaces:**
- Consumes: toàn bộ các task trước. Test tự chạy `uvicorn --factory control.api:build_app --port 8100` và `python -m control.worker` dưới dạng tiến trình con, nhờ đó tắt được chúng giữa chừng.

- [ ] **Bước 1: Viết test e2e.** Đây là các dòng trong bảng "Kiểm tra" của spec mà lát 0 làm được.

```python
def test_two_businesses_isolated_and_survive_control_shutdown(control, worker):
    a = create_and_publish("e2e-a"); b = create_and_publish("e2e-b")
    wait_until(lambda: status(a) == status(b) == "running", timeout=300)
    ha, hb = health(a.url), health(b.url)
    assert ha["instance_id"] != hb["instance_id"] and ha["release_version"] == 1
    assert compose_port(a, "db", 5432) == "" and network_of(a) != network_of(b)
    control.kill(); worker.kill()
    assert health(a.url)["status"] == health(b.url)["status"] == "ok"

def test_worker_killed_mid_provision_resumes_without_duplicates(control, worker):
    c = create_and_publish("e2e-c")
    wait_until(lambda: compose_project_exists(c)); worker.kill(); worker.restart()
    wait_until(lambda: status(c) == "running", timeout=300)   # đủ, vì heartbeat phát hiện worker chết sau 30 giây
    assert count_containers(c.project, "db") == 1
```

  Khi xong, test gọi `LocalComposeDriver.destroy(..., remove_data=True)` để dọn mọi dự án có tên bắt đầu bằng `biz-e2e-` (slug `e2e-a` cho ra dự án `biz-e2e-a-live`). Fixture dọn cả lúc bắt đầu, phòng lần chạy trước bị ngắt giữa chừng. Sau khi dọn, test kiểm không còn container, volume và port nào của các dự án này.
- [ ] **Bước 2: Chạy `uv run pytest tests/e2e -m e2e -q`.** Kết quả mong đợi: PASS. Nếu FAIL thì dùng skill systematic-debugging, không nới tiêu chí.
- [ ] **Bước 3: Đo RAM.** Chạy `docker stats --no-stream` cho một dự án `biz-*` đang chạy, rồi ghi bảng số đo và giới hạn đang đặt vào `docs/van-hanh/lat-0.md`. Ghi rõ **số này chưa có Temporal và năm tiến trình của lát 1, không dùng để báo giá**. Số để tính giá lấy ở phép thử T.
- [ ] **Bước 4: Viết `docs/van-hanh/lat-0.md`.** Nội dung gồm:
  - Cách sinh khóa ký: `uv run python -c "from release_signing import generate_keypair; print(generate_keypair())"`.
  - Các biến môi trường cần đặt: `CONTROL_ADMIN_TOKEN`, `SIGNING_PRIVATE_KEY`, `SIGNING_PUBLIC_KEYS`, `DATABASE_URL`.
  - Lệnh chạy theo thứ tự: `dev/compose.yaml`, migration, api, worker, Studio.
  - Cách dọn một bản chạy, và cảnh báo: xóa `.env` là mất đường mở volume.
- [ ] **Bước 5: Chạy toàn bộ test.** Gồm `uv run pytest -m "not e2e" -q` (có cả test docker), rồi `pnpm -C web/studio test --run`. Kết quả mong đợi: tất cả PASS.
- [ ] **Bước 6: Commit.** `git commit -m "test: end-to-end isolation and resume checks; ops notes for slice 0"`
