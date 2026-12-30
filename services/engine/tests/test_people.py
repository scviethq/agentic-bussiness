import pytest
import sqlalchemy as sa

from engine import people

SALES = "ou_trade_sales"


@pytest.fixture
def conn(engine, staff):
    with engine.connect() as c:
        yield c


def test_department_head_of_the_right_department(conn, program):
    assert people.holders(conn, program, "role_dept_head", "unit", SALES) == ["u_head"]
    assert people.holders(conn, program, "role_dept_head", "unit", "ou_trade_bd") == []


def test_company_director_is_found_from_a_department(conn, program):
    assert people.holders(conn, program, "role_company_director", "company", SALES) == ["u_director"]
    assert people.holders(conn, program, "role_company_director", "company", "ou_mfg_eng") == ["u_director_mfg"]
    assert people.holders(conn, program, "role_company_director", "company", "ou_group") == []  # trên nhóm không có pháp nhân


def test_group_and_branch(conn, program):
    assert people.holders(conn, program, "role_group_leader", "group", SALES) == ["u_owner"]
    assert people.place(conn, program, "branch", "ou_trade_bd") == "ou_trade_bd"
    assert people.place(conn, program, "branch", SALES) == "ou_trade"  # phòng không thuộc chi nhánh nào thì là pháp nhân


def test_inactive_user_holds_nothing(conn, program):
    conn.execute(sa.text("UPDATE registry.app_user SET active = false WHERE id = 'u_head'"))
    assert people.holders(conn, program, "role_dept_head", "unit", SALES) == []
    assert not people.holds(conn, program, "u_head", "role_dept_head", "unit", SALES)
    assert not people.may_write(conn, program, "u_head", "sales.create_order", "mi_ban1")


def test_owner_from_any_unit_below(conn, program):
    assert people.is_owner(conn, program, "u_owner", SALES) and not people.is_owner(conn, program, "u_director", SALES)


def test_write_follows_module_access(conn, program):
    assert people.may_write(conn, program, "u_sale", "sales.create_order", "mi_ban1")
    assert not people.may_write(conn, program, "u_sale", "sales.create_order", "mi_ban2")  # bản phân hệ khác
    assert not people.may_write(conn, program, "u_accountant", "sales.create_order", "mi_ban1")
    assert not people.may_write(conn, program, "u_admin", "crm.create_visit", "mi_crm1")  # chỉ được đọc
    assert not people.may_write(conn, program, "nobody", "sales.create_order", "mi_ban1")


def test_deny_on_a_tool_beats_write_on_the_module(conn, minh_phat, program):
    program.roles["role_sales_rep"]["system_access"]["sys_3"]["tools"] = {"sales.create_order": "deny"}
    assert not people.may_write(conn, program, "u_sale", "sales.create_order", "mi_ban1")
    assert people.may_write(conn, program, "u_sale", "sales.cancel_order", "mi_ban1")


def test_second_role_can_allow_what_the_first_denies(conn, program):
    program.roles["role_sales_rep"]["system_access"]["sys_3"]["tools"] = {"sales.create_order": "deny"}
    conn.execute(sa.text("INSERT INTO registry.user_role VALUES ('u_sale', 'role_sales_admin', 'ou_trade_sales')"))
    assert people.may_write(conn, program, "u_sale", "sales.create_order", "mi_ban1")


def test_write_stops_at_the_units_the_module_serves(conn, program):
    conn.execute(sa.text("UPDATE registry.user_role SET org_unit_id = 'ou_mfg_eng' WHERE user_id = 'u_sale'"))
    assert not people.may_write(conn, program, "u_sale", "sales.create_order", "mi_ban1")  # mi_ban1 phục vụ Phòng Kinh doanh
    conn.execute(sa.text("UPDATE registry.user_role SET org_unit_id = 'ou_trade' WHERE user_id = 'u_sale'"))
    assert people.may_write(conn, program, "u_sale", "sales.create_order", "mi_ban1")  # công ty mẹ của phòng đó


@pytest.fixture
def trial_head(conn):
    """Một người thử giữ đúng vai trò của Trưởng phòng thật."""
    conn.execute(sa.text("INSERT INTO registry.app_user (id, name, trial) VALUES ('a_thu', 'Người thử', true)"))
    conn.execute(sa.text("INSERT INTO registry.user_role VALUES ('a_thu', 'role_dept_head', :o)"), {"o": SALES})


def test_trial_people_never_approve_real_runs(conn, program, trial_head):
    level = [{"role_id": "role_dept_head", "at": "unit"}]
    assert people.holders(conn, program, "role_dept_head", "unit", SALES) == ["u_head"]
    assert people.eligible(conn, program, level, SALES, {"u_sale"}) == ["u_head"]


def test_real_people_never_get_trial_work(conn, program, trial_head):
    conn.execute(sa.text("INSERT INTO registry.app_user (id, name, trial) VALUES ('b_thu', 'Người lập thử', true)"))
    level = [{"role_id": "role_dept_head", "at": "unit"}]
    assert people.holders(conn, program, "role_dept_head", "unit", SALES, trial=True) == ["a_thu"]
    assert people.eligible(conn, program, level, SALES, {"b_thu"}) == ["a_thu"]
