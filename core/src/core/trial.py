"""Luồng nào chạy thử được mà không cần AI, và người chạy thử phải nhập ô nào."""

from __future__ import annotations

from dataclasses import dataclass

#: Các ô quyết định đường đi của luồng. Ô khác, như đại lý hay mặt hàng, thì hệ thống điền dữ liệu thử.
ASKED = {"number", "percent", "money", "boolean"}


@dataclass(frozen=True)
class TrialField:
    name: str
    label: str
    type: str
    required: bool


@dataclass(frozen=True)
class TrialFlow:
    workflow_id: str
    name: str
    fields: list[TrialField]


def trial_flows(doc: dict) -> list[TrialFlow]:
    workflows = doc.get("workflows", {})
    return [TrialFlow(wid, w["name"], [TrialField(name, f.get("label", name), f["type"], f.get("required", False))
                                       for name, f in (w["start"]["manual"].get("input") or {}).items() if f["type"] in ASKED])
            for wid, w in workflows.items() if "manual" in w["start"] and not any(s["type"] == "agent" for s in all_steps(workflows, wid))]


def all_steps(workflows: dict, workflow_id: str) -> list[dict]:
    """Mọi bước của luồng, kể cả trong các luồng con."""
    seen, todo, steps = set(), [workflow_id], []
    while todo:
        if (wid := todo.pop()) in seen or wid not in workflows:
            continue
        seen.add(wid)
        steps += workflows[wid]["steps"].values()
        todo += [s["workflow_id"] for s in workflows[wid]["steps"].values() if s["type"] == "subflow"]
    return steps
