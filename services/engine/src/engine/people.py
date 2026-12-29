"""Ai giữ vai trò nào, ở đâu, và được ghi gì. Luôn hỏi CSDL, không nhớ lại: mất vai trò là mất quyền ngay."""

from __future__ import annotations

import sqlalchemy as sa
from core.compiler import Program
from core.rules import ancestors

KINDS = {"branch": ("branch", "company"), "company": ("company",)}


def place(program: Program, at: str, org_unit_id: str) -> str | None:
    """Đơn vị để tìm người giữ vai trò, tính từ đơn vị của hồ sơ ngược lên."""
    units = program.doc["org_units"]
    chain = list(ancestors(units, org_unit_id))
    if at == "unit":
        return chain[0]
    if at == "group":
        return chain[-1]
    return next((u for u in chain if units[u]["kind"] in KINDS[at]), None)


def holders(conn: sa.Connection, program: Program, role_id: str, at: str, org_unit_id: str) -> list[str]:
    return list(conn.execute(sa.text(
        "SELECT u.id FROM registry.app_user u JOIN registry.user_role r ON r.user_id = u.id "
        "WHERE u.active AND r.role_id = :r AND r.org_unit_id = :o ORDER BY u.id"),
        {"r": role_id, "o": place(program, at, org_unit_id)}).scalars())


def holds(conn: sa.Connection, program: Program, user_id: str, role_id: str, at: str, org_unit_id: str) -> bool:
    return user_id in holders(conn, program, role_id, at, org_unit_id)


def _roles(conn: sa.Connection, user_id: str) -> list[tuple[str, str]]:
    return [tuple(r) for r in conn.execute(sa.text(
        "SELECT r.role_id, r.org_unit_id FROM registry.user_role r JOIN registry.app_user u ON u.id = r.user_id "
        "WHERE u.id = :u AND u.active"), {"u": user_id})]


def is_owner(conn: sa.Connection, program: Program, user_id: str, org_unit_id: str) -> bool:
    """Chủ doanh nghiệp, khai ở approval_policy.owner_role_id: người xử lý hồ sơ bị kẹt."""
    owner = program.doc["business"].get("approval_policy", {}).get("owner_role_id")
    above = set(ancestors(program.doc["org_units"], org_unit_id))
    return any(role == owner and unit in above for role, unit in _roles(conn, user_id))


def may_write(conn: sa.Connection, program: Program, user_id: str, tool: str, module_instance_id: str) -> bool:
    return _may(conn, program, user_id, tool, module_instance_id, ("write",))


def may_read(conn: sa.Connection, program: Program, user_id: str, tool: str, module_instance_id: str) -> bool:
    return _may(conn, program, user_id, tool, module_instance_id, ("read", "write"))


def _may(conn: sa.Connection, program: Program, user_id: str, tool: str, module_instance_id: str, levels: tuple[str, ...]) -> bool:
    """Có vai trò nào cho phép không. Cấm một tool thì hơn quyền trên cả phân hệ, trong cùng một vai trò."""
    units = program.doc["org_units"]
    serves = program.doc["module_instances"][module_instance_id].get("org_unit_ids", [])

    def in_reach(unit: str) -> bool:
        """Đơn vị của người này nằm trong, hoặc ở trên, nơi bản phân hệ phục vụ."""
        return not serves or any(s in ancestors(units, unit) or unit in ancestors(units, s) for s in serves)

    def allows(role_id: str) -> bool:
        access = program.roles.get(role_id, {}).get("system_access", {}).values()
        said = {a["tools"][tool] for a in access if tool in a.get("tools", {})}
        if said:
            return "deny" not in said
        return any(a["module_access"].get(module_instance_id) in levels for a in access)

    return any(unit in units and in_reach(unit) and allows(role) for role, unit in _roles(conn, user_id))
