import blueprint
import pytest

from control import rehearsal

AT = "/api/businesses/duc-anh/design"


@pytest.fixture
def doc():
    return blueprint.load_example("minh-phat")


def ask(doc, rule_id, given, facts=None, params=None):
    return rehearsal.try_rule(doc, doc["rules"][rule_id], given, facts or {}, params or {})


def test_decision_table_answers_with_the_row_and_the_approvers(doc):
    got = ask(doc, "rule_discount_approval", {"discount": 8, "order_value": 50_000_000})
    assert (got["action"], got["levels"], got["row"]) == ("approve", [["role_dept_head"]], 2)
    assert ask(doc, "rule_discount_approval", {"discount": 8, "order_value": 50_000_000}, params={"self_approve_max": 9})["action"] == "auto"


def test_blocking_rule_answers_yes_or_no(doc):
    facts = {"debt": 90_000_000, "open_orders": 0, "credit_limit": 100_000_000}
    assert [ask(doc, "rule_credit_limit", {"order_value": v}, facts)["triggered"] for v in (10_000_000, 20_000_000)] == [False, True]


def test_says_which_number_is_missing(doc):
    assert ask(doc, "rule_discount_approval", {"discount": 3})["missing"] == "order_value"
    assert ask(doc, "rule_credit_limit", {"order_value": 1}, {"debt": 1, "open_orders": 1})["missing"] == "credit_limit"
    assert "sai kiểu" in ask(doc, "rule_discount_approval", {"discount": "ba", "order_value": 1})["error"]


def test_every_input_and_output_has_a_name():
    for name, t in {**rehearsal.tools(), **rehearsal.events()}.items():
        for key, f in {**t.get("inputs", {}), **t["outputs"]}.items():
            assert f["label"] != key, f"{name}.{key}"


def test_rule_trial_over_http(client, business, doc):
    client.post(f"{AT}/example", json={"revision": client.get(AT).json()["revision"]})
    rule = doc["rules"]["rule_discount_approval"]
    r = client.post(f"{AT}/rule-trial", json={"rule": rule, "input": {"discount": 18, "order_value": 1}})
    assert r.status_code == 200 and r.json()["levels"] == [["role_company_director"]]
    assert client.post(f"{AT}/rule-trial", json={"rule": {**rule, "rows": []}}).status_code == 422


def test_results_of_the_sample_scenarios(client, business):
    client.post(f"{AT}/example", json={"revision": client.get(AT).json()["revision"]})
    doc = client.get(f"{AT}/doc").json()["doc"]
    got = client.get(f"{AT}/tests").json()["results"]
    assert set(got) == set(doc["tests"]) and not any(got.values())

    test = doc["tests"]["test_discount_small"]
    client.patch(f"{AT}/items", json={"edits": [{"section": "tests", "key": "test_discount_small", "before": test, "value": {**test, "expect": {"action": "approve"}}}]})
    assert "thực tế tự duyệt" in client.get(f"{AT}/tests").json()["results"]["test_discount_small"][0]

    flow = doc["workflows"]["wf_quick_order"]
    loop = {**flow, "steps": {**flow["steps"], "tell": {**flow["steps"]["tell"], "next": "quote"}}}
    client.patch(f"{AT}/items", json={"edits": [{"section": "workflows", "key": "wf_quick_order", "before": flow, "value": loop}]})
    left = client.get(f"{AT}/tests").json()["results"]
    assert "test_quick_order_40" not in left and "test_discount_edge" in left


def test_flow_check_and_trial_over_http(client, business, doc):
    client.post(f"{AT}/example", json={"revision": client.get(AT).json()["revision"]})
    flow = doc["workflows"]["wf_quick_order"]
    got = client.post(f"{AT}/flow-check", json={"workflow_id": "wf_quick_order", "workflow": flow}).json()
    assert got["findings"] == [] and got["have"]["decide"] == ["quote"]

    steps = {**flow["steps"], "order": {**flow["steps"]["order"], "next": "quote"}}
    got = client.post(f"{AT}/flow-check", json={"workflow_id": "wf_quick_order", "workflow": {**flow, "steps": steps}}).json()
    assert got["have"] == {} and "K02" in {f["code"] for f in got["findings"]}
    assert client.post(f"{AT}/flow-check", json={"workflow_id": "wf_quick_order", "workflow": {**flow, "ends": {}}}).json()["findings"]

    test = doc["tests"]["test_quick_order_40"]
    got = client.post(f"{AT}/flow-trial", json={"workflow": flow, "input": test["input"]}).json()
    assert got["asks"] == "quote"
    got = client.post(f"{AT}/flow-trial", json={"workflow": flow, "input": test["input"], "answers": test["answers"]}).json()
    assert got["end"] == "stopped" and got["path"][-1]["to"] == "stopped"
    assert client.post(f"{AT}/flow-trial", json={"workflow": {}}).status_code == 422
    assert client.get(f"{AT}/doc").json()["doc"]["workflows"]["wf_quick_order"] == flow  # chỉ tính, không lưu
