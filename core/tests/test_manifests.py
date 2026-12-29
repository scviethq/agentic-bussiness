"""Các bản khai trong kho: gói phân hệ, adapter, bộ câu hỏi. Sai ở đây là lỗi của đội phát triển, không phải của BA."""
import json
from pathlib import Path

import jsonschema
import pytest
from referencing import Registry, Resource

SCHEMAS = Path(__file__).resolve().parents[2] / "schemas"
read = lambda p: json.loads(p.read_text(encoding="utf-8"))
ALL = {p: read(p) for p in SCHEMAS.glob("**/*.schema.json")}
REGISTRY = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in ALL.values())
files = lambda folder: [pytest.param(p, id=p.stem) for p in sorted((SCHEMAS / folder).glob("*.json"))]


def shape_errors(kind, doc):
    [schema] = [s for p, s in ALL.items() if p.name == f"{kind}.schema.json"]
    return [f"{e.json_path}: {e.message[:140]}" for e in jsonschema.Draft202012Validator(schema, registry=REGISTRY).iter_errors(doc)]


@pytest.mark.parametrize("path", [pytest.param(p, id=p.name) for p in ALL])
def test_schema_is_valid(path):
    jsonschema.Draft202012Validator.check_schema(ALL[path])


@pytest.mark.parametrize("path", files("module/v1/modules"))
def test_module(path, catalog):
    m = read(path)
    assert shape_errors("module", m) == []
    out = []
    for name, t in m.get("tools", {}).items():
        used = {(o["entity"], o["field"]) for o in t["output"].values() if "entity" in o}
        out += [f"{name}: không có {e}.{f}" for e, f in used if f not in catalog.entities.get(e, {}).get("fields", {})]
        named = [*t.get("reads", []), *([t["writes"]["entity"]] if "writes" in t else [])]
        out += [f"{name}: không có loại dữ liệu {e}" for e in named if e not in catalog.entities]
        if t["risk"] == "read":
            out += [f"{name}: trả {e} mà reads không ghi" for e in {e for e, _ in used} - set(t["reads"])]
        if "undo" in t and catalog.tools.get(t["undo"], {}).get("risk", "read") == "read":
            out.append(f"{name}: tool hoàn tác {t['undo']} không có hoặc không phải tool ghi")
    assert out == []


def test_each_entity_is_defined_once(catalog):
    names = [e for p in (SCHEMAS / "module/v1/modules").glob("*.json") for e in read(p)["entities"]]
    assert sorted(names) == sorted(catalog.entities)


@pytest.mark.parametrize("path", files("adapter/v1/adapters"))
def test_adapter(path, catalog):
    a = read(path)
    assert shape_errors("adapter", a) == []
    assert [f"{e}.{f}" for e, x in a["entities"].items() for f in ["", *x.get("fields", {})]
            if e not in catalog.entities or f and f not in catalog.entities[e]["fields"]] == []


@pytest.mark.parametrize("path", files("eval/v1/examples"))
def test_questions(path, catalog):
    """Câu hỏi trỏ tới vai trò, tool, luồng có thật."""
    e = read(path)
    assert shape_errors("eval", e) == []
    doc = read(SCHEMAS / "blueprint/v1/examples" / e["blueprint"])
    out = []
    for qid, q in e["questions"].items():
        want = q["expect"]
        for t in [*q.get("tool_data", {}), *(c["tool"] for c in want.get("calls", [])), *want.get("never_calls", [])]:
            if t not in catalog.tools:
                out.append(f"{qid}: không có tool {t}")
        for c in want.get("calls", []):
            out += [f"{qid}: {c['tool']} không nhận {k}" for k in c.get("with", {}) if k not in catalog.tools.get(c["tool"], {}).get("input", {})]
        if q["role_id"] not in doc["roles"] or want.get("proposes_workflow_id") not in {None, *doc["workflows"]}:
            out.append(f"{qid}: vai trò hoặc luồng không có trong {e['blueprint']}")
    assert out == []
