"""Kể lại một hồ sơ bằng tiếng Việt: đã qua bước nào, quy tắc nào, bản phát hành nào, ai quyết định."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

import sqlalchemy as sa

from .releases import at

DECIDED = {"approved": "duyệt", "rejected": "từ chối", "returned": "trả lại để sửa"}
CHOSE = {"retry": "thử lại", "skip": "bỏ qua bước này", "cancel": "hủy hồ sơ"}
ENDED = {"done": "Hồ sơ hoàn tất", "stopped": "Hồ sơ dừng lại", "cancelled": "Hồ sơ đã hủy"}
CALLED = {"ok": "xong", "blocked": "bị chặn", "unknown": "không rõ kết quả"}


@dataclass(frozen=True)
class TraceLine:
    at: datetime
    step: str | None  # tên bước như BA đặt
    text: str
    data: dict  # số liệu gốc, cho màn hình muốn hiện chi tiết


def explain(engine: sa.Engine, run_id: str) -> list[TraceLine]:
    with engine.connect() as c:
        run = c.execute(sa.text("SELECT workflow_id, release_seq FROM runtime.workflow_run WHERE id = :r"), {"r": run_id}).mappings().one()
        rows = c.execute(sa.text("SELECT at, step, kind, data FROM runtime.trace_step WHERE run_id = :r ORDER BY id"), {"r": run_id}).mappings().all()
        names = {r.id: r.name for r in c.execute(sa.text("SELECT id, name FROM registry.app_user"))}
        versions = {r.seq: r.version for r in c.execute(sa.text("SELECT seq, version FROM design.release"))}
    say = _Say(at(engine, run["release_seq"]).program, names, versions)
    return [TraceLine(r["at"], say.step(run["workflow_id"], r["step"]), getattr(say, r["kind"])(r["data"]), r["data"]) for r in rows]


class _Say:
    """Mỗi loại dòng ghi chép có một cách kể."""

    def __init__(self, program: Any, names: dict[str, str], versions: dict[int, int]):
        self.program, self.names, self.versions = program, names, versions

    def version(self, seq: int) -> int:
        """Số bản mà Studio hiện. Dùng lại một bản cũ thì số lần gửi tăng mà số bản không đổi."""
        return self.versions.get(seq, seq)

    def numbers(self, d: dict) -> str:
        """Theo bản phát hành nào, và theo những lần doanh nghiệp tự đổi con số nào."""
        own = ", ".join(str(n) for n in d.get("config", []))
        return f"bản phát hành số {self.version(d['release'])}" + (f", cấu hình số {own}" if own else "")

    def who(self, user_id: str | None) -> str:
        return self.names.get(user_id, user_id) if user_id else "Hệ thống"

    def role(self, role_id: str) -> str:
        return self.program.roles.get(role_id, {}).get("label", role_id)

    def levels(self, levels: list) -> str:
        return ", rồi ".join(" hoặc ".join(self.role(a["role_id"]) for a in level) for level in levels)

    def step(self, workflow_id: str, path: str | None) -> str | None:
        """`goi_con.1/buoc` là bước `buoc` của luồng con mà bước `goi_con` gọi."""
        if path is None:
            return None
        *callers, last = path.split("/")
        for name in callers:
            workflow_id = self.program.workflows[workflow_id]["steps"][name.rpartition(".")[0]]["workflow_id"]
        return self.program.workflows[workflow_id]["steps"][last].get("name", last)

    def rule_name(self, rule_id: str) -> str:
        rule = self.program.rules.get(rule_id, {})
        source = rule.get("source")
        return f"“{rule.get('name', rule_id)}”" + (f" ({source['document']}, mục {source['clause']})" if source and "clause" in source else "")

    # ---- các loại dòng

    def start(self, d: dict) -> str:
        who = f"Tới giờ theo lịch, hệ thống thay {self.who(d['by'])}" if d.get("scheduled") else self.who(d["by"])
        return f"{who} bắt đầu “{d['name']}”, theo bản phát hành số {self.version(d['release'])}"

    def rule(self, d: dict) -> str:
        source = d.get("source") or {}
        where = f" ({source['document']}{', mục ' + source['clause'] if 'clause' in source else ''})" if source.get("document") else ""
        then = "đi tiếp, không cần duyệt" if d["action"] == "auto" else f"cần {self.levels(d['levels'])} duyệt" if d["levels"] else f"kết quả {d['action']}"
        return f"Quy tắc “{d['name']}”{where}, dòng {d['row'] + 1}, {self.numbers(d)}: {then}"

    def hard_rule(self, d: dict) -> str:
        return f"Quy tắc {self.rule_name(d['rule_id'])}, {self.numbers(d)}: {'vướng' if d['hit'] else 'không vướng'}"

    def waived(self, d: dict) -> str:
        return f"Đã được duyệt cho qua quy tắc {self.rule_name(d['rule_id'])}"

    def tool(self, d: dict) -> str:
        done = "chạy xong nhưng không ghi gì" if d.get("status") == "ok" and d.get("wrote") is False else CALLED[d.get("status", "ok")]
        text = f"{self.who(d['by'])} gọi {d['tool']}: {done}"
        why = d.get("reason") or d.get("wrote") is False and d["result"].get("reason")
        return f"{text}. {why}" if why else text

    def agent(self, d: dict) -> str:
        return f"{self.program.doc['agents'].get(d['agent_id'], {}).get('name', d['agent_id'])} đã trả lời"

    def human(self, d: dict) -> str:
        return f"Giao việc cho {self.role(d['role_id'])}"

    def undo(self, d: dict) -> str:
        return f"Giao {self.role(d['role_id'])} xử lý phần không tự lùi được: {d['note']}"

    def stuck(self, d: dict) -> str:
        return f"Cần người xử lý: {d['note']}"

    def halted(self, d: dict) -> str:
        return d["reason"]

    def approval(self, d: dict) -> str:
        return f"Chờ {self.levels(d['levels'])} duyệt"

    def done(self, d: dict) -> str:
        return f"{self.who(d['by'])} đã làm xong việc được giao"

    def decision(self, d: dict) -> str:
        own = " (tự duyệt hồ sơ của mình)" if d.get("own") else f" (thay {self.who(d['instead_of'])}, theo ủy quyền)" if d.get("instead_of") else ""
        return f"{self.who(d['by'])} {DECIDED[d['decision']]}{own}" + (f": {d['reason']}" if d.get("reason") else "")

    def resolved(self, d: dict) -> str:
        return f"{self.who(d['by'])} chọn {CHOSE[d['action']]}: {d['reason']}"

    def cancel(self, d: dict) -> str:
        return f"{self.who(d['by'])} bấm hủy hồ sơ: {d['reason']}"

    def event(self, d: dict) -> str:
        return f"Nhận sự kiện {d['name']}"

    def notice(self, d: dict) -> str:
        to = ", ".join(self.who(u) for u in d["to"]) or (f"khách {d['customer_id']}" if d.get("customer_id") else "không có ai nhận")
        return f"Nhắn {to}: {d['text']}"

    def end(self, d: dict) -> str:
        return ENDED[d["status"]]
