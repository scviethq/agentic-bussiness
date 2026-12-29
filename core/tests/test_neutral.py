"""`core` không nhắc tên phân hệ hay phần mềm nguồn nào, và không biết CSDL hay Temporal."""
import ast
import re
from pathlib import Path

import core

SRC = Path(core.__file__).parent
FILES = [p for p in SRC.rglob("*.py")]
FORBIDDEN = {"modules", "adapters", "engine", "temporalio", "sqlalchemy", "psycopg", "control", "instance_api"}


def test_core_names_no_module(catalog):
    types = {t.split(".")[0] for t in catalog.tools}
    names = "|".join(sorted(types | set(catalog.adapters)))
    found = [f"{p.name}: {m[0]}" for p in FILES for m in re.finditer(rf"\b(?:{names})\b", p.read_text(encoding="utf-8"))]
    assert len(types) >= 5 and found == []


def test_core_imports_nothing_that_runs():
    got = set()
    for p in FILES:
        for node in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                got |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and not node.level:
                got.add(node.module.split(".")[0])
    assert got & FORBIDDEN == set()
