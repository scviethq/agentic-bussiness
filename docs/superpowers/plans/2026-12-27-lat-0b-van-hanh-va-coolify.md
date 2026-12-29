# Lát 0b: nâng cấp, tạm dừng, gỡ, khôi phục và chạy trên server — kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Phạm vi:** lát 0b của [lộ trình](../../../thiet-ke-chi-tiet.md). Lát 0a đã xong, cách chạy ở [lat-0.md](../../van-hanh/lat-0.md).

**Mục tiêu:** Nâng cấp, tạm dừng, gỡ và khôi phục một bản chạy từ Studio; nâng cấp hỏng thì tự lùi. Cùng các việc đó chạy được trên server thật qua Coolify.

**Kiến trúc:** Mỗi thao tác là một workflow Temporal, mỗi bản chạy chỉ có một thao tác tại một thời điểm. Workflow gọi `DeployDriver` (hàm `upgrade` trong spec gộp vào `create`, vì cả hai đều là "đưa bản chạy về đúng phiên bản này"); `LocalComposeDriver` và `CoolifyDriver` phải qua cùng một bộ test. Image được đóng gói và đánh số một lần, driver không bao giờ tự đóng gói. Bản chạy nằm trên server nào do bảng `registry.server` quyết định.

**Công nghệ:** Như lát 0a. Thêm Coolify v4.7.13 (phát hành 19/12/2026) và một kho chứa image riêng tư. Không thêm thư viện Python nào.

**Spec:** `docs/superpowers/specs/2026-12-21-quan-ly-business-design.md`, bước 7 và 8. Bối cảnh ở `thiet-ke-chi-tiet.md` mục 4.4, 12, 13 và quy tắc K14.

**Hai phần:**
- **Phần A, Task 1 đến 8:** làm trọn trên máy hiện tại, không chờ gì.
- **Phần B, Task 9 đến 11:** cần bạn chuẩn bị các mục ở "Cần có trước phần B".

## Cần có trước phần B

| Thứ | Yêu cầu |
|---|---|
| Server | Linux, đặt tại Việt Nam, đã cài Coolify **đúng v4.7.13**, tắt tự cập nhật. Đề xuất 4 vCPU, 8 GB RAM cho hai bản chạy thử |
| Tên miền | Bản ghi wildcard, ví dụ `*.chay.example.vn`, trỏ về server |
| Token API của Coolify | Quyền `read`, `write`, `deploy`, `delete`. **Không** cấp `read:sensitive` hay `root`: hai quyền này đọc được mật khẩu CSDL của khách |
| Kho chứa image | Riêng tư, server đăng nhập sẵn bằng tài khoản chỉ đọc. Đề xuất GHCR; image không chứa dữ liệu khách |

## Quyết định cần bạn xem

1. **Lùi bản chỉ lùi phần mềm, không lùi dữ liệu.** Đơn khách vừa nhập trong lúc nâng cấp không bị mất. Đổi lại, migration mới phải để bản phần mềm liền trước còn chạy được. Muốn lùi cả dữ liệu thì dùng Khôi phục.
2. **Hết 30 ngày không tự xóa dữ liệu.** Nút "Xóa hẳn" mới bật lên và phải gõ lại tên. Trước 30 ngày không xóa hẳn được từ Studio.
3. **Tên miền con của business đã gỡ không cấp cho ai khác.** Business đó dựng lại được bất cứ lúc nào.
4. **Bản sao lưu trong lát này vẫn nằm cùng server với database.** Đủ để thử nâng cấp và khôi phục, không đủ khi server hỏng. Phải có bản sao ra nơi khác tại Việt Nam trước lát 2a, là lúc có dữ liệu thật của khách.

**Ngoài kế hoạch này:** chép bản sao lưu ra ngoài server, tên miền riêng của khách (bảng `registry.domain`), khôi phục sang một bản chạy khác, trình cài đặt cho khách, lệnh `agb instance` (lát 1), đăng nhập thật cho Studio.

## Điều đã kiểm chứng

**Chạy thật trên máy, Compose v2.30.3, ngày 27/12/2026:**
- `up` với image không tồn tại trả lỗi, **nhưng vẫn dừng api đang chạy**, trang báo 502. Phải kiểm image có sẵn trước khi gọi `up`.
- CSDL đã ở migration mới thì image cũ lỗi `Can't locate revision` và không khởi động. Bước migrate phải bỏ qua khi gặp phiên bản nó không biết.
- `up` lần nữa sẽ chạy lại dịch vụ `migrate`, nên khôi phục xong gọi `create` là đủ để nâng CSDL cũ.

**Đọc trong mã nguồn Coolify v4.7.13, chưa thử (Task 9 thử):**
- `POST /services/{uuid}/start` luôn chạy `docker compose pull` rồi mới `up -d --force-recreate`. Kéo lỗi thì dừng ở đó. Lệnh API trả 200 ngay, không cho biết kết quả.
- `stop` xóa container, giữ volume. Tham số `docker_cleanup` mặc định là `true`.
- `DELETE /services/{uuid}` xóa luôn biến môi trường, tức là **mất mật khẩu CSDL**. Vì vậy "gỡ, giữ 30 ngày" trên Coolify là `stop`, không phải `DELETE`.
- Biến tên `SERVICE_PASSWORD_64_<TÊN>` trong Compose được Coolify tự sinh giá trị, không có ký tự đặc biệt. Token không có `read:sensitive` không đọc được giá trị.
- Dịch vụ có `restart: "no"` được loại khỏi tính trạng thái. Tên volume được thêm tiền tố uuid.
- Chạy lệnh trong container qua `scheduled-tasks`: tạo, `execute`, đọc `executions[].status` và `message`.

## Ràng buộc chung

- Giữ mọi ràng buộc của [kế hoạch 0a](2026-12-22-lat-0-cap-phat.md), trừ port PostgreSQL phát triển là `55433`.
- Trạng thái lưu trong CSDL vẫn là bảy giá trị cũ. Việc đang làm nằm ở cột riêng `operation`: `provision`, `pause`, `resume`, `upgrade`, `restore`, `remove`, `purge`; `NULL` là rảnh.
- Workflow id: `op-{instance_id}`. Có thao tác đang chạy thì mọi thao tác khác trả 409 "Đang có thao tác khác trên bản chạy này".
- Nâng cấp, tạm dừng, gỡ và khôi phục một bản đang `running` **luôn sao lưu trước**. Sao lưu hỏng thì dừng lại, bản chạy giữ nguyên. Từ `error` thì vẫn thử sao lưu, hỏng thì ghi nhật ký và đi tiếp, vì bản chạy có thể không còn sao lưu được. Từ `paused` thì không sao lưu lại, vì lúc tạm dừng đã làm.
- Tên file sao lưu: `<yyyymmddTHHMMSSZ>[-<nhãn>].sql.gz`, nhãn là `nang-cap`, `tam-dung`, `go`, `khoi-phuc`. Giữ 7 bản hằng ngày và 3 bản mới nhất **cho mỗi nhãn**, để thao tác dồn dập không đẩy mất bản hằng ngày.
- Gỡ, khôi phục và xóa hẳn phải gõ lại tên business. So sánh sau khi chuẩn hóa NFC và bỏ khoảng trắng hai đầu, vì máy Mac có thể gửi chữ có dấu ở dạng tách rời.
- Token Coolify chỉ ở biến môi trường của worker: `COOLIFY_TOKEN_<KHÓA_SERVER>`, viết hoa, `-` đổi thành `_`. Không vào CSDL, tham số activity, log hay lý do lỗi.
- Server có `country` khác `VN` thì không phát hành được (K14). Không có đường vượt.
- Image: `{image_prefix}/instance-{api,web,backup}:{version}`. Một số phiên bản đã phát hành thì không đóng gói lại.

## Bảng thao tác

| Thao tác | Từ trạng thái | Trong lúc chạy | Xong | Hỏng |
|---|---|---|---|---|
| Tạm dừng | `running` | `running` | `paused` | `running`, kèm lý do |
| Chạy lại | `paused` | `provisioning` | `running` | `error` |
| Nâng cấp | `running` | `upgrading` | `running`, bản mới | Lùi được: `running`, bản cũ, kèm lý do. Không lùi được: `error` |
| Khôi phục | `running`, `error` | giữ nguyên | `running` | Hỏng trước khi đổi CSDL: giữ nguyên, kèm lý do. Sau đó: `error` |
| Gỡ | `draft`, `running`, `paused`, `error` | giữ nguyên | `removed` | giữ nguyên, kèm lý do |
| Dựng lại | `removed` | `provisioning` | `running` | `error` |
| Xóa hẳn | `removed`, quá 30 ngày | `removed` | `removed`, có `purged_at` | `removed`, kèm lý do |

Từ `error`, "Thử lại" như ở 0a: dựng lại ở `bundle_version` đang ghi, tức là bản cũ nếu lần nâng cấp vừa hỏng.

## Điểm cần soát khi review

1. **Bản mới đã đổi CSDL rồi mới hỏng.** Bản cũ vẫn lên được. (Task 1, Task 5)
2. **Gõ sai số phiên bản, hoặc image chưa đẩy lên kho.** Bản đang chạy không bị đụng. (Task 1, Task 10)
3. **File sao lưu cụt, hoặc là của business khác.** Từ chối, dữ liệu hiện tại còn nguyên. (Task 2)
4. **Hai người bấm hai nút cùng lúc.** Chỉ một thao tác chạy, người kia thấy 409. (Task 3)
5. **Worker chết giữa lúc nâng cấp.** Bật lại thì đi tiếp tới "xong" hoặc "đã lùi", không kẹt ở `upgrading`. (Task 5)
6. **Tạm dừng lâu, port bị chương trình khác lấy.** Chạy lại thì có port mới. (Task 4)
7. **Tên "Công ty Đức Anh" gõ từ máy Mac.** Dạng NFD vẫn khớp. (Task 6)
8. **Bản gỡ rồi dựng lại sau hai tuần.** Dữ liệu còn, mật khẩu cũ mở được, chạy đúng bản phát hành cuối. (Task 6)
9. **Khôi phục về bản sao lưu trước lần nâng cấp.** CSDL được nâng lại, bản phát hành mới nhất được gửi lại. (Task 7)
10. **Coolify đã tạo xong nhưng mất câu trả lời.** Lần sau tìm theo tên, không tạo dịch vụ thứ hai. (Task 10)
11. **Coolify báo đã khởi động nhưng thật ra hỏng.** Phát hiện bằng phiên bản đọc từ `/api/health`, không tin câu trả lời của lệnh. (Task 10)
12. **Tên business có `$`, `#`, nháy kép.** Hiện đúng trên cả hai driver. (Task 10)

---

## Cấu trúc file

```
bundle/
  build.sh                      đóng gói ba image theo số phiên bản, tùy chọn đẩy lên kho
  compose.yaml                  sửa: IMAGE_PREFIX, dịch vụ backup dùng image riêng
  api/src/instance_api/migrate.py   chạy migration, bỏ qua khi CSDL mới hơn image
  backup/{Dockerfile,backup.sh,restore.sh}
control/
  migrations/versions/0002_operations_and_servers.py
  src/control/
    servers.py                  danh sách server, driver cho từng server, lệnh thêm server
    lifecycle_api.py            các đường vào của bảng thao tác
    drivers/{base,local_compose,coolify,coolify_compose}.py
    provisioning/{activities,workflow,lifecycle,starter,reconcile}.py
                                lifecycle.py: workflow của các thao tác mới
  tests/driver_contract.py      bộ test chung cho mọi driver
web/studio/src/pages/{InstanceActions,ConfirmByName,BackupList}.tsx
tests/e2e/test_lifecycle.py, tests/e2e/test_coolify.py
docs/van-hanh/{lat-0.md,coolify.md}
```

---

# Phần A. Trên máy

### Task 1: Image có số phiên bản, và migrate chịu được CSDL mới hơn

**Files:**
- Create: `bundle/build.sh`, `bundle/backup/Dockerfile`, `bundle/api/src/instance_api/migrate.py`
- Modify: `bundle/compose.yaml`, `bundle/api/Dockerfile`, `bundle/web/Dockerfile`, `bundle/api/src/instance_api/main.py`, `control/src/control/drivers/{base,local_compose}.py`, `.dockerignore`
- Test: `bundle/api/tests/test_migrate.py`, `bundle/tests/test_compose.py`, `control/tests/test_local_compose_driver.py`; `conftest.py` ở gốc kho cho fixture đóng gói

**Interfaces:**
- Produces: `bundle/build.sh <version> [--prefix <prefix>] [--push] [--platform <p>]`, mặc định prefix `agentic`. Có `--push` thì từ chối đóng gói lại một phiên bản đã có trên kho.
- Produces: `GET /api/health` thêm `bundle_version: str`. Giá trị **nằm sẵn trong image** (`ARG`/`ENV BUNDLE_VERSION` ở tầng cuối), Compose không truyền vào. Nhờ vậy nó nói đúng phần mềm đang chạy.
- Produces: `python -m instance_api.migrate`, thay lệnh `alembic` của dịch vụ `migrate`.
- Produces: `InstanceSpec` thêm `image_prefix: str = "agentic"`, `url: str | None = None`. Biến `IMAGE_PREFIX` trong `.env`.
- Produces: `LocalComposeDriver.create` không đóng gói. Thiếu image nào thì raise `DriverError("Chưa có image <tên>. Chạy: bundle/build.sh <phiên bản>")` **trước** khi gọi `up`.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_migrate_fresh_db_reaches_head(empty_database_url): ...            # current == head
def test_migrate_skips_when_db_is_newer(database_url):                     # Điểm soát 1
    set_alembic_version(database_url, "9999_tuong_lai")
    r = run_module("instance_api.migrate", DATABASE_URL=database_url)
    assert r.returncode == 0 and "mới hơn" in r.stderr
    assert alembic_version(database_url) == "9999_tuong_lai"
def test_migrate_fails_when_db_unreachable(): ...                          # returncode != 0

def test_health_reports_version_baked_in_image(stack): assert health(stack)["bundle_version"] == "test"
def test_backup_image_has_no_bind_mount(stack): ...                        # backup.sh nằm trong image

def test_missing_image_leaves_running_instance_alone(driver, spec):        # Điểm soát 2
    driver.create(spec); before = container_started_at(spec, "api")
    with pytest.raises(DriverError, match="bundle/build.sh khong-co"): driver.create(replace(spec, bundle_version="khong-co"))
    assert container_started_at(spec, "api") == before and health(spec)["status"] == "ok"
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest bundle control -m "docker or not docker" -k "migrate or baked or bind_mount or missing_image" -q`
- [ ] **Bước 3: Viết code.** `migrate.py`: đọc phiên bản hiện tại của CSDL; nếu có và không nằm trong thư mục migration của image thì in cảnh báo ra stderr và thoát 0, ngoài ra chạy `upgrade head`. Trong `_up_command` thay `--build` bằng `--no-build --pull never`. Fixture phiên (`scope="session"`) chạy `bundle/build.sh test` một lần cho mọi test Docker.
- [ ] **Bước 4: Chạy lại, thấy PASS.** Chạy thêm toàn bộ test nhanh và Docker của 0a.
- [ ] **Bước 5: Commit.** `feat(bundle): versioned images and migrations that tolerate a newer database`

### Task 2: Sao lưu có nhãn và khôi phục tại bản chạy

**Files:**
- Create: `bundle/backup/restore.sh`
- Modify: `bundle/backup/backup.sh`, `bundle/compose.yaml` (truyền `INSTANCE_ID` cho `backup`), `control/src/control/drivers/{base,local_compose}.py`
- Test: `bundle/tests/test_backup_script.py`, `control/tests/driver_contract.py` (mới, `LocalComposeDriver` chạy qua `test_local_compose_driver.py`)

**Interfaces:**
- Produces: `backup.sh now [nhãn]` in đường dẫn file; `backup.sh list` in mỗi dòng `<tên>\t<số byte>`, mới nhất trước; `restore.sh <tên>`.
- Produces: mã thoát của `restore.sh`: `0` xong; `2` từ chối, CSDL chưa bị đụng; mã khác là hỏng giữa chừng.
- Produces trong `DeployDriver`:

```python
@dataclass(frozen=True)
class BackupInfo: name: str; size: int                       # thời điểm đọc từ tên file

class RestoreRefused(DriverError): ...                       # CSDL chưa bị đụng

def stop(self, project: str, beat=...) -> None               # dừng, giữ volume và bí mật
def backup(self, project: str, label: str, beat=...) -> str  # tên file
def list_backups(self, project: str) -> list[BackupInfo]
def restore(self, project: str, name: str, beat=...) -> None
```

- [ ] **Bước 1: Viết test chưa đạt.** Bộ test chung nhận fixture `driver` và `spec`, không dùng gì riêng của Compose:

```python
def test_backup_then_restore_brings_data_back(driver, spec):
    driver.create(spec); psql(spec, "CREATE TABLE t AS SELECT 'cũ' v"); name = driver.backup(spec.project, "nang-cap")
    psql(spec, "UPDATE t SET v = 'mới'"); driver.restore(spec.project, name)
    assert psql(spec, "SELECT v FROM t") == "cũ" and health(spec)["status"] == "ok"   # api tự nối lại
def test_restore_refuses_truncated_file(driver, spec): ...            # Điểm soát 3: RestoreRefused, dữ liệu còn
def test_restore_refuses_other_instance_dump(driver, spec): ...       # Điểm soát 3
@pytest.mark.parametrize("name", ["../x.sql.gz", "khong-co.sql.gz", "a b", "-rf"])
def test_restore_refuses_bad_name(driver, spec, name): ...
def test_labels_do_not_push_out_daily(...):   # 7 bản hằng ngày + 5 bản nang-cap → còn 7 và 3
def test_stop_then_create_keeps_data(driver, spec): ...               # status "stopped" rồi "running"
```

- [ ] **Bước 2: Chạy, thấy FAIL.**
- [ ] **Bước 3: Viết `restore.sh` theo đúng thứ tự này.** Bước 1 đến 4 hỏng thì xóa `app_restore` và thoát 2.
  1. Tên khớp `^[0-9]{8}T[0-9]{6}Z(-[a-z]+)*\.sql\.gz$`, file có thật, `gunzip -t` đạt.
  2. Xóa `app_restore` nếu còn từ lần trước, rồi tạo mới.
  3. Nạp với `ON_ERROR_STOP=1` trong một transaction.
  4. `registry.instance_identity.id` trong `app_restore` bằng `$INSTANCE_ID`.
  5. Nối vào CSDL `postgres`, ngắt mọi kết nối tới `app`, rồi **trong một transaction** đổi `app` thành `app_old` và `app_restore` thành `app`. Có kết nối chen vào thì thử lại tối đa 5 lần.
  6. Xóa `app_old`.
- [ ] **Bước 4: Viết ba hàm của driver.** Dùng `docker compose -p <dự án> exec -T backup ...`, giữ khóa dự án. Mã 2 thành `RestoreRefused`.
- [ ] **Bước 5: Chạy lại, thấy PASS. Commit.** `feat(bundle): labelled backups and verified restore`

### Task 3: Server, thao tác đang chạy, và khóa một thao tác

**Files:**
- Create: `control/migrations/versions/0002_operations_and_servers.py`, `control/src/control/servers.py`
- Modify: `control/src/control/{models,settings,api,worker}.py`, `control/src/control/provisioning/{activities,workflow,starter,reconcile}.py`
- Test: `control/tests/test_servers.py`, `control/tests/test_operations.py`

**Interfaces:**
- Produces: bảng `registry.server(key text PK, name, driver CHECK IN ('local','coolify'), country char(2), base_domain, image_prefix, coolify_url, coolify_server_uuid, coolify_project_uuid, coolify_environment)`. Migration thêm sẵn dòng `local`: "Máy này", `VN`, prefix `agentic`.
- Produces: `registry.instance` bỏ cột `driver`, thêm `server_key` (FK, dòng cũ nhận `local`), `operation`, `operation_args jsonb NOT NULL DEFAULT '{}'`, `removed_at`, `purged_at`.
- Produces: `make_driver(server: Server, settings: Settings) -> DeployDriver`. Driver `coolify` raise `ValueError` cho tới Task 10.
- Produces: `begin_operation(session, inst, operation, *, allowed: set[str], args: dict = {}) -> None`. Khóa dòng, kiểm rảnh và đúng trạng thái, ghi cột; raise `HTTPException(409)`. Dùng cho cả `publish` và `retry` cũ.
- Produces: activity `finish_operation(instance_id, status, reason, changes: dict)`: ghi trạng thái, xóa `operation`, ghi nhật ký trong một transaction. Thay `mark_status`.
- Produces: `ProvisionStarter.start(instance_id: str, operation: str)`, thay `start_provision`. Workflow id `op-{instance_id}`; bảng `WORKFLOWS: dict[str, type]` chọn workflow theo thao tác.
- Produces: lệnh `uv run python -m control.servers add|list`. Không nhận token qua tham số.
- Produces: `POST /api/businesses` nhận `server` tùy chọn, mặc định `Settings.default_server = "local"`; `GET /api/servers`; `InstanceOut` thêm `operation`, `bundle_version`, `latest_version`, `server`, `removed_at`.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_two_operations_at_once_one_wins(session_factory, instance): ...   # Điểm soát 4: hai luồng thật, một 409
def test_reconcile_restarts_any_stuck_operation(...):                      # operation='upgrade', quá 60 giây → start(id, "upgrade")
def test_finish_operation_clears_and_audits(...): ...
def test_publish_blocked_outside_vietnam(client, server_sg):               # K14
    r = client.post("/api/businesses/duc-anh/publish")
    assert r.status_code == 422 and "ngoài Việt Nam" in r.json()["detail"]
def test_publish_uses_current_bundle_version(...): ...                     # nháp tạo lúc 0.1.0, phát hành lúc 0.2.0 → 0.2.0
def test_migration_0002_keeps_existing_rows(...): ...                      # dữ liệu 0001 còn đủ, server_key = 'local'
```

- [ ] **Bước 2: Chạy, thấy FAIL. Bước 3: Viết code.** Bộ quét chọn theo `operation IS NOT NULL`, không theo `status`.
- [ ] **Bước 4: Chạy lại, thấy PASS**, gồm toàn bộ test cũ của `control` sau khi đổi tên hàm. **Commit.** `feat(control): servers and one operation at a time per instance`

### Task 4: Tạm dừng và chạy lại

**Files:**
- Create: `control/src/control/lifecycle_api.py`, `control/src/control/provisioning/lifecycle.py`
- Modify: `control/src/control/provisioning/activities.py`
- Test: `control/tests/test_lifecycle_api.py`, `control/tests/test_lifecycle_workflows.py`

**Interfaces:**
- Consumes: `begin_operation`, `finish_operation`, `driver.backup`, `driver.stop`.
- Produces: `POST /api/businesses/{slug}/pause` và `/resume`, trả 202 và `BusinessOut`.
- Produces: activity `backup_instance(instance_id, label) -> str`, `stop_instance(instance_id)`. Báo sống như `create_instance`, tối đa 30 phút, thử lại 3 lần.
- Produces: workflow `PauseInstance`: sao lưu nhãn `tam-dung`, rồi dừng. `resume` dùng lại `ProvisionInstance`.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
async def test_pause_backs_up_before_stopping(env): assert calls == ["backup:tam-dung", "stop", "finish:paused"]
async def test_pause_backup_failure_keeps_running(env): assert "stop" not in calls and finish == ("running", ANY_REASON)
def test_resume_gets_new_port_when_taken(acts, paused): ...          # Điểm soát 6
@pytest.mark.parametrize("status", ["draft", "provisioning", "paused", "removed", "error"])
def test_pause_only_from_running_409(client, set_status, status): ...
```

- [ ] **Bước 2: FAIL. Bước 3: Viết code. Bước 4: PASS. Commit.** `feat(control): pause and resume`

### Task 5: Nâng cấp, tự lùi, và nâng cấp cả nhóm

**Files:**
- Modify: `control/src/control/{lifecycle_api,settings}.py`, `control/src/control/provisioning/{activities,lifecycle,starter}.py`
- Create: `bundle/tests/broken_images.py`
- Test: `control/tests/test_lifecycle_workflows.py`, `tests/e2e/test_lifecycle.py`

**Interfaces:**
- Produces: `POST /api/businesses/{slug}/upgrade`, đích luôn là `Settings.bundle_version`. Đang ở bản đó thì 409 "Đang ở bản mới nhất".
- Produces: `POST /api/upgrades`: nâng mọi bản `running`, đang rảnh, chưa ở bản đích. Trả `{"target", "slugs"}`, bản đầu danh sách là bản thử trước. Đang có đợt chạy dở thì 409.
- Produces: `create_instance(instance_id, bundle_version: str | None = None)`; `wait_version(instance_id, bundle_version)`: health `ok`, đúng `instance_id`, đúng `bundle_version`, và `blueprint_versions` có phiên bản schema của bản phát hành đang dùng. Tối đa 5 phút.
- Produces: workflow `UpgradeInstance -> "upgraded" | "rolled_back" | "error" | "skipped"`:
  1. Sao lưu nhãn `nang-cap`. Hỏng thì về `running` kèm lý do, trả `skipped`.
  2. `create_instance(đích)`, `wait_version(đích)`. Đạt thì ghi `bundle_version = đích`.
  3. Hỏng ở bước 2: `create_instance(cũ)`, `wait_version(cũ)`. Đạt thì `running`, lý do "Nâng lên {đích} không được, đã lùi về {cũ}. {lỗi gốc}". Không đạt thì `error`, lý do kèm tên file sao lưu.
- Produces: workflow `UpgradeFleet(slugs, target)`, id `fleet-upgrade`: chạy lần lượt từng `UpgradeInstance`, **dừng ở kết quả đầu tiên khác `upgraded`**, ghi nhật ký `fleet.stopped` kèm slug và các bản chưa nâng.

- [ ] **Bước 1: Viết test chưa đạt.** `broken_images.py` dựng ba image từ `:test`: `next` (thêm một migration), `next-broken` (thêm migration, `uvicorn` thoát 1), `next-old-schema` (health không đọc được schema của bản phát hành).

```python
async def test_rollback_order(env): ...            # sao lưu, dựng mới, hỏng, dựng cũ, chờ bản cũ, running kèm lý do
async def test_rollback_failure_names_backup(env): assert status == "error" and backup_name in reason
async def test_fleet_stops_after_first_failure(env): assert upgraded == ["a"] and untouched == ["c", "d"]   # b hỏng

# e2e, Docker thật
def test_broken_upgrade_rolls_back_and_neighbour_untouched():              # Điểm soát 1, và bảng Kiểm tra của spec
    # A có dữ liệu, nâng lên next-broken: CSDL đã ở migration mới, A lùi về test, dữ liệu còn
    # container của B có cùng StartedAt trước và sau
def test_worker_killed_mid_upgrade_finishes(): ...                         # Điểm soát 5
```

- [ ] **Bước 2: FAIL. Bước 3: Viết code. Bước 4: PASS. Commit.** `feat(control): upgrade with automatic rollback, one canary first`

### Task 6: Gỡ, dựng lại, xóa hẳn

**Files:**
- Modify: `control/src/control/{lifecycle_api,settings}.py`, `control/src/control/provisioning/{activities,lifecycle}.py`
- Test: `control/tests/test_lifecycle_api.py`, `control/tests/test_lifecycle_workflows.py`, `tests/e2e/test_lifecycle.py`

**Interfaces:**
- Produces: `POST .../remove`, `.../purge` nhận `{"confirm_name": str}`; `POST .../rebuild` không cần. Sai tên trả 422 "Tên gõ lại không khớp".
- Produces: `same_name(a: str, b: str) -> bool`, theo cách so ở Ràng buộc chung.
- Produces: `Settings.keep_removed_days: int = 30`; `InstanceOut.purge_after: datetime | None`.
- Produces: activity `destroy_instance(instance_id, remove_data: bool)`; workflow `RemoveInstance`, `PurgeInstance`. `rebuild` dùng lại `ProvisionInstance`.
- `RemoveInstance` từ `running`: sao lưu nhãn `go`, rồi `destroy(remove_data=False)`. Từ `paused`: không sao lưu, vì lúc tạm dừng đã làm. Từ `error`: thử sao lưu, hỏng thì ghi nhật ký và vẫn gỡ. Từ `draft`: API chuyển thẳng sang `removed`, không chạy workflow.
- Dựng lại từ một bản gỡ lúc còn nháp thì về `draft`, vì chưa có bản phát hành.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_confirm_name_accepts_nfd_and_spaces(): assert same_name(unicodedata.normalize("NFD", "Công ty Đức Anh") + " ", "Công ty Đức Anh")  # Điểm soát 7
def test_remove_wrong_name_422(client, running, starter): ...              # starter không được gọi
def test_purge_before_30_days_409(client, removed): ...                    # thông báo nêu ngày được xóa
async def test_remove_running_stops_when_backup_fails(env): ...            # vẫn running, không destroy
async def test_remove_error_goes_on_when_backup_fails(env): ...
def test_removed_then_rebuilt_has_data_and_release():                      # e2e, điểm soát 8
def test_purge_leaves_no_volume_and_no_env_file(): ...                     # e2e
```

- [ ] **Bước 2: FAIL. Bước 3: Viết code. Bước 4: PASS. Commit.** `feat(control): remove with 30-day retention, rebuild and purge`

### Task 7: Khôi phục từ Studio

**Files:**
- Modify: `control/src/control/lifecycle_api.py`, `control/src/control/provisioning/{activities,lifecycle,starter}.py`
- Test: `control/tests/test_lifecycle_api.py`, `control/tests/test_lifecycle_workflows.py`, `tests/e2e/test_lifecycle.py`

**Interfaces:**
- Produces: `GET /api/businesses/{slug}/backups -> [{"name", "size", "taken_at", "label"}]`. API không gọi driver, vì token Coolify chỉ worker có: `starter.list_backups(instance_id) -> list[dict]` chạy workflow `ListBackups` và chờ tối đa 30 giây. Không kịp hoặc bản chạy đang dừng thì 503 kèm lý do.
- Produces: `POST /api/businesses/{slug}/restore` nhận `{"backup": str, "confirm_name": str}`.
- Produces: workflow `RestoreInstance`: sao lưu nhãn `khoi-phuc` (từ `error` thì hỏng vẫn đi tiếp), `driver.restore`, `create_instance`, `wait_healthy`, `push_release`. `RestoreRefused` không thử lại và giữ nguyên trạng thái cũ.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
async def test_restore_takes_safety_backup_first(env): ...
async def test_refused_restore_keeps_status_with_reason(env): ...
def test_restore_from_before_upgrade():                                    # e2e, điểm soát 9
    # sao lưu ở test (bản phát hành 1), nâng lên next, khôi phục
    # → dữ liệu cũ, CSDL ở migration của next, release_version == 1, health ok
```

- [ ] **Bước 2: FAIL. Bước 3: Viết code. Bước 4: PASS. Commit.** `feat(control): list backups and restore`

### Task 8: Các nút trên Studio, và hướng dẫn vận hành

**Files:**
- Create: `web/studio/src/pages/{InstanceActions,ConfirmByName,BackupList}.tsx` và file test cùng tên
- Modify: `web/studio/src/{api,status}.ts`, `web/studio/src/pages/{BusinessDetail,BusinessList,CreateBusiness}.tsx`, `docs/van-hanh/lat-0.md`

**Interfaces:**
- Consumes: mọi đường vào ở Task 3 đến 7.
- Nhãn khi `operation` khác `null`: `provision` "Đang tạo", `pause` "Đang tạm dừng", `resume` "Đang chạy lại", `upgrade` "Đang nâng cấp", `restore` "Đang khôi phục", `remove` "Đang gỡ", `purge` "Đang xóa hẳn". Rảnh thì dùng nhãn trạng thái cũ.
- Trang chi tiết tự cập nhật mỗi 2 giây khi `operation` khác `null`.

- [ ] **Bước 1: Viết test chưa đạt.**

```tsx
test.each([["running", ["Mở bản chạy", "Nâng cấp", "Tạm dừng", "Khôi phục", "Gỡ"]], ["paused", ["Chạy lại", "Gỡ"]],
           ["removed", ["Dựng lại", "Xóa hẳn"]], ["error", ["Thử lại", "Khôi phục", "Gỡ"]]])("nút theo trạng thái %s", ...)
test("đang có thao tác thì mọi nút đều tắt", ...)
test("Gỡ: chưa gõ đúng tên thì nút xác nhận tắt; gõ dạng NFD vẫn được", ...)
test("đã lùi bản: hiện lý do dù trạng thái là Đang chạy", ...)
test("Xóa hẳn bị tắt trước hạn và ghi rõ ngày", ...)
test("danh sách: Nâng cấp tất cả nói rõ bao nhiêu bản và bản nào thử trước", ...)
test("chỉ có một server thì form tạo không hỏi server", ...)
```

- [ ] **Bước 2: FAIL. Bước 3: Viết code.** Hộp xác nhận nói rõ hậu quả: Gỡ "Dữ liệu được giữ 30 ngày"; Khôi phục "Mọi thay đổi sau {giờ} sẽ mất. Hệ thống sao lưu trước khi khôi phục"; Xóa hẳn "Xóa cả dữ liệu và bản sao lưu, không lấy lại được".
- [ ] **Bước 4: PASS.** `pnpm -C web/studio test --run` và `build`. Mở Studio thật, làm lần lượt cả bảy thao tác trên một business.
- [ ] **Bước 5: Sửa `lat-0.md`.** Thay phần dọn bằng lệnh Python bằng các nút, thêm `bundle/build.sh`, cách nâng cấp, khôi phục và việc cần làm khi thấy `error` sau nâng cấp. Mọi lệnh trong đó phải được chạy thật.
- [ ] **Bước 6: Chạy toàn bộ test. Commit.** `feat(studio): lifecycle actions`

**Xong phần A thì dừng, báo kết quả.** Phần B chỉ bắt đầu khi có đủ mục ở "Cần có trước phần B".

---

# Phần B. Trên server

> **Tình trạng phần B, ngày 28/12/2026:** code xong; mọi bước đã chạy trên một Coolify 4.7.13 thật dựng trong máy (`dev/coolify-lab`). Ba bước còn để trống phải chạy lại trên server, sau khi có token Coolify và kho image. Kết quả khác dự kiến ghi ở `docs/van-hanh/coolify.md`, mục "Điều đã kiểm".

### Task 9: Thử từng lời gọi trên Coolify thật

Spec đòi làm việc này trước khi viết driver. Kết quả là một bảng sự thật, không phải code dùng tiếp.

**Files:**
- Create: `docs/van-hanh/coolify.md`, `control/tests/fixtures/coolify/*.json` (câu trả lời thật, đã bỏ token, IP và tên miền)

- [x] **Bước 1: Đẩy image.** `bundle/build.sh 0.2.0 --prefix <kho> --push --platform linux/amd64`. Trên server, `docker pull` được.
- [x] **Bước 2: Thử bằng `curl`, ghi câu trả lời thật.** Mỗi dòng ghi "đúng" hoặc "sai, thực tế là…":

| # | Cần biết |
|---|---|
| 1 | `GET /version` trả `4.7.13` |
| 2 | `POST /services` với `docker_compose_raw` (base64), `urls`, `instant_deploy: false` trả `uuid` |
| 3 | `${SERVICE_PASSWORD_64_DB}` được sinh, giữ nguyên qua `PATCH`, `stop` và `start` |
| 4 | Token không có `read:sensitive`: `GET /services/{uuid}` và `/envs` không lộ giá trị mật khẩu |
| 5 | `PATCH /envs/bulk` với `is_literal: true` giữ đúng `Xưởng #1 "A" $5` |
| 6 | `migrate` thoát 0 không làm trạng thái dịch vụ thành lỗi |
| 7 | `https://<slug>.<miền>` có chứng chỉ, vào đúng `web`; `db` không mở port; hai dịch vụ không nối được db của nhau |
| 8 | Image không tồn tại: `start` trả gì, bản đang chạy còn sống không |
| 9 | `scheduled-tasks` với `enabled: false`: tạo, `execute`, đọc `status` và `message`; `message` có bị cắt không; lệnh thoát 2 hiện thế nào |
| 10 | `stop?docker_cleanup=false` giữ volume; `start` lại đọc được dữ liệu cũ |
| 11 | `DELETE` với `delete_volumes=true` không để lại volume |

- [x] **Bước 3: Đối chiếu với mục "Điều đã kiểm chứng" và sửa Task 10 cho khớp.** Dòng 3, 4, 8 hoặc 10 sai thì dừng và hỏi lại, vì cách giữ mật khẩu hoặc cách lùi bản phải đổi.
- [x] **Bước 4: Xóa dịch vụ thử. Commit.** `docs: verified Coolify API behaviour`

### Task 10: `CoolifyDriver`

**Files:**
- Create: `control/src/control/drivers/{coolify,coolify_compose}.py`
- Modify: `control/src/control/servers.py`, `control/src/control/provisioning/activities.py`
- Test: `control/tests/test_coolify_driver.py` (dùng `httpx.MockTransport` và câu trả lời thật của Task 9), `control/tests/test_coolify_compose.py`

**Interfaces:**
- Produces: `render(compose: dict) -> str`. Từ `bundle/compose.yaml`: bỏ `name`, `build`, `ports`; thay `DB_PASSWORD` bằng `SERVICE_PASSWORD_64_DB`; giữ mọi thứ khác. Không có file Compose thứ hai viết tay.
- Produces: `CoolifyDriver(base_url, token, server_uuid, project_uuid, environment, bundle_dir, http=None)`, đủ mọi hàm của `DeployDriver`. `holds_port` trả `False`.
- Produces: `reserve_endpoint` trên server Coolify trả `https://{slug}.{base_domain}`, không cấp port.
- Cách làm từng việc:
  - Tìm dịch vụ theo `name == project` ở `GET /services`. Hai dịch vụ cùng tên thì raise `DriverError`, không đoán.
  - `create`: chưa có thì `POST` với `instant_deploy: false`; ghi biến bằng `envs/bulk`; `start`; rồi hỏi `/api/health` tới khi `bundle_version` đúng, tối đa 5 phút. Hết giờ thì `DriverError` kèm đường dẫn tới trang log của dịch vụ trên Coolify.
  - `stop` và `destroy(remove_data=False)`: `stop?docker_cleanup=false`. `destroy(remove_data=True)`: `DELETE` kèm volume.
  - `backup`, `list_backups`, `restore`: tạo task tắt lịch trong container `backup`, `execute`, chờ `executions`, rồi xóa task.
  - Mọi lỗi HTTP qua một hàm bỏ token khỏi thông báo.

- [x] **Bước 1: Viết test chưa đạt.**

```python
def test_render_has_no_build_ports_or_password_value(): ...
def test_render_matches_bundle_services(): ...                    # đủ dịch vụ, mem_limit và healthcheck như gói gốc
def test_create_after_lost_response_reuses_service(): ...         # Điểm soát 10
def test_start_ok_but_old_version_still_up_is_an_error(): ...     # Điểm soát 2 và 11
def test_business_name_sent_as_literal(): ...                     # Điểm soát 12
def test_remove_keeps_service_and_never_calls_delete(): ...
def test_token_never_in_error_or_log(caplog): ...
def test_wrong_coolify_version_refused(): ...                     # khác 4.7.13 thì nói rõ, không chạy
```

- [x] **Bước 2: FAIL. Bước 3: Viết code. Bước 4: PASS. Commit.** `feat(control): Coolify driver`

### Task 11: Cùng bộ test trên server thật

**Files:**
- Create: `tests/e2e/test_coolify.py` (marker mới `coolify`, mặc định bỏ qua, đọc `COOLIFY_TEST_*`)
- Modify: `control/tests/driver_contract.py` nếu cần tách phần `psql`, `docs/van-hanh/coolify.md`, `pyproject.toml`

- [x] **Bước 1: Chạy `driver_contract.py` với `CoolifyDriver`.** Mọi test đạt, không bỏ qua test nào. Phần đọc CSDL dùng chính cách chạy lệnh trong container của driver. Tên dự án thử bắt đầu bằng `biz-e2e-`; dọn cả lúc bắt đầu và kết thúc, chỉ đụng tên có tiền tố đó.
- [x] **Bước 2: Chạy bảng "Kiểm tra" của spec trên server.** Hai business; A không nối được db của B; tắt trung tâm cả hai vẫn mở; nâng cấp A bằng `next-broken` thì A lùi và B không gián đoạn; khôi phục A.
- [x] **Bước 3: Viết `coolify.md`.** Chuẩn bị server, thêm server bằng `control.servers add`, đặt token, đẩy image, nâng cấp cả nhóm, xem log, giới hạn cấp chứng chỉ của Let's Encrypt. Mọi lệnh đã chạy thật. Kèm số RAM đo trên server.
- [x] **Bước 4: Chạy toàn bộ test. Commit.** `test: driver contract on a real Coolify server`

---

## Xong khi

| Điều kiện của lộ trình | Kiểm ở |
|---|---|
| Cùng bộ kiểm thử của 0a chạy trên server | Task 11 |
| Nâng cấp hỏng thì lùi được | Task 5 trên máy, Task 11 trên server |
| Khôi phục từ bản sao lưu và mở được | Task 7 trên máy, Task 11 trên server |
