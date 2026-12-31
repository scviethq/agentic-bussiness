# Lát 1c: Đổi con số, nạp Excel, luồng theo lịch — kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Phạm vi:** phần 1c, phần cuối của lát 1 trong [lộ trình](../../../thiet-ke-chi-tiet.md). [Lát 1b](2026-12-29-lat-1b-bo-may-len-server.md) đã chạy trên tino2 từ 30/12/2026.

**Mục tiêu:** Đổi mức chiết khấu tự duyệt của một doanh nghiệp mà không cần phát hành, có người thứ hai xác nhận. Quy tắc nợ xét theo công nợ trong file Excel vừa nạp. Một luồng tự chạy đúng giờ đã khai.

**Kiến trúc:** Con số doanh nghiệp tự đặt nằm trong database của bản chạy thành từng phiên bản, chồng lên giá trị mặc định của bản phát hành. Studio đọc và đổi chúng bằng lệnh đã ký, như lệnh chạy thử hiện nay. File Excel đi thẳng từ trình duyệt vào bản chạy qua một đường dẫn dùng một lần. Worker tự xem lịch và mở hồ sơ.

**Công nghệ:** Như lát 1b, thêm `openpyxl` 3.1.5 (giấy phép MIT) để đọc file `.xlsx`. Không gọi AI.

**Spec:** [thiet-ke-chi-tiet.md](../../../thiet-ke-chi-tiet.md) mục 4.5, 5.5, 7.3, 12, 16. Các quyết định dưới đây bổ sung cho spec.

## Quyết định cần bạn xem

1. **Đổi con số trên Studio, chưa phải trên trang của doanh nghiệp.** Trang của doanh nghiệp chưa có đăng nhập (lát 2a), nên chưa biết ai đang bấm. Trang doanh nghiệp trên Studio có thêm phần "Con số đang dùng": sửa số, ghi lý do, chọn ngày hiệu lực. Sang 2a thì phần này chuyển cho người của doanh nghiệp, dữ liệu giữ nguyên.

2. **Người thứ hai là một tài khoản Studio khác** có tham gia doanh nghiệp đó, hoặc một quản trị. Chỉ những con số BA đánh dấu cần hai người mới phải chờ, ví dụ mức chiết khấu. **Hiện Studio chỉ có một tài khoản đang dùng là của bạn,** nên bạn cần mời thêm một người thì mới thử được bước xác nhận. Doanh nghiệp chỉ có một người thì theo điều BA đã khai: không cho đổi, hoặc có hiệu lực sau 24 giờ.

3. **Hồ sơ đang dở giữ con số lúc nó bắt đầu.** Riêng tham số BA ghi `apply: immediately` thì đổi là áp dụng ngay cho mọi hồ sơ.

4. **Con số doanh nghiệp đã tự đặt thắng mặc định trong bản phát hành.** Doanh nghiệp đặt 6, BA phát hành bản mới có mặc định 7, thì vẫn chạy 6. Studio ghi rõ điều này trước khi bấm Phát hành. Số đang đặt nằm ngoài khoảng của bản mới thì chưa phát hành được, phải đổi số trước. Quay về bản cũ thì không bị chặn: số nào không hợp lệ ở bản cũ sẽ dùng mặc định của bản đó.

5. **File Excel không đi qua Studio.** File công nợ có dữ liệu khách, mà Studio là nơi chung của mọi doanh nghiệp. BA bấm "Nạp file", Studio đưa một đường dẫn dùng một lần, có hiệu lực 15 phút, mở thẳng trang nạp file ở địa chỉ của doanh nghiệp. File gốc không được lưu lại; cột nào không cần thì bỏ, ví dụ tên và điện thoại khách.

6. **Mỗi lần nạp thay toàn bộ lần trước, và sai một dòng là không nhận cả file.** Trang nạp chỉ ra dòng sai và lý do. Nhận một phần thì công nợ sẽ thiếu mà không ai biết. Trước khi nhận, người nạp thấy số dòng, tổng tiền, và chênh so với lần trước.

7. **Số liệu quá cũ thì coi như không có, và quy tắc nợ sẽ chặn.** Bản thiết kế đã có chỗ khai "số này cũ tối đa bao lâu" (`max_age`), nhưng bộ máy hiện chưa dùng tới. Lát này làm cho nó có tác dụng. Mẫu Minh Phát ghi 30 phút vì định lấy từ NetSuite; dùng Excel thì BA phải ghi dài hơn, ví dụ 2 ngày. Khai lệch thì Studio nhắc.

8. **Luồng theo lịch do worker tự xem giờ,** không dùng tính năng lịch của Temporal, để lịch luôn khớp với bản phát hành và bản sao lưu. Server tắt lúc tới giờ thì bật lại trong vòng 1 giờ sẽ chạy bù; lâu hơn thì bỏ lần đó và ghi lại. Ngày lễ vẫn chạy.

9. **Việc giao cho AI theo lịch thì chưa chạy.** Trong mẫu Minh Phát, "Rà công nợ" và "Theo dõi đơn trễ" đều do AI làm, phải chờ lát 2b. Studio liệt kê chúng kèm chữ "chờ AI". Mẫu có thêm một luồng nhắc kế toán nạp file công nợ lúc 7:30 để thấy lịch chạy thật.

10. **`agb` chỉ thêm hai lệnh `diff` và `simulate`,** chạy trên file. Các lệnh phát hành, nâng cấp, xem tình trạng thì Studio đã có nút, còn làm bằng dòng lệnh phải mở thêm một loại chìa khóa vào Studio. Tôi đề nghị để tới khi thật sự cần.

11. **Làm luôn hai việc nhỏ.** Người thử không còn được tính là người duyệt cho hồ sơ thật (lỗi còn treo từ 1b, phải xong trước 2a). Lệnh kiểm tra sức khỏe của api chạy thưa hơn: mỗi doanh nghiệp lúc rảnh đang tốn khoảng 20% một nhân, hơn nửa là ở api, và nhiều khả năng do lệnh này chạy 3 giây một lần. Task 8 đo lại để biết đúng không.

**Việc trên tino2 (Task 8) cần bạn đồng ý riêng khi tới lúc.** Không chạy test Coolify trên `ceverp.io.vn` trước 6/1/2027 vì sắp hết hạn mức chứng chỉ. Nâng cấp các doanh nghiệp đang có thì không cần chứng chỉ mới.

**Ngoài kế hoạch này:** đăng nhập, quyền đặt luật cho người của doanh nghiệp, hộp "Việc của tôi" (2a); luồng bắt đầu bằng sự kiện hoặc khi được giao (2a, 2b); AI theo lịch (2b); trợ lý soạn đề xuất đổi con số (2b); tự lấy file từ thư mục hay email.

## Điều đã kiểm chứng ngày 30/12/2026

| Điều | Kết quả |
|---|---|
| Khai công nợ của Minh Phát lấy từ Excel (`receivable.system_id = sys_5`) | Qua hết các kiểm tra, không cần đổi schema |
| Khai tên cột tiếng Việt như "Mã KH" trong bản thiết kế | Schema không nhận. Vì vậy việc ghép cột làm ở trang nạp file và nhớ trong bản chạy |
| Luồng có `start.schedule`, gồm một bước nhắn tin | Qua hết các kiểm tra |
| `max_age` trong bộ máy | Bộ kiểm tra có đòi khai, bộ máy không dùng tới. Sửa ở Task 4 |
| Đọc file 20.000 dòng bằng `openpyxl` chế độ chỉ đọc | 0,2 giây, thêm khoảng 3 MB RAM. Gói nặng 1,9 MB |
| Docker trên tino2 | 29.7.2, dùng được `start_interval` của healthcheck (cần từ 25) |
| Số ngày nghỉ lễ trong `core.worktime.add_wait` | Hàm đã nhận `holidays`, chưa nơi nào truyền vào |

## Ràng buộc chung

- Giữ mọi ràng buộc của lát 0, 1a, 1b. Kho công khai: không mật khẩu, token, email thật, IP hay dữ liệu khách.
- Schema bản thiết kế vẫn là 1.3.
- Migration chỉ thêm, không sửa: image 0.4.0 phải chạy được trên database của 0.5.0. Compose mới phải chạy được với image 0.4.0, nên không cần thêm file trong `bundle/older/`.
- Con số, ngày nghỉ và lịch sử của chúng chỉ nằm ở bản chạy. Studio hỏi khi cần, không chép về.
- Nội dung file nạp lên không đi qua Studio, không vào log, không vào câu báo lỗi: chỉ nêu số dòng, tên cột và lý do.
- Bản cấu hình đã áp dụng thì không sửa, không xóa được, chặn ngay ở database.
- Đầu vào mới của luồng Temporal phải có giá trị mặc định, để hồ sơ dở từ 0.4.0 chạy tiếp được.
- File nạp tối đa 5 MB, 50.000 dòng, giải nén tối đa 100 MB. Chỉ `.xlsx` và `.csv` (UTF-8).
- Studio với bản chạy dưới 0.5.0: ba phần mới ghi "hãy bấm Nâng cấp trước".
- Câu người dùng thấy viết bằng tiếng Việt, nói rõ phải làm gì.
- Phiên bản phần mềm của lát này: **0.5.0**.

## Các file

| File | Trách nhiệm |
|---|---|
| `core/src/core/params.py` | Kiểm giá trị, ràng buộc giữa hai tham số, tính giá trị đang dùng |
| `core/src/core/schedule.py` | Các mốc giờ tới hạn trong một khoảng thời gian |
| `services/engine/src/engine/config.py` | Đọc, đề nghị, xác nhận, từ chối bản cấu hình |
| `services/engine/src/engine/clock.py` | Mở hồ sơ tới giờ, ghi lần bị bỏ |
| `adapters/src/adapters/spreadsheet.py` | Đọc file, ghép cột, kiểm từng dòng; adapter chỉ đọc |
| `services/engine/src/engine/sources.py` | Hệ thống nào khai `spreadsheet` thì đọc file đã nạp, còn lại là nguồn giả |
| `bundle/api/src/instance_api/{commands,uploads}.py` | Các lệnh đã ký mới; nhận file |
| `bundle/api/migrations/versions/0004_config.py` | Các bảng ở Task 2, 4, 6 |
| `bundle/web/nap-file.html` | Trang nạp file |
| `control/src/control/config_api.py` | API cho ba phần mới của Studio |
| `web/studio/src/pages/{Numbers,Files,Timetable}.tsx` | "Con số đang dùng", "File đã nạp", "Lịch chạy" |

## Review Focus

- Hai người cùng đổi một con số → người sau được báo số đã đổi, không ghi đè. (Task 2)
- Đặt sẵn mức Tết rồi giữa chừng đổi một con số khác → hết Tết quay về mức cũ mà con số kia không bị kéo lùi. (Task 1)
- Mở file Excel có mã khách `00123` lưu dạng số, tiền dạng chữ `"1.200.000"` hay ô công thức → đọc đúng hoặc báo dòng sai, không âm thầm hiểu nhầm. (Task 4)
- Nạp nhầm file tháng trước hoặc file rỗng → thấy tổng tiền chênh bất thường trước khi nhận; file rỗng thì không nhận. (Task 5)
- Đổi giờ chạy từ 8:00 sang 7:00 lúc 7:30 → hôm đó chạy đúng một lần. (Task 6)

---

### Task 1: Tính con số đang dùng

**Files:**
- Create: `core/src/core/params.py`; Test: `core/tests/test_params.py`

**Interfaces — Produces:**
- `@dataclass Setting(param: str, org_unit_id: str | None, value, effective_at: datetime, version: int)`.
- `problems(doc, settings: list[Setting], at: datetime) -> list[str]`: sai kiểu, ngoài khoảng, ngoài danh sách chọn, đặt theo đơn vị cho tham số không có `per_org_unit`, phạm `param_checks` ở bất kỳ đơn vị nào và ở mọi mốc hiệu lực từ `at` trở đi.
- `effective(doc, settings, *, started_at, now, org_unit_id) -> Values(params: dict, versions: dict[str, int], fallen_back: list[str])`. Tham số `on_start` lấy số có hiệu lực lúc `started_at`, `immediately` lấy lúc `now`. Mỗi tham số lấy dòng có `effective_at` mới nhất, cùng lúc thì số phiên bản lớn hơn; riêng đơn vị thắng chung, đơn vị gần thắng đơn vị xa. Giá trị không hợp lệ với `doc` thì dùng mặc định và ghi tên vào `fallen_back`.

- [x] **Bước 1: Viết test.**

```python
def test_default_when_nothing_is_set(): ...                    # self_approve_max == 5, versions == {}
def test_the_business_number_beats_a_new_default(): ...        # đặt 6, bản mới mặc định 7 -> 6
def test_open_run_keeps_the_number_it_started_with(): ...      # on_start
def test_immediate_number_reaches_open_runs(): ...             # late_report_time
def test_holiday_level_ends_without_undoing_other_changes(): ...
    # v1 mức=8 từ 1/2, v2 mức=5 từ 10/2, v3 big_order=300 triệu từ 5/2 -> ngày 11/2: mức 5, big_order 300 triệu
def test_nearest_unit_wins(): ...                              # head_approve_max riêng cho một công ty
@pytest.mark.parametrize("value", [11, -1, "7", True, None])
def test_bad_value_is_named(value): ...                        # câu báo có "Mức chiết khấu tự duyệt" và khoảng 0 đến 10
def test_two_numbers_that_contradict_later(): ...              # tự duyệt 6 từ mai, trưởng phòng 5 từ kia -> câu của chk_discount_order
def test_old_release_falls_back(): ...                         # số ngoài khoảng của doc -> mặc định, có trong fallen_back
```

- [x] **Bước 2: Chạy, thấy FAIL.** `uv run pytest core/tests/test_params.py -q`
- [x] **Bước 3: Viết code.** Phần kiểm kiểu và khoảng dùng chung với K01: chuyển từ `core/checks/structure.py` sang `params.py`, câu báo K01 giữ nguyên.
- [x] **Bước 4: Chạy cả `core`, thấy PASS. Commit.** `feat(core): numbers a business sets for itself`

### Task 2: Bộ máy dùng con số và ngày nghỉ của doanh nghiệp

**Files:**
- Create: `services/engine/src/engine/config.py`, `bundle/api/migrations/versions/0004_config.py`
- Modify: `services/engine/src/engine/{activities,gateway,desk,workflow,explain}.py`, `core/src/core/flow.py`
- Test: `services/engine/tests/{test_config,test_runs,test_hard_rules,test_replay}.py`

**Interfaces — Produces:**
- Bảng `config.version (no, kind 'params'|'holidays', status 'waiting'|'applied'|'rejected', reason, proposed_by, proposed_at, effective_at, decided_by, decided_at, decision_note, release_seq, request_id UNIQUE)`, `config.param_value (version_no, param, org_unit_id, value jsonb)`, `config.holiday (version_no, day, name)`. Trigger chặn sửa và xóa dòng `applied` cùng các giá trị của nó.
- `propose(engine, changes, *, by, others: bool, reason, effective_at, base: int) -> int`. `base` là số phiên bản mới nhất người gửi đã thấy; khác thì `Conflict`. `others`: có người khác xác nhận được không.
- `decide(engine, no, *, by, approve: bool, note) -> None`; `by` trùng người đề nghị thì `NotAllowed`. `state(engine) -> State` cho Studio, gồm giá trị, mặc định, khoảng, đang chờ, 50 bản gần nhất.
- `holidays(engine) -> frozenset[date]`: lấy trọn danh sách của bản `holidays` mới nhất đang hiệu lực.
- `RunInput.holidays: list[str] = []`. Hồ sơ dở từ 0.4.0 không có trường này nên giữ nguyên hạn cũ.

- [x] **Bước 1: Viết test.**

```python
def test_number_that_needs_two_people_waits(engine): ...            # status waiting, giá trị đang dùng chưa đổi
def test_nobody_confirms_their_own_change(engine): ...
def test_number_without_the_mark_applies_at_once(engine): ...       # big_order
def test_only_one_person_follows_the_policy(engine, fallback): ...  # block: NotAllowed; delay_24h: hiệu lực sau 24 giờ
def test_effective_date_is_never_in_the_past(engine): ...           # xác nhận muộn thì hiệu lực từ lúc xác nhận
def test_second_editor_is_told_the_number_moved(engine): ...        # Conflict
def test_applied_version_cannot_be_changed(engine): ...             # UPDATE và DELETE đều lỗi ở database
async def test_six_percent_follows_the_new_number(office): ...      # đặt 7, không phát hành: 6% tự duyệt; lời kể có "cấu hình số 1"
async def test_waiting_run_keeps_its_number(office): ...
async def test_hard_rule_uses_the_number_too(office): ...
async def test_deadline_skips_a_holiday(office): ...                # hạn 2wd, ngày mai nghỉ
def test_history_from_0_4_0_still_replays(): ...
```

- [x] **Bước 2: Chạy, thấy FAIL.** `uv run pytest services/engine core -q -n 6`
- [x] **Bước 3: Viết code.** Mọi chỗ đang đọc `program.params` chuyển sang `config.values(conn, program, run)`. Không gọi tới nó ngoài một hồ sơ thì `started_at` là bây giờ. Lưu lịch sử của một hồ sơ 0.4.0 vào `services/engine/tests/histories/` trước khi sửa.
- [x] **Bước 4: Chạy lại cùng `-m slow`, thấy PASS. Commit.** `feat(engine): use the numbers a business sets`

### Task 3: Đổi con số qua Studio

**Files:**
- Create: `control/src/control/config_api.py`
- Modify: `bundle/api/src/instance_api/{commands,release}.py`, `control/src/control/provisioning/{release,activities,starter}.py`, `control/src/control/{api,design_api}.py`
- Test: `bundle/api/tests/{test_commands,test_release}.py`, `control/tests/test_config_api.py`

**Interfaces:**
- Consumes: `engine.config` ở Task 2.
- Produces: lệnh đã ký `config.state`, `config.propose`, `config.decide`, cùng khuôn và cùng hạn 5 phút với `trial`. `by` là email tài khoản Studio. Một lệnh gửi lại lần hai không tạo bản thứ hai: chữ ký là khóa chống trùng, lưu ở `config.version.request_id`.
- `GET /api/businesses/{slug}/config` → `ConfigOut`; `POST …/config` `{changes, reason, effective_at?, base}`; `POST …/config/{no}/decision` `{approve, note}`. Quyền `operate`. Nhật ký `config.proposed`, `config.approved`, `config.rejected`.
- `others` tính ở trung tâm: có tài khoản đang dùng nào khác, là quản trị hoặc tham gia doanh nghiệp này không.
- Bản chạy từ chối bản phát hành mới (422) khi số đang đặt không hợp lệ với nó, trừ khi `accepted_before`. `DesignOut` thêm `held: list[str]`: các tham số doanh nghiệp đã tự đặt mà bản nháp đổi mặc định.

- [x] **Bước 1: Viết test.**

```python
def test_two_accounts_change_a_number(client, instance): ...
def test_same_account_cannot_confirm(client, instance): ...          # 409, nói cần tài khoản khác
def test_outsider_gets_404(client): ...
def test_replayed_command_makes_one_version(instance_client): ...
def test_old_instance_is_told_to_upgrade(client): ...                # 0.4.0
def test_publish_blocked_by_a_number_out_of_range(instance_client): ...   # câu báo nêu tên tham số và khoảng mới
def test_going_back_is_never_blocked(instance_client): ...
def test_publish_warns_when_the_new_default_will_not_apply(client): ...
```

- [x] **Bước 2: Chạy, thấy FAIL.** `uv run pytest control bundle/api -q -n 6`
- [x] **Bước 3: Viết code.**
- [x] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(control): change a number with a second person`

### Task 4: Đọc Excel và dùng làm nguồn

**Files:**
- Create: `adapters/src/adapters/spreadsheet.py`, `services/engine/src/engine/sources.py`
- Modify: `services/engine/src/engine/{gateway,main,trial}.py`, `bundle/api/src/instance_api/commands.py`, `core/src/core/checks/rules.py`, `schemas/module/v1/modules/*.json` (thêm `label` tiếng Việt cho trường), `adapters/pyproject.toml`
- Test: `adapters/tests/test_spreadsheet.py`, `services/engine/tests/{test_gateway,test_trial}.py`, `core/tests/test_checks.py`

**Interfaces — Produces:**
- `read_file(name: str, data: bytes) -> Table(columns: list[str], rows)`; `BadFile` khi quá cỡ, hỏng, có mật khẩu, không có dòng tiêu đề.
- `guess(columns, fields) -> dict[str, str]`: ghép theo tên cột đã nhớ, rồi theo `label`, rồi theo tên trường; không phân biệt hoa thường và dấu.
- `convert(table, mapping, fields) -> Converted(rows: list[dict], errors: list[RowError(line, column, reason)])`, tối đa 50 lỗi đầu.
- Bảng `mirror.load (id, system_id, entity, status 'checked'|'current'|'old', rows, totals jsonb, mapping jsonb, loaded_by, loaded_at)` và `mirror.row (load_id, data jsonb)`. Giữ 3 lần gần nhất.
- `SpreadsheetAdapter.read` trả dòng của lần nạp `current`; `write` báo `ToolRefused`; `loaded_at(entity) -> datetime | None`.
- `Sources(engine, url)`: `Mapping[str, Adapter]`, tra `platform` ở bản phát hành mới nhất.
- `Gateway.facts`: nguồn có `loaded_at` và quá `max_age` thì số đó coi như thiếu; lý do ghi "file nạp lúc … đã quá …".
- K28 thêm cảnh báo khi `max_age` ngắn hơn `every` của nguồn.
- Chạy thử nhận thêm `customer_id` (trống là khách thử), để thử được với một khách có trong file.

- [x] **Bước 1: Viết test.** File mẫu tạo ngay trong test bằng `openpyxl`, số liệu bịa.

```python
def test_money_written_the_vietnamese_way(): ...   # "1.200.000", "1,200,000", 1200000.0, "1.200.000 đ" -> 1200000
def test_unclear_money_is_an_error(): ...          # "1.200", "12,5", "#N/A", ngày tháng -> RowError, không đoán
def test_customer_code_keeps_its_zeros(): ...      # ô chữ "00123" giữ nguyên; ô số 123 định dạng "00000" -> "00123"
def test_formula_cell_uses_its_saved_value(): ...  # chưa có giá trị lưu -> lỗi nêu dòng
def test_columns_are_matched_by_vietnamese_name(): ...  # "Mã khách", "ma khach", "Còn nợ" đã nhớ từ lần trước
def test_unmapped_columns_are_dropped(): ...       # "Tên khách", "Điện thoại" không có trong rows
def test_huge_or_broken_file_is_refused(): ...     # > 5 MB, zip bung quá 100 MB, .xls cũ, file có mật khẩu
async def test_debt_rule_reads_the_file(office): ...     # khách nợ 90 triệu, hạn mức 100 triệu, đơn 20 triệu -> cần Giám đốc
async def test_stale_file_blocks(office): ...            # quá max_age -> bị chặn, lý do nêu giờ nạp
async def test_customer_missing_from_the_file_blocks(office): ...
```

- [x] **Bước 2: Chạy, thấy FAIL.** `uv run pytest adapters services/engine core -q -n 6`
- [x] **Bước 3: Viết code.** `"1.200"` mơ hồ giữa 1200 và 1,2 nên là lỗi, trừ khi cả cột đều viết một kiểu có ít nhất hai nhóm ba số.
- [x] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat: read debts from an Excel file`

### Task 5: Trang nạp file

**Files:**
- Create: `bundle/api/src/instance_api/uploads.py`, `bundle/web/nap-file.html`
- Modify: `bundle/web/{Dockerfile,nginx.conf}`, `bundle/api/src/instance_api/{commands,main}.py`, `control/src/control/config_api.py`, `control/src/control/provisioning/{activities,starter}.py`
- Test: `bundle/api/tests/test_uploads.py`, `control/tests/test_config_api.py`

**Interfaces — Produces:**
- Lệnh `upload.link {system_id, entity, by}` → `{token}`. Bảng `registry.upload_link` chỉ giữ mã băm, hết hạn sau 15 phút, hết tác dụng khi đã nhận một file.
- `GET …/files` và `POST …/files/link` ở Studio. Đường dẫn: `https://<bản chạy>/nap-file.html#<token>`; phần sau `#` không vào log nào.
- `POST /api/uploads/check` (file, ghép cột) → số dòng, tổng từng cột tiền, tổng của lần trước, các lỗi, `load_id`. `POST /api/uploads/accept` `{load_id}` → thành `current`. Cả hai nhận token ở header `X-Upload-Token`.

- [x] **Bước 1: Viết test.**

```python
def test_check_then_accept(client): ...                 # trước accept, công nợ vẫn là lần cũ
def test_one_bad_row_refuses_the_whole_file(client): ... # nêu số dòng, không nêu nội dung ô
def test_empty_file_is_refused(client): ...
def test_totals_show_the_change(client): ...
def test_token_expired_used_or_wrong(client): ...       # 403 cùng một câu
def test_file_contents_never_reach_the_log(client, caplog): ...
def test_mapping_is_remembered(client): ...
def test_link_command_needs_a_spreadsheet_system(client): ...  # NetSuite -> 409
```

- [x] **Bước 2: Chạy, thấy FAIL.** `uv run pytest bundle/api control -q -n 6`
- [x] **Bước 3: Viết code.** Trang là một file HTML với JavaScript thuần, không tải gì từ ngoài. nginx giới hạn 6 MB riêng cho `/api/uploads/`.
- [x] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(bundle): upload a file straight to the instance`

### Task 6: Luồng theo lịch

**Files:**
- Create: `core/src/core/schedule.py`, `services/engine/src/engine/clock.py`
- Modify: `services/engine/src/engine/{worker,people,desk,trial}.py`, `bundle/api/src/instance_api/commands.py`, `schemas/blueprint/v1/examples/minh-phat.json`
- Test: `core/tests/test_schedule.py`, `services/engine/tests/{test_clock,test_people,test_desk}.py`

**Interfaces — Produces:**
- `due(schedule, params, after: datetime, until: datetime) -> list[datetime]`, giờ Việt Nam.
- `timetable(doc, params) -> list[Planned(duty_id, role_id, workflow_id | None, name, next_at, waiting_for: 'ai' | 'person' | None)]`.
- Bảng `runtime.schedule_slot (duty_id, org_unit_id, day date, planned_at, run_id, skipped_reason)`, khóa chính ba cột đầu: mỗi việc mỗi đơn vị mỗi ngày tối đa một lần, kể cả khi đổi giờ giữa ngày.
- `Clock(engine, desk).tick(now)`, worker gọi ở mỗi lần quét 30 giây.
- Hồ sơ đứng tên người giữ vai trò có mã nhỏ nhất ở từng đơn vị. Không ai giữ thì ghi `skipped_reason`, không mở hồ sơ kẹt.
- Cột `registry.app_user.trial` có thêm tác dụng: `people.holders` chỉ trả người thử khi người lập hồ sơ cũng là người thử, và ngược lại. Lịch chỉ dùng người thử khi doanh nghiệp chưa có người thật.
- Lệnh `schedule.state` cho phần "Lịch chạy" của Studio.

- [x] **Bước 1: Viết test.** Giờ truyền vào hàm, không chờ thời gian thật.

```python
def test_due_by_day_month_and_last_day(): ...         # days, month_day 1..28 và "last"; tháng 2
def test_time_from_a_parameter(): ...                 # $params.late_report_time
async def test_runs_once_with_two_workers(engine): ...
async def test_catches_up_within_an_hour(engine): ... # trễ 59 phút: chạy; 61 phút: ghi "server tắt lúc tới giờ"
async def test_moving_the_time_does_not_run_twice(engine): ...
async def test_new_release_does_not_run_past_slots(engine): ...   # phát hành lúc 9:00, lịch 8:00 -> từ mai
async def test_nobody_holds_the_role(engine): ...
def test_agent_duty_waits_for_ai(): ...
def test_trial_people_never_approve_real_runs(engine): ...
```

- [x] **Bước 2: Chạy, thấy FAIL.** `uv run pytest core services/engine -q -n 6`
- [x] **Bước 3: Viết code.** Mẫu Minh Phát thêm `wf_remind_debt_file` và việc `duty_debt_file` của Kế toán trưởng, 7:30 các ngày làm việc.
- [x] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(engine): start runs on a timetable`

### Task 7: Studio, `agb`, test cả đường, tài liệu

**Files:**
- Create: `web/studio/src/pages/{Numbers,Files,Timetable}.tsx` và file test cùng tên; `docs/van-hanh/lat-1c.md`
- Modify: `web/studio/src/{api.ts,testing.ts}`, `web/studio/src/pages/{BusinessDetail,Design,Trial}.tsx`, `core/src/core/cli.py`, `bundle/compose.yaml`, `thiet-ke-chi-tiet.md`, `docs/van-hanh/{coolify,studio}.md`
- Test: `tests/e2e/test_numbers.py`, `core/tests/test_cli.py`

**Interfaces — Produces:**
- `agb blueprint diff <cũ> <mới> [--json]` in các mục của `core.changes`; `agb blueprint simulate <file> [--test <mã>] [--json]` chạy kịch bản mẫu, thoát 1 khi có kịch bản sai.
- Healthcheck của `api` và `web`: `interval: 30s`, `start_period: 60s`, `start_interval: 3s`.

- [x] **Bước 1: Viết test giao diện.** Ô sửa số hiện mặc định, khoảng, ai đang chờ xác nhận; người đề nghị không thấy nút Xác nhận; bản chạy 0.4.0 thấy lời nhắc nâng cấp; việc AI ghi "chờ AI".
- [x] **Bước 2: Viết `test_numbers.py`:** hai tài khoản đổi mức 5 thành 7, chạy thử 6% không cần duyệt mà container không dựng lại; nạp file, đơn vượt hạn mức cần Giám đốc; sao lưu, đổi số, khôi phục thì số quay lại; nâng từ 0.4.0 khi còn hồ sơ dở.
- [x] **Bước 3: Chạy, thấy FAIL, rồi viết code.** `pnpm vitest run`, `uv run pytest -m "docker or e2e" -q -n 3`
- [x] **Bước 4:** Mở Studio thật trên máy, bấm hết các nút mới, xem cả màn hình điện thoại.
- [x] **Bước 5:** Tài liệu cho BA và người vận hành. Sửa spec: mục 4.5 theo quyết định 10, 5.5 theo quyết định 1 và 4, 12 thêm các bảng mới, 16 cập nhật 1b và 1c.
- [x] **Bước 6:** Chạy toàn bộ test, kể cả `slow`, `docker`, `e2e`. **Commit.** `feat(studio): numbers, files and timetable`

### Task 8: Lên tino2

Mỗi bước đánh dấu ★ cần bạn đồng ý trước.

- [x] ★ **Bước 1: Gộp vào main, đẩy tag `v0.5.0`,** sao lưu rồi nâng Studio.
- [x] ★ **Bước 2: Nâng "Minh Phát tập",** đổi mức qua hai tài khoản, nạp một file công nợ bịa, chạy thử một đơn vượt hạn mức, xem luồng 7:30 sáng hôm sau có chạy.
- [x] **Bước 3: Đo lại RAM và CPU,** so với 383 MB và 20% một nhân của 0.4.0, ghi vào `docs/van-hanh/coolify.md`.
- [x] ★ **Bước 4: Nâng `dnx`.**
- [ ] **Bước 5:** Sau 6/1/2027, chạy `test_coolify.py` một lượt.

---

## Xong khi

| Điều kiện | Kiểm ở |
|---|---|
| Đổi mức tự duyệt có người thứ hai xác nhận, đơn sau theo mức mới, không phát hành, không dựng lại container | Task 2, 3, 7, 8 |
| Quy tắc nợ dùng công nợ từ file Excel; file quá cũ thì chặn | Task 4, 5, 8 |
| Luồng theo lịch chạy đúng giờ, mỗi ngày một lần | Task 6, 8 |
| Không dữ liệu nào trong file Excel đi qua Studio hay vào log | Task 5 |
| Hồ sơ dở từ 0.4.0 chạy tiếp sau khi nâng cấp | Task 2, 7 |
| CPU lúc rảnh của một doanh nghiệp giảm so với 0.4.0 | Task 8 |
