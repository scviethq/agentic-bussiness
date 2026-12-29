import copy
import json
from pathlib import Path

import pytest

SCHEMAS = Path(__file__).resolve().parents[2] / "schemas"
EXAMPLES = SCHEMAS / "blueprint" / "v1" / "examples"


def load(path: Path | str) -> dict:
    path = EXAMPLES / path if isinstance(path, str) else path
    return json.loads(path.read_text(encoding="utf-8"))


def patched(doc: dict, changes: list) -> dict:
    """Bản sao của doc với từng (đường dẫn, giá trị) đặt vào. None là bỏ đi; {"$null": true} là ghi null."""
    doc = copy.deepcopy(doc)
    for path, value in changes:
        node = doc
        for k in path[:-1]:
            node = node.setdefault(k, {}) if isinstance(node, dict) else node[k]
        if value is None:
            del node[path[-1]]
        else:
            node[path[-1]] = None if value == {"$null": True} else value
    return doc


@pytest.fixture
def minh_phat() -> dict:
    return load("minh-phat.json")


@pytest.fixture
def small_shop() -> dict:
    return load("cua-hang-nho.json")


@pytest.fixture(scope="session")
def catalog():
    from core.catalog import load_catalog

    return load_catalog()


@pytest.fixture
def minimal_doc():
    def make(schema_version: str = "1.3") -> dict:
        return {
            "schema_version": schema_version,
            "business": {"name": "Công ty Thử", "business_types": ["retail"], "structure": "small_company"},
            "org_units": {"ou_root": {"kind": "company", "name": "Công ty Thử", "parent_id": None}},
            "systems": {"sys_1": {"no": 1, "name": "Phần mềm chính"}},
            "module_instances": {"mi_ban1": {"type": "sales", "code": "BAN-01", "system_id": "sys_1"}},
            "roles": {},
        }

    return make


@pytest.fixture
def patch():
    return patched


def pytest_generate_tests(metafunc):
    for name, file in (("bad_case", "invalid-cases.json"), ("good_case", "valid-cases.json"), ("notice_case", "notice-cases.json")):
        if name in metafunc.fixturenames:
            metafunc.parametrize(name, [pytest.param(c, id=c["name"]) for c in load(file)["cases"]])
