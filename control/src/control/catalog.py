"""Đọc danh mục của nền tảng và dựng bản nháp đầu tiên cho business mới."""
import blueprint
import sqlalchemy as sa
from core.catalog import load_catalog
from sqlalchemy.orm import Session

from control import rehearsal
from control.role_templates import ROLE_TEMPLATES
from control.screens import read_tools, view_templates

#: Cách nối trong bản thiết kế, theo cách adapter làm việc.
KIND = {"rest": "api", "mcp": "mcp", "database": "database", "file": "file"}


def for_design() -> dict:
    """Danh mục cho các trang khai: phần mềm nào có bộ nối, đọc được loại dữ liệu gì, trường nào là dữ liệu cá nhân."""
    known = load_catalog()
    return {
        "platforms": [
            {"key": a["key"], "name": a["name"], "version": a["version"], "kind": KIND[a["transport"]], "personal": a.get("personal", {}),
             "entities": {k: {"read": e["read"], "fields": e.get("fields", {})} for k, e in a["entities"].items()}}
            for a in known.adapters.values()],
        "entities": {
            k: {"label": e["label"], "shared": bool(e.get("shared")), "module_type": known.homes[k],
                "fields": {f: {"label": x.get("label", f), "personal": x.get("personal")} for f, x in e["fields"].items()}}
            for k, e in known.entities.items()},
        "role_templates": ROLE_TEMPLATES, "view_templates": view_templates(), "read_tools": read_tools(),
        "tools": rehearsal.tools(), "events": rehearsal.events(),
    }


def business_types(session: Session) -> list[dict]:
    rows = session.execute(sa.text("SELECT key, label FROM catalog.business_type ORDER BY sort"))
    return [{"key": k, "label": lbl} for k, lbl in rows]


def module_types(session: Session) -> list[dict]:
    rows = session.execute(sa.text("SELECT key, label, code_prefix FROM catalog.module_type ORDER BY sort"))
    return [{"key": k, "label": lbl, "code_prefix": prefix} for k, lbl, prefix in rows]


def module_prefixes(session: Session) -> dict[str, str]:
    return dict(session.execute(sa.text("SELECT key, code_prefix FROM catalog.module_type")).all())


def initial_draft(name: str, business_types: list[str], modules: list[str], prefixes: dict[str, str]) -> dict:
    """Bản nháp hợp lệ theo schema hiện hành: một đơn vị gốc, một hệ thống, mỗi phân hệ một bản."""
    module_instances = {}
    for key in modules:
        prefix = prefixes[key]
        module_instances[f"mi_{prefix.lower()}1"] = {"type": key, "code": f"{prefix}-01", "system_id": "sys_1"}
    return {
        "schema_version": blueprint.CURRENT_VERSION,
        "business": {"name": name, "business_types": list(business_types), "structure": "small_company"},
        "org_units": {"ou_root": {"kind": "company", "name": name, "parent_id": None}},
        "systems": {"sys_1": {"no": 1, "name": "Phần mềm chính"}},
        "module_instances": module_instances,
        "roles": {},
    }
