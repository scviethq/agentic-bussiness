"""Bộ chuyển đổi dữ liệu cá nhân. Ví dụ và tiêu chí đạt: mục 14 của bản thiết kế bộ chuyển đổi."""
import json

import pytest
from login import Box

from engine.privacy import CODE, KEPT, UNKNOWN, BadCode, Dictionary, Veil, good_code, new_code

LAN, HOA = ("sys_1", "employee", "NV-1"), ("sys_1", "employee", "NV-2")


@pytest.fixture
def words(engine):
    return Dictionary(engine, Box(Box.new_key()), "real")


@pytest.fixture
def lan(words):
    code = words.people([LAN])[LAN]
    words.remember([(code, "name", "Trần Thị Lan"), (code, "phone", "0901 234 567"), (code, "bank_account", "0071 0012 34567")])
    return code


def test_codes_catch_a_wrong_letter():
    code = new_code("employee")
    assert CODE.fullmatch(code) and code.startswith("emp_") and good_code(code) and good_code(code + ".phone")
    assert not good_code(code[:-1] + ("2" if code[-1] != "2" else "3"))


def test_one_person_keeps_one_code(words, lan):
    both = words.people([LAN, HOA, LAN])
    assert both[LAN] == lan != both[HOA] and words.people([LAN])[LAN] == lan


@pytest.mark.parametrize("said", ["Chị Trần Thị Lan còn mấy ngày phép?", "chi tran thi lan con may ngay phep", "TRẦN  THỊ LAN, gọi đi"])
def test_known_names_are_found_however_they_are_typed(words, lan, said):
    got = words.scan(said)
    assert lan in got.text and "lan" not in got.text.lower().replace(lan, "") and got.codes == {lan} and not got.unsure


def test_numbers_known_and_unknown(words, lan):
    got = words.scan("gọi +84 901.234.567 hoặc 0912345678, tk 0071001234567, mail a.b@example.vn, đơn 90.000.000đ ngày 30/12/2026")
    assert f"{lan}.phone" in got.text and f"{lan}.bank_account" in got.text and "per_" in got.text and ".email" in got.text
    assert "0912345678" not in got.text and "example.vn" not in got.text
    assert "90.000.000đ ngày 30/12/2026" in got.text


def test_short_common_words_are_left_alone(words):
    an = words.people([HOA])[HOA]
    words.remember([(an, "name", "An")])
    assert words.scan("an toàn và ăn uống").codes == set() and words.scan("Hỏi An nhé").codes == {an}


def test_two_people_with_one_name_are_not_guessed(words, lan):
    hoa = words.people([HOA])[HOA]
    words.remember([(hoa, "name", "Trần Thị Lan")])
    got = words.scan("Trần Thị Lan nghỉ hôm nào?")
    assert got.unsure == [("Trần Thị Lan", sorted([lan, hoa]))] and got.text.startswith("per_") and lan not in got.text


def test_reveal_only_what_was_shown_here(words, lan):
    words.shown_in("chat:1", [lan])
    broken = lan[:-1] + ("2" if lan[-1] != "2" else "3")
    said = f"{lan} gọi {lan}.phone; {broken}; {new_code('employee')}"
    assert words.reveal(said, "chat:1", "u") == f"Trần Thị Lan gọi 0901 234 567; {UNKNOWN}; {UNKNOWN}"
    assert words.reveal(lan, "chat:2", "u") == UNKNOWN


def test_links_never_carry_a_real_name(words, lan):
    words.shown_in("chat:1", [lan])
    said = f"![x](https://a.vn/{lan}) https://b.vn/?q={lan} [{lan}](http://c.vn)"
    assert words.reveal(said, "chat:1", "u") == said


def test_new_name_shows_and_old_name_is_still_recognised(words, lan):
    words.shown_in("chat:1", [lan])
    words.remember([(lan, "name", "Trần Thị Lan Anh")])
    assert words.reveal(lan, "chat:1", "u") == "Trần Thị Lan Anh"
    assert words.scan("Trần Thị Lan").codes == words.scan("Trần Thị Lan Anh").codes == {lan}
    words.remember([(lan, "name", "Trần Thị Lan")])  # đổi về như cũ
    assert words.reveal(lan, "chat:1", "u") == "Trần Thị Lan"


def test_forgotten_person_and_other_world(words, engine, lan):
    words.shown_in("chat:1", [lan])
    trial = Dictionary(engine, words.box, "sample")
    assert trial.scan("Trần Thị Lan").codes == set() and trial.reveal(lan, "chat:1", "u") == UNKNOWN
    words.forget(lan)
    assert words.reveal(lan, "chat:1", "u") == UNKNOWN and words.scan("Trần Thị Lan").codes == set()


def test_nothing_readable_in_the_database(words, world, lan):
    assert "Lan" not in str(world.sql("SELECT * FROM privacy.entry")) and "0901" not in str(world.sql("SELECT * FROM privacy.entry"))


# ---- bọc một lần gọi tool


def test_rows_and_results(words, program):
    veil = Veil(words, "chat:1")
    rows = veil.rows(program, "mi_crm1", "customer", [{"customer_id": "12", "name": "Đại lý Hai", "phone": "0901234567", "debt": 5}, {"customer_id": None, "name": "Khách lẻ"}])
    assert rows[0]["name"] == "Đại lý Hai" and rows[0]["name"].casefold() == "đại lý hai"  # tool vẫn tìm được theo tên thật
    data = [{"customer_id": r["customer_id"], "customer_name": r["name"]} for r in rows]
    out, kept = veil.result(program, lambda _: "mi_crm1", "crm.find_customer", data)
    code = out[0]["customer_name"]
    assert code.startswith("cus_") and out[0]["customer_id"] == "12" and out[1]["customer_name"].startswith("per_") and kept == []
    assert words.reveal(code, "chat:1", "u") == "Đại lý Hai"
    # Tool lỡ ghép tên vào một chuỗi khác thì chữ đó không còn bọc: giữ lại, không gửi.
    out, kept = veil.result(program, lambda _: "mi_crm1", "crm.find_customer", [{"customer_id": "12", "customer_name": f"{rows[0]['name']} (nợ)"}])
    assert out[0]["customer_name"] == KEPT and kept == ["customer_name"]
    assert veil.result(program, lambda _: None, "crm.find_customer", [{"customer_id": "12"}])[1] == ["customer_id"]


def test_rows_inside_a_result_are_checked_too(words, program):
    """Tool trả số chung kèm danh sách dòng: trường không biết có phải dữ liệu cá nhân không thì giữ lại ở từng dòng."""
    data = {"has_moves": True, "notes": ["Dời 1 lệnh"], "rows": [{"job_code": "L1", "late_days": 2}], "moves": [{"job_code": "L1", "la": "?"}]}
    out, kept = Veil(words, "chat:1").result(program, lambda _: None, "manufacturing.propose_schedule", data)
    assert kept == ["job_code", "la"] and out["rows"][0]["late_days"] == 2 and out["rows"][0]["job_code"] == out["moves"][0]["job_code"] != "L1"
    assert out["notes"] == ["Dời 1 lệnh"] and out["has_moves"] is True


def test_hidden_scanned_and_undeclared(words, program, minh_phat, patched, lan):
    from core.catalog import load_catalog
    from core.compiler import compile_blueprint

    doc = patched(minh_phat, [(("data_objects", "obj_partner", "fields", "email"), {"ai": "hide"}), (("data_objects", "obj_partner", "fields", "street"), None),
                              (("data_objects", "obj_partner", "fields", "contact_address"), {"ai": "scan"}), (("data_objects", "obj_partner", "fields", "phone"), None)])
    p = compile_blueprint(doc, load_catalog(), accepted=True)
    [row] = Veil(words, "chat:1").rows(p, "mi_crm1", "customer", [{"customer_id": "12", "email": "a@example.vn", "address": "Nhà Trần Thị Lan", "phone": "0901234567"}])
    assert row["email"].shown is None and row["address"].shown == f"Nhà {lan}" and type(row["phone"]) is str


def test_arguments_come_back_as_real_values(words, program):
    veil = Veil(words, "chat:1")
    [row] = veil.rows(program, "mi_crm1", "customer", [{"customer_id": "12", "name": "Đại lý Hai"}])
    code, system_of = row["name"].shown, lambda name: "sys_3" if name == "customer_id" else None
    assert veil.args({"q": f"{code}", "customer_id": code, "n": 3}, system_of) == {"q": "Đại lý Hai", "customer_id": "12", "n": 3}
    for bad in (code[:-1] + "2" if code[-1] != "2" else code[:-1] + "3", "cus_aaaa1111"):
        with pytest.raises(BadCode):
            veil.args({"q": bad}, system_of)
    with pytest.raises(BadCode):
        Veil(words, "chat:2").args({"q": code}, system_of)


@pytest.fixture
def ask_as_ai(world, words):
    from engine.gateway import Call, Caller, Gateway, Scope

    def go(tool, module, args, place="chat:1", user="u_sale"):
        gw = Gateway(world.engine, world.sources)
        return gw.for_ai(Call(tool, module, args, "", Caller(user, "ou_trade_sales")), Scope(None), Veil(words, place))

    return go


def test_ai_never_sees_a_declared_value(ask_as_ai, world):
    real = {r["name"] for r in world.rows("customer")}
    [found], seen, refused = ask_as_ai("crm.find_customer", "mi_crm1", {"q": "hai"})
    code = found["customer_name"]
    assert code.startswith("cus_") and found["customer_id"] == "KH-2" and seen == [("sys_3", "customer")] and refused == []
    again, _, _ = ask_as_ai("crm.find_customer", "mi_crm1", {"q": code})
    assert again == [found]
    orders, _, _ = ask_as_ai("sales.list_orders", "mi_ban1", {})
    assert not any(name in str(orders) for name in real)
    world.source("receivable").seed("receivable", [{"customer_id": "KH-2", "amount": 5, "due_date": "2026-01-01"}])
    debts, _, _ = ask_as_ai("accounting.list_receivables", "mi_kt1", {}, user="u_accountant")
    assert debts and not any(name in str(debts) for name in real)


def test_declaring_a_field_takes_effect_from_the_next_call(ask_as_ai, world, minh_phat, patched):
    world.publish(patched(minh_phat, [(("data_objects", "obj_partner", "fields", "name"), None)]))
    assert ask_as_ai("crm.find_customer", "mi_crm1", {"q": "hai"})[0][0]["customer_name"] == "Đại lý Hai"
    world.publish(minh_phat)
    assert ask_as_ai("crm.find_customer", "mi_crm1", {"q": "hai"})[0][0]["customer_name"].startswith("cus_")


def test_the_practice_design_lets_the_ai_name_the_goods_it_counts():
    from core.catalog import load_catalog
    from core.compiler import compile_blueprint
    from engine.demo import EXAMPLE
    from engine.gateway import Gateway

    program = compile_blueprint(json.loads(EXAMPLE.read_text("utf-8")), load_catalog(), accepted=True)
    holder = lambda entity: Gateway._held_at(program, "mi_kho1", entity)
    out = program.catalog.tools["inventory.check_stock"]["output"]
    assert [k for k, o in out.items() if not Veil._may_pass(program, holder, o)] == ["incoming_date"]
