"""Model AI đóng thế cho các bài thử: trả lần lượt các câu đã soạn, và giữ lại đúng những gì đã nhận."""
import json

import httpx


def use(name, args, id="toolu_1"):
    return {"stop": "tool_use", "content": [{"type": "thinking", "thinking": "", "signature": "ky"}, {"type": "tool_use", "id": id, "name": name, "input": args}]}


def say(text):
    return {"stop": "end_turn", "content": [{"type": "text", "text": text}]}


class Model:
    def __init__(self, *script):
        self.script, self.asked, self.key = list(script), [], True

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path != "/ask":
            return httpx.Response(200, json={"key": self.key, "models": {}})
        body = json.loads(request.content)
        self.asked.append(body)
        got = self.script.pop(0)
        got = got(body) if callable(got) else got
        if isinstance(got, httpx.Response):
            return got
        return httpx.Response(200, json={"model": "m", "tokens": {}, "cost_vnd": 100, "found": {}, "abroad": True} | got)

    def transport(self):
        return httpx.MockTransport(self)
