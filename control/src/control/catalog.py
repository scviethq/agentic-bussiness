"""Đọc danh mục của nền tảng và dựng bản nháp đầu tiên cho business mới."""
import blueprint
import sqlalchemy as sa
from sqlalchemy.orm import Session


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
