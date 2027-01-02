"""OpenAI và Gemini nói qua cổng AI: cùng một dạng hỏi đáp như Anthropic, khóa riêng từng bên."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from fastapi.testclient import TestClient

from ai_gateway import rest
from ai_gateway.main import app

TOOLS = [{"name": "doc", "description": "Đọc bản nháp", "input_schema": {"type": "object", "properties": {"q": {"type": "string"}}}}]
OPENAI = {"id": "resp_1", "status": "completed", "model": "gpt-6.2-sol",
          "output": [{"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "ma-hoa-0901234567"},
                     {"type": "message", "role": "assistant", "content": [{"type": "output_text", "text": "Để tôi xem", "annotations": []}]},
                     {"type": "function_call", "id": "fc_1", "call_id": "call_1", "name": "doc", "arguments": '{"q": "gia"}', "status": "completed"}],
          "usage": {"input_tokens": 12000, "input_tokens_details": {"cached_tokens": 10000, "cache_write_tokens": 1000}, "output_tokens": 500}}
GEMINI = {"modelVersion": "gemini-4-carbon", "candidates": [{"finishReason": "STOP", "content": {"role": "model", "parts": [
              {"text": "nghĩ thầm", "thought": True}, {"text": "Để tôi xem"},
              {"functionCall": {"id": "f1", "name": "doc", "args": {"q": "gia"}}, "thoughtSignature": "chu-ky-0901234567"},
              {"functionCall": {"id": "f2", "name": "doc", "args": {}}}]}}],
          "usageMetadata": {"promptTokenCount": 12000, "cachedContentTokenCount": 10000, "candidatesTokenCount": 300, "thoughtsTokenCount": 200}}


class Far:
    """Máy chủ giả, trả lần lượt các câu trong `replies`, hết thì nhắc lại câu cuối."""

    def __init__(self):
        self.seen: list[tuple[str, str, dict, dict | None]] = []
        self.replies: list[tuple[int, object]] = [(200, {})]
        outer = self

        class H(BaseHTTPRequestHandler):
            def _go(self):
                body = self.rfile.read(int(self.headers.get("content-length", 0)))
                outer.seen.append((self.command, self.path, {k.lower(): v for k, v in self.headers.items()}, json.loads(body) if body else None))
                status, said = outer.replies.pop(0) if len(outer.replies) > 1 else outer.replies[0]
                raw = said.encode() if isinstance(said, str) else json.dumps(said).encode()
                self.send_response(status)
                self.send_header("content-length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            do_GET = do_POST = _go

            def log_message(self, *a):
                pass

        self.server = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True).start()


@pytest.fixture
def far(monkeypatch):
    f = Far()
    url = f"http://127.0.0.1:{f.server.server_port}"
    for name in ("OPENAI_BASE_URL", "GEMINI_BASE_URL", "ANTHROPIC_BASE_URL"):
        monkeypatch.setenv(name, url)
    monkeypatch.setattr(rest, "WAITS", (0, 0))
    yield f
    f.server.shutdown()
    f.server.server_close()


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setenv("AI_SECRETS_DIR", str(tmp_path / "ai"))
    monkeypatch.delenv("USD_VND", raising=False)
    return TestClient(app())


def use(api, far, provider, *replies):
    assert api.put("/key", json={"key": f"khoa-{provider}", "provider": provider}).status_code == 204
    far.seen.clear()
    far.replies = [r if isinstance(r, tuple) else (200, r) for r in replies]


def ask(api, *messages):
    return api.post("/ask", json={"profile": "strong", "system": "Bạn là trợ lý", "tools": TOOLS, "messages": list(messages)})


Q = {"role": "user", "content": "xem giúp"}


def results(got, *texts, error=False):
    ids = [b["id"] for b in got["content"] if b["type"] == "tool_use"]
    return {"role": "user", "content": [{"type": "tool_result", "tool_use_id": i, "content": t, **({"is_error": True} if error else {})} for i, t in zip(ids, texts, strict=True)]}


def test_each_provider_keeps_its_own_key_and_the_newest_one_answers(api, far, tmp_path):
    assert [(p["id"], p["key"]) for p in api.get("/status").json()["providers"]] == [("anthropic", False), ("openai", False), ("gemini", False)]
    use(api, far, "openai", OPENAI)
    use(api, far, "gemini", GEMINI)
    s = api.get("/status").json()
    assert s["provider"] == "gemini" and s["key"] and [p["key"] for p in s["providers"]] == [False, True, True] and "khoa-" not in json.dumps(s)
    assert (tmp_path / "ai" / "openai.key").read_text() == "khoa-openai"
    assert api.put("/provider", json={"provider": "openai"}).status_code == 204 and api.get("/status").json()["provider"] == "openai"
    assert api.put("/provider", json={"provider": "anthropic"}).status_code == 409  # chưa có khóa


def test_dropping_the_key_in_use_does_not_send_anything_to_another_provider(api, far):
    use(api, far, "openai", OPENAI)
    use(api, far, "gemini", GEMINI)
    assert api.delete("/key", params={"provider": "gemini"}).status_code == 204
    s = api.get("/status").json()
    assert s["provider"] == "gemini" and not s["key"] and ask(api, Q).status_code == 409 and far.seen == []


def test_openai_is_asked_in_its_own_words(api, far):
    use(api, far, "openai", OPENAI)
    got = ask(api, {"role": "user", "content": "cũ"}, {"role": "assistant", "content": "đáp"}, Q).json()
    _, path, headers, body = far.seen[-1]
    assert path == "/v1/responses" and headers["authorization"] == "Bearer khoa-openai"
    assert body["model"] == "gpt-6.2-sol" and body["reasoning"] == {"effort": "high"} and body["store"] is False and body["include"] == ["reasoning.encrypted_content"]
    assert body["instructions"] == "Bạn là trợ lý" and body["input"] == [{"role": "user", "content": "cũ"}, {"role": "assistant", "content": "đáp"}, {"role": "user", "content": "xem giúp"}]
    assert body["tools"] == [{"type": "function", "name": "doc", "description": "Đọc bản nháp", "parameters": TOOLS[0]["input_schema"], "strict": False}]
    assert got["stop"] == "tool_use" and got["abroad"] and [b for b in got["content"] if b["type"] != "raw"] == [{"type": "text", "text": "Để tôi xem"}, {"type": "tool_use", "id": "call_1", "name": "doc", "input": {"q": "gia"}}]
    assert got["tokens"] == {"in": 1000, "out": 500, "cache_write": 1000, "cache_read": 10000}
    assert got["cost_vnd"] == pytest.approx((1000 * 2 + 500 * 10 + 1000 * 2.5 + 10000 * 0.1) / 1e6 * 27000)


def test_openai_gets_its_own_reasoning_back_with_the_tool_result(api, far):
    use(api, far, "openai", OPENAI)
    got = ask(api, Q).json()
    again = ask(api, Q, {"role": "assistant", "content": got["content"]}, results(got, "giá 5")).json()
    assert far.seen[-1][3]["input"] == [{"role": "user", "content": "xem giúp"}, *OPENAI["output"], {"type": "function_call_output", "call_id": "call_1", "output": "giá 5"}]
    assert again["found"] == {}  # phần mã hóa của model không bị đếm nhầm là số điện thoại


def test_gemini_is_asked_in_its_own_words_and_gets_its_signature_back(api, far):
    use(api, far, "gemini", GEMINI)
    got = ask(api, {"role": "user", "content": "cũ"}, {"role": "assistant", "content": "đáp"}, Q).json()
    _, path, headers, body = far.seen[-1]
    assert path == "/v1beta/models/gemini-4-carbon:generateContent" and headers["x-goog-api-key"] == "khoa-gemini" and "key=" not in path
    assert body["systemInstruction"] == {"parts": [{"text": "Bạn là trợ lý"}]} and body["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "HIGH"}
    assert body["contents"] == [{"role": "user", "parts": [{"text": "cũ"}]}, {"role": "model", "parts": [{"text": "đáp"}]}, {"role": "user", "parts": [{"text": "xem giúp"}]}]
    assert body["tools"] == [{"functionDeclarations": [{"name": "doc", "description": "Đọc bản nháp", "parametersJsonSchema": TOOLS[0]["input_schema"]}]}]
    assert got["stop"] == "tool_use" and [b for b in got["content"] if b["type"] != "raw"] == [{"type": "text", "text": "Để tôi xem"}, {"type": "tool_use", "id": "f1", "name": "doc", "input": {"q": "gia"}}, {"type": "tool_use", "id": "f2", "name": "doc", "input": {}}]
    assert got["tokens"] == {"in": 2000, "out": 500, "cache_write": 0, "cache_read": 10000}
    assert got["cost_vnd"] == pytest.approx((2000 * 4 + 500 * 20 + 10000 * 0.2) / 1e6 * 27000)
    ask(api, Q, {"role": "assistant", "content": got["content"]}, results(got, "giá 5", "hỏng", error=True))
    contents = far.seen[-1][3]["contents"]
    assert contents[1] == GEMINI["candidates"][0]["content"]
    assert contents[2] == {"role": "user", "parts": [{"functionResponse": {"id": "f1", "name": "doc", "response": {"error": "giá 5"}}}, {"functionResponse": {"id": "f2", "name": "doc", "response": {"error": "hỏng"}}}]}


@pytest.mark.parametrize("first, second, reply", [("openai", "gemini", GEMINI), ("gemini", "openai", OPENAI), ("gemini", "anthropic", None), ("openai", "anthropic", None)])
def test_switching_provider_in_the_middle_of_a_question_still_works(api, far, first, second, reply):
    use(api, far, first, OPENAI if first == "openai" else GEMINI)
    got = ask(api, Q).json()
    use(api, far, second, reply or {"id": "m", "type": "message", "role": "assistant", "model": "claude-opus-5-6", "stop_reason": "end_turn", "stop_sequence": None,
                                    "content": [{"type": "text", "text": "xong"}], "usage": {"input_tokens": 1, "output_tokens": 1}})
    texts = ["giá 5"] * sum(b["type"] == "tool_use" for b in got["content"])
    assert ask(api, Q, {"role": "assistant", "content": got["content"]}, results(got, *texts)).status_code == 200
    sent = json.dumps(far.seen[-1][3], ensure_ascii=False)
    assert "giá 5" in sent and "chu-ky" not in sent and "ma-hoa" not in sent and '"raw"' not in sent


@pytest.mark.parametrize("provider, reply, stop", [
    ("openai", {**OPENAI, "output": [{"type": "message", "content": [{"type": "refusal", "refusal": "no"}]}]}, "refusal"),
    ("openai", {**OPENAI, "status": "incomplete", "incomplete_details": {"reason": "max_output_tokens"}}, "max_tokens"),
    ("openai", {**OPENAI, "status": "incomplete", "incomplete_details": {"reason": "content_filter"}}, "refusal"),
    ("openai", {**OPENAI, "output": OPENAI["output"][:2]}, "end_turn"),
    ("gemini", {**GEMINI, "candidates": [{"finishReason": "MAX_TOKENS", "content": {"role": "model", "parts": []}}]}, "max_tokens"),
    ("gemini", {**GEMINI, "candidates": [{"finishReason": "SAFETY"}]}, "refusal"),
    ("gemini", {"promptFeedback": {"blockReason": "SAFETY"}}, "refusal"),
    ("gemini", {**GEMINI, "candidates": [{"finishReason": "STOP", "content": {"role": "model", "parts": [{"text": "xong"}]}}]}, "end_turn"),
])
def test_every_way_of_stopping_is_understood(api, far, provider, reply, stop):
    use(api, far, provider, reply)
    assert ask(api, Q).json()["stop"] == stop


@pytest.mark.parametrize("provider, status, body, code, words", [
    ("openai", 401, {"error": {"message": "bi-mat"}}, 409, "không nhận khóa"),
    ("openai", 429, {"error": {"code": "credit_balance_exhausted", "message": "bi-mat"}}, 409, "hết tiền"),
    ("openai", 429, {"error": {"code": "rate_limit_exceeded"}}, 503, "giới hạn số lượt"),
    ("openai", 404, {"error": {"code": "model_not_found"}}, 409, "không có model"),
    ("openai", 400, {"error": {"message": "bi-mat"}}, 502, "mã 400"),
    ("openai", 500, "hỏng, không phải JSON", 502, "sự cố"),
    ("openai", 200, "không phải JSON", 502, "sự cố"),
    ("gemini", 400, {"error": {"status": "INVALID_ARGUMENT", "details": [{"reason": "API_KEY_INVALID"}]}}, 409, "không nhận khóa"),
    ("gemini", 402, {"error": {"message": "bi-mat"}}, 409, "hết tiền"),
    ("gemini", 403, {"error": {"message": "bi-mat"}}, 409, "chưa được phép"),
    ("gemini", 200, {"candidates": [{"finishReason": "MALFORMED_FUNCTION_CALL"}]}, 502, "hỏi lại"),
])
def test_trouble_is_told_in_words(api, far, provider, status, body, code, words):
    use(api, far, provider, (status, body))
    r = ask(api, Q)
    assert r.status_code == code and words in r.json()["detail"] and "bi-mat" not in r.text and "khoa-" not in r.text


def test_a_passing_hiccup_is_tried_again(api, far):
    use(api, far, "openai", (503, {}), (429, {"error": {"code": "slow_down"}}), (200, OPENAI))
    assert ask(api, Q).status_code == 200 and len(far.seen) == 3


@pytest.mark.parametrize("provider", ["openai", "gemini"])
def test_a_bad_key_is_not_kept(api, far, provider):
    far.replies = [(401, {})]
    r = api.put("/key", json={"key": "khoa-hong", "provider": provider})
    assert r.status_code == 409 and "khoa-hong" not in r.text and not api.get("/status").json()["key"]


def test_model_of_each_provider_can_be_changed_by_environment(api, far, monkeypatch):
    monkeypatch.setenv("AI_OPENAI_STRONG", "gpt-6.3-astra:xhigh")
    use(api, far, "openai", {**OPENAI, "model": "gpt-6.3-astra"})
    assert ask(api, Q).json()["cost_vnd"] == pytest.approx((1000 * 8 + 500 * 40 + 1000 * 10 + 10000 * 0.4) / 1e6 * 27000)
    assert far.seen[-1][3]["model"] == "gpt-6.3-astra" and api.get("/status").json()["providers"][1]["model"] == "gpt-6.3-astra"


def test_unknown_provider_is_refused(api):
    assert api.put("/key", json={"key": "x", "provider": "khac"}).status_code == 422 and api.put("/provider", json={"provider": "khac"}).status_code == 422
