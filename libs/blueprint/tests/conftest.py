import json
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parents[3] / "schemas" / "blueprint" / "v1" / "examples"


def load(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf-8"))


def make_minimal_doc(schema_version: str = "1.3") -> dict:
    return {
        "schema_version": schema_version,
        "business": {"name": "Công ty Thử", "business_types": ["retail"], "structure": "small_company"},
        "org_units": {"ou_root": {"kind": "company", "name": "Công ty Thử", "parent_id": None}},
        "systems": {"sys_1": {"no": 1, "name": ""}},
        "module_instances": {"mi_ban1": {"type": "sales", "code": "BAN-01", "system_id": "sys_1"}},
        "roles": {},
    }


def patched(doc: dict, path: list, value):
    """Như patched() trong schemas/check.py: None là bỏ đi, {"$null": true} là ghi null."""
    import copy

    doc = copy.deepcopy(doc)
    node = doc
    for k in path[:-1]:
        node = node.setdefault(k, {}) if isinstance(node, dict) else node[k]
    if value is None:
        del node[path[-1]]
    else:
        node[path[-1]] = None if value == {"$null": True} else value
    return doc


def _schema_cases():
    base = load("minh-phat.json")
    out = []
    for i, case in enumerate(load("invalid-cases.json")["cases"]):
        if case.get("expect") != "schema":
            continue
        doc = base
        for path, value in case.get("set", []):
            doc = patched(doc, path, value)
        out.append(pytest.param(doc, id=f"{i}-{case['name']}"))
    return out




@pytest.fixture
def minimal_doc():
    return make_minimal_doc


@pytest.fixture
def example():
    return load


def pytest_generate_tests(metafunc):
    if "schema_case" in metafunc.fixturenames:
        metafunc.parametrize("schema_case", _schema_cases())
