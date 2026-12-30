"""Hỏi AI và trang AI của quản trị, đi qua HTTP. Cổng AI chạy ngay trong bài thử, chưa có khóa nên model giả trả lời."""
import time

import pytest
from fastapi.testclient import TestClient

from ai_gateway import claude
from ai_gateway.main import app as gateway_app

from .test_people import REP, add, app, boss, browser, empty, invite, released  # noqa: F401
from .test_work import quiet  # noqa: F401


@pytest.fixture(autouse=True)
def gateway(app, monkeypatch, tmp_path):  # noqa: F811
    monkeypatch.setenv("AI_SECRETS_DIR", str(tmp_path / "ai"))
    monkeypatch.setattr(claude, "try_key", lambda key: None)
    app.app.state.chat.ai.http = TestClient(gateway_app())


@pytest.fixture
def lan(boss, browser, released):  # noqa: F811
    return add(boss, browser, trial=True, roles=[REP])[0]


def talk(b, text, **more):
    got = b.post("/api/ai/ask", json={"text": text, **more}).json()
    for _ in range(100):
        seen = b.get(f"/api/ai/conversations/{got['conversation_id']}").json()
        if not seen["running"]:
            return got["conversation_id"], seen
        time.sleep(0.05)
    raise AssertionError("AI không trả lời")


def test_a_trial_account_asks_and_confirms_a_card(lan):
    customer = lan.get("/api/pick/customer_id").json()[0]
    talk_id, seen = talk(lan, "Lập đơn nhân viên nhập tay cho @X: 2 MAU-01 chiết khấu 5%", mentions=[{"text": "@X", "key": "customer_id", "id": customer["id"]}])
    [turn] = seen["turns"]
    [card] = turn["cards"]
    assert turn["fake"] and customer["name"] in turn["question"] and card["input"][0]["value"] == customer["name"]
    first = lan.post(f"/api/ai/cards/{card['id']}", json={"yes": True}).json()
    assert first["run_id"] and lan.post(f"/api/ai/cards/{card['id']}", json={"yes": True}).json() == first
    assert [r["id"] for r in lan.get("/api/work").json()["mine"]] == [first["run_id"]]
    assert lan.get(f"/api/ai/conversations/{talk_id}").json()["turns"][0]["cards"][0]["run_id"] == first["run_id"]
    [c] = lan.get("/api/ai").json()["conversations"]
    assert customer["name"] in c["title"] and lan.delete(f"/api/ai/conversations/{talk_id}").status_code == 204
    assert lan.get(f"/api/ai/conversations/{talk_id}").status_code == 409


def test_strangers_and_outsiders(lan, boss, browser):  # noqa: F811
    talk_id, _ = talk(lan, "xin chào")
    nam, _ = add(boss, browser, "nam@example.vn", trial=True, roles=[REP])
    assert nam.get(f"/api/ai/conversations/{talk_id}").status_code == 409 and nam.post("/api/ai/ask", json={"text": "x", "conversation_id": talk_id}).status_code == 409
    for method, path in (("GET", "settings"), ("PUT", "key"), ("DELETE", "key"), ("POST", "real")):
        assert lan.request(method, f"/api/ai/{path}", json={"key": "k", "on": True}).status_code == 403
    assert lan.post("/api/ai/ask", json={"text": "  "}).status_code == 409


def test_the_admin_turns_ai_on_for_real_data(boss, browser, released, app):  # noqa: F811
    lan, _ = add(boss, browser, roles=[REP])
    assert "chưa được bật" in lan.get("/api/ai").json()["off"] and lan.post("/api/ai/ask", json={"text": "x"}).status_code == 409
    assert boss.post("/api/ai/real", json={"on": True}).status_code == 409  # chưa có khóa
    saved = boss.put("/api/ai/key", json={"key": "sk-thu"})
    assert saved.json()["key"] and "sk-thu" not in saved.text
    assert boss.post("/api/ai/real", json={"on": True}).json()["real_on_at"] and lan.get("/api/ai").json()["off"] is None
    gone = boss.delete("/api/ai/key").json()
    assert not gone["key"] and gone["real_on_at"] is None and lan.get("/api/ai").json()["off"]


def test_the_page_still_opens_when_the_gateway_is_down(boss, app):  # noqa: F811
    import httpx

    def dead(request):
        raise httpx.ConnectError("tắt")

    app.app.state.chat.ai.http = httpx.Client(base_url="http://ai", transport=httpx.MockTransport(dead))
    got = boss.get("/api/ai/settings")
    assert got.status_code == 200 and "Chưa nối được" in got.json()["down"]
    assert boss.put("/api/ai/key", json={"key": "x"}).status_code == 503
