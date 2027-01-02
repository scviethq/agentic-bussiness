"""Ai giữ vai trò nào, ở đâu, và được ghi gì. Luôn hỏi CSDL, không nhớ lại: mất vai trò là mất quyền ngay."""

from __future__ import annotations

import sqlalchemy as sa
from core.compiler import Program
from core.rules import ancestors

#: Ba loại người không xử lý việc của nhau. `studio`: người thử do nút Chạy thử của Studio lập ra. `sample`: tài khoản
#: thử đăng nhập được, làm trên số liệu mẫu. `real`: người thật.
WORLD = ("CASE WHEN NOT u.trial THEN 'real' WHEN EXISTS (SELECT 1 FROM registry.account a WHERE a.user_id = u.id) THEN 'sample' ELSE 'studio' END")
KINDS = {"branch": ("branch", "company"), "company": ("company",)}


def org_units(conn: sa.Connection, program: Program, org_unit_id: str) -> dict:
    """Cây tổ chức có chứa đơn vị này. Bản mới đã bỏ nó thì ghép thêm từ bản gần nhất còn nó, để hồ sơ dở vẫn biết
    ai ở trên mình."""
    units = program.doc["org_units"]
    if org_unit_id in units:
        return units
    old = conn.execute(sa.text(
        "SELECT payload->'blueprint'->'org_units' FROM design.release "
        "WHERE jsonb_exists(payload->'blueprint'->'org_units', :u) ORDER BY seq DESC LIMIT 1"), {"u": org_unit_id}).scalar()
    return {**(old or {}), **units}


def place(conn: sa.Connection, program: Program, at: str, org_unit_id: str) -> str | None:
    """Đơn vị để tìm người giữ vai trò, tính từ đơn vị của hồ sơ ngược lên."""
    units = org_units(conn, program, org_unit_id)
    chain = list(ancestors(units, org_unit_id))
    if at == "unit":
        return chain[0]
    if at == "group":
        return chain[-1]
    return next((u for u in chain if u in units and units[u]["kind"] in KINDS[at]), None)


def real_ones(conn: sa.Connection) -> bool:
    """Đã có người thật giữ vai trò nào chưa. Quản trị mới được mời mà chưa có vai trò thì chưa tính."""
    return conn.execute(sa.text("SELECT 1 FROM registry.app_user u JOIN registry.user_role r ON r.user_id = u.id WHERE NOT u.trial LIMIT 1")).first() is not None


def world_of(conn: sa.Connection, user_id: str) -> str:
    return conn.execute(sa.text(f"SELECT {WORLD} FROM registry.app_user u WHERE u.id = :u"), {"u": user_id}).scalar_one()


def world_of_run(conn: sa.Connection, run_id: str) -> str:
    """Hồ sơ thuộc loại của người lập, và chỉ người cùng loại xử lý."""
    return conn.execute(sa.text(f"SELECT {WORLD} FROM runtime.workflow_run w JOIN registry.app_user u ON u.id = w.requester WHERE w.id = :r"), {"r": run_id}).scalar_one()


def holders(conn: sa.Connection, program: Program, role_id: str, at: str, org_unit_id: str, world: str = "real") -> list[str]:
    """Người đang giữ vai trò, trong cùng một loại."""
    return list(conn.execute(sa.text(
        "SELECT u.id FROM registry.app_user u JOIN registry.user_role r ON r.user_id = u.id "
        f"WHERE u.active AND {WORLD} = :w AND r.role_id = :r AND r.org_unit_id = :o ORDER BY u.id"),
        {"r": role_id, "w": world, "o": place(conn, program, at, org_unit_id)}).scalars())


def first_holders(conn: sa.Connection, role_id: str, trial: bool) -> dict[str, str]:
    """Đơn vị → người có mã nhỏ nhất đang giữ vai trò ở đó. Tài khoản thử đăng nhập được đứng trước người thử của
    Studio, để luồng chạy theo lịch báo tới người đang tập thật sự."""
    return {r.unit: r.who for r in conn.execute(sa.text(
        "SELECT DISTINCT ON (r.org_unit_id) r.org_unit_id AS unit, u.id AS who FROM registry.app_user u JOIN registry.user_role r ON r.user_id = u.id "
        f"WHERE u.active AND u.trial = :t AND r.role_id = :r ORDER BY 1, ({WORLD}) = 'studio', u.id"), {"r": role_id, "t": trial})}


def holds(conn: sa.Connection, program: Program, user_id: str, role_id: str, at: str, org_unit_id: str, world: str = "real") -> bool:
    return user_id in holders(conn, program, role_id, at, org_unit_id, world)


def _roles(conn: sa.Connection, user_id: str) -> list[tuple[str, str]]:
    return [tuple(r) for r in conn.execute(sa.text(
        "SELECT r.role_id, r.org_unit_id FROM registry.user_role r JOIN registry.app_user u ON u.id = r.user_id "
        "WHERE u.id = :u AND u.active"), {"u": user_id})]


def eligible(conn: sa.Connection, program: Program, level: list[dict], org_unit_id: str, asking: set[str]) -> list[str]:
    """Ai duyệt được một cấp. Chỉ người cùng loại với người đang xin (`asking`). Họ luôn bị loại, trừ khi là chủ và bản thiết kế cho chủ tự duyệt."""
    world = world_of(conn, min(asking))
    found = {u for a in level for u in holders(conn, program, a["role_id"], a["at"], org_unit_id, world)}
    # Người đang xin mà ủy quyền cho ai thì người đó cũng không duyệt thay được.
    found |= {u for a in level for u in stand_ins(conn, a["role_id"], place(conn, program, a["at"], org_unit_id), world, asking)}
    self_ok = program.doc["business"].get("approval_policy", {}).get("owner_self_approve", False)
    return sorted(u for u in found if u not in asking or self_ok and is_owner(conn, program, u, org_unit_id))


def asking(conn: sa.Connection, run_id: str) -> set[str]:
    """Những người đứng sau một hồ sơ: người lập, và ai đã nhập số liệu cho nó. Họ không được duyệt chính hồ sơ này."""
    return set(conn.execute(sa.text(
        "SELECT requester FROM runtime.workflow_run WHERE id = :r UNION SELECT done_by FROM runtime.task "
        "WHERE run_id = :r AND kind = 'human' AND status = 'done' AND fields <> '{}'"), {"r": run_id}).scalars())


def label(program: Program, role_id: str) -> str:
    """Tên vai trò. Bản phát hành mới có thể đã bỏ vai trò mà hồ sơ cũ còn nhắc tới."""
    role = program.roles.get(role_id)
    return role["label"] if role else f"{role_id} (đã bỏ khỏi bản phát hành mới nhất)"


def nobody(program: Program, levels: list[list[dict]]) -> str:
    need = ", rồi ".join(" hoặc ".join(label(program, a["role_id"]) for a in level) for level in levels)
    return f"Không có ai duyệt được: cần {need}, không tính người lập hồ sơ và người nhập số liệu"


def no_one(conn: sa.Connection, program: Program, role_id: str, at: str, org_unit_id: str) -> str:
    """Vì sao chưa giao việc được, nói rõ thiếu người ở đơn vị nào để quản trị biết chỗ mà sửa."""
    units, unit = org_units(conn, program, org_unit_id), place(conn, program, at, org_unit_id)
    name = lambda u: units.get(u, {}).get("name", u)  # noqa: E731
    if unit is None:
        return f"{name(org_unit_id)} không nằm trong công ty nào, nên không tìm được người giữ vai trò {label(program, role_id)}. Hãy gửi lại và chọn đơn vị thuộc một công ty"
    return f"Chưa có ai giữ vai trò {label(program, role_id)} ở {name(unit)} để giao việc"


def is_owner(conn: sa.Connection, program: Program, user_id: str, org_unit_id: str) -> bool:
    """Chủ doanh nghiệp, khai ở approval_policy.owner_role_id: người xử lý hồ sơ bị kẹt."""
    owner = program.doc["business"].get("approval_policy", {}).get("owner_role_id")
    above = set(ancestors(org_units(conn, program, org_unit_id), org_unit_id))
    return any(role == owner and unit in above for role, unit in _roles(conn, user_id))


def starters(program: Program, workflow_id: str) -> set[str]:
    """Các vai trò có luồng này trong phần việc, hoặc có nút chạy nó ở một màn hình mở được từ menu."""
    views = program.doc.get("views", {})

    def reaches(view_id: str, hidden: list[str], seen: set[str]) -> bool:
        if view_id in seen or view_id not in views:
            return False
        runs = [m["run"] for name, m in views[view_id].get("methods", {}).items() if name not in hidden]
        return any(run.get("workflow_id") == workflow_id or "open_view_id" in run and reaches(run["open_view_id"], [], seen | {view_id}) for run in runs)

    return {rid for rid, role in program.roles.items()
            if any(d.get("workflow_id") == workflow_id for d in role.get("duties", {}).values())
            or any(reaches(v, m.get("hide_methods", []), set()) for v, m in role.get("menu", {}).items())}


def may_start(conn: sa.Connection, program: Program, user_id: str, workflow_id: str, org_unit_id: str) -> bool:
    """Luồng chưa gắn vào phần việc hay màn hình nào thì chưa ai bắt đầu được."""
    above = set(ancestors(program.doc["org_units"], org_unit_id))
    return bool({role for role, unit in _roles(conn, user_id) if unit in above} & starters(program, workflow_id))


def may_write(conn: sa.Connection, program: Program, user_id: str, tool: str, module_instance_id: str) -> bool:
    return _may(conn, program, user_id, tool, module_instance_id, ("write",))


def may_read(conn: sa.Connection, program: Program, user_id: str, tool: str, module_instance_id: str) -> bool:
    return _may(conn, program, user_id, tool, module_instance_id, ("read", "write"))


def readers(conn: sa.Connection, program: Program, user_id: str, tool: str, module_instance_id: str) -> list[tuple[str, str]]:
    """Các cặp (vai trò, đơn vị) cho người này xem bằng tool đó."""
    return _allowing(conn, program, user_id, tool, module_instance_id, ("read", "write"))


def _may(conn: sa.Connection, program: Program, user_id: str, tool: str, module_instance_id: str, levels: tuple[str, ...]) -> bool:
    return bool(_allowing(conn, program, user_id, tool, module_instance_id, levels))


def _allowing(conn: sa.Connection, program: Program, user_id: str, tool: str, module_instance_id: str, levels: tuple[str, ...]) -> list[tuple[str, str]]:
    return allowing(program, _roles(conn, user_id), tool, module_instance_id, levels)


def allowing(program: Program, held: list[tuple[str, str]], tool: str, module_instance_id: str, levels: tuple[str, ...]) -> list[tuple[str, str]]:
    """Trong các vai trò đang giữ, những cái cho phép. Cấm một tool thì hơn quyền trên cả phân hệ, trong cùng một vai trò."""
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

    return [(role, unit) for role, unit in held if unit in units and in_reach(unit) and allows(role)]


# ---- ủy quyền duyệt

TODAY = "(now() AT TIME ZONE 'Asia/Ho_Chi_Minh')::date"
LENT = f"d.ended_at IS NULL AND {TODAY} BETWEEN d.first_day AND d.last_day"
#: Người ủy quyền phải còn giữ vai trò đó: mất vai trò là ủy quyền hết theo.
STILL = ("JOIN registry.user_role r ON r.user_id = d.from_user AND r.role_id = d.role_id AND r.org_unit_id = d.org_unit_id "
         "JOIN registry.app_user f ON f.id = d.from_user AND f.active JOIN registry.app_user u ON u.id = d.to_user AND u.active")


def stand_ins(conn: sa.Connection, role_id: str, org_unit_id: str | None, world: str, asking: set[str]) -> list[str]:
    return list(conn.execute(sa.text(f"SELECT DISTINCT d.to_user FROM registry.delegation d {STILL} WHERE {LENT} AND d.role_id = :r AND d.org_unit_id = :o "
                                     f"AND {WORLD} = :w AND d.from_user <> ALL(:x)"), {"r": role_id, "o": org_unit_id, "w": world, "x": list(asking)}).scalars())


def lent_to(conn: sa.Connection, user_id: str) -> list[sa.RowMapping]:
    return list(conn.execute(sa.text(f"SELECT d.role_id, d.org_unit_id, d.from_user FROM registry.delegation d {STILL} WHERE {LENT} AND d.to_user = :u"), {"u": user_id}).mappings())
