"""Mẫu ngành: đọc mẫu, xem bản nháp khác mẫu ở đâu, gộp khi mẫu ra bản mới.

Bản nháp luôn là bản đầy đủ; phần khác mẫu được tính ra khi cần. Mỗi bản mẫu là một file `templates/<khóa>/<số>.json`,
đã ra thì không sửa nữa: doanh nghiệp đang theo bản cũ cần đúng bản ấy để biết mình đã sửa gì.

Rút mẫu từ một bản thiết kế: python -m control.templates <file bản thiết kế> <khóa mẫu> <tên mẫu>
"""
import copy
import json
import os
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Literal

import blueprint
from core.changes import FIELDS, IGNORED, SINGLE, Change, changes

ABSENT: Any = object()  # phần tử không có, khác với phần tử có giá trị trống
Part = tuple[str, str]  # (phần, khóa); ở `business` và `ai` thì khóa là tên ô
#: Tên doanh nghiệp là của từng nơi, không bao giờ so với mẫu.
OWN = {("business", "name")}


@dataclass(frozen=True)
class Template:
    key: str
    version: int
    name: str
    description: str
    origin: str  # rút từ đâu, để người chọn biết nên tin tới mức nào
    todo: tuple[str, ...]  # việc mẫu không khai hộ được
    notes: tuple[str, ...]  # bản này khác bản trước ở đâu
    locked: frozenset[Part]
    doc: dict

    def fill(self, name: str) -> dict:
        """Bản thiết kế đầy đủ của mẫu, mang tên doanh nghiệp."""
        doc = copy.deepcopy(self.doc)
        doc["business"]["name"] = name
        for unit in doc["org_units"].values():
            if unit.get("parent_id") is None:
                unit["name"] = name
        return doc


def folder() -> Path:
    if given := os.environ.get("TEMPLATES_DIR"):
        return Path(given)
    packaged = Path(__file__).parent / "_templates"
    return packaged if packaged.is_dir() else Path(__file__).resolve().parents[3] / "templates"


def _part(path: str) -> Part:
    section, key = path.split("/", 1)
    return section, key


@cache
def _read(path: Path, _changed: int) -> Template:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return Template(key=path.parent.name, version=int(path.stem), name=raw["name"], description=raw["description"], origin=raw["origin"],
                    todo=tuple(raw["todo"]), notes=tuple(raw["notes"]), locked=frozenset(map(_part, raw["locked"])),
                    doc=blueprint.upgrade(raw["doc"]))


def _versions(key: str) -> list[Path]:
    return sorted((p for p in (folder() / key).glob("*.json") if p.stem.isdigit()), key=lambda p: int(p.stem))


def latest() -> list[Template]:
    """Bản mới nhất của từng mẫu."""
    found = [versions[-1] for d in sorted(folder().iterdir()) if d.is_dir() and (versions := _versions(d.name))]
    return [_read(p, p.stat().st_mtime_ns) for p in found]


def find(key: str | None, version: int | str | None = None) -> Template | None:
    """Trống `version` là bản mới nhất. Không có thì trả None: Studio vừa lùi bản, hoặc mẫu đã thôi dùng."""
    if key is None or not re.fullmatch(r"[a-z0-9-]+", key):
        return None
    for p in reversed(_versions(key)):
        if version is None or p.stem == str(version):
            return _read(p, p.stat().st_mtime_ns)
    return None


# ---- So và gộp


def parts(doc: dict) -> dict[Part, Any]:
    return {(section, key): value for section, items in doc.items() if section not in IGNORED and isinstance(items, dict)
            for key, value in items.items() if (section, key) not in OWN}


def rebuild(doc: dict, wanted: dict[Part, Any]) -> dict:
    """`doc` với các phần tử đặt theo `wanted`; ABSENT là bỏ."""
    doc = copy.deepcopy(doc)
    for (section, key), value in wanted.items():
        if value is ABSENT:
            doc.get(section, {}).pop(key, None)
        else:
            doc.setdefault(section, {})[key] = copy.deepcopy(value)
    return doc


def told(a: dict, b: dict, part: Part, old: Any, new: Any) -> Change:
    """Một phần tử đổi thế nào, viết bằng lời. `a`, `b` chỉ để tra tên."""
    section, key = part
    around = {s: {**(a.get(s) or {}), **(b.get(s) or {})} for s in {**a, **b} if s not in IGNORED}

    def put(value: Any) -> dict:
        items = {k: v for k, v in around.get(section, {}).items() if k != key}
        return {**around, section: items if value is ABSENT else {**items, key: value}}

    [change] = changes(put(old), put(new), full=True)
    if section not in SINGLE:
        return change
    kind = "added" if old is ABSENT else "removed" if new is ABSENT else "changed"
    return Change(section, FIELDS.get(key, key), kind, change.details, change.more)


def name_of(doc: dict, part: Part, value: Any) -> str:
    if part[0] in SINGLE:
        return FIELDS.get(part[1], part[1])
    return next((value[n] for n in ("name", "label", "message", "code") if isinstance(value, dict) and value.get(n)), part[1])


@dataclass(frozen=True)
class Difference:
    part: Part
    name: str
    state: Literal["same", "changed", "added", "removed"]
    locked: bool
    change: Change | None


def compare(template: Template, doc: dict) -> list[Difference]:
    """Từng phần tử của doanh nghiệp: theo mẫu, đã sửa, tự thêm, hay đã bỏ."""
    base = template.fill(doc["business"]["name"])
    theirs, mine = parts(base), parts(doc)
    out = []
    for part in dict.fromkeys([*theirs, *mine]):
        a, b = theirs.get(part, ABSENT), mine.get(part, ABSENT)
        state = "added" if a is ABSENT else "removed" if b is ABSENT else "same" if a == b else "changed"
        out.append(Difference(part, name_of(doc, part, a if b is ABSENT else b), state, part in template.locked,
                              None if state == "same" else told(base, doc, part, a, b)))
    return out


def broken_locks(template: Template, doc: dict) -> list[str]:
    """Tên những phần tử mẫu đã khóa mà bản thiết kế này làm khác đi."""
    theirs, mine = parts(template.fill(doc["business"]["name"])), parts(doc)
    return [name_of(doc, p, theirs.get(p, mine.get(p))) for p in sorted(template.locked) if theirs.get(p, ABSENT) != mine.get(p, ABSENT)]


def merge(base: Any, mine: Any, theirs: Any) -> tuple[Any, bool]:
    """Gộp ba bên. Trả cả việc hai bên có sửa trùng một chỗ không; trùng thì lấy `mine`."""
    if mine == theirs or theirs == base:
        return mine, True
    if mine == base:
        return theirs, True
    if not (isinstance(mine, dict) and isinstance(theirs, dict)):
        return mine, False
    under = base if isinstance(base, dict) else {}
    out, clean = {}, True
    for k in dict.fromkeys([*mine, *theirs]):
        value, ok = merge(under.get(k, ABSENT), mine.get(k, ABSENT), theirs.get(k, ABSENT))
        clean = clean and ok
        if value is not ABSENT:
            out[k] = value
    return out, clean


@dataclass(frozen=True)
class Step:
    """Một chỗ phải xử lý khi lên bản mẫu mới."""
    part: Part
    name: str
    kind: Literal["take", "ask", "lock"]  # theo mẫu, hỏi người, theo mẫu vì mẫu khóa
    theirs: Change | None  # mẫu đổi gì so với bản mẫu cũ; trống khi mẫu chỉ khóa thêm
    mine: Change | None  # doanh nghiệp đã đổi gì so với bản mẫu cũ
    both: Any  # hai bên sửa khác ô thì đây là bản gộp, không thì ABSENT
    value: Any  # nội dung ở bản mẫu mới


def plan(doc: dict, old: Template, new: Template) -> list[Step]:
    name = doc["business"]["name"]
    before, after = old.fill(name), new.fill(name)
    b, t, m = parts(before), parts(after), parts(doc)
    out = []
    for part in dict.fromkeys([*t, *b]):
        was, now, own = b.get(part, ABSENT), t.get(part, ABSENT), m.get(part, ABSENT)
        locked = part in new.locked
        if own == now or (now == was and not locked):
            continue
        kind = "lock" if locked and own != was else "take" if own == was else "ask"
        both, clean = merge(was, own, now) if kind == "ask" else (ABSENT, False)
        out.append(Step(part, name_of(doc, part, next((x for x in (own, now, was) if x is not ABSENT), None)), kind,
                        None if now == was else told(before, after, part, was, now),
                        None if own == was else told(before, doc, part, was, own),
                        both if clean else ABSENT, now))
    return out


def upgraded(doc: dict, old: Template, new: Template, choices: dict[Part, str]) -> tuple[dict, list[Step]]:
    """Bản thiết kế sau khi lên bản mẫu mới, và những chỗ chưa ai chọn."""
    wanted, open_ = {}, []
    for step in plan(doc, old, new):
        choice = choices.get(step.part) if step.kind == "ask" else "theirs"
        if choice == "theirs":
            wanted[step.part] = step.value
        elif choice == "both" and step.both is not ABSENT:
            wanted[step.part] = step.both
        elif choice != "mine":
            open_.append(step)
    out = rebuild(doc, wanted)
    if "layout" in new.doc:  # chỗ đứng của hình vẽ: thêm cho phần tử mới, không dời thứ người ta đã xếp
        out["layout"] = {**{k: v for k, v in new.doc["layout"].items() if _drawn(out, k)}, **out.get("layout", {})}
    return out, open_


def _drawn(doc: dict, key: str) -> bool:
    return any(key in doc.get(s, {}) for s in ("systems", "workflows"))


# ---- Rút mẫu từ một bản thiết kế


def extract(doc: dict) -> dict:
    """Bỏ những gì chỉ đúng với một doanh nghiệp hoặc một phần mềm nguồn."""
    doc = blueprint.upgrade(doc)
    doc.pop("$schema", None)
    doc.pop("data_objects", None)  # khai theo bảng của phần mềm nguồn; mỗi nơi một khác
    doc["business"] = {k: v for k, v in doc["business"].items() if k not in ("description", "tax_code")} | {"name": "Doanh nghiệp"}
    for unit in doc["org_units"].values():
        unit.pop("tax_code", None)
        if unit.get("parent_id") is None:
            unit["name"] = "Doanh nghiệp"
    for system in doc["systems"].values():
        system.pop("connection", None)
    for module in doc["module_instances"].values():
        for feed in module.get("data", {}).values():
            feed.pop("fields", None)
    for rule in doc.get("rules", {}).values():
        rule.get("source", {}).pop("clause", None)  # số điều khoản trong quy chế của nơi khác
    for test in doc.get("tests", {}).values():
        # Kịch bản ghi rõ con số nó giả định. Không thì nơi khác đổi số theo ý mình là kịch bản của mẫu hỏng, chặn phát hành.
        if used := _params(doc, test):
            test["params"] = {k: doc["params"][k]["default"] for k in sorted(used)} | test.get("params", {})
    return doc


def _params(doc: dict, test: dict) -> set[str]:
    """Những con số mà quy tắc hoặc luồng được thử có dùng tới."""
    seen = [doc["rules"][test["rule_id"]]] if "rule_id" in test else [doc["workflows"][test["workflow_id"]]]
    text = json.dumps(seen)
    text += "".join(json.dumps(doc["rules"][r]) for r in set(re.findall(r"rule_[a-z0-9_]+", text)) if r in doc.get("rules", {}))
    return {k for k in re.findall(r"\$params\.([a-z0-9_]+)", text) if k in doc.get("params", {})}


def _walk(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for v in value.values():
            yield from _walk(v)
    elif isinstance(value, list):
        for v in value:
            yield from _walk(v)
    elif isinstance(value, str):
        yield value


def main(argv: list[str]) -> None:
    source, key, name = argv
    original = json.loads(Path(source).read_text(encoding="utf-8"))
    doc = extract(original)
    versions = _versions(key)
    version = int(versions[-1].stem) + 1 if versions else 1
    out = folder() / key / f"{version}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"name": name, "description": "…", "origin": "…", "todo": [], "notes": [], "locked": [], "doc": doc},
                              ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    left = sorted({x for x in _walk(doc) if original["business"]["name"] in x})
    print(f"Đã viết {out}. Hãy điền mô tả, nguồn gốc, việc còn phải khai, rồi đọc lại tên đơn vị và các câu chữ.")
    for text in left:
        print(f"Còn tên doanh nghiệp cũ trong: {text}")


if __name__ == "__main__":
    main(sys.argv[1:])
