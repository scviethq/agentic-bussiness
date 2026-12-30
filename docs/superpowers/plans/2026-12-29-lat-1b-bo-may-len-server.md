# Lát 1b: Đưa bộ máy vào bản chạy trên server — kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Phạm vi:** phần 1b của lát 1 trong [lộ trình](../../../thiet-ke-chi-tiet.md). [Lát 1a](2026-12-29-lat-1a-bo-may-chay-luong.md) đã xong, chạy trên máy phát triển.

**Mục tiêu:** Một doanh nghiệp trên tino2 chạy trọn một đơn bán buôn. BA đổi mức chiết khấu tự duyệt, bấm phát hành trên Studio, đơn sau theo mức mới ngay. Nâng cấp phần mềm hoặc khôi phục sao lưu khi còn hồ sơ dở thì hồ sơ đó chạy tiếp, không ghi trùng.

**Kiến trúc:** Mỗi bản chạy có thêm hai tiến trình: Temporal và worker của `services/engine`. Temporal ghi vào chính database của bản chạy, ở schema riêng, nên một bản sao lưu chứa cả hai ở cùng một thời điểm. Trung tâm dùng thư viện `core` để kiểm bản thiết kế trước khi phát hành, và ra lệnh cho bản chạy bằng gói đã ký như lúc gửi bản phát hành.

**Công nghệ:** Như lát 1a, thêm `temporalio/server:1.33.0` và `temporalio/admin-tools:1.33.0`, hai image gói Studio đang dùng. Không thêm thư viện nào, không gọi AI.

**Spec:** [thiet-ke-chi-tiet.md](../../../thiet-ke-chi-tiet.md) mục 4.3, 4.4, 5.3, 5.4, 12, 16. Các quyết định dưới đây bổ sung cho spec.

## Quyết định cần bạn xem

1. **BA nạp bản thiết kế bằng file.** Màn hình khai vai trò, quy tắc, luồng thuộc lát 3 và 4, nên hiện chưa có chỗ nào để nhập. Trang doanh nghiệp trên Studio có thêm ba nút: "Tải file xuống", "Tải file lên", "Dùng mẫu Minh Phát". Muốn đổi một con số thì tải xuống, sửa, tải lên. Khi có màn hình thì ba nút này vẫn dùng được.

2. **Studio kiểm bản nháp và cho xem trước khi phát hành:** lỗi phải sửa, điều nên xem, và những gì khác với bản đang chạy, ví dụ "Sửa tham số: Mức chiết khấu tự duyệt". Còn lỗi phải sửa thì nút Phát hành không bấm được.

3. **Phát hành lại được bản cũ.** Đã cho phát hành nhiều lần thì phải có đường quay về khi phát hành nhầm. Lộ trình đang để việc này ở lát 3, tôi kéo lên vì chỉ thêm một nút.

4. **Nút "Chạy thử một đơn" nằm trên Studio, không nằm trên trang của doanh nghiệp.** Trang của doanh nghiệp chưa có đăng nhập (lát 2a) mà ai cũng mở được, nên không đặt nút ở đó. BA chọn luồng, nhập chiết khấu, bấm chạy; vài giây sau thấy từng bước, quy tắc nào khớp, bản phát hành số mấy. Hệ thống tự tạo người giả và hàng hóa giả, và bấm duyệt hộ. Khi doanh nghiệp có người dùng thật thì nút này tự tắt.

5. **Phần mềm nguồn vẫn là giả** cho tới lát 2. Studio ghi rõ "đang dùng dữ liệu thử".

6. **Temporal ghi chung database với bản chạy,** ở schema riêng. Gói Studio thì tách riêng. Tôi chọn khác vì khôi phục: tách riêng thì database quay về hôm qua mà Temporal vẫn nhớ hôm nay, hồ sơ dở sẽ lệch. Đã thử thật, xem bảng dưới.

7. **Kiểm lỗi thiết kế chỉ chặn lúc phát hành.** Bản đã chạy rồi thì không bị kiểm lại bằng bộ kiểm tra mới hơn. Nếu không, một lần nâng cấp phần mềm có thể làm đứng doanh nghiệp đang hoạt động.

8. **Lùi K06, K07, K09, K11, K22 sang lát 2a.** Spec xếp năm mã này vào 1b, nhưng chúng cần danh sách người dùng thật và kết nối thật, mà hai thứ đó tới 2a mới có. K14 (server ở Việt Nam) đã làm từ lát 0b.

9. **tino2 chứa được khoảng 15 doanh nghiệp.** Con số 330 MB tôi ước lượng ở kế hoạch 1a là thấp: một doanh nghiệp sẽ dùng khoảng **430 MB** lúc rảnh. tino2 đang trống khoảng 8 GB, tức tối đa 18, nhưng nên chừa chỗ cho lúc bận. Muốn nhiều hơn thì thêm RAM hoặc thêm server.

**Việc trên tino2 (Task 8) cần bạn đồng ý riêng khi tới lúc:** đẩy tag lên GitHub, nâng Studio, tạo doanh nghiệp thử. Doanh nghiệp `dnx` của bạn giữ nguyên ở 0.3.0 cho tới khi bạn bấm Nâng cấp.

**Ngoài kế hoạch này:** đổi con số ngay trên bản chạy, nạp Excel, luồng theo lịch (1c); đăng nhập và màn hình cho nhân viên (2a); hộp duyệt, AI, ghi vào Odoo và NetSuite thật (2b); màn hình khai báo thay cho file (3, 4). Chuyện "giá đổi giữa lúc duyệt và lúc tạo đơn" chốt ở 2b, khi có giá thật.

## Điều đã kiểm chứng ngày 29/12/2026

| Điều | Kết quả |
|---|---|
| Temporal 1.33.0 dùng chung database, mỗi phần một role có `search_path` riêng, 4 shard | Chạy. Chỉ cần biến môi trường, không cần file cấu hình |
| Hồ sơ đang chờ duyệt → sao lưu → duyệt tiếp → khôi phục bản sao lưu | Hồ sơ quay lại đúng chỗ chờ duyệt và chạy tiếp. Đúng cả khi có và không khởi động lại Temporal |
| **Lỗi thật:** đơn đã tạo ở nguồn sau lúc sao lưu | Sau khi khôi phục bị tạo **lần hai**. Sửa ở Task 1 |
| **Lỗi thật:** lùi về image cũ | Trung tâm luôn dùng `compose.yaml` mới nhất. Image 0.3.0 không có worker nên container đó chết lặp lại, bản lùi bị coi là hỏng. Sửa ở Task 3 |
| Bản nháp do Studio tạo | Chỉ vướng K16, vì component system chưa có tên. Có tên là sạch |
| Đổi `self_approve_max` của Minh Phát từ 5 lên 7 | Không lỗi. Lên 8 thì K25 chặn, vì kịch bản mẫu ghi "8% phải có Trưởng phòng duyệt". Đúng ý, nhưng câu báo đang in cả dữ liệu Python. Sửa ở Task 4 |
| Kích thước image api khi có thêm bộ máy | 254 MB lên 317 MB |
| `compose.yaml` từ v0.2.0 tới nay | Không đổi, nên một file cũ dùng cho cả 0.2.0 và 0.3.0 |

RAM lúc rảnh:

| | `dnx` trên tino2 | Thêm ở 1b, đo trong máy |
|---|---|---|
| api | 158 MB | |
| db | 32 MB | + khoảng 55 MB |
| web, backup | 11 MB | |
| Temporal | | 108 MB (của Studio trên tino2: 118 MB) |
| worker | | 69 MB |
| **Tổng** | **201 MB** | **khoảng 430 MB** |

## Ràng buộc chung

- Giữ mọi ràng buộc của lát 0 và 1a. Kho công khai: không mật khẩu, token, email thật, IP hay dữ liệu khách.
- Schema bản thiết kế vẫn là 1.3.
- Không dịch vụ mới nào mở port hay vào mạng của Traefik. Điểm vào duy nhất của bản chạy vẫn là `web`.
- **Migration chỉ thêm, không sửa:** image 0.3.0 phải chạy được trên database của 0.4.0.
- `NUM_HISTORY_SHARDS` là **4** và không bao giờ đổi: Temporal không cho đổi sau khi đã có dữ liệu.
- Giới hạn RAM: `temporal` 384m, `worker` 256m, `temporal-setup` 128m.
- Khóa ký chỉ nằm ở `studio-worker`. Lệnh gửi bản chạy đi qua worker như khi gửi bản phát hành; api của Studio không ký.
- Lệnh đã ký chỉ có hiệu lực 5 phút, và gói bản phát hành không dùng làm lệnh được, cũng như ngược lại.
- Compose gửi qua Coolify không dùng ký hiệu `$` ngoài các biến đã có.
- Câu người dùng thấy viết bằng tiếng Việt, nói rõ phải làm gì.
- Phiên bản phần mềm của lát này: **0.4.0**.

## Các file

| File | Trách nhiệm |
|---|---|
| `services/engine/src/engine/main.py` | Tiến trình worker: nối Temporal, tạo namespace, báo còn sống |
| `services/engine/src/engine/trial.py` | Người giả, dữ liệu giả, chạy một đơn và bấm hộ |
| `adapters/src/adapters/fake.py` | Thêm `FakeSources`: nguồn giả cho mọi component system |
| `bundle/api/src/instance_api/{migrate,release,commands,main}.py` | Role của Temporal; kiểm khi nhận; nhận lệnh đã ký; báo tình trạng bộ máy |
| `bundle/api/migrations/versions/0003_engine.py` | `runtime.worker_beat`, cột `registry.app_user.trial` |
| `bundle/compose.yaml`, `bundle/older/0.3.0.yaml` | Gói mới; gói cũ cho các phiên bản tới 0.3.0 |
| `control/src/control/design_api.py` | Nạp, tải, kiểm bản nháp; phát hành; danh sách bản phát hành; chạy thử |
| `control/src/control/provisioning/release.py` | Workflow gửi bản phát hành và chạy thử |
| `core/src/core/{changes,trial}.py` | So hai bản thiết kế; danh sách luồng chạy thử được |
| `web/studio/src/pages/{Design,Trial}.tsx` | Hai phần mới trên trang doanh nghiệp |

## Review Focus

- BA tải lên nhầm file của doanh nghiệp khác → thấy ngay danh sách khác biệt dài trước khi bấm, và phát hành lại được bản cũ. (Task 4, 5)
- Hai BA cùng sửa bản nháp → người tải lên sau được báo "đã có người sửa", không ghi đè. (Task 4)
- Bản mới bỏ một vai trò hoặc đơn vị mà hồ sơ dở đang cần → hồ sơ vào hàng chờ chủ xử lý với lý do đọc được, không đứng im. (Task 1)
- Khôi phục bản sao lưu lấy từ trước 0.4.0, lúc chưa có Temporal → bản chạy lên được, bộ máy tự dựng lại phần còn thiếu. (Task 3)
- Bản phát hành bị bản chạy từ chối → bản đang chạy giữ nguyên, và các lần Chạy lại, Khôi phục sau đó không gửi lại bản hỏng ấy. (Task 5)

---

### Task 1: Bộ máy chịu được khôi phục và phát hành nhiều lần

**Files:**
- Modify: `core/src/core/compiler.py`, `services/engine/src/engine/{releases,gateway,people,activities}.py`
- Test: `services/engine/tests/{test_releases,test_gateway,test_runs}.py`

**Interfaces — Produces:**
- `compile_blueprint(doc, catalog, *, accepted: bool = False) -> Program`. `accepted=True`: bản đã nhận, bỏ qua kiểm tra. `releases.at` luôn dùng `accepted=True`.
- `Gateway._write` với lệnh `create`: chưa có dòng `runtime.tool_call` mà nguồn cho tìm theo khóa thì hỏi nguồn trước khi ghi.

- [ ] **Bước 1: Viết test.**

```python
def test_accepted_release_is_not_checked_again(engine, publish, minh_phat):
    minh_phat["systems"]["sys_1"]["name"] = ""            # K16
    seq = publish(minh_phat)
    assert at(engine, seq).program.rules

def test_write_after_restore_finds_the_old_document(world, gateway):
    first = gateway.call(order_call)
    world.sql("DELETE FROM runtime.tool_call")            # như vừa khôi phục bản sao lưu cũ hơn
    again = gateway.call(order_call)
    assert again.data == first.data and again.wrote and len(world.rows("order")) == 1

@pytest.mark.parametrize("gone", ["role", "unit", "module"])
async def test_new_release_drops_what_an_open_run_needs(office, minh_phat, gone): ...
    # hồ sơ chờ duyệt 8% -> phát hành bản đã bỏ vai trò, đơn vị hoặc phân hệ -> duyệt hoặc hết hạn
    # -> status "exception", reason không chứa "Lỗi trong hệ thống"; chủ hủy được
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest services/engine -q -n 6`
- [ ] **Bước 3: Sửa.** Chủ doanh nghiệp tính theo đơn vị còn lại gần nhất ở bản mới, nên bỏ đơn vị vẫn có người gỡ.
- [ ] **Bước 4: Chạy lại, thấy PASS,** kể cả `test_replay.py`: năm lịch sử cũ vẫn chạy được. **Commit.** `fix(engine): survive a restore and later releases`

### Task 2: Temporal và worker trong gói bản chạy

**Files:**
- Create: `services/engine/src/engine/main.py`, `bundle/api/migrations/versions/0003_engine.py`
- Modify: `bundle/compose.yaml`, `bundle/api/{Dockerfile,Dockerfile.dockerignore,pyproject.toml}`, `bundle/api/src/instance_api/{migrate,main,settings}.py`, `adapters/src/adapters/{__init__,fake}.py`
- Test: `bundle/tests/test_compose.py`, `bundle/api/tests/test_health.py`, `services/engine/tests/test_main.py`

**Interfaces — Produces:**
- `FakeSources(url: str)`: `Mapping[str, Adapter]`, trả `FakeAdapter` cho mọi mã component system, dùng chung một pool kết nối.
- `python -m engine.main` đọc `DATABASE_URL`, `TEMPORAL_ADDRESS`, `BUNDLE_VERSION`. Chưa có bản phát hành thì vẫn chạy và chờ. Nhận SIGTERM thì dừng nhận việc, chờ tối đa 10 giây.
- `runtime.worker_beat(one boolean PRIMARY KEY, bundle_version text, at timestamptz)`, ghi mỗi 10 giây, chỉ khi Temporal còn trả lời.
- `/api/health` thêm `"engine": "ok" | "down"` (`ok` là có nhịp dưới 45 giây, đúng phiên bản của api) và `"sources": "fake"`. `status` không phụ thuộc bộ máy.
- Dịch vụ mới: `temporal-setup` (chạy một lần), `temporal`, `worker`. `api` không chờ ba dịch vụ này.

- [ ] **Bước 1: Viết test.** Phần Compose đánh dấu `docker`.

```python
def test_engine_comes_up(stack): ...                    # health["engine"] == "ok" trong 60 giây
def test_temporal_lives_in_the_app_database(stack): ... # pg_database chỉ có app và postgres; schema temporal, temporal_visibility
def test_nothing_new_is_reachable_from_outside(stack): ...   # chỉ web có port
def test_broken_engine_does_not_take_the_page_down(stack): ... # dừng temporal -> /api/health vẫn 200, engine "down"
async def test_worker_waits_for_first_release(...): ...
def test_beat_from_another_version_is_down(...): ...
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `bundle/build.sh test && uv run pytest bundle -q -m docker -n 4 --dist loadgroup`
- [ ] **Bước 3: Role và schema.** `instance_api.migrate` sau khi chạy Alembic thì làm thêm, mỗi lần chạy đều làm lại được: tạo role `temporal` và `temporal_visibility` cùng mật khẩu của `app`, schema trùng tên, `ALTER ROLE … SET search_path = <schema>, public`, chuyển chủ mọi bảng trong hai schema về đúng role (sau khôi phục chúng thuộc `app`), `CREATE EXTENSION IF NOT EXISTS btree_gin`.
- [ ] **Bước 4: Compose.** `temporal-setup` dùng `admin-tools`, viết thẳng bốn lệnh `setup-schema -v 0.0` và `update-schema` cho hai schema, không dùng vòng lặp vì có ký hiệu `$`. `temporal`: `DBNAME=app`, `VISIBILITY_DBNAME=app`, `SQL_MAX_CONNS=10`, `SQL_VIS_MAX_CONNS=5`, 4 shard. `temporal` và `worker` nhận `DEPLOY_ID` để mỗi lần triển khai đều khởi động lại. Worker tự tạo namespace `default`, giữ 72 giờ.
- [ ] **Bước 5: Chạy lại, thấy PASS. Commit.** `feat(bundle): engine inside the instance`

### Task 3: Sao lưu, khôi phục, nâng cấp và lùi khi còn hồ sơ dở

**Files:**
- Create: `bundle/older/0.3.0.yaml` (chép từ `git show v0.3.0:bundle/compose.yaml`)
- Modify: `control/src/control/drivers/{base,local_compose,coolify}.py`, `control/src/control/provisioning/activities.py`, `control/{Dockerfile,Dockerfile.dockerignore}`, `bundle/tests/broken_images.py`
- Test: `control/tests/{driver_contract,test_local_compose_driver,test_coolify_driver,test_provision_activities}.py`

**Interfaces — Produces:**
- `compose_for(bundle_dir: Path, version: str) -> Path` ở `drivers/base.py`: file nhỏ nhất trong `older/` có số ≥ `version`, không có thì `compose.yaml`. Phiên bản không phải số thì luôn là `compose.yaml`.
- Cả hai driver sinh `DEPLOY_ID` mới ở mỗi lần `create`. `LocalComposeDriver` thêm `--remove-orphans`, để lùi về 0.3.0 không để lại Temporal và worker.
- `wait_version` và `wait_healthy` đòi `engine == "ok"` khi bản chạy có trả trường này; bản cũ không có thì bỏ qua.

- [ ] **Bước 1: Viết test.** Hồ sơ dở tạo bằng `docker exec` vào worker, gọi thẳng `Desk`.

```python
# driver_contract.py: chạy cho cả hai driver
def test_restore_keeps_open_runs_in_step(driver, spec, probe): ...
    # chờ duyệt -> sao lưu -> duyệt, tạo đơn -> khôi phục -> create -> lại chờ duyệt; duyệt -> chạy tới xong
def test_restore_a_backup_from_before_the_engine(driver, spec, probe): ...
def test_upgrade_with_an_open_run(driver, spec, probe): ...      # test -> next, duyệt, xong, đúng một đơn
def test_back_to_a_version_without_engine(driver, spec, probe): ...  # không còn container temporal, worker; status "running"

@pytest.mark.parametrize("version, file", [("0.2.0", "older/0.3.0.yaml"), ("0.3.0", "older/0.3.0.yaml"),
                                           ("0.4.0", "compose.yaml"), ("0.10.0", "compose.yaml"), ("test", "compose.yaml")])
def test_compose_for(version, file): ...
def test_upgrade_with_a_dead_worker_rolls_back(...): ...          # ảnh next-no-worker: api tốt, engine.main hỏng
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest control -q -m docker -n 4 --dist loadgroup`
- [ ] **Bước 3: Sửa driver.** Nguồn giả nằm cùng database nên cũng quay về theo bản sao lưu; test ghi trùng đã có ở Task 1 với nguồn tách riêng.
- [ ] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(control): restore, upgrade and roll back with open runs`

### Task 4: Nạp, kiểm và so bản thiết kế

**Files:**
- Create: `core/src/core/changes.py`, `control/src/control/design_api.py`, `control/migrations/versions/0005_releases.py`
- Modify: `core/src/core/simulate.py` (câu báo K25), `control/pyproject.toml`, `control/{Dockerfile,Dockerfile.dockerignore}`, `control/src/control/{api,catalog}.py`
- Test: `core/tests/{test_changes,test_simulate}.py`, `control/tests/test_design_api.py`, `control/tests/test_migrate.py`

**Interfaces — Produces:**
- `changes(old: dict, new: dict) -> list[Change]`, `Change(section: str, name: str, kind: "added" | "changed" | "removed")`. Một dòng cho mỗi mục trong từng phần, tên lấy từ `name` hoặc `label`; bỏ qua `layout` và `$schema`.
- `GET /api/businesses/{slug}/design` → `{revision, findings: [{code, message, blocking}], changes, releases: [{version, created_at, created_by, running}], sources}`. `changes` so với bản đang chạy.
- `GET …/design/file` tải bản nháp; `GET …/releases/{version}/file` tải một bản phát hành.
- `PUT …/design/file` `{revision, doc}`: quyền `edit`. Nâng schema 1.2 lên 1.3 nếu cần. Sai hình dạng thì 422 và không lưu; sai K01–K28 thì vẫn lưu nháp. `revision` cũ thì 409 "Đã có người sửa bản thiết kế này. Hãy tải bản mới nhất xuống rồi sửa lại". Ghi nhật ký.
- `POST …/design/example`: thay bản nháp bằng Minh Phát, cùng quy tắc `revision`.
- `business.name` trong file luôn bị thay bằng tên doanh nghiệp trên Studio. Tối đa 1 MB, như nginx của Studio đang đặt.

- [ ] **Bước 1: Viết test.**

```python
def test_change_one_number(minh_phat): ...        # [Change("params", "Mức chiết khấu tự duyệt", "changed")]
def test_key_order_is_not_a_change(minh_phat): ...
def test_new_business_has_no_blocking_error(client, business): ...
def test_broken_shape_is_refused_and_draft_kept(client, business): ...
def test_two_people_uploading(client, business): ...   # người sau 409, bản nháp là của người trước
def test_failed_scenario_reads_as_vietnamese(minh_phat): ...
    # "Kịch bản “Chiết khấu 8%: Trưởng phòng duyệt”: mong đợi cần duyệt, thực tế tự duyệt"
def test_unnamed_systems_get_a_name(...): ...          # migration 0005
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest core control -q -n 6`
- [ ] **Bước 3: Viết code.** Component system của doanh nghiệp mới tên "Phần mềm chính". Migration 0005 đặt "Phần mềm chính" cho hệ thống chưa có tên trong bản nháp, tăng `revision`, và thêm `release` vào ràng buộc của cột `operation`. Bản phát hành cũ giữ nguyên.
- [ ] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(control): upload, check and compare a design`

### Task 5: Phát hành nhiều lần

**Files:**
- Create: `control/src/control/provisioning/release.py`
- Modify: `control/src/control/{design_api,api,api_common,operations,models}.py`, `control/src/control/provisioning/{activities,starter}.py`, `bundle/api/src/instance_api/release.py`
- Test: `control/tests/{test_publish_api,test_provision_activities,test_lifecycle_workflows}.py`, `bundle/api/tests/test_release.py`

**Interfaces — Produces:**
- `POST …/publish` nhận `{version?: int}`. Trống: tạo bản mới từ bản nháp. Có số: gửi lại bản cũ như một lần gửi mới, `seq` lớn hơn, không tạo bản phát hành mới.
- Trạng thái nào thì làm gì: `draft` và `error` → `provision`; `running` → thao tác mới `release`, chỉ gửi, không dựng lại container; `paused` → 409 "Hãy bấm Chạy lại trước"; `removed` → 409 "Hãy bấm Dựng lại trước".
- Workflow `PublishRelease`: hỏng thì trạng thái vẫn là `running`, lý do "Chưa gửi được bản N, bản chạy vẫn dùng bản M. …".
- `_last_deployment` bỏ qua các lần gửi có `result` bắt đầu bằng `rejected`.
- `BusinessOut` thêm `running_version: int | None` (bản được nhận gần nhất).
- Bản chạy kiểm bằng `core.checks.check` sau khi so `seq`; có lỗi chặn thì 422 kèm danh sách. Cùng `seq` và cùng nội dung thì nhận như cũ, không kiểm lại.

- [ ] **Bước 1: Viết test.**

```python
def test_publish_again_only_sends(client, starter, running): ...        # operation "release", status "running"
def test_nothing_changed_is_refused(client, running): ...               # 409 "Bản nháp giống bản đang chạy"
def test_same_draft_after_a_lost_send_is_sent_again(...): ...           # không tạo bản phát hành thứ hai
def test_blocking_error_cannot_be_published(client, business): ...      # 422, có mã và câu báo
def test_old_version_again(client, running): ...                        # seq tăng, release không thêm dòng
def test_rejected_release_is_never_resent(activities): ...
def test_publish_from_error_uses_the_new_draft(...): ...
def test_failed_send_keeps_the_old_one_running(...): ...
def test_instance_refuses_a_bad_design(...): ...                        # 422, design.release không thêm dòng
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest control bundle/api -q -n 6`
- [ ] **Bước 3: Viết code.** Hai test cũ `test_publish_running_409` và `test_publish_from_error_409` đổi theo hành vi mới.
- [ ] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(control): publish more than once`

### Task 6: Chạy thử một đơn

**Files:**
- Create: `services/engine/src/engine/trial.py`, `bundle/api/src/instance_api/commands.py`, `core/src/core/trial.py`
- Modify: `services/engine/src/engine/demo.py` (dùng lại phần bấm hộ của `trial.py`), `control/src/control/design_api.py`, `control/src/control/provisioning/{release,activities,starter}.py`
- Test: `services/engine/tests/test_trial.py`, `bundle/api/tests/test_commands.py`, `core/tests/test_trial.py`, `control/tests/test_design_api.py`

**Interfaces — Produces:**
- `core.trial.trial_flows(doc) -> list[TrialFlow]`: luồng bắt đầu bằng tay, không có bước `agent`; mỗi luồng có `workflow_id`, `name` và các ô loại `number`, `percent`, `money`, `boolean`.
- `engine.trial.run(engine, desk, sources, workflow_id: str, values: dict, limit: float = 40) -> TrialResult(status, lines)`.
- `POST /internal/command`: gói `SignedRelease` với payload `{command: "trial", instance_id, issued_at, args}`. Kiểm chữ ký, đúng bản chạy, không quá 5 phút, rồi mới làm.
- `GET …/trial` → `{available, reason, flows}`; `POST …/trial` `{workflow_id, values}` → `{status, lines: [{at, step, text}]}`, quyền `operate`. Chỉ khi `running` và không có thao tác nào.

- [ ] **Bước 1: Viết test.**

```python
@pytest.mark.parametrize("discount, who", [(3, None), (8, "Trưởng phòng"), (16, "Giám đốc")])
async def test_trial_of_minh_phat(live, discount, who): ...
async def test_trial_uses_the_newest_release(live): ...        # 6%: bản 1 cần duyệt; self_approve_max = 7, bản 2 tự duyệt
async def test_trial_works_for_the_small_shop(live): ...       # cua-hang-nho.json, không có dữ liệu riêng cho Minh Phát
async def test_fifty_trials_do_not_run_out_of_stock(live): ... # chỉ kiểm số tồn mẫu, không chạy 50 đơn thật
async def test_trial_is_off_once_real_people_exist(live): ...
async def test_trial_that_cannot_finish_is_cancelled(live): ...# hết giờ hoặc kẹt: trả lý do, hồ sơ được hủy
def test_command_old_or_for_another_instance_or_unsigned(client): ...
def test_release_is_not_a_command_and_back(client): ...
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest services/engine core bundle/api -q -n 6`
- [ ] **Bước 3: Viết code.** Mỗi vai trò có một người giả ở mỗi đơn vị, tên dạng "Người thử: Trưởng phòng", cột `trial` là true. Dữ liệu mẫu khai theo loại dữ liệu (mặt hàng, tồn kho, khách, công nợ), nạp vào hệ thống nào giữ loại đó, chỉ nạp khi chưa có. Người bắt đầu là người giả đầu tiên có quyền bắt đầu luồng và quyền gọi các tool mà luồng đứng tên họ.
- [ ] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat: run one order from Studio`

### Task 7: Studio, test cả đường, tài liệu

**Files:**
- Create: `web/studio/src/pages/{Design,Trial}.tsx` và test
- Modify: `web/studio/src/{api,status}.ts`, `web/studio/src/pages/{BusinessDetail,InstanceActions}.tsx`, `tests/e2e/{test_lifecycle,test_two_businesses,harness}.py`
- Create: `docs/van-hanh/lat-1b.md`
- Modify: `docs/van-hanh/{lat-0,lat-1a,coolify,studio}.md`, `schemas/blueprint/README.md`, `thiet-ke-chi-tiet.md` (mục 4.3, 5.3, 5.4, 12, 16)

- [ ] **Bước 1: Viết test giao diện,** thấy FAIL rồi viết hai phần mới.
  - **Bản thiết kế:** bản đang chạy, ba nút file, khác biệt với bản đang chạy, "Lỗi phải sửa (n)", "Nên xem lại (n)" gập lại, nút Phát hành, danh sách bản cũ kèm nút "Dùng lại bản này". Nút này hỏi lại trước khi gửi. Nút Phát hành chuyển từ hàng nút thao tác sang đây.
  - **Chạy thử:** chọn luồng, các ô số, nút Chạy thử, kết quả từng dòng. Ghi rõ "Dữ liệu thử, không phải của khách".
  - Chọn file không phải JSON thì báo ngay trên trang, không gửi lên.

  Chạy: `cd web/studio && npm test -- --run`
- [ ] **Bước 2: Test cả đường trên Docker,** đánh dấu `e2e`: tạo doanh nghiệp → dùng mẫu → phát hành → chạy thử 6% cần duyệt → đổi mức thành 7 → phát hành → chạy thử 6% tự duyệt → dùng lại bản 1 → lại cần duyệt. Container không bị dựng lại giữa các lần phát hành.
- [ ] **Bước 3: Mở Studio thật trong máy,** bấm hết các nút mới, chụp màn hình để bạn xem.
- [ ] **Bước 4: Tài liệu.** `lat-1b.md` cho BA: nạp mẫu, đổi một con số, đọc lỗi, phát hành, quay về bản cũ, chạy thử. Phần vận hành ghi rõ: **đơn nhập sau bản sao lưu thì mất khỏi hệ thống khi khôi phục, nhưng chứng từ đã ghi sang phần mềm nguồn thì vẫn còn ở đó.** Câu này cũng hiện trong hộp Khôi phục trên Studio.
- [ ] **Bước 5: Chạy toàn bộ test của kho,** chia các nhóm chạy song song. **Commit.** `feat(studio): design and trial` và `docs: slice 1b`
- [ ] **Bước 6: Một người đánh giá độc lập xem cả nhánh,** kèm Review Focus. Sửa lỗi nặng và lỗi quan trọng, mỗi lỗi có test.

### Task 8: Lên tino2

Mỗi bước đánh dấu ★ cần bạn đồng ý trước.

- [x] ★ **Bước 1: Đẩy tag `thu-3`,** chạy `tests/e2e/test_coolify.py` trên tino2. Test chỉ tạo và xóa các dịch vụ `biz-e2e-…`. Phải kiểm ở đây, vì máy phát triển không thay được: `depends_on` nhiều tầng, container cũ có mất khi lùi về 0.3.0 không, và Coolify đọc trạng thái ra sao khi `temporal-setup` đã thoát. Khác dự kiến thì sửa driver kèm test giả lập.
- [x] ★ **Bước 2: Gộp vào main, đẩy tag `v0.4.0`,** chờ GitHub đóng gói, sao lưu Studio rồi nâng Studio.
- [x] ★ **Bước 3: Tạo doanh nghiệp thử trên Studio** (tên bạn chọn), nạp mẫu Minh Phát, phát hành, chạy thử, đổi mức từ 5 lên 7, phát hành, chạy thử lại.
- [x] **Bước 4: Đo.** RAM và CPU lúc rảnh, sau 10 đơn, và một ngày sau (số một ngày sau chưa đo). Ghi vào `docs/van-hanh/coolify.md`, sửa lại con số "khoảng 15 doanh nghiệp" theo số thật.
- [x] **Bước 5:** Kiểm các ứng dụng khác trên tino2 vẫn chạy như trước. Báo bạn để tự bấm Nâng cấp cho `dnx`.

---

## Xong khi

| Điều kiện | Kiểm ở |
|---|---|
| Một doanh nghiệp trên tino2 chạy trọn một đơn | Task 8 |
| Đổi mức tự duyệt, phát hành, đơn sau theo mức mới, không dựng lại container | Task 7, 8 |
| Bản thiết kế có lỗi thì không phát hành được, câu báo BA đọc hiểu | Task 4, 5 |
| Phát hành nhầm thì quay về bản cũ được | Task 5, 7 |
| Nâng cấp khi còn hồ sơ chờ duyệt: duyệt xong chạy tiếp, một đơn | Task 3 |
| Khôi phục sao lưu khi còn hồ sơ dở: chạy tiếp, không tạo đơn lần hai | Task 1, 3 |
| Nâng cấp hỏng thì lùi về 0.3.0 được, không còn container thừa | Task 3, 8 |
| Có số RAM thật của một doanh nghiệp trên tino2 | Task 8 |
