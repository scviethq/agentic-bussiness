"""Cổng tool: đường duy nhất tới phần mềm nguồn.

Mỗi lệnh ghi đi qua, theo thứ tự: quyền ở bản phát hành mới nhất, khóa chống ghi trùng, quy tắc cứng, rồi mới tới nguồn.
Dòng `tool_call` trạng thái `started` được lưu trước khi gọi ra ngoài. Nếu sập giữa chừng, lần gọi lại thấy dòng đó và
tìm chứng từ ở nguồn theo khóa, thay vì tạo cái thứ hai.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from datetime import datetime
from typing import Any, Literal

import sqlalchemy as sa
from adapters import Adapter, SourceDown, SourceRefused
from core.compiler import Program
from core.refs import MissingValue, resolve
from core.rules import hard_rules, triggered
from core.worktime import LOCAL, add_wait
from modules import KEEPS_HOURS, TOOLS, NoWrite, ToolRefused, WriteTool

from . import config, people, trace
from .privacy import Veil
from .releases import Release, current

LOCK_WAIT = "30s"  # chờ lâu hơn thì báo lỗi để Temporal thử lại, không giữ kết nối mãi


@dataclass(frozen=True)
class Caller:
    user_id: str | None  # người đứng tên; None là hệ thống, chỉ hợp lệ khi chạy trong một hồ sơ
    org_unit_id: str
    run_id: str | None = None
    step: str | None = None
    visit: int = 0
    attempt: int = 1


@dataclass(frozen=True)
class Scope:
    """Người xem được thấy dòng của ai. `owners` là None khi thấy cả doanh nghiệp."""

    owners: frozenset[str] | None
    codes: Mapping[str, frozenset[str]] = field(default_factory=dict)  # hệ thống → mã ở đó của các người trên
    unknown: Mapping[str, int] = field(default_factory=dict)  # hệ thống → số người đang làm mà chưa biết mã ở đó

    def at(self, system_id: str) -> list[str] | None:
        return None if self.owners is None else sorted(self.codes.get(system_id, ()))


@dataclass(frozen=True)
class Call:
    tool: str
    module_instance_id: str
    args: dict
    key: str
    caller: Caller


@dataclass(frozen=True)
class Result:
    status: Literal["ok", "blocked", "needs_approval", "unknown"]
    data: dict = field(default_factory=dict)
    reason: str | None = None
    rule_id: str | None = None
    approval_id: str | None = None
    due_at: datetime | None = None  # hạn của hồ sơ duyệt
    wrote: bool = False


class Denied(Exception):
    """Không có quyền, hoặc đi sai đường. Đã ghi nhật ký."""


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


class Gateway:
    def __init__(self, engine: sa.Engine, adapters: Mapping[str, Adapter]):
        self.engine, self.adapters = engine, adapters

    def call(self, call: Call) -> Result:
        try:
            return self._call(call)
        except SourceRefused as e:  # nguồn nói không, gọi lại cũng vậy: để người xem
            raise ToolRefused(str(e)) from e

    def _call(self, call: Call) -> Result:
        release = current(self.engine)
        spec = self._permit(release.program, call)
        tool = TOOLS.get(call.tool)
        if tool is None:
            raise ToolRefused(f"Tool {call.tool} đã khai nhưng chưa làm")
        args = self._with_hours(release.program, call)
        if isinstance(tool, WriteTool):
            return self._write(release, call, spec, tool, args)
        data = tool(self._reader(release.program, call.module_instance_id), args)
        # Tool trả danh sách thì luồng đọc các dòng ở `items`.
        result = Result("ok", data if isinstance(data, dict) else {"items": data})
        with self.engine.begin() as c:
            self._trace(c, call, "tool", tool=call.tool, args=args, result=result.data, by=call.caller.user_id, release=release.seq)
        return result

    def _with_hours(self, program: Program, call: Call) -> dict:
        """Tham số đã có giá trị, kèm giờ làm việc và ngày nghỉ của doanh nghiệp cho tool cần biết."""
        args = {k: v for k, v in call.args.items() if v is not None}
        if call.tool in KEEPS_HOURS and (hours := program.doc["business"].get("working_time")):
            args["working_time"] = {**hours, "holidays": [d.isoformat() for d in sorted(config.holidays(self.engine))]}
        return args

    def for_ai(self, call: Call, scope: Scope, veil: Veil) -> tuple[Any, list[tuple[str, str]], list[str]]:
        """Như `look`, cho AI: mã trong tham số được dịch lại trước khi hỏi nguồn, dữ liệu đã khai thành mã trước khi trả ra.
        Không trả gì khi phần chuyển đổi hỏng: lỗi cứ ném ra để lượt AI dừng."""
        program = current(self.engine).program
        holder = lambda entity: self._held_at(program, call.module_instance_id, entity)
        call = replace(call, args=self.real_args(program, call.module_instance_id, call.args, veil))
        data, seen, refused = self.look(call, scope, veil)
        data, kept = veil.result(program, holder, call.tool, data)
        return data, seen, refused + ([f"Không gửi {', '.join(kept)} vì chưa chắc đã chuyển thành mã"] if kept else [])

    def real_args(self, program: Program, module_instance_id: str, args: dict, veil: Veil) -> dict:
        """Mã thay thế trong tham số AI đưa: ở ô mã khách thì thành mã khách ở nguồn, ở ô chữ thì thành giá trị thật."""
        shared = {next(iter(e["fields"])): kind for kind, e in program.catalog.entities.items() if e.get("shared")}  # customer_id → customer
        holder = lambda entity: self._held_at(program, module_instance_id, entity)
        return veil.args(args, lambda name: self._system(program, holder(shared[name]), shared[name]) if name in shared and holder(shared[name]) else None)

    def look(self, call: Call, scope: Scope, veil: Veil | None = None) -> tuple[dict | list[dict], list[tuple[str, str]], list[str]]:
        """Đọc cho một màn hình, chỉ các dòng trong phạm vi người xem: (kết quả, các (hệ thống, loại dữ liệu) đã đọc,
        vì sao có phần không đọc được)."""
        program = current(self.engine).program
        spec = self._permit(program, call)
        tool, seen, refused = TOOLS.get(call.tool), [], []
        if tool is None or isinstance(tool, WriteTool):
            raise ToolRefused("Phần số liệu này sẽ có ở bản sau")

        def read(entity: str, **where) -> list[dict]:
            try:
                return scoped(entity, where)
            except ToolRefused as e:  # tool có thể vẫn trả lời được phần còn lại
                if entity in spec.get("reads", []) or self._held_at(program, call.module_instance_id, entity):  # dữ liệu tùy chọn mà không khai thì thôi
                    refused.append(str(e))
                raise

        def scoped(entity: str, where: dict) -> list[dict]:
            system, source = self._holder(program, call.module_instance_id, entity)
            owner = program.catalog.entities[entity].get("owner")
            if owner and (codes := scope.at(system)) is not None:
                if not codes:
                    raise ToolRefused(f"Chưa biết mã nhân viên của bạn ở phần mềm “{program.doc['systems'][system]['name']}”. "
                                      "Hãy nhờ quản trị của doanh nghiệp nối giúp ở trang Người dùng")
                where[owner] = codes
            if (system, entity) not in seen:
                seen.append((system, entity))
            try:
                rows = source.read(entity, **where)
            except SourceRefused as e:
                raise ToolRefused(str(e)) from e
            return veil.rows(program, self._held_at(program, call.module_instance_id, entity), entity, rows) if veil else rows

        return tool(read, self._with_hours(program, call)), seen, refused

    def allow_again(self, run_id: str, step: str, visit: int, undoing: bool = False) -> None:
        """Người bấm thử lại: bỏ kết quả của các lệnh chưa ghi gì để chúng được làm lại. Lệnh đã ghi giữ nguyên kết quả.
        Lệnh không rõ kết quả cũng được làm lại, vì người bấm đã xác nhận là nguồn chưa có. `undoing`: chỉ các lệnh lùi."""
        with self.engine.begin() as c:
            c.execute(sa.text("DELETE FROM runtime.tool_call WHERE run_id = :r AND step = :s AND visit = :v "
                              "AND (split_part(key, ':', -1) = 'undo') = :u AND (status = 'unknown' OR status IN ('done', 'blocked') AND NOT wrote)"),
                      {"r": run_id, "s": step, "v": visit, "u": undoing})

    def find_written(self, call: Call) -> dict | None:
        """Lệnh hỏng giữa chừng này rốt cuộc đã ghi ở nguồn chưa? Đã ghi thì trả kết quả của nó, chắc chắn chưa thì None."""
        release = current(self.engine)
        writes = release.program.catalog.tools[call.tool]["writes"]
        with self._one_at_a_time(f"key:{call.key}"):
            with self.engine.connect() as c:
                row = c.execute(sa.text("SELECT status, wrote, args, result FROM runtime.tool_call WHERE key = :k"), {"k": call.key}).mappings().one_or_none()
            if row is None or row["status"] == "blocked":
                return None
            if row["status"] == "done":
                return row["result"]["data"] if row["wrote"] else None
            if writes["op"] != "create":
                return {}  # có thể đã sửa hay hủy; lùi thừa thì không sao
            source = self._source(release.program, call.module_instance_id, writes["entity"])
            if not source.can_find_by_key:
                raise ToolRefused("không biết phần mềm nguồn đã ghi chưa, và phần mềm này không cho tìm lại. "
                                  "Hãy xem ở nguồn: có chứng từ thì hủy ở đó, xong chọn bỏ qua")
            try:
                made = source.find_by_key(writes["entity"], call.key)
            except SourceRefused as e:
                raise ToolRefused(str(e)) from e
            if made is None:
                return None
            return self._save(release, call, row["args"], "done", Result("ok", TOOLS[call.tool].result(made), wrote=True)).data

    # ---- quyền

    def _permit(self, program: Program, call: Call) -> dict:
        spec, who = program.catalog.tools.get(call.tool), call.caller
        module = program.doc["module_instances"].get(call.module_instance_id)
        if spec is None or module is None or module["type"] != call.tool.split(".")[0]:
            raise ToolRefused(f"Không có tool {call.tool} ở {call.module_instance_id}")
        for name in call.args:
            if name not in spec["input"]:
                raise ToolRefused(f"{call.tool} không nhận tham số {name}")
        for name, want in spec["input"].items():
            if want.get("required") and call.args.get(name) is None:
                raise ToolRefused(f"{call.tool} thiếu tham số {name}")
        writes = spec["risk"] != "read"
        with self.engine.begin() as c:
            if why := self._refusal(c, program, call, spec, writes):
                trace.audit(c, who.user_id or "system", "tool.denied", tool=call.tool, module_instance_id=call.module_instance_id,
                            run_id=who.run_id, step=who.step, reason=why)
        if why:
            raise Denied(why)
        return spec

    def _refusal(self, c: sa.Connection, program: Program, call: Call, spec: dict, writes: bool) -> str | None:
        who = call.caller
        if who.user_id is None:
            return None if who.run_id else "Lệnh không có người đứng tên và không thuộc hồ sơ nào"
        if writes and who.run_id is None:
            if spec["risk"] == "workflow_only" or call.tool in program.ruled_tools and not self._direct(program, call.tool):
                return f"{call.tool} chỉ chạy trong một luồng, vì có quy tắc phải xét trước"
        allowed = people.may_write if writes else people.may_read
        if allowed(c, program, who.user_id, call.tool, call.module_instance_id):
            return None
        name = c.execute(sa.text("SELECT name FROM registry.app_user WHERE id = :u"), {"u": who.user_id}).scalar_one_or_none()
        return f"{name or who.user_id} không có quyền {'ghi' if writes else 'xem'} bằng {call.tool} ở {call.module_instance_id}"

    @staticmethod
    def _direct(program: Program, tool: str) -> bool:
        """BA đã ghi lý do cho một nút gọi thẳng tool này."""
        return any(m["run"].get("tool") == tool and "direct_reason" in m
                   for v in program.doc.get("views", {}).values() for m in v.get("methods", {}).values())

    # ---- nơi giữ dữ liệu

    def _source(self, program: Program, module_instance_id: str, entity: str) -> Adapter:
        return self._holder(program, module_instance_id, entity)[1]

    def _holder(self, program: Program, module_instance_id: str, entity: str) -> tuple[str, Adapter]:
        holder = self._held_at(program, module_instance_id, entity)
        if holder is None:
            raise ToolRefused(f"Bản thiết kế chưa khai “{program.catalog.entities[entity]['label']}” lấy ở phần mềm nào")
        system = self._system(program, holder, entity)
        if system not in self.adapters:
            raise ToolRefused(f"Chưa có kết nối tới {program.doc['systems'][system]['name']}")
        return system, self.adapters[system]

    @staticmethod
    def _held_at(program: Program, module_instance_id: str, entity: str) -> str | None:
        """Phân hệ giữ loại dữ liệu này: chính nó nếu có khai, không thì nơi giữ bản gốc."""
        modules = program.doc["module_instances"]
        if entity in modules[module_instance_id].get("data", {}):
            return module_instance_id
        return next((mid for mid, m in modules.items() if m.get("data", {}).get(entity, {}).get("master")), None)

    @staticmethod
    def _system(program: Program, holder: str, entity: str) -> str:
        module = program.doc["module_instances"][holder]
        return module["data"][entity].get("system_id", module["system_id"])

    def _reader(self, program: Program, module_instance_id: str):
        return lambda entity, **where: self._source(program, module_instance_id, entity).read(entity, **where)

    # ---- ghi

    def _write(self, release: Release, call: Call, spec: dict, tool: WriteTool, args: dict) -> Result:
        program, who = release.program, call.caller
        entity, op = spec["writes"]["entity"], spec["writes"]["op"]
        source = self._source(program, call.module_instance_id, entity)
        if why := source.refuses_to_write(entity):
            raise ToolRefused(f"{call.tool} không ghi được. {why}")
        rules = hard_rules(program, call.tool, call.module_instance_id, org_unit_id=who.org_unit_id, on=datetime.now(LOCAL).date())
        with self._one_at_a_time(f"key:{call.key}", f"data:{call.module_instance_id}:{entity}", *(f"rule:{r}" for r in rules)):
            known = self._earlier(call, args)
            if known and known["status"] != "started":
                return self._stored(known)
            if op == "create":  # sửa và hủy thì làm lại không sao
                if known and not source.can_find_by_key:
                    return self._save(release, call, args, "unknown", Result("unknown", reason=(
                        "Không biết phần mềm nguồn đã ghi chưa, và phần mềm này không cho tìm lại. Hãy xem ở nguồn rồi chọn thử lại hoặc bỏ qua")))
                # Chưa từng gửi cũng hỏi: vừa khôi phục bản sao lưu thì CSDL không nhớ, còn nguồn thì đã có chứng từ.
                if source.can_find_by_key and (made := source.find_by_key(entity, call.key)) and not made.get("unfinished"):
                    return self._save(release, call, args, "done", Result("ok", tool.result(made), wrote=True))
            if stop := self._check_rules(release, call, args, rules):
                return stop if stop.status == "needs_approval" else self._save(release, call, args, "blocked", stop)
            data = tool.prepare(self._reader(program, call.module_instance_id), args)
            if isinstance(data, NoWrite):
                return self._save(release, call, args, "done", Result("ok", data.answer))
            self._mark_started(call, args)
            try:
                made = source.write(entity, op, data, key=call.key, by=who.user_id)
            except (SourceDown, SourceRefused):  # chắc chắn chưa ghi
                with self.engine.begin() as c:
                    c.execute(sa.text("DELETE FROM runtime.tool_call WHERE key = :k"), {"k": call.key})
                raise
            return self._save(release, call, args, "done", Result("ok", tool.result(made), wrote=True))

    @contextmanager
    def _one_at_a_time(self, *names: str) -> Iterator[None]:
        """Khóa của PostgreSQL, lấy theo thứ tự chữ cái để không khóa chéo nhau. Tiến trình chết thì tự nhả."""
        with self.engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
            c.execute(sa.text(f"SET lock_timeout = '{LOCK_WAIT}'"))
            try:
                for name in sorted(names):
                    c.execute(sa.text("SELECT pg_advisory_lock(hashtextextended(:n, 0))"), {"n": name})
                yield
            finally:
                c.execute(sa.text("SELECT pg_advisory_unlock_all()"))
                c.execute(sa.text("RESET lock_timeout"))

    def _earlier(self, call: Call, args: dict) -> sa.RowMapping | None:
        with self.engine.connect() as c:
            row = c.execute(sa.text("SELECT status, args_hash, wrote, result FROM runtime.tool_call WHERE key = :k"), {"k": call.key}).mappings().one_or_none()
        if row and row["args_hash"] != _hash([call.tool, call.module_instance_id, args]):
            raise Denied(f"Khóa {call.key} đã dùng cho một lệnh khác")
        return row

    @staticmethod
    def _stored(row: sa.RowMapping) -> Result:
        return Result("ok" if row["status"] == "done" else row["status"], wrote=row["wrote"], **row["result"])

    def _mark_started(self, call: Call, args: dict) -> None:
        with self.engine.begin() as c:
            self._put(c, call, args, "started", False, None)

    def _save(self, release: Release, call: Call, args: dict, status: str, result: Result) -> Result:
        with self.engine.begin() as c:
            self._put(c, call, args, status, result.wrote, {"data": result.data, "reason": result.reason, "rule_id": result.rule_id})
            self._trace(c, call, "tool", tool=call.tool, args=args, status=result.status, result=result.data, reason=result.reason,
                        rule_id=result.rule_id, by=call.caller.user_id, wrote=result.wrote, release=release.seq)
            if result.wrote:
                trace.audit(c, call.caller.user_id or "system", "tool.write", tool=call.tool, module_instance_id=call.module_instance_id,
                            key=call.key, args=args, result=result.data)
        return result

    def _put(self, c: sa.Connection, call: Call, args: dict, status: str, wrote: bool, result: dict | None) -> None:
        c.execute(sa.text(
            "INSERT INTO runtime.tool_call (key, run_id, step, visit, tool, module_instance_id, acting_user, args, args_hash, status, wrote, result, ended_at) "
            "VALUES (:k, :r, :s, :v, :t, :m, :u, CAST(:a AS jsonb), :h, :st, :w, CAST(:res AS jsonb), CASE WHEN :st = 'started' THEN NULL ELSE clock_timestamp() END) "
            "ON CONFLICT (key) DO UPDATE SET status = excluded.status, wrote = excluded.wrote, result = excluded.result, ended_at = excluded.ended_at"),
            {"k": call.key, "r": call.caller.run_id, "s": call.caller.step, "v": call.caller.visit, "t": call.tool, "m": call.module_instance_id,
             "u": call.caller.user_id, "a": trace.as_json(args), "h": _hash([call.tool, call.module_instance_id, args]), "st": status, "w": wrote,
             "res": None if result is None else trace.as_json(result)})

    @staticmethod
    def _trace(c: sa.Connection, call: Call, kind: str, **data: Any) -> None:
        if call.caller.run_id:
            trace.add(c, call.caller.run_id, call.caller.step, call.caller.visit, kind, **data)

    # ---- quy tắc cứng

    def _check_rules(self, release: Release, call: Call, args: dict, rules: list[str]) -> Result | None:
        """Chạy mọi quy tắc. Có cái chặn hẳn thì chặn; còn lại lần lượt xin duyệt từng cái."""
        asks: list[tuple[str, dict, dict]] = []
        found = config.values(self.engine, release.program, run_id=call.caller.run_id, org_unit_id=call.caller.org_unit_id)
        for rid in rules:
            rule = release.program.rules[rid]
            given = {k: args.get(k) for k in rule["input"]}
            facts, missing = self.facts(release.program, rule, given, found.params)
            if missing and any(rule["facts"][n]["on_missing"] == "exception" for n in missing):
                raise ToolRefused(self.no_figure(rule, missing))
            hit = bool(missing) or self._hit(rule, given, facts, found.params)
            with self.engine.begin() as c:
                self._trace(c, call, "hard_rule", rule_id=rid, input=given, facts=facts, hit=hit, release=release.seq,
                            config=config.versions_used(release.program, found, rule))
            if missing:
                return Result("blocked", reason=self.no_figure(rule, missing), rule_id=rid)
            if hit and rule["effect"] == "block" and "waiver" not in rule:
                return Result("blocked", reason=rule["message"], rule_id=rid)
            if hit:
                asks.append((rid, given, facts))
        for rid, given, facts in asks:
            if stop := self._ask_approval(release, call, args, rid, given, facts):
                return stop
        return None

    @staticmethod
    def _hit(rule: dict, given: dict, facts: dict, params: dict) -> bool:
        try:
            return triggered(rule, given, facts, params)
        except MissingValue as e:
            raise ToolRefused(f"Quy tắc “{rule['name']}” thiếu số để xét: {e}") from e

    @staticmethod
    def no_figure(rule: dict, missing: dict[str, str | None]) -> str:
        where = ", ".join(f"{n} (từ {rule['facts'][n]['tool']})" for n in missing)
        why = ". ".join(dict.fromkeys(w for w in missing.values() if w))
        return f"Không lấy được số liệu {where} nên chưa xét được quy tắc “{rule['name']}”" + (f". {why}" if why else "")

    def facts(self, program: Program, rule: dict, given: dict, params: dict) -> tuple[dict, dict[str, str | None]]:
        """(số liệu, những số không có và vì sao). Số liệu nạp từ file mà đã quá cũ thì coi như không có."""
        facts: dict[str, Any] = {}
        missing: dict[str, str | None] = {}
        for name, f in rule.get("facts", {}).items():
            tool = TOOLS.get(f["tool"])
            if tool is None:
                raise ToolRefused(f"Tool {f['tool']} đã khai nhưng chưa làm")
            wanted = {k: v for k, v in resolve(f.get("with", {}), {"input": given, "params": params}).items() if v is not None}
            got = tool(self._reader(program, f["module_instance_id"]), wanted)
            facts[name] = got.get(f["field"]) if isinstance(got, dict) else None
            files = [self._file_age(program, f["module_instance_id"], entity, f.get("max_age")) for entity in program.catalog.tools[f["tool"]].get("reads", [])]
            if old := next((why for why, stale in files if stale), None):
                facts[name] = None
            if facts[name] is None:
                missing[name] = old or next((why for why, _ in files if why), None)
        return facts, missing

    def _file_age(self, program: Program, module_instance_id: str, entity: str, max_age: str | None) -> tuple[str | None, bool]:
        """(câu nói về file đang dùng, file có quá cũ không). Loại dữ liệu không lấy từ file thì (None, False)."""
        try:
            source = self._source(program, module_instance_id, entity)
        except ToolRefused:
            return None, False
        if not hasattr(source, "loaded_at"):
            return None, False
        what, at = program.catalog.entities[entity]["label"], source.loaded_at(entity)
        if at is None:
            return f"Chưa nạp file {what} lần nào", True
        said = f"File {what} nạp lúc {at.astimezone(LOCAL):%H:%M ngày %d/%m/%Y}"
        if max_age and add_wait(at, max_age, None) < datetime.now(LOCAL):
            return f"{said} đã cũ hơn mức cho phép là {max_age}, hãy nạp file mới", True
        return f"{said} không có dòng nào cho trường hợp này", False

    def _ask_approval(self, release: Release, call: Call, args: dict, rid: str, given: dict, facts: dict) -> Result | None:
        """None là đã được duyệt cho đúng hồ sơ này với đúng các số này."""
        rule, who = release.program.rules[rid], call.caller
        waiver = rule.get("waiver")
        if who.run_id is None:
            return Result("blocked", reason=f"{rule['message']} Việc này cần duyệt nên phải làm qua luồng.", rule_id=rid)
        key = {"r": who.run_id, "rule": rid, "h": _hash(given)}
        with self.engine.begin() as c:
            if c.execute(sa.text("SELECT 1 FROM runtime.approval WHERE run_id = :r AND rule_id = :rule AND input_hash = :h AND status = 'approved'"), key).first():
                self._trace(c, call, "waived", rule_id=rid)
                return None
            here = {**key, "s": who.step, "v": who.visit, "a": who.attempt}
            row = c.execute(sa.text("SELECT id, status, due_at FROM runtime.approval WHERE run_id = :r AND rule_id = :rule AND input_hash = :h "
                                    "AND step = :s AND visit = :v AND attempt = :a"), here).mappings().one_or_none()
            if row and row["status"] != "open":
                why = {"rejected": "bị từ chối", "expired": "quá hạn mà chưa ai duyệt"}.get(row["status"], "không được duyệt")
                return Result("blocked", reason=f"{rule['message']} Đề nghị cho qua {why}.", rule_id=rid)
            approval_id, due = (str(row["id"]), row["due_at"]) if row else (str(uuid.uuid4()), None)
            if row is None:
                levels = [waiver["approvers"]] if waiver else rule["levels"]
                due = add_wait(datetime.now(LOCAL), (waiver or rule)["expires_after"], release.program.doc["business"].get("working_time"),
                               config.holidays(self.engine))
                requester = c.execute(sa.text("SELECT requester FROM runtime.workflow_run WHERE id = :r"), {"r": who.run_id}).scalar_one()
                if not all(people.eligible(c, release.program, level, who.org_unit_id, people.asking(c, who.run_id) | {who.user_id or requester}) for level in levels):
                    raise ToolRefused(f"{rule['message']} {people.nobody(release.program, levels)}")
                c.execute(sa.text(
                    "INSERT INTO runtime.approval (id, run_id, step, visit, attempt, rule_id, input_hash, command, facts, levels, requested_by, due_at) "
                    "VALUES (:id, :r, :s, :v, :a, :rule, :h, CAST(:cmd AS jsonb), CAST(:f AS jsonb), CAST(:l AS jsonb), :by, :due)"),
                    {**here, "id": approval_id, "cmd": trace.as_json({"tool": call.tool, "module_instance_id": call.module_instance_id, "args": args}),
                     "f": trace.as_json(facts), "l": trace.as_json(levels), "by": who.user_id or requester, "due": due})
                self._trace(c, call, "approval", approval_id=approval_id, rule_id=rid, levels=levels, due_at=due)
        return Result("needs_approval", reason=rule["message"], rule_id=rid, approval_id=approval_id, due_at=due)
