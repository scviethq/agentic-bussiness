"""Diễn tập một luồng: hỏi tới đâu trả lời tới đó, ra đúng như kịch bản mẫu."""
import copy

import blueprint
import pytest

from core.checks.flows import available
from core.simulate import rehearse

DOC = blueprint.load_example("minh-phat")
FLOWS = {k: t for k, t in DOC["tests"].items() if "workflow_id" in t}
ORDER = DOC["workflows"]["wf_wholesale_order"]


def go(flow=ORDER, given=None, answers=None, facts=None, params=None):
    return rehearse(DOC, flow, {"message": "Đặt hàng"} if given is None else given, answers or {}, facts or {}, params or {})


@pytest.mark.parametrize("key", FLOWS)
def test_same_answers_same_end_as_the_sample(key):
    t = FLOWS[key]
    got = rehearse(DOC, DOC["workflows"][t["workflow_id"]], t["input"], t["answers"], {}, {})
    assert (got["asks"], got["error"], got["end"]) == (None, None, t["expect"]["end"])
    went = {p["step"] for p in got["path"]} | {p["to"] for p in got["path"]}
    assert set(t["expect"].get("visits", [])) <= went and not set(t["expect"].get("skips", [])) & went


def test_asks_one_step_at_a_time():
    answers, asked = {}, []
    t = FLOWS["test_order_approved"]
    while (got := go(answers=answers))["asks"]:
        asked.append(got["asks"])
        answers[got["asks"]] = t["answers"][got["asks"]]
    assert asked == ["read", "review", "quote", "approve", "order", "reserve", "deliver", "invoice"]  # quy tắc tự trả lời, không hỏi
    assert (got["end"], got["result"]) == ("done", "success")


def test_stops_and_says_why():
    got = go(answers={**FLOWS["test_order_no_stock"]["answers"]})
    assert got["end"] == "stuck" and got["result"] == "cancelled" and "dòng 1" in got["reason"]


def test_flow_still_being_drawn_does_not_hang_or_crash():
    loop = copy.deepcopy(ORDER)
    loop["steps"]["quote"]["next"] = "quote"
    answers = FLOWS["test_order_auto"]["answers"]
    assert "vòng" in go(loop, answers=answers)["error"]
    lost = copy.deepcopy(ORDER)
    lost["steps"]["quote"]["next"] = "nowhere"
    assert "nowhere" in go(lost, answers=answers)["error"]
    assert available(loop) == {} == available(lost)
    assert "sai kiểu" in go(answers={**answers, "review": {"outcome": "done", "data": {"customer_id": "A", "items": [{}], "discount": "ba"}}})["error"]


def test_asks_for_the_figures_a_rule_looks_up():
    doc = copy.deepcopy(DOC)
    doc["rules"]["rule_discount_approval"]["facts"] = {"debt": {"tool": "accounting.customer_debt", "module_instance_id": "mi_kt1", "field": "amount", "on_missing": "block"}}
    doc["rules"]["rule_discount_approval"]["rows"][0]["when"] = {"debt": {"gt": 5}}
    answers = FLOWS["test_order_auto"]["answers"]
    got = rehearse(doc, ORDER, {"message": "x"}, answers, {}, {})
    assert (got["asks"], got["missing"]) == ("decide", "debt")
    assert rehearse(doc, ORDER, {"message": "x"}, answers, {"rule_discount_approval": {"debt": 1}}, {})["asks"] is None


def test_available_follows_every_road():
    have = available(ORDER)
    assert have["read"] == set() and {"read", "review", "quote", "decide"} <= have["order"]
    assert "approve" not in have["order"]  # có đường tự duyệt không qua bước này
    assert "deliver" in have["invoice"]
