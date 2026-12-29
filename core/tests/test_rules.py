from datetime import date

import pytest

from core.compiler import compile_blueprint
from core.refs import MissingValue, resolve
from core.rules import NoRule, decide, hard_rules, pick_rule, triggered

TODAY = date(2026, 12, 29)


@pytest.fixture
def program(minh_phat, catalog):
    return compile_blueprint(minh_phat, catalog)


def hard(**calc_and_when):
    return {"kind": "hard", **calc_and_when}


def test_resolve_replaces_paths_at_any_depth():
    scope = {"order": {"id": "DH-1"}, "item": {"q": 2}, "start": {"rows": [1]}}
    assert resolve({"a": "$order.id", "b": ["$item.q", "x"], "c": "$start.rows", "d": 5}, scope) == {"a": "DH-1", "b": [2, "x"], "c": [1], "d": 5}


def test_resolve_names_the_missing_path():
    with pytest.raises(MissingValue) as e:
        resolve({"a": "$order.total"}, {"order": {"id": 1}})
    assert e.value.path == "$order.total" and "$order.total" in str(e.value)


def test_rule_uses_exact_numbers():
    rule = hard(calc={"sum": {"add": ["$input.a", "$input.b"]}}, when={"sum": {"gt": 0.3}})
    assert not triggered(rule, {"a": 0.1, "b": 0.2}, {}, {})


def test_calc_can_use_an_earlier_calc():
    rule = hard(calc={"net": {"subtract": ["$input.a", 10]}, "tax": {"multiply": ["net", 0.1]}}, when={"tax": {"eq": 9}})
    assert triggered(rule, {"a": 100}, {}, {})


def test_empty_figure_is_missing_not_zero():
    with pytest.raises(MissingValue):
        triggered(hard(when={"a": {"gt": 5}}), {"a": None}, {}, {})


def test_first_matching_row_wins(program):
    got = decide(program.rules["rule_discount_approval"], {"discount": 18, "order_value": 300_000_000}, {}, program.params)
    assert (got["action"], got["row"]) == ("approve", 0)
    assert got["levels"] == [[{"role_id": "role_company_director", "at": "company"}]]


def test_two_levels_and_auto(program):
    rule = program.rules["rule_discount_approval"]
    two = decide(rule, {"discount": 2, "order_value": 300_000_000}, {}, program.params)
    auto = decide(rule, {"discount": 5, "order_value": 200_000_000}, {}, program.params)
    assert len(two["levels"]) == 2 and (auto["action"], auto["levels"], auto["row"]) == ("auto", [], 3)


def test_row_values_come_back_by_name():
    rule = {"rows": [{"when": {}, "then": {"action": "auto", "values": {"rate": "$params.r", "cap": 7}}}]}
    got = decide(rule, {}, {}, {"r": 1.5})
    assert got == {"rate": 1.5, "cap": 7, "values": {"rate": 1.5, "cap": 7}, "action": "auto", "levels": [], "row": 0}


def with_rules(minh_phat, catalog, **rules):
    base = minh_phat["rules"]["rule_discount_approval"]
    for name, more in rules.items():
        minh_phat["rules"][name] = {"name": name, "kind": "dynamic", "apply": "on_start", "input": base["input"],
                                    "replaces": "rule_discount_approval", "rows": [{"when": {}, "then": {"action": "auto"}}], **more}
    return compile_blueprint(minh_phat, catalog)


def test_branch_rule_beats_the_general_one(minh_phat, catalog):
    p = with_rules(minh_phat, catalog, rule_sales={"org_unit_ids": ["ou_trade_sales"]})
    assert pick_rule(p, "rule_discount_approval", org_unit_id="ou_trade_sales", on=TODAY) == "rule_sales"
    assert pick_rule(p, "rule_discount_approval", org_unit_id="ou_trade_bd", on=TODAY) == "rule_discount_approval"


def test_nearest_unit_wins(minh_phat, catalog):
    p = with_rules(minh_phat, catalog, rule_company={"org_unit_ids": ["ou_trade"]}, rule_dept={"org_unit_ids": ["ou_trade_sales"]})
    assert pick_rule(p, "rule_discount_approval", org_unit_id="ou_trade_sales", on=TODAY) == "rule_dept"
    assert pick_rule(p, "rule_discount_approval", org_unit_id="ou_trade_bd", on=TODAY) == "rule_company"


def test_rule_of_a_module_instance_follows_the_units_it_serves(minh_phat, catalog):
    p = with_rules(minh_phat, catalog, rule_retail={"module_instance_ids": ["mi_ban2"]})  # mi_ban2 phục vụ Bình Dương
    assert pick_rule(p, "rule_discount_approval", org_unit_id="ou_trade_bd", on=TODAY) == "rule_retail"
    assert pick_rule(p, "rule_discount_approval", org_unit_id="ou_trade_sales", on=TODAY) == "rule_discount_approval"


def test_rule_outside_its_dates_is_ignored(minh_phat, catalog):
    p = with_rules(minh_phat, catalog, rule_tet={"org_unit_ids": ["ou_trade_sales"], "effective_from": "2027-01-10", "effective_to": "2027-01-20"})
    pick = lambda on: pick_rule(p, "rule_discount_approval", org_unit_id="ou_trade_sales", on=on)
    assert [pick(date(2027, 1, d)) for d in (9, 10, 20, 21)] == ["rule_discount_approval", "rule_tet", "rule_tet", "rule_discount_approval"]


def test_no_rule_in_force_is_said_out_loud(minh_phat, catalog):
    minh_phat["rules"]["rule_discount_approval"]["effective_to"] = "2026-01-01"
    with pytest.raises(NoRule, match="Thẩm quyền duyệt chiết khấu"):
        pick_rule(compile_blueprint(minh_phat, catalog), "rule_discount_approval", org_unit_id="ou_trade_sales", on=TODAY)


def test_hard_rules_of_a_tool(program, minh_phat, catalog):
    ask = lambda p, **k: hard_rules(p, **{"tool": "inventory.reserve", "module_instance_id": "mi_kho1", "org_unit_id": "ou_trade_sales", "on": TODAY, **k})
    assert ask(program) == ["rule_credit_limit"] and ask(program, tool="inventory.release") == []
    minh_phat["rules"]["rule_credit_limit"]["org_unit_ids"] = ["ou_trade"]
    p = compile_blueprint(minh_phat, catalog)
    assert ask(p) == ["rule_credit_limit"] and ask(p, org_unit_id="ou_mfg") == []
