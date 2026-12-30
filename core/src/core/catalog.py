"""Danh mục: gói phân hệ và bản khai adapter, đọc từ các file JSON trong `schemas/`.

Khi cài từ wheel, file nằm trong gói (`core/_schemas`). Khi phát triển thì đọc thẳng ở gốc kho.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path


@dataclass(frozen=True)
class Catalog:
    """Tool và sự kiện theo tên đầy đủ, loại dữ liệu theo tên, adapter theo khóa. Nội dung giữ nguyên như file."""

    tools: dict[str, dict]
    events: dict[str, dict]
    entities: dict[str, dict]
    adapters: dict[str, dict]
    homes: dict[str, str] = field(default_factory=dict)  # loại dữ liệu → loại phân hệ định nghĩa nó


def _folder(kind: str) -> Path:
    packaged = Path(__file__).parent / "_schemas" / kind
    if packaged.is_dir():
        return packaged
    for parent in Path(__file__).resolve().parents:
        if (found := parent / "schemas" / kind / "v1").is_dir():
            return found
    raise FileNotFoundError(f"Không tìm thấy thư mục schema {kind}")


def _read(folder: Path) -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]


@cache
def load_catalog() -> Catalog:
    tools, events, entities, homes = {}, {}, {}, {}
    for m in _read(_folder("module") / "modules"):
        tools.update({f"{m['key']}.{k}": v for k, v in m.get("tools", {}).items()})
        events.update({f"{m['key']}.{k}": v for k, v in m.get("events", {}).items()})
        entities.update(m["entities"])
        homes.update(dict.fromkeys(m["entities"], m["key"]))
    return Catalog(tools, events, entities, {a["key"]: a for a in _read(_folder("adapter") / "adapters")}, homes)


def file_feeds(doc: dict, catalog: Catalog) -> dict[tuple[str, str], dict]:
    """(hệ thống, loại dữ liệu) nào có người nạp từ file Excel hay CSV."""
    out = {}
    for module in doc["module_instances"].values():
        for entity, feed in module.get("data", {}).items():
            system_id = feed.get("system_id", module["system_id"])
            system = doc["systems"][system_id]
            adapter = catalog.adapters.get(system.get("connection", {}).get("platform"))
            if adapter and adapter["transport"] == "file" and entity in adapter["entities"]:
                out.setdefault((system_id, entity), {"system": system["name"], "every": feed.get("every")})
    return out
