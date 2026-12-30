"""Đường duy nhất từ bản chạy tới model AI: `uvicorn --factory ai_gateway.main:app`.

Tiến trình này giữ khóa của nhà cung cấp AI và chỉ nhận nội dung đã chuyển thành mã. Nó không có mật khẩu CSDL và không có
khóa mở từ điển, nên không dịch được mã nào về tên thật.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, SecretStr

from . import claude, fake, scan


class Question(BaseModel):
    profile: Literal["fast", "default", "strong"] = "default"
    system: str
    tools: list[dict] = []
    messages: list[dict] = Field(min_length=1)
    #: Bên gọi là người thật thì không được nhận câu trả lời của model giả.
    fake_ok: bool = False


class NewKey(BaseModel):
    key: SecretStr


def _where() -> Path:
    return Path(os.environ.get("AI_SECRETS_DIR", "/ai-secrets")) / "claude.key"


def _key() -> str | None:
    try:
        return _where().read_text().strip() or None
    except FileNotFoundError:
        return None


def app() -> FastAPI:
    api = FastAPI(title="Cổng AI", docs_url=None, redoc_url=None, openapi_url=None)

    @api.exception_handler(claude.Failed)
    def failed(_, e: claude.Failed) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, e.status)

    @api.get("/status")
    def status() -> dict:
        ready = _key() is not None
        return {"key": ready, "models": {p: claude.profile(p)[0] for p in claude.PROFILES} if ready else {}}

    @api.put("/key", status_code=204)
    def put_key(new: NewKey) -> None:
        key = new.key.get_secret_value().strip()
        if not key or not key.isascii() or any(c.isspace() for c in key):
            raise HTTPException(422, "Khóa AI không hợp lệ")
        claude.try_key(key)
        path = _where()
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".new")
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            f.write(key)
        temp.replace(path)

    @api.delete("/key", status_code=204)
    def drop_key() -> None:
        _where().unlink(missing_ok=True)

    @api.post("/ask")
    def ask(q: Question) -> dict:
        found = scan.look([q.system, q.messages])
        if key := _key():
            return claude.ask(key, q.profile, q.system, q.tools, q.messages) | {"found": found, "abroad": True}
        if not q.fake_ok:
            raise HTTPException(409, "Chưa có khóa AI")
        return fake.ask(q.system, q.tools, q.messages) | {"found": found, "abroad": False}

    return api
