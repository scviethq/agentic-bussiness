from __future__ import annotations

import json
import stat
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from ai_gateway import claude, scan
from ai_gateway.main import app

REPLY = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": "tool_use", "stop_sequence": None,
         "content": [{"type": "thinking", "thinking": "", "signature": "ky-0901234567"},
                     {"type": "tool_use", "id": "toolu_1", "name": "kho__ton", "input": {"q": "A"}}],
         "usage": {"input_tokens": 1000, "output_tokens": 100, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 10000}}
TOOLS = [{"name": "kho__ton", "description": "Tồn kho theo mặt hàng", "input_schema": {"type": "object", "properties": {"q": {"type": "string"}}, "required": []}},
         {"name": "kd__cong_no", "description": "Công nợ quá hạn của khách", "input_schema": {"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]}}]


class Provider:
    """Nhà cung cấp AI giả, để chạy đúng thư viện thật mà không ra ngoài."""

    def __init__(self):
        self.seen, self.status, self.reply = [], 200, REPLY
        outer = self

        class H(BaseHTTPRequestHandler):
            def _go(self):
                n = int(self.headers.get("content-length", 0))
                outer.seen.append((self.path, dict(self.headers), json.loads(self.rfile.read(n) or "null")))
                body = outer.reply if self.command == "POST" else {"id": "m", "type": "model", "display_name": "M", "created_at": "2026-01-01T00:00:00Z"}
                if outer.status != 200:
                    body = {"type": "error", "error": {"type": "x", "message": "noi-dung-bi-mat"}}
                raw = json.dumps(body).encode()
                self.send_response(outer.status)
                self.send_header("content-type", "application/json")
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_POST = _go

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()


@pytest.fixture
def provider(monkeypatch):
    p = Provider()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{p.server.server_port}")
    yield p
    p.server.shutdown()
    p.server.server_close()


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_SECRETS_DIR", str(tmp_path / "ai"))
    monkeypatch.delenv("USD_VND", raising=False)
    return TestClient(app())


def _ask(api, text="tồn kho", **more):
    return api.post("/ask", json={"system": "s", "tools": TOOLS, "messages": [{"role": "user", "content": text}], **more})


def test_without_a_key_only_a_trial_caller_gets_the_fake_model(api):
    assert api.get("/status").json().items() >= {"key": False, "models": {}, "provider": "anthropic"}.items()
    assert _ask(api).status_code == 409
    got = _ask(api, "Xem tồn kho giúp tôi", fake_ok=True).json()
    assert (got["model"], got["stop"], got["abroad"], got["cost_vnd"]) == ("gia", "tool_use", False, 0)
    assert got["content"][0]["name"] == "kho__ton"


def test_the_fake_model_uses_the_code_in_the_question_and_reads_the_result_back(api):
    got = _ask(api, "công nợ của cus_abc123", fake_ok=True).json()
    assert got["content"][0]["input"] == {"customer_id": "cus_abc123"}
    messages = [{"role": "user", "content": "công nợ của cus_abc123"}, {"role": "assistant", "content": got["content"]},
                {"role": "user", "content": [{"type": "tool_result", "tool_use_id": got["content"][0]["id"], "content": json.dumps({"rows": [{"so_tien": 5}]})}]}]
    said = api.post("/ask", json={"system": "s", "tools": TOOLS, "messages": messages, "fake_ok": True}).json()
    assert said["stop"] == "end_turn" and "so_tien: 5" in said["content"][0]["text"]
    assert _ask(api, "công nợ", fake_ok=True).json()["stop"] == "end_turn"  # thiếu tham số bắt buộc thì không gọi


def test_a_key_is_tried_before_it_is_kept_and_never_shown(api, provider, tmp_path):
    provider.status = 401
    r = api.put("/key", json={"key": "sk-hong"})
    assert r.status_code == 409 and "sk-hong" not in r.text and not api.get("/status").json()["key"]
    provider.status = 200
    assert api.put("/key", json={"key": " sk-tot \n"}).status_code == 204
    path = tmp_path / "ai" / "claude.key"
    assert path.read_text() == "sk-tot" and stat.S_IMODE(path.stat().st_mode) == 0o600
    assert "sk-tot" not in api.get("/status").text and api.get("/status").json()["key"]
    assert api.delete("/key").status_code == 204 and not api.get("/status").json()["key"]


@pytest.mark.parametrize("bad", ["", "  ", "a b", "khóa"])
def test_a_key_of_the_wrong_shape_is_refused_without_repeating_it(api, bad):
    r = api.put("/key", json={"key": bad})
    assert r.status_code == 422 and (not bad.strip() or bad not in r.text)


def test_a_real_question_keeps_raw_blocks_and_counts_the_money(api, provider):
    api.put("/key", json={"key": "sk-tot"})
    got = _ask(api, "gọi 0901234567 giúp", profile="strong", fake_ok=True).json()
    assert got["content"] == REPLY["content"] and got["abroad"] and got["found"] == {"phone": 1}
    assert got["cost_vnd"] == pytest.approx((1000 * 4 + 100 * 20 + 10000 * 0.2) / 1e6 * 27000)
    path, headers, body = provider.seen[-1]
    assert path.startswith("/v1/messages") and "server-side-fallback-2026-07-01" in headers["anthropic-beta"]
    assert (body["model"], body["output_config"], body["fallbacks"]) == ("claude-opus-5-6", {"effort": "high"}, "default")
    assert not {"tool_choice", "temperature", "thinking"} & body.keys()


def test_provider_trouble_is_told_in_words_without_the_providers_text(api, provider):
    api.put("/key", json={"key": "sk-tot"})
    provider.status = 400
    r = _ask(api)
    assert r.status_code == 502 and "mã 400" in r.json()["detail"] and "bi-mat" not in r.text


def test_the_model_can_be_changed_by_environment(monkeypatch):
    monkeypatch.setenv("AI_MODEL_FAST", "claude-haiku-5-5:low")
    assert claude.profile("fast") == ("claude-haiku-5-5", "low") and claude.profile("default")[0] == "claude-opus-5-6"


def test_the_last_look_counts_what_seems_personal_and_leaves_amounts_alone():
    assert scan.look(["0901 234 567, a@b.vn", {"t": "001099012345"}, {"signature": "0901234567"}]) == {"phone": 1, "email": 1, "id_number": 1}
    assert scan.look(["tổng 1250000000 đồng, đơn S00123, ngày 2026-12-30"]) == {}


def test_the_fake_model_does_not_take_the_date_for_a_quantity():
    from ai_gateway import fake

    tool = {"name": "start__don", "description": "Lập đơn", "input_schema": {"properties": {"items": {}}, "required": ["items"]}}
    said = "Hôm nay là thứ Tư, 2026-12-30.\nLập đơn: 3 MAU-02 chiết khấu 2%"
    [use] = fake.ask("", [tool], [{"role": "user", "content": said}])["content"]
    assert use["input"]["items"] == [{"product_id": "MAU-02", "quantity": 3}]


def _design(*messages):
    from ai_gateway import fake
    tools = [{"name": n, "description": "x", "input_schema": {"type": "object", "properties": {}}} for n in ("doc_ban_nhap", "gui_de_xuat")]
    return fake.ask("", tools, list(messages))


@pytest.mark.parametrize("question, value", [("đổi mức đơn giá trị lớn thành 300 triệu", 300_000_000), ("đơn giá trị lớn là 1.500.000 đồng", 1_500_000), ("đơn giá trị lớn từ 2 tỷ xuống 1,5 tỷ", 1_500_000_000)])
def test_fake_designer_changes_one_number(question, value):
    asked = {"role": "user", "content": question}
    first = _design({"role": "user", "content": "cũ"}, {"role": "assistant", "content": "đáp"}, asked)
    params = {"big_order": {"label": "Đơn giá trị lớn", "type": "money", "default": 1}, "x": {"label": "Chiết khấu", "type": "percent", "default": 1}}
    result = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": json.dumps(params)}]}
    (use,) = _design(asked, {"role": "assistant", "content": first["content"]}, result)["content"]
    assert use["name"] == "gui_de_xuat" and use["input"]["edits"] == [{"section": "params", "key": "big_order", "value": {**params["big_order"], "default": value}}]


def test_fake_designer_says_what_it_understands():
    assert _design({"role": "user", "content": "vẽ giúp tôi một luồng"})["content"][0]["text"].startswith("Tôi là AI giả")
