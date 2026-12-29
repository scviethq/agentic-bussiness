# Lát 1a: Bộ máy chạy luồng nghiệp vụ — kế hoạch triển khai

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Phạm vi:** phần đầu của lát 1 trong [lộ trình](../../../thiet-ke-chi-tiet.md). Lát 0c đã xong và đang chạy trên tino2.

**Mục tiêu:** Một đơn bán buôn chạy trọn từ lúc nhập, qua xét chiết khấu, duyệt, tạo đơn, giữ hàng, giao hàng, tới hóa đơn, đi qua ba phân hệ bán hàng, kho và kế toán. Đổi quy tắc thì đơn sau theo ngay, không khởi động lại gì. Tắt đột ngột giữa chừng rồi bật lại thì chạy tiếp, không tạo hai đơn.

**Kiến trúc:** `core` là thư viện thuần: kiểm bản thiết kế, xét quy tắc, thông dịch luồng. Nó không biết CSDL, Temporal hay tên một phân hệ nào. `services/engine` cho cùng bộ thông dịch đó chạy trên Temporal, và gọi mọi tool qua một cổng kiểm quyền, chống ghi trùng, chạy quy tắc cứng. Phần mềm nguồn là adapter giả, có thể cố tình hỏng để thử.

**Công nghệ:** Python 3.12, PostgreSQL 17, Temporal (SDK Python 1.38.0), SQLAlchemy 2, Alembic, Typer. Tất cả đã có trong kho. Không thêm thư viện nào, không gọi AI.

**Spec:** [thiet-ke-chi-tiet.md](../../../thiet-ke-chi-tiet.md) mục 5.4, 5.6, 6, 7, 8.2, 8.3, 12. Hợp đồng dữ liệu: [schemas/](../../../schemas/blueprint/README.md), ví dụ [minh-phat.json](../../../schemas/blueprint/v1/examples/minh-phat.json). Các quyết định dưới đây bổ sung cho spec.

## Quyết định cần bạn xem

1. **Chia lát 1 thành ba phần,** mỗi phần chạy thử được riêng. Kế hoạch này chỉ là 1a; 1b và 1c viết kế hoạch sau khi phần trước xong.

   | Phần | Làm gì | Xong khi |
   |---|---|---|
   | **1a** | Bộ máy, chạy trên máy phát triển với phần mềm nguồn giả | Ba điều ở "Mục tiêu" |
   | **1b** | Đưa bộ máy vào bản chạy trên tino2. Phát hành được nhiều lần (hiện mỗi doanh nghiệp chỉ phát hành được một lần). Studio báo lỗi thiết kế trước khi phát hành. Nâng cấp khi còn hồ sơ dở. Đo RAM | Một doanh nghiệp trên tino2 chạy trọn một đơn, đổi quy tắc bằng cách phát hành bản mới |
   | **1c** | Đổi con số trên bản chạy (mức duyệt, ngày nghỉ lễ), nạp Excel, luồng chạy theo lịch, phần còn lại của lệnh `agb` | Đổi mức tự duyệt có người thứ hai xác nhận; quy tắc nợ dùng số công nợ từ file Excel |

2. **Tự viết phần xét quy tắc, không dùng ZEN Engine** như spec dự kiến. Quy tắc của mình chỉ có bảy phép so sánh và ba phép tính, chừng 100 dòng code. Dùng ZEN thì phải dịch mỗi quy tắc sang ngôn ngữ riêng của nó và kèm một gói 9 MB. Cách khai quy tắc không đổi, nên sau này cần thì vẫn thay được.
3. **Chưa có AI.** Luồng đọc tin nhắn đại lý vẫn chạy, nhưng bước "agent đọc" trả kết quả giả. AI thật vào ở lát 2b, sau khi có bộ chuyển đổi dữ liệu cá nhân.
4. **Hồ sơ bị kẹt thì chủ doanh nghiệp xử lý:** thử lại, bỏ qua bước đó, hoặc hủy. "Chủ" là vai trò khai ở `approval_policy.owner_role_id`. Spec chỉ ghi "người phụ trách" mà không nói là ai.
5. **Cổng tool nằm chung tiến trình với worker** cho tới lát 2b, để đỡ tốn RAM. Tách riêng khi có AI và màn hình cùng gọi vào.
6. **Mỗi lúc chỉ một lệnh ghi cho một loại dữ liệu của một phân hệ,** ví dụ hai đơn cùng giữ hàng ở KHO-01 thì xếp hàng lần lượt. Nhờ vậy không giữ quá tồn. Với công ty vài chục người thì không thấy chậm.
7. **Hai đơn cùng lúc của một đại lý thì cả hai có thể cùng bị dừng.** Quy tắc nợ đang khai cộng cả các đơn chưa ra hóa đơn. Hạn mức còn 100 triệu, hai đơn 60 triệu vừa tạo xong cùng lúc: đơn nào cũng thấy đơn kia, nên cả hai chờ giám đốc cho qua. An toàn, không bao giờ lọt, nhưng giám đốc phải chọn. Tôi giữ nguyên cách này.
8. **Giám đốc cho qua một lần là đủ cho cả đơn.** Hàng được giữ theo từng dòng, nhưng quy tắc nợ xét cả đơn, nên đơn 10 dòng chỉ hỏi một lần, không phải 10 lần.

**Sau lát này trên Studio chưa có gì mới.** Bạn xem kết quả bằng một lệnh chạy thử in ra từng bước của đơn hàng. Phần nhìn thấy trên tino2 nằm ở 1b.

**RAM cho 1b, ước lượng:** mỗi doanh nghiệp tăng từ khoảng 120 MB lên khoảng 330 MB, vì thêm Temporal và worker (số đo của hai thứ đó ở gói Studio). tino2 còn trống khoảng 8 GB. Số thật sẽ đo ở đầu 1b.

**Ngoài kế hoạch này:** ủy quyền duyệt, lọc dữ liệu theo phạm vi của người xem, dịch mã dữ liệu cá nhân, chia lượt gọi theo giới hạn của nguồn (lát 2); kết nối Odoo và NetSuite thật (lát 2). Lát này chỉ dùng dữ liệu giả.

## Điều đã kiểm chứng ngày 29/12/2026

| Điều | Kết quả |
|---|---|
| Lệnh của người dùng gửi vào luồng (Temporal Update), trong đó gọi tiếp một bước ghi CSDL | Chạy, cả trên server dev lẫn server tua giờ |
| Chờ 14 ngày rồi hết hạn, bằng server tua giờ | 0,1 giây |
| **Bẫy:** server tua giờ nhảy thêm 10 năm sau khi hồ sơ đầu tiên xong | Mỗi test phải mở một server riêng (0,2 giây). Thời hạn thì kiểm ở hàm tính giờ, không kiểm qua server này |
| `schemas/check.py` | 112 mục đạt, trong đó 82 ca sai, 9 ca đúng, 6 ca cảnh báo. Kiểm Minh Phát mất 5 ms |
| Tool hoàn tác lấy tham số ở đâu | Cả bốn chỗ trong Minh Phát đều đủ, khi lấy từ kết quả của bước rồi tới tham số đã gửi |
| Bản nháp do Studio tạo ra | Bị K16 chặn vì component system chưa có tên. Phải lo ở 1b |
| Giấy phép ZEN Engine 2.1.8 | MIT, có trong gói. Không phải lý do loại |

## Ràng buộc chung

- Giữ mọi ràng buộc của các kế hoạch lát 0. Kho công khai: không mật khẩu, token, email thật, IP hay dữ liệu khách.
- **`core` không nhắc tên phân hệ hay phần mềm nguồn nào,** và không import `modules`, `adapters`, `engine`, `temporalio`, `sqlalchemy`. Có test canh.
- Schema bản thiết kế vẫn là 1.3. Lát này không sửa hình dạng schema.
- Không mở API hay port mới. Không đụng `control`, `web`, `deploy`, tino2.
- Tiền là số nguyên đồng. Tính bằng `Decimal`, làm tròn nửa lên ở kết quả cuối.
- Giờ Việt Nam (`Asia/Ho_Chi_Minh`) cho giờ làm việc; CSDL lưu `timestamptz`.
- `4wh` chỉ đếm trong `business.working_time`. `2wd` là cùng giờ đó, hai ngày làm việc sau; bắt đầu ngoài giờ thì tính từ đầu buổi làm việc kế tiếp.
- Bước gọi tool: báo sống mỗi 5 giây, mất 15 giây coi như worker chết; tự thử lại 5 lần, giãn từ 1 tới 30 giây, rồi mới vào hàng ngoại lệ.
- `for_each` tối đa 200 dòng.
- **Bấm thử lại không đổi khóa chống trùng.** Lệnh đã ghi vào nguồn giữ kết quả cũ; chỉ lệnh chưa ghi gì (bị chặn, thiếu hàng, nguồn ngừng) được làm lại.
- Luồng chỉ bắt đầu bằng `manual`. `schedule`, `event`, `assigned` thuộc 1c: gặp thì báo rõ là chưa hỗ trợ.
- Tham số (`$params`) dùng giá trị mặc định trong bản phát hành. Bản cấu hình thuộc 1c.
- Mọi câu báo lỗi người dùng có thể thấy viết bằng tiếng Việt, nói rõ phải làm gì.

## Các file

| File | Trách nhiệm |
|---|---|
| `core/src/core/catalog.py` | Nạp gói phân hệ và bản khai adapter |
| `core/src/core/checks/{structure,rules,flows,views,notices}.py` | Mã K01 đến K28, chuyển từ `schemas/check.py` |
| `core/src/core/compiler.py` | Bản thiết kế đã kiểm thành `Program`, thứ duy nhất bộ máy đọc |
| `core/src/core/{refs,rules,worktime}.py` | Đường dẫn `$`, xét quy tắc, tính giờ làm việc |
| `core/src/core/flow.py`, `simulate.py` | Bộ thông dịch; chạy kịch bản mẫu bằng chính bộ thông dịch đó |
| `core/src/core/cli.py` | Lệnh `agb`, chuyển từ `libs/blueprint` |
| `modules/src/modules/{sales,inventory,accounting,crm}.py` | Tool của từng phân hệ |
| `adapters/src/adapters/{base,fake}.py` | Giao diện tới phần mềm nguồn; bản giả |
| `bundle/api/migrations/versions/0002_runtime.py` | Bảng mới trong CSDL bản chạy |
| `services/engine/src/engine/{releases,people,trace}.py` | Đọc bản phát hành; ai giữ vai trò nào; nhật ký từng bước |
| `services/engine/src/engine/gateway.py` | Đường duy nhất tới tool |
| `services/engine/src/engine/{workflow,activities,desk,worker,demo}.py` | Luồng Temporal, các bước, cửa vào cho người dùng, tiến trình chạy, lệnh chạy thử |

`core`, `modules`, `adapters`, `services/engine` là bốn thành viên mới của uv workspace.

## Review Focus

- Nhân viên bấm "Gửi đơn" hai lần vì mạng chậm → một hồ sơ, không phải hai đơn. (Task 7)
- Để trống ô chiết khấu → bị chặn từ lúc thiết kế, không phải kẹt ở bước xét. (Task 1)
- Hai giám đốc cùng bấm, một duyệt một từ chối, đúng lúc hồ sơ hết hạn → một kết quả duy nhất, người bấm sau được báo đã có người xử lý. (Task 7)
- Người duyệt mất vai trò sau khi việc đã giao tới họ → bấm duyệt bị từ chối. (Task 7)
- Phần mềm nguồn ngừng 10 phút → hồ sơ vào hàng ngoại lệ với lý do đọc được; bấm thử lại thì chạy tiếp, không ghi trùng. (Task 7)

---

### Task 1: Bộ kiểm tra thành thư viện

**Files:**
- Create: `core/pyproject.toml`, `core/src/core/{__init__,catalog,compiler,cli}.py`, `core/src/core/checks/{__init__,structure,rules,flows,views,notices}.py`
- Modify: `pyproject.toml`, `libs/blueprint/pyproject.toml` (bỏ lệnh `agb`), `schemas/blueprint/README.md`, `schemas/blueprint/v1/examples/{minh-phat,invalid-cases}.json`
- Delete: `schemas/check.py`, sau khi mọi ca của nó đã thành test
- Move: `libs/blueprint/src/blueprint/cli.py` → `core/src/core/cli.py`, test đi cùng
- Test: `core/tests/{test_checks,test_manifests,test_neutral,test_cli}.py`

**Interfaces — Produces:**
- `@dataclass(frozen=True) Finding(code: str, message: str, blocking: bool)`
- `load_catalog() -> Catalog`, có `tools`, `events`, `entities`, `adapters`: dict theo tên đầy đủ, nội dung giữ nguyên như file JSON
- `check(doc: dict, catalog: Catalog) -> list[Finding]`: hình dạng trước; sai hình dạng thì dừng ở đó với mã `schema`
- `compile_blueprint(doc: dict, catalog: Catalog) -> Program`, raise `CompileError(findings)`
- `Program(doc, catalog, content_hash)`, có `rules`, `workflows`, `roles`, `params: dict[str, Any]` (giá trị mặc định), `ruled_tools: frozenset[str]`
- `agb blueprint validate <file> [--json]` chạy toàn bộ kiểm tra; `upgrade` giữ nguyên

- [ ] **Bước 1: Viết test từ các file ca có sẵn.** Chép nguyên cách so của `main()` trong `check.py`: 82 ca sai phải ra đúng mã, 9 ca đúng phải sạch, 6 ca cảnh báo đúng số lượng, hai ví dụ sạch, các gói phân hệ, adapter và bộ câu hỏi hợp lệ.

```python
@pytest.mark.parametrize("case", cases("invalid-cases.json"), ids=lambda c: c["name"])
def test_bad_design_is_blocked(case, minh_phat, catalog):
    assert case["expect"] in {f.code for f in check(apply(minh_phat, case["set"]), catalog) if f.blocking}

def test_optional_field_feeding_a_required_input(minh_phat, catalog):
    del minh_phat["workflows"]["wf_quick_order"]["start"]["manual"]["input"]["discount"]["required"]
    [f] = [f for f in check(minh_phat, catalog) if f.blocking]
    assert f.code == "K03" and "discount" in f.message

def test_undo_tool_that_cannot_get_its_input(minh_phat, catalog): ...   # tool hoàn tác đòi trường mà bước không trả, cũng không gửi -> K03
def test_core_names_no_module(): ...   # quét core/src: không có khóa phân hệ, khóa adapter, và không import các gói bị cấm
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest core -q`
- [ ] **Bước 3: Chuyển code.** Chuyển chứ không viết lại: chia `semantic` và `notices` theo các file ở trên, giữ nguyên logic và lời báo. Thêm hai kiểm tra mới, đều là K03: ô không bắt buộc nối vào tham số bắt buộc, và tool hoàn tác thiếu tham số. Tham số của tool hoàn tác lấy theo tên, từ kết quả của bước, rồi tới `with` của bước. Trong Minh Phát, ghi `required: true` cho `discount` ở `review.output` và ở `start` của `wf_quick_order`, nhãn "Chiết khấu, ghi 0 nếu không có". Kiểm lại `cua-hang-nho.json` với hai kiểm tra mới, sai thì sửa ví dụ cùng cách.
- [ ] **Bước 4: Chạy lại, thấy PASS.** So danh sách tên ca với `check.py` cũ: đủ 112 mục. Rồi mới xóa `check.py` và sửa README.
- [ ] **Bước 5: Commit.** `feat(core): blueprint checks as a library`

### Task 2: Xét quy tắc và tính giờ làm việc

**Files:**
- Create: `core/src/core/{refs,rules,worktime}.py`
- Test: `core/tests/{test_rules,test_worktime}.py`

**Interfaces — Produces:**
- `resolve(node: Any, scope: dict) -> Any`: thay mọi chuỗi `$a.b` trong node; thiếu thì raise `MissingValue(path)`
- `decide(rule, given, facts, params) -> dict`: `{"action", "levels", "values", **values, "row": <số thứ tự dòng khớp>}`
- `triggered(rule, given, facts, params) -> bool`
- `pick_rule(program, rule_id, *, org_unit_id: str, on: date) -> str`
- `hard_rules(program, tool, module_instance_id, *, org_unit_id, on) -> list[str]`, xếp theo khóa
- `add_wait(start: datetime, wait: str, working_time: dict | None, holidays: Collection[date] = ()) -> datetime`

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_rule_uses_exact_numbers(rule):      # 0.1 + 0.2 so với 0.3 phải là bằng nhau
    assert not triggered(rule(add=["$input.a", "$input.b"], gt=0.3), {"a": 0.1, "b": 0.2}, {}, {})

def test_first_matching_row_wins(minh_phat): # chiết khấu 18, đơn 300 triệu: dòng giám đốc, không phải dòng hai cấp
    got = decide(minh_phat.rules["rule_discount_approval"], {"discount": 18, "order_value": 300_000_000}, {}, minh_phat.params)
    assert (got["action"], got["row"]) == ("approve", 0)

def test_branch_rule_beats_the_general_one(): ...       # replaces kèm org_unit_ids; đơn vị khác vẫn dùng quy tắc chung
def test_rule_outside_its_dates_is_ignored(): ...       # effective_from, effective_to tính cả hai ngày đầu cuối

@pytest.mark.parametrize("start, wait, end", [
    ("2026-12-26T16:30", "4wh", "2026-12-28T11:30"),    # thứ Bảy gần hết giờ: sang thứ Hai
    ("2026-12-26T16:30", "4h", "2026-12-26T20:30"),
    ("2026-12-25T10:00", "2wd", "2026-12-28T10:00"),
    ("2026-12-26T20:00", "2wd", "2026-12-30T08:00"),    # ngoài giờ: tính từ 08:00 thứ Hai
])
def test_working_time_monday_to_saturday(start, wait, end): ...
def test_holiday_is_skipped(): ...                      # nghỉ thứ Hai thì 4wh ở dòng đầu rơi vào 11:30 thứ Ba
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest core/tests/test_rules.py core/tests/test_worktime.py -q`
- [ ] **Bước 3: Viết code.** Số nào cũng qua `Decimal(str(x))` trước khi so và tính. Quy tắc khai `module_instance_ids` thì áp cho hồ sơ khi một trong các bản phân hệ đó phục vụ đơn vị của hồ sơ. Thứ tự chọn: đơn vị, bản phân hệ, chung.
- [ ] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(core): rules and working time`

### Task 3: Bộ thông dịch luồng

**Files:**
- Create: `core/src/core/{flow,simulate}.py`
- Modify: `core/src/core/checks/__init__.py` (K25 dùng `simulate`), bỏ `run_tests` cũ
- Test: `core/tests/{test_flow,test_simulate}.py`

**Interfaces:**
- Consumes: `resolve`, `decide`, `pick_rule`, `add_wait`
- Produces:

```python
@dataclass(frozen=True)
class Visit:   step: str; n: int; attempt: int = 1   # n tăng khi luồng quay lại bước; attempt tăng khi người ta bấm thử lại
@dataclass(frozen=True)
class Outcome: name: str; data: dict = {}; by: str | None = None; reason: str | None = None
class StepFailed(Exception): ...                 # có reason tiếng Việt

class Effects(Protocol):                         # thứ mà core cần từ bên ngoài
    def now(self) -> datetime: ...
    def cancelled(self) -> bool: ...
    async def tool(self, v: Visit, step: dict, given: dict, line: int | None) -> Outcome: ...   # ok, blocked
    async def rule(self, v: Visit, step: dict, given: dict) -> dict: ...
    async def human_task(self, v: Visit, step: dict, until: datetime, note: str | None) -> Outcome: ...  # done, expired, cancelled
    async def approval(self, v: Visit, step: dict, levels: list, until: datetime) -> Outcome: ... # approved, rejected, expired, returned, cancelled
    async def wait_event(self, v: Visit, step: dict, match: dict, until: datetime) -> Outcome: ... # received, expired, cancelled
    async def timer(self, v: Visit, until: datetime) -> Outcome: ...                               # done, cancelled
    async def agent(self, v: Visit, step: dict, given: dict) -> dict: ...
    async def notify(self, v: Visit, step: dict, to: Any, text: str) -> None: ...
    async def subflow(self, v: Visit, step: dict, given: dict) -> str: ...
    async def stuck(self, v: Visit, reason: str) -> Outcome: ...                                   # retry, skip, cancel
    async def undo(self, v: Visit, how: str | dict, given: dict, line: int | None) -> None: ...

async def run_flow(definition: dict, start: dict, params: dict, working_time: dict | None, fx: Effects) -> FlowResult
FlowResult(end: str, result: str, visits: list[Visit])
def run_tests(program: Program) -> list[Finding]  # K25
```

- [ ] **Bước 1: Viết test chưa đạt.** `Scripted(answers)` trong `simulate.py` là một `Effects` trả kết quả viết sẵn và ghi lại mọi lời gọi; cả test lẫn K25 dùng nó.

```python
async def test_returned_for_changes_at_most_twice(wholesale):
    fx = Scripted({"approve": [Outcome("returned", reason="sửa lại giá")] * 3})
    r = await run_flow(...)
    assert [v.step for v in r.visits].count("review") == 3 and fx.stuck_reasons == ["approve: đã trả lại 2 lần, không trả lại được nữa"]

async def test_undo_runs_backwards_line_by_line(wholesale):    # giữ được 2 dòng, dòng 3 bị chặn -> đi tới stopped
    ...
    assert fx.undone == [("inventory.release", 1), ("inventory.release", 0), ("sales.cancel_order", None)]

async def test_cancel_waits_for_the_running_tool_then_undoes(): ...
async def test_parallel_branches_join_once(): ...
async def test_skip_needs_the_data_later_steps_read(): ...      # skip bước quote mà không kèm total -> từ chối, nêu tên trường
async def test_retry_after_reaching_an_exception_end(): ...     # tới stuck, bấm thử lại: đúng bước vừa rồi, n giữ nguyên, attempt là 2
async def test_blocked_without_on_blocked_is_stuck(): ...
async def test_more_than_200_lines_is_stuck_before_any_call(): ...
def test_all_20_sample_scenarios_pass(): ...                    # hai ví dụ
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest core/tests/test_flow.py core/tests/test_simulate.py -q`
- [ ] **Bước 3: Viết `run_flow`.** Chỉ dùng `asyncio`, không đọc đồng hồ hay số ngẫu nhiên: Temporal chạy lại hàm này từ đầu và phải ra đúng các bước cũ. Dữ liệu mỗi bước nằm ở `scope[step]`; vào lại một bước thì ghi đè. Hủy chỉ có hiệu lực giữa hai bước hoặc lúc đang chờ. Hoàn tác chỉ gồm các bước ghi đã trả `ok`. Tới điểm kết thúc có `result: exception` thì gọi `stuck`.
- [ ] **Bước 4: Chạy lại, thấy PASS,** cả `core/tests/test_checks.py`.
- [ ] **Bước 5: Commit.** `feat(core): workflow interpreter`

### Task 4: Bảng trong CSDL bản chạy, và ai giữ vai trò nào

**Files:**
- Create: `bundle/api/migrations/versions/0002_runtime.py`, `services/engine/pyproject.toml`, `services/engine/src/engine/{__init__,releases,people,trace}.py`, `services/engine/tests/conftest.py`
- Test: `bundle/api/tests/test_migrate.py` (thêm), `services/engine/tests/{test_people,test_releases}.py`

**Interfaces — Produces:**
- Bảng, khóa chính là cột đầu:
  - `registry.app_user(id text, name text, active bool)`, `registry.user_role(user_id, role_id, org_unit_id)` khóa cả ba cột
  - `runtime.workflow_run(id uuid, request_id text UNIQUE, workflow_id, release_seq int, org_unit_id, requester, input jsonb, status, reason, started_at, ended_at)`; `status`: `starting, running, exception, done, stopped, cancelled`
  - `runtime.task(id uuid, run_id, step, visit int, attempt int, kind, role_id, org_unit_id, fields jsonb, note, due_at, status, done_by, data jsonb)` UNIQUE `(run_id, step, visit, attempt, kind)`; `kind`: `human, undo`
  - `runtime.approval(id uuid, run_id, step, visit, attempt, rule_id, input_hash, command jsonb, facts jsonb, levels jsonb, level int, requested_by, due_at, status, decisions jsonb)`; `status`: `open, approved, rejected, expired, returned, cancelled`. `rule_id`, `input_hash`, `command`, `facts` chỉ có khi quy tắc cứng đòi duyệt; `input_hash` là mã băm của đúng các trường quy tắc khai ở `input`
  - `runtime.tool_call(key text, run_id, tool, module_instance_id, acting_user, args jsonb, args_hash, status, wrote bool, result jsonb, started_at, ended_at)`; `status`: `started, done, blocked, unknown`
  - `runtime.event(id text, name, module_instance_id, payload jsonb, at timestamptz, received_at)`, `runtime.event_wait(id uuid, run_id, step, visit, attempt, name, module_instance_id, match jsonb, event_id, signalled_at)`
  - `runtime.notice(id uuid, run_id, to_user, to_customer, text, created_at)`
  - `runtime.trace_step(id bigserial, run_id, at, step, visit, kind, data jsonb)`
  - `audit.entry(id bigserial, at, actor, action, data jsonb)`, chặn sửa và xóa bằng trigger
- `releases.current(engine) -> Release(seq, program)`, `releases.at(engine, seq) -> Release`: giữ trong bộ nhớ theo `seq`, mỗi lần gọi `current` chỉ hỏi số lớn nhất
- `people.holders(conn, program, role_id, at, org_unit_id) -> list[str]`; `people.holds(conn, program, user_id, role_id, at, org_unit_id) -> bool`; `people.may_write(conn, program, user_id, tool, module_instance_id) -> bool`
- `trace.add(conn, run_id, step, visit, kind, **data) -> None`

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_department_head_of_the_right_department(db, minh_phat): ...   # at=unit không lấy trưởng phòng của phòng khác
def test_company_director_is_found_from_a_department(db, minh_phat): ... # at=company đi lên tới pháp nhân gần nhất, không lên nhóm
def test_inactive_user_holds_nothing(db, minh_phat): ...
def test_deny_on_a_tool_beats_write_on_the_module(db, minh_phat): ...
def test_new_release_is_seen_without_restart(engine, minh_phat): ...
def test_audit_cannot_be_changed(engine): ...
def test_previous_app_version_still_runs_on_the_new_tables(): ...      # quy định lùi bản của lát 0b
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest services/engine bundle/api -q`
- [ ] **Bước 3: Viết migration và code.** `at` đi từ đơn vị của hồ sơ ngược lên: `unit` là chính nó, `branch` là chi nhánh hoặc pháp nhân gần nhất, `company` là pháp nhân gần nhất, `group` là gốc. Không chép quy tắc và luồng ra bảng riêng như spec mục 12 dự kiến: đọc thẳng `design.release` là đủ nhanh và không bao giờ lệch.
- [ ] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(engine): runtime tables and role lookup`

### Task 5: Tool của ba phân hệ và phần mềm nguồn giả

**Files:**
- Create: `adapters/pyproject.toml`, `adapters/src/adapters/{__init__,base,fake}.py`, `modules/pyproject.toml`, `modules/src/modules/{__init__,sales,inventory,accounting,crm}.py`
- Test: `adapters/tests/test_fake.py`, `modules/tests/{conftest,test_sales,test_inventory,test_accounting}.py`

**Interfaces — Produces:**

```python
class SourceDown(Exception): ...     # chắc chắn chưa ghi, thử lại được
class ResultUnknown(Exception): ...  # đã gửi mà không biết nguồn ghi chưa
class ToolRefused(Exception): ...    # sai dữ liệu, thử lại cũng vô ích; lời báo tiếng Việt

class Adapter(Protocol):
    can_find_by_key: bool
    def read(self, entity: str, **where) -> list[dict]: ...
    def write(self, entity: str, op: str, data: dict, *, key: str) -> dict: ...
    def find_by_key(self, entity: str, key: str) -> dict | None: ...

@dataclass(frozen=True)
class Context: read: Callable[..., list[dict]]; write: Callable[..., dict]   # đã gắn sẵn nguồn và khóa chống trùng
TOOLS: dict[str, Callable[[Context, dict], dict]]                            # modules/__init__.py
class FakeAdapter:  __init__(url: str, system_id: str, can_find_by_key: bool = True); prepare(); seed(entity, rows); fail(op, when, kind, times=1)
```

- Tool làm ở lát này: `sales.{price_list,quote_order,create_order,cancel_order,open_order_value}`, `inventory.{check_stock,reserve,release}`, `accounting.{customer_debt,issue_einvoice}`, `crm.find_customer`. Tool khác trong bản khai mà chưa có code thì gọi vào báo `ToolRefused("Tool … chưa làm")`.

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_quote_rounds_once_and_flags_the_floor(ctx):    # 3 × 333.333 giảm 5% = 949.999,05 -> 949999; giá sàn 320000 -> dưới sàn
    assert TOOLS["sales.quote_order"](ctx, {"customer_id": "KH-1", "items": [{"product_id": "SP-1", "quantity": 3}], "discount": 5}) \
        == {"total": 949_999, "below_floor": True}

def test_unknown_product_and_bad_quantity_are_refused(ctx): ...
def test_open_orders_leave_out_invoiced_cancelled_and_this_one(ctx): ...
def test_reserve_says_no_without_writing_when_stock_is_short(ctx): ...
def test_release_twice_and_cancel_twice_are_harmless(ctx): ...
def test_tools_return_exactly_the_declared_fields(): ...  # so với output trong bản khai, cho cả 11 tool
def test_fake_source_really_makes_duplicates(fake):       # nguồn giả KHÔNG tự chống trùng, nếu không các test sau vô nghĩa
    fake.write("order", "create", {}, key="k"); fake.write("order", "create", {}, key="k")
    assert len(fake.read("order")) == 2
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest adapters modules -q`
- [ ] **Bước 3: Viết code.** Nguồn giả ghi vào bảng `fake_source.record(system_id, entity, id, data, key)` bằng kết nối riêng, commit ngay, như một phần mềm ngoài thật. Lỗi đặt trước nằm ở bảng `fake_source.fault` để tiến trình khác cũng gặp: `when` là `before` hoặc `after`; `kind` là `down`, `unknown`, hoặc `hold` (đứng im 60 giây, để test giết tiến trình).
- [ ] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat: module tools and a fake source system`

### Task 6: Cổng tool

**Files:**
- Create: `services/engine/src/engine/gateway.py`
- Test: `services/engine/tests/{test_gateway,test_hard_rules}.py`

**Interfaces:**
- Consumes: `releases`, `people`, `trace`, `hard_rules`, `triggered`, `TOOLS`, `Adapter`
- Produces:

```python
@dataclass(frozen=True)
class Caller: user_id: str | None; org_unit_id: str; run_id: str | None = None; step: str | None = None; visit: int = 0
    # user_id None là hệ thống, chỉ hợp lệ khi có run_id
@dataclass(frozen=True)
class Call: tool: str; module_instance_id: str; args: dict; key: str; caller: Caller
@dataclass(frozen=True)
class Result: status: Literal["ok", "blocked", "needs_approval", "unknown"]; data: dict; reason: str | None; rule_id: str | None; approval_id: str | None
class Denied(Exception): ...
Gateway(engine, adapters: Mapping[str, Adapter]).call(call: Call) -> Result    # adapters theo khóa component system
Gateway.allow_again(run_id: str, step: str, visit: int) -> None                # người bấm thử lại: bỏ kết quả của các lệnh chưa ghi gì
```

- [ ] **Bước 1: Viết test chưa đạt.**

```python
def test_same_key_twice_writes_once(gw, order_call):
    assert gw.call(order_call) == gw.call(order_call); assert count("order") == 1

def test_source_wrote_but_the_answer_was_lost(gw, fake, order_call):
    fake.fail("create", "after", "unknown")
    with pytest.raises(ResultUnknown): gw.call(order_call)
    assert gw.call(order_call).status == "ok" and count("order") == 1

def test_source_that_cannot_be_searched_goes_to_a_person(...): ...   # can_find_by_key=False -> "unknown", không ghi lần hai
def test_same_key_with_other_arguments_is_an_error(...): ...
def test_two_threads_same_key_write_once(...): ...
def test_two_orders_together_never_pass_the_limit(...): ...    # hai luồng cùng tạo đơn rồi giữ hàng, hạn mức 100 triệu, mỗi đơn 60 triệu: tổng đã giữ <= 100 triệu
def test_second_order_after_the_first_is_blocked(...): ...     # đơn đầu giữ được hàng, đơn sau needs_approval
def test_two_orders_for_the_last_item(...): ...                            # tồn 1, hai luồng -> một được, một không
def test_missing_debt_figure_blocks(...): ...                              # on_missing: block, lý do nêu tên số bị thiếu
def test_floor_price_needs_the_director_then_goes_through_once(...): ...   # needs_approval, chưa ghi gì; duyệt xong gọi lại -> ok
def test_one_approval_covers_every_line_of_the_order(...): ...             # rule_credit_limit, đơn 3 dòng: đúng một dòng approval
def test_approval_does_not_fit_another_run_or_other_figures(...): ...      # khác hồ sơ, hoặc khác giá trị đơn -> needs_approval lần nữa
def test_allow_again_keeps_what_was_written(...): ...                      # dòng 1 đã giữ, dòng 2 thiếu hàng: thử lại chỉ gọi dòng 2
def test_source_down_leaves_no_trace_of_a_write(...): ...                  # SourceDown rồi gọi lại -> ok, kể cả khi can_find_by_key=False
def test_other_hard_rules_still_run_after_an_approval(...): ...
def test_write_behind_a_rule_cannot_be_called_directly(...): ...           # K26 lúc chạy: sales.create_order không có run_id -> Denied
def test_user_without_write_access_is_denied_and_logged(...): ...
def test_permission_removed_in_a_newer_release_applies_at_once(...): ...   # hồ sơ chạy bản cũ vẫn bị chặn (N7)
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest services/engine/tests/test_gateway.py services/engine/tests/test_hard_rules.py -q`
- [ ] **Bước 3: Viết `Gateway.call`,** theo đúng thứ tự này:
  1. Tìm bản phát hành **mới nhất**, kiểm tool, tham số bắt buộc, quyền. Không đạt thì ghi `audit.entry` rồi `Denied`.
  2. Tool đọc: gọi adapter, ghi trace, trả về.
  3. Tool ghi: lấy khóa `pg_advisory_lock` trên một kết nối riêng, giữ tới khi xong. Khóa cho: `key`, từng quy tắc cứng liên quan, và cặp phân hệ với loại dữ liệu sẽ ghi. Lấy theo thứ tự chữ cái để không khóa chéo nhau. Tiến trình chết thì PostgreSQL tự nhả.
  4. Tra `tool_call` theo `key`. Có `done` hoặc `blocked` thì trả lại kết quả cũ. Có `started` thì hỏi `find_by_key`: thấy thì nhận kết quả đó, không thấy thì đi tiếp; nguồn không tra được thì thành `unknown` và dừng. Cùng `key` mà khác tham số thì `Denied`.
  5. Chạy mọi quy tắc cứng của bản mới nhất; số liệu trong `facts` lấy qua đường tool đọc. `block` không có `waiver` thì `blocked`. `require_approval`, hoặc `block` có `waiver`, thì tìm `approval` cùng `run_id`, `rule_id`, `input_hash`: đã `approved` thì bỏ qua riêng quy tắc đó, chưa có thì tạo rồi trả `needs_approval`.
  6. Ghi dòng `started` và **commit trước khi gọi ra ngoài**, rồi gọi adapter với `key`. `SourceDown` thì xóa dòng `started`, vì chắc chắn nguồn chưa ghi.
  7. Lưu kết quả kèm `wrote`, ghi trace và nhật ký.
- `allow_again` xóa các dòng `wrote = false`. Dòng `unknown` cũng xóa, vì người bấm thử lại phải xác nhận đã xem ở nguồn và chưa có.
- [ ] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(engine): tool gateway`

### Task 7: Luồng chạy trên Temporal

**Files:**
- Create: `services/engine/src/engine/{workflow,activities,desk,worker}.py`
- Test: `services/engine/tests/{test_desk,test_runs,test_events}.py`

**Interfaces:**
- Consumes: `run_flow`, `Effects`, `Gateway`, bảng ở Task 4
- Produces:
  - `workflow.BusinessRun`, id `run-<run_id>`, hàng đợi `engine`. Đầu vào: `RunInput(run_id, definition, release_seq, params, working_time, start, requester, org_unit_id)`
  - `desk.Desk(engine, client)`, mọi hàm là `async`, là cửa duy nhất cho màn hình sau này:
    - `start(workflow_id, user_id, org_unit_id, data, request_id) -> run_id`
    - `complete_task(task_id, user_id, data)`, `decide(approval_id, user_id, decision, reason)`, `decision` là `approved | rejected | returned`
    - `resolve(run_id, user_id, action, reason, data=None, source_checked=False)`, `action` là `retry | skip | cancel`
    - `cancel(run_id, user_id, reason)`
    - `receive_event(id, name, module_instance_id, payload, at)`
    - `explain(run_id) -> list[TraceLine]`
    - Không được phép hoặc quá muộn thì raise `NotAllowed(câu tiếng Việt)`
  - `worker.serve(client, engine, adapters, agent_runner=None)`; `agent_runner(agent_id, given) -> dict`, không có thì bước agent vào hàng ngoại lệ với lý do "Chưa bật AI"

- [ ] **Bước 1: Viết test chưa đạt.** Mỗi test mở một server tua giờ riêng.

```python
async def test_quick_order_within_the_limit_runs_to_the_invoice(run): ...        # chiết khấu 3%: 1 đơn, giữ đủ dòng, 1 hóa đơn, done
async def test_eight_percent_waits_for_the_department_head(run): ...
async def test_two_levels_in_order(run): ...                                     # 300 triệu: giám đốc chưa thấy việc khi trưởng phòng chưa duyệt
async def test_requester_cannot_approve_their_own_order(run): ...                # kể cả khi giữ vai trò duyệt; trừ owner_self_approve
async def test_two_people_decide_at_once_and_it_expires(run): ...                # đúng một kết quả; người sau nhận "Đã có người xử lý"
async def test_approver_who_lost_the_role_is_refused(run): ...
async def test_nobody_can_approve_goes_to_exception(run): ...                    # không tự duyệt
async def test_double_click_starts_one_run(run): ...                             # cùng request_id -> cùng run_id
async def test_delivered_before_we_started_waiting(run): ...                     # và báo trùng hai lần -> một hóa đơn
async def test_event_for_another_order_is_ignored(run): ...
async def test_source_down_then_retry(run): ...                                  # lý do đọc được; chủ bấm thử lại -> done, 1 đơn
async def test_answer_lost_and_source_down_then_retry(run): ...                  # nguồn đã ghi rồi mới ngừng; thử lại vẫn 1 đơn
async def test_unknown_result_needs_a_confirmed_retry(run): ...                  # thiếu source_checked=True -> NotAllowed
async def test_reminder_reaches_the_approver(run): ...                           # remind_every 4wh: người đang giữ vai trò nhận runtime.notice
async def test_only_the_owner_resolves_a_stuck_run(run): ...
async def test_rejected_after_partial_reserve_releases_and_cancels(run): ...
async def test_issued_invoice_is_undone_by_a_person(run): ...                    # undo dạng giao việc -> một việc cho Kế toán trưởng
async def test_task_data_must_match_the_declared_fields(run): ...
async def test_explain_names_rule_row_release_and_person(run): ...
```

- [ ] **Bước 2: Chạy, thấy FAIL.** `uv run pytest services/engine -q -n 4`
- [ ] **Bước 3: Viết code.**
  - Bấm nút là một Temporal Update. Trong đó một activity khóa dòng `task` hoặc `approval` bằng `FOR UPDATE`, kiểm lại vai trò **lúc này**, ghi kết quả nếu còn mở. Hết hạn cũng đi qua đúng activity đó, nên ai ghi trước thì thắng.
  - Quy tắc `apply: on_start` xét theo `release_seq` lúc bắt đầu, `immediately` theo bản mới nhất.
  - Nhận sự kiện và bắt đầu chờ đều lấy khóa `pg_advisory_xact_lock` theo tên sự kiện, rồi mới ghi dòng của mình và tìm dòng của bên kia. Thiếu khóa này thì hai bên có thể cùng không thấy nhau.
  - Mỗi 30 giây worker quét: hồ sơ `starting` quá một phút thì khởi động lại, `event_wait` đã khớp mà chưa báo thì báo lại.
  - `needs_approval` từ cổng tool: chờ như bước `approval`, rồi gọi lại với cùng `key`. Từ chối hoặc hết hạn thì trả `blocked`.
  - Khóa chống trùng: `<run_id>:<bước>:<n>[:<dòng>]`, không có `attempt`; hoàn tác thêm `:undo`. `retry` gọi `Gateway.allow_again` trước.
  - Nhắc việc (`remind_every`, `remind_after`) tính bằng `add_wait`, ghi `runtime.notice` cho người đang giữ vai trò lúc nhắc.
- [ ] **Bước 4: Chạy lại, thấy PASS. Commit.** `feat(engine): workflows on Temporal`

### Task 8: Giết tiến trình giữa chừng, lệnh chạy thử, tài liệu

**Files:**
- Create: `services/engine/tests/{test_crash,test_replay}.py`, `services/engine/tests/histories/`, `services/engine/src/engine/demo.py`, `docs/van-hanh/lat-1a.md`
- Modify: `thiet-ke-chi-tiet.md` (dòng trạng thái ở đầu; mục 5.4 và 5.6 nhắc `check.py`; mục 6 và 15 về ZEN; mục 12 về bảng `policy`, `workflow`; mục 16 chia lát 1; mục 7.3 về người phụ trách)

- [ ] **Bước 1: Viết test giết tiến trình.** Worker chạy bằng `subprocess`, dùng Temporal và PostgreSQL thật của `dev/compose.yaml`, giết bằng `SIGKILL`. Đánh dấu `slow`.

```python
@pytest.mark.parametrize("entity, when", [("order", "before"), ("order", "after"), ("reservation", "after"), ("einvoice", "after")])
def test_kill_during_a_write(entity, when, crash):   # nguồn đứng im tại đúng chỗ đó -> kill -9 -> bật worker mới
    run = crash(entity, when)
    assert run.status == "done" and run.counts == {"order": 1, "reservation": 3, "einvoice": 1}

def test_kill_while_waiting_for_approval(crash): ...          # bấm duyệt trong lúc không có worker -> worker lên là chạy tiếp
def test_rule_change_applies_to_the_next_order(live): ...     # cùng một tiến trình worker: đơn 6% tự duyệt sau bản phát hành mới; hồ sơ đang chờ vẫn theo bản cũ
```

- [ ] **Bước 2: Chạy, thấy PASS.** `uv run pytest services/engine -q -m slow -n 4`. Test nào hỏng thì sửa code ở task tương ứng, kèm test nhỏ hơn ở đó. Thử ngược một lần: bỏ bước `find_by_key` trong cổng tool, `("order", "after")` phải hỏng.
- [ ] **Bước 3: Giữ lại lịch sử chạy.** Xuất lịch sử Temporal của ba hồ sơ (chạy thẳng, chờ duyệt, hoàn tác) vào `histories/`; `test_replay.py` cho code hiện tại chạy lại bằng `Replayer`. Từ nay sửa bộ thông dịch làm hỏng hồ sơ đang dở là test báo ngay.
- [ ] **Bước 4: Lệnh chạy thử.** `uv run python -m engine.demo [--discount 8]` tạo CSDL tạm, nạp Minh Phát, chạy một đơn và in từng bước bằng tiếng Việt: ai làm, quy tắc nào khớp dòng nào, bản phát hành số mấy. Xong thì tự dọn. Có test so các dòng chính.
- [ ] **Bước 5: Tài liệu.** `lat-1a.md`: cách chạy thử, cách đọc kết quả, cách thêm một tool. Sửa spec theo các quyết định đã duyệt.
- [ ] **Bước 6: Chạy toàn bộ test của kho,** cả `docker`, `slow`, `e2e`. **Commit.** `feat(engine): crash tests and demo` và `docs: slice 1a`

---

## Xong khi

| Điều kiện | Kiểm ở |
|---|---|
| Đơn bán buôn chạy trọn qua ba phân hệ | Task 7, lệnh chạy thử ở Task 8 |
| Đổi quy tắc, đơn sau theo ngay, không khởi động lại | Task 8 |
| Giết worker ở bốn chỗ hiểm nhất, không ghi trùng, chạy tới xong | Task 8 |
| Hai đơn cùng lúc không lọt hạn mức nợ, không giữ quá tồn | Task 6 |
| Quy tắc cứng đòi duyệt thì chưa ghi gì, duyệt xong mới ghi, mỗi lần duyệt chỉ dùng cho một hồ sơ | Task 6, 7 |
| Trả lời được "vì sao hồ sơ này được duyệt, theo quy tắc nào, bản nào" | Task 7 |
| 112 mục của `check.py` cũ vẫn đạt | Task 1 |
| `core` không nhắc tên phân hệ nào | Task 1 |
