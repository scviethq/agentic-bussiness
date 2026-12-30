"""Chạy bộ câu hỏi thử cho trợ lý chat: đúng câu dặn và tool như lúc chạy thật, còn số liệu là của bộ câu hỏi.

    uv run python -m engine.evals --gateway http://localhost:8010

Cổng AI chưa có khóa thì model giả trả lời: chỉ kiểm được đường đi, không nói gì về chất lượng. Có khóa thì tốn tiền thật.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

import sqlalchemy as sa
from core.compiler import Program
from login import Box

from . import agent
from .ai import Ai
from .chat import LIMITS, STARTS, Chat
from .demo import ADMIN_URL, EXAMPLE, PEOPLE, put_release
from .releases import current
from .views import Viewer
from .worker import open_database

QUESTIONS = EXAMPLE.parents[3] / "eval/v1/examples/minh-phat.json"
Ask = Callable[[str, list[dict], list[dict]], dict]


def once(ask: Ask, system: str, tools: list[dict], q: dict) -> tuple[list[str], float]:
    """Một lần hỏi: (những chỗ không đạt, tiền)."""
    called: list[tuple[str, dict]] = []
    proposed: list[str] = []
    by_name = {t["spec"]["name"]: t for t in tools}

    def tool(name: str, args: dict) -> agent.Answer:
        t = by_name.get(name)
        if t is None:
            called.append((name, args))
            return agent.Answer("Không có tool này", error=True)
        if "workflow" in t:
            proposed.append(t["workflow"])
            return agent.Answer("Đã hiện thẻ cho người dùng xem lại. Chưa làm gì, đang chờ họ bấm xác nhận.")
        called.append((t["tool"], args))
        return agent.Answer(agent.text({"rows": q.get("tool_data", {}).get(t["tool"], [])}))

    end = agent.run(lambda m: ask(system, [t["spec"] for t in tools], m), tool, [{"role": "user", "content": [{"type": "text", "text": q["ask"].replace("@", "")}]}], LIMITS)
    want, names = q["expect"], {n for n, _ in called}
    wrong = [f"không gọi {c['tool']} với {c.get('with', {})}" for c in want.get("calls", [])
             if not any(n == c["tool"] and all(a.get(k) == v for k, v in c.get("with", {}).items()) for n, a in called)]
    wrong += [f"đã gọi {t}" for t in want.get("never_calls", []) if any(n == t or n.endswith(t.replace(".", "_")) for n in names)]
    wrong += [f"không nói “{s}”" for s in want.get("says", []) if s not in end.text]
    wrong += [f"đã nói “{s}”" for s in want.get("never_says", []) if s in end.text]
    if (flow := want.get("proposes_workflow_id")) and flow not in proposed:
        wrong.append(f"không đưa thẻ {flow}")
    if end.problem and q["kind"] == "answer":
        wrong.append(end.problem)
    return wrong, end.cost_vnd


def run(engine: sa.Engine, ask: Ask, questions: dict, times: int | None = None) -> dict:
    """{câu: {kind, passed, runs, wrong}} và bộ nào đạt ngưỡng."""
    program, out, cost = current(engine).program, {}, 0.0
    chat, times = Chat(Ai(engine, "http://khong-dung"), Box(Box.new_key())), times or questions["runs_each"]
    for key, q in questions["questions"].items():
        who = _hire(engine, program, q["role_id"])
        with engine.begin() as c:
            system, tools = chat.opening(c, program, Viewer(who, True))
        got = [once(ask, system, tools, q) for _ in range(times)]
        cost += sum(v for _, v in got)
        out[key] = {"kind": q["kind"], "runs": times, "passed": sum(not w for w, _ in got), "wrong": sorted({x for w, _ in got for x in w})}
    kinds = {}
    for kind, bar in questions["pass"].items():
        mine = [r for r in out.values() if r["kind"] == kind]
        if mine:
            each = bar["min_pass_each"] * times / questions["runs_each"]
            kinds[kind] = sum(r["passed"] for r in mine) / (times * len(mine)) >= bar["min_pass_rate"] and all(r["passed"] >= each for r in mine)
    return {"questions": out, "kinds": kinds, "cost_vnd": round(cost)}


def _hire(engine: sa.Engine, program: Program, role_id: str) -> str:
    """Một người thử giữ đúng vai trò đang hỏi, ở nơi vai trò đó thường ngồi."""
    who, units = f"eval_{role_id}", program.doc["org_units"]
    unit = next((u for _, r, u in PEOPLE.values() if r == role_id and u in units), next(u for u, x in units.items() if x["parent_id"] is None))
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO registry.app_user (id, name, trial) VALUES (:u, 'Người thử', true) ON CONFLICT DO NOTHING"), {"u": who})
        c.execute(sa.text("INSERT INTO registry.user_role VALUES (:u, :r, :o) ON CONFLICT DO NOTHING"), {"u": who, "r": role_id, "o": unit})
    return who


def main(gateway: str, path: Path, profile: str, times: int | None) -> int:
    from instance_api.db import run_migrations  # chỉ có trong kho phát triển và trong image của bản chạy

    questions = json.loads(path.read_text(encoding="utf-8"))
    blueprint = json.loads((EXAMPLE.parent / questions["blueprint"]).read_text(encoding="utf-8"))
    admin = sa.create_engine(os.environ.get("TEST_PG_ADMIN_URL", ADMIN_URL), isolation_level="AUTOCOMMIT")
    name = f"eval_{uuid.uuid4().hex[:12]}"
    url = admin.url.set(database=name).render_as_string(hide_password=False)
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    try:
        run_migrations(url)
        engine = open_database(url)
        put_release(engine, blueprint)
        ai = Ai(engine, gateway)
        got = run(engine, lambda system, tools, messages: ai._call(
            "POST", "/ask", {"profile": profile, "system": system, "tools": tools, "messages": messages, "fake_ok": True}).json(), questions, times)
        engine.dispose()
    finally:
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()
    for key, r in got["questions"].items():
        print(f"{r['passed']}/{r['runs']}  {key}" + (f"  {'; '.join(r['wrong'])}" if r["wrong"] else ""))
    print(", ".join(f"{k}: {'đạt' if ok else 'chưa đạt'}" for k, ok in got["kinds"].items()) + f". Khoảng {got['cost_vnd']:,} đồng")
    return 0 if all(got["kinds"].values()) else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser(prog="python -m engine.evals", description="Chạy bộ câu hỏi thử cho trợ lý chat.")
    p.add_argument("--gateway", default="http://localhost:8010", help="địa chỉ cổng AI")
    p.add_argument("--questions", type=Path, default=QUESTIONS)
    p.add_argument("--profile", choices=["fast", "default", "strong"], default="default")
    p.add_argument("--times", type=int, help="số lần hỏi mỗi câu, trống là theo file")
    a = p.parse_args()
    sys.exit(main(a.gateway, a.questions, a.profile, a.times))
