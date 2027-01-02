import copy
import json
import time

import blueprint
import pytest
import sqlalchemy as sa
from ai_gateway import claude, gemini, openai
from ai_gateway import main as gateway
from fastapi.testclient import TestClient

from control import assist, templates
from control.models import Assist, AuditEntry, BusinessMember

AT = "/api/businesses/duc-anh"


@pytest.fixture
def doc():
    return blueprint.load_example("minh-phat")


def says(text):
    return {"stop": "end_turn", "content": [{"type": "text", "text": text}], "cost_vnd": 10, "model": "m"}


def uses(name, **args):
    return {"stop": "tool_use", "content": [{"type": "tool_use", "id": "t1", "name": name, "input": args}], "cost_vnd": 10, "model": "m"}


class Script:
    """Model đóng thế: trả lời theo kịch bản, và nhớ đã được gửi gì."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []

    def __call__(self, system, tools, messages):
        self.sent.append(copy.deepcopy(messages))
        got = self.replies.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    @property
    def result(self):
        """Kết quả công cụ model nhận gần nhất."""
        return self.sent[-1][-1]["content"][0]


def run(doc, *replies, history=(), steps=16, cost=20_000):
    script = Script(*replies)
    return assist.answer(script, doc, list(history), "sửa giúp", steps, cost, lambda *_: None), script


def number(doc, key, default):
    return {"section": "params", "key": key, "value": {**doc["params"][key], "default": default}}


# ---- vòng hỏi


def test_proposal_lists_every_change_and_leaves_the_draft_alone(doc):
    before = copy.deepcopy(doc)
    got, _ = run(doc, uses("gui_de_xuat", edits=[number(doc, "self_approve_max", 4)], reason="Siết lại", document="Quy chế", clause="4.2"), says("Xong"))
    assert (got.said, got.failed, doc) == ("Xong", False, before)
    p = got.proposal
    assert p["changes"] == [{"section": "params", "name": "Mức chiết khấu tự duyệt", "kind": "changed", "details": ({"where": "Mặc định", "before": "5", "after": "4"},), "more": 0}]
    assert (p["clause"], p["findings"], p["edits"][0]["before"]) == ("4.2", [], doc["params"]["self_approve_max"])
    assert [t["name"] for t in p["tests"]] == ["Chiết khấu đúng 5%: vẫn tự duyệt"]  # hạ mức thì kịch bản này phải sửa theo


def test_part_locked_by_the_template_cannot_be_proposed(doc):
    held = templates.Template("x", 1, "Mẫu", "", "", (), (), frozenset({("params", "self_approve_max")}), copy.deepcopy(doc))
    script = Script(uses("gui_de_xuat", edits=[number(doc, "self_approve_max", 4)], reason="x"), says("Phần này bị khóa"))
    got = assist.answer(script, doc, [], "sửa giúp", 5, 1e9, lambda *_: None, held)
    assert got.proposal is None and script.result["is_error"] and "khóa Mức chiết khấu tự duyệt" in script.result["content"]


def test_wrong_shape_goes_back_to_the_model_not_to_the_ba(doc):
    bad = {"section": "params", "key": "self_approve_max", "value": {"label": "x"}}
    got, script = run(doc, uses("gui_de_xuat", edits=[bad], reason="x"), says("Tôi chưa làm được"))
    assert got.proposal is None and script.result["is_error"] and "params.self_approve_max" in script.result["content"]


def test_new_faults_and_failing_scenarios_are_shown(doc):
    got, script = run(doc, uses("gui_de_xuat", edits=[number(doc, "self_approve_max", 20)], reason="x"), says("Xong"))
    assert any(f["blocking"] for f in got.proposal["findings"])
    assert json.loads(script.result["content"])["loi_moi"] == got.proposal["findings"]
    rule = copy.deepcopy(doc["rules"]["rule_discount_approval"])
    rule["rows"][2]["then"] = {"action": "auto"}
    got, _ = run(doc, uses("gui_de_xuat", edits=[{"section": "rules", "key": "rule_discount_approval", "value": rule}], reason="x"), says("Xong"))
    assert got.proposal["tests"]


def test_a_new_item_is_shown_with_its_content(doc):
    """BA không viết ra nó, nên không được chỉ hiện mỗi cái tên."""
    rule = {**copy.deepcopy(doc["rules"]["rule_discount_approval"]), "name": "Quy tắc mới"}
    got, _ = run(doc, uses("gui_de_xuat", edits=[{"section": "rules", "key": "rule_moi", "value": rule}], reason="x"), says("Xong"))
    (change,) = got.proposal["changes"]
    text = json.dumps(change, ensure_ascii=False)
    assert change["kind"] == "added" and change["more"] == 0 and "Giám đốc" in text and "mục" not in {d["after"] for d in change["details"]}


@pytest.mark.parametrize("name, args, word", [
    ("phat_hanh", {}, "Không có công cụ"),
    ("doc_ban_nhap", {"section": "rules", "key": "rule_x"}, "Không có rules/rule_x"),
    ("doc_ban_nhap", {"section": "layout"}, "Đầu vào chưa đúng"),
    ("chay_thu", {}, "đúng một"),
    ("chay_thu", {"workflow_id": "wf_quick_order", "answers": {"x": 3}, "facts": {"y": 1}}, ""),
    ("gui_de_xuat", {"edits": [], "reason": "x"}, "edits"),
    ("kiem_tra", {"edits": [{"section": "rules", "value": {}}]}, "thiếu định danh"),
    ("kiem_tra", {"edits": [{"section": "business", "value": None}]}, ""),
])
def test_wrong_tool_calls_come_back_as_errors(doc, name, args, word):
    got, script = run(doc, uses(name, **args), says("Thôi"))
    assert got.said == "Thôi" and (not word or script.result["is_error"]) and word in script.result["content"]
    assert "đang hỏng" not in script.result["content"]


def test_no_tool_can_save_or_publish(doc):
    assert set(assist.Desk(doc).tools) == {"doc_ban_nhap", "xem_khuon", "tra_danh_muc", "kiem_tra", "chay_thu", "gui_de_xuat"}


def test_every_part_can_be_read_and_described(doc):
    desk = assist.Desk(doc)
    for part in assist.Part.__args__:
        desk.use("doc_ban_nhap", {"section": part})
        text = desk.use("xem_khuon", {"section": part})
        assert all(name in json.loads(text)["$defs"] for name in __import__("re").findall(r"#/\$defs/(\w+)", text))
    for what in assist.Look.model_fields["what"].annotation.__args__:
        assert desk.use("tra_danh_muc", {"what": what}) and desk.use("tra_danh_muc", {"what": what, "module_type": "sales"})
    assert json.loads(desk.use("chay_thu", {"rule_id": "rule_discount_approval", "input": {"discount": 18, "order_value": 1}}))["levels"] == [["role_company_director"]]


def test_personal_data_in_the_draft_never_reaches_the_model(doc):
    doc["agents"][next(iter(doc["agents"]))]["instructions"] = "Gọi chị Hoa 0912 345 678, hoa@example.vn"
    got, script = run(doc, uses("doc_ban_nhap", section="agents"), says("Xong"))
    sent = json.dumps(script.sent, ensure_ascii=False)
    assert "345 678" not in sent and "hoa@" not in sent and assist.HIDDEN in sent
    key, agent = next(iter(doc["agents"].items()))
    masked = {**agent, "instructions": f"Gọi {assist.HIDDEN}"}
    got, script = run(doc, uses("gui_de_xuat", edits=[{"section": "agents", "key": key, "value": masked}], reason="x"), says("Xong"))
    assert got.proposal is None and "sửa tay" in script.result["content"]


def test_stops_at_the_step_and_cost_limits(doc):
    look = uses("doc_ban_nhap")
    got, script = run(doc, *[look] * 5, steps=3)
    assert got.failed and "nhiều bước" in got.said and len(script.sent) == 3
    got, script = run(doc, *[look] * 5, cost=20)
    assert got.failed and "chi phí" in got.said and len(script.sent) == 2
    propose = uses("gui_de_xuat", edits=[number(doc, "self_approve_max", 4)], reason="x")
    got, _ = run(doc, propose, look, steps=2)
    assert not got.failed and got.proposal  # đã có đề xuất thì vẫn đưa cho BA


@pytest.mark.parametrize("reply, word", [
    ({**says(""), "stop": "refusal", "content": []}, "từ chối"), ({**says("dở"), "stop": "max_tokens"}, "quá dài"), (assist.Down("Chưa nối được"), "Chưa nối được")])
def test_model_that_cannot_finish_is_explained(doc, reply, word):
    got, _ = run(doc, reply)
    assert got.failed and word in got.said


def test_replies_go_back_unchanged(doc):
    """Khối suy nghĩ của model phải gửi lại nguyên vẹn, không thì lượt sau bị từ chối."""
    reply = uses("doc_ban_nhap")
    reply["content"].insert(0, {"type": "thinking", "thinking": "", "signature": "abc"})
    _, script = run(doc, reply, says("Xong"), history=[("hỏi", "đáp")])
    assert script.sent[1][:3] == script.sent[0] and script.sent[1][3]["content"] == reply["content"]


# ---- trên trang


@pytest.fixture
def ai(raw_client, tmp_path, monkeypatch):
    monkeypatch.setenv("AI_SECRETS_DIR", str(tmp_path / "ai"))
    g = raw_client.app.state.ai
    g.on, g.http = True, TestClient(gateway.app())
    return g


@pytest.fixture
def desk(client, business, ai):
    assert client.post(f"{AT}/design/example", json={"revision": 1}).status_code == 200
    return client


def ask(browser, question):
    r = browser.post(f"{AT}/assist", json={"question": question})
    assert r.status_code == 202, r.text
    for _ in range(200):
        turn = browser.get(f"{AT}/assist").json()[-1]
        if turn["status"] != "running":
            return turn
        time.sleep(0.05)
    raise AssertionError("trợ lý không trả lời")


def param(browser):
    return browser.get(f"{AT}/design/doc").json()["doc"]["params"]["self_approve_max"]["default"]


def test_change_an_authority_with_one_sentence(desk, session):
    turn = ask(desk, "Cho nhân viên tự duyệt chiết khấu từ 5% xuống 4% thôi")
    assert turn["fake"] and turn["steps"] == ["Đọc bản nháp", "Viết đề xuất"] and param(desk) == 5
    assert turn["proposal"]["changes"][0]["details"] == [{"where": "Mặc định", "before": "5", "after": "4"}]
    assert not turn["proposal"]["stale"]
    r = desk.post(f"{AT}/assist/{turn['id']}/accept")
    assert r.status_code == 200 and r.json()["doc"]["params"]["self_approve_max"]["default"] == param(desk) == 4
    assert desk.get(f"{AT}/assist").json()[-1]["decided"] == "accepted"
    assert desk.post(f"{AT}/assist/{turn['id']}/accept").status_code == 409
    saved = session.scalars(sa.select(AuditEntry).where(AuditEntry.action == "design.edited")).one()
    assert saved.data["assist"] == turn["id"] and saved.data["items"] == ["params/self_approve_max"]
    assert desk.get(AT).json()["release_version"] == 0  # chưa phát hành gì


def test_old_proposal_cannot_be_accepted(desk):
    turn = ask(desk, "Đổi mức chiết khấu tự duyệt thành 4%")
    doc = desk.get(f"{AT}/design/doc").json()["doc"]
    unit, now = next(iter(doc["org_units"].items()))
    assert desk.patch(f"{AT}/design/items", json={"edits": [{"section": "org_units", "key": unit, "before": now, "value": {**now, "name": "Tên khác"}}]}).status_code == 200
    r = desk.post(f"{AT}/assist/{turn['id']}/accept")
    assert r.status_code == 409 and "hỏi lại" in r.json()["detail"] and param(desk) == 5
    again = desk.get(f"{AT}/assist").json()[-1]
    assert again["decided"] is None and again["proposal"]["stale"]


def test_drop_changes_nothing(desk):
    turn = ask(desk, "Đổi mức chiết khấu tự duyệt thành 4%")
    assert desk.post(f"{AT}/assist/{turn['id']}/drop").status_code == 204
    assert param(desk) == 5 and desk.post(f"{AT}/assist/{turn['id']}/accept").status_code == 409


def test_personal_data_in_the_question_is_refused(desk):
    r = desk.post(f"{AT}/assist", json={"question": "Gọi 0912345678 hỏi mức chiết khấu"})
    assert r.status_code == 422 and "số điện thoại" in r.json()["detail"] and desk.get(f"{AT}/assist").json() == []


def test_month_budget_stops_new_questions(desk, session):
    ask(desk, "xin chào")
    session.execute(sa.update(Assist).values(cost_vnd=1_000_000))
    session.commit()
    r = desk.post(f"{AT}/assist", json={"question": "Đổi mức chiết khấu tự duyệt thành 4%"})
    assert r.status_code == 409 and "ngân sách" in r.json()["detail"]
    assert desk.get("/api/assistant").json().items() >= {"key": False, "down": None, "spent_vnd": 1_000_000, "month_vnd": 1_000_000}.items()


def test_one_question_at_a_time_and_interrupted_ones_are_closed(desk, session, session_factory):
    ask(desk, "xin chào")
    session.execute(sa.update(Assist).values(status="running"))
    session.commit()
    assert desk.post(f"{AT}/assist", json={"question": "nữa"}).status_code == 409
    from control.assist_api import give_up
    give_up(session_factory)
    turn = desk.get(f"{AT}/assist").json()[-1]
    assert turn["status"] == "failed" and "khởi động lại" in turn["said"]


def test_questions_are_private_and_viewers_cannot_ask(desk, login_as, session):
    turn = ask(desk, "Đổi mức chiết khấu tự duyệt thành 4%")
    lan = login_as("lan@example.vn")
    desk.patch(f"{AT}/members", json={"add": ["lan@example.vn"]})
    assert lan.get(f"{AT}/assist").json() == [] and lan.post(f"{AT}/assist/{turn['id']}/accept").status_code == 404
    session.execute(sa.update(BusinessMember).values(can_edit=False))
    session.commit()
    assert lan.post(f"{AT}/assist", json={"question": "x"}).status_code == 403


def test_model_down_is_told_and_can_be_asked_again(desk, ai):
    works, ai.http = ai.http, __import__("httpx").Client(base_url="http://127.0.0.1:1")
    turn = ask(desk, "Đổi mức chiết khấu tự duyệt thành 4%")
    assert turn["status"] == "failed" and "Chưa nối được" in turn["said"]
    ai.http = works
    assert ask(desk, "Đổi mức chiết khấu tự duyệt thành 4%")["proposal"]


def test_key_goes_to_the_gateway_and_nowhere_else(desk, monkeypatch, session):
    monkeypatch.setattr(claude, "try_key", lambda key: None)
    r = desk.put("/api/assistant/key", json={"key": "khoa-thu-123"})
    assert r.status_code == 200 and r.json()["key"] and "khoa-thu" not in r.text
    assert "khoa-thu" not in json.dumps([e.data for e in session.scalars(sa.select(AuditEntry))])
    assert desk.delete("/api/assistant/key").json()["key"] is False


def test_admin_picks_who_answers(desk, monkeypatch, session):
    for provider in (claude, openai, gemini):
        monkeypatch.setattr(provider, "try_key", lambda key: None)
    assert [p["label"] for p in desk.get("/api/assistant").json()["providers"]] == ["Anthropic", "OpenAI", "Google Gemini"]
    for provider in ("openai", "gemini"):
        got = desk.put("/api/assistant/key", json={"key": "khoa-thu-123", "provider": provider}).json()
        assert got["provider"] == provider and got["key"]
    assert desk.put("/api/assistant/provider", json={"provider": "openai"}).json()["provider"] == "openai"
    r = desk.put("/api/assistant/provider", json={"provider": "anthropic"})
    assert r.status_code == 409 and r.json()["detail"] == "Chưa có khóa Anthropic"
    got = desk.delete("/api/assistant/key", params={"provider": "openai"}).json()
    assert got["provider"] == "openai" and not got["key"] and [p["key"] for p in got["providers"]] == [False, False, True]
    assert [e.data for e in session.scalars(sa.select(AuditEntry).where(AuditEntry.action.like("assistant.%")).order_by(AuditEntry.id))] == [{"provider": p} for p in ("openai", "gemini", "openai", "openai")]


def test_studio_without_the_ai_part_says_so(client, business):
    assert "chưa cài" in client.get("/api/assistant").json()["down"]
    assert client.post(f"{AT}/assist", json={"question": "x"}).status_code == 409
