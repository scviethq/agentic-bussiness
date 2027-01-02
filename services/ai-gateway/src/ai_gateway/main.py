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

from . import claude, fake, gemini, openai, rest, scan

PROVIDERS = {"anthropic": claude, "openai": openai, "gemini": gemini}
Provider = Literal["anthropic", "openai", "gemini"]


class Question(BaseModel):
    profile: Literal["fast", "default", "strong"] = "default"
    system: str
    tools: list[dict] = []
    messages: list[dict] = Field(min_length=1)
    #: Bên gọi là người thật thì không được nhận câu trả lời của model giả.
    fake_ok: bool = False


class NewKey(BaseModel):
    key: SecretStr
    provider: Provider = "anthropic"


class Choice(BaseModel):
    provider: Provider


def _folder() -> Path:
    return Path(os.environ.get("AI_SECRETS_DIR", "/ai-secrets"))


def _where(provider: str) -> Path:
    return _folder() / ("claude.key" if provider == "anthropic" else f"{provider}.key")


def _read(path: Path) -> str | None:
    try:
        return path.read_text().strip() or None
    except FileNotFoundError:
        return None


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".new")
    with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        f.write(text)
    temp.replace(path)


def _chosen() -> str:
    """Bên đang được chọn. Bỏ khóa của bên này thì không tự chuyển sang bên khác: nội dung đi tới đâu phải do người chọn."""
    name = _read(_folder() / "chosen")
    return name if name in PROVIDERS else "anthropic"


def app() -> FastAPI:
    api = FastAPI(title="Cổng AI", docs_url=None, redoc_url=None, openapi_url=None)

    @api.exception_handler(rest.Failed)
    def failed(_, e: rest.Failed) -> JSONResponse:
        return JSONResponse({"detail": str(e)}, e.status)

    @api.get("/status")
    def status() -> dict:
        now = _chosen()
        ready = _read(_where(now)) is not None
        return {"key": ready, "models": {p: PROVIDERS[now].profile(p)[0] for p in claude.PROFILES} if ready else {}, "provider": now,
                "providers": [{"id": k, "label": m.LABEL, "model": m.profile("strong")[0], "key": _read(_where(k)) is not None} for k, m in PROVIDERS.items()]}

    @api.put("/key", status_code=204)
    def put_key(new: NewKey) -> None:
        """Khóa vừa lưu là khóa được dùng."""
        key = new.key.get_secret_value().strip()
        if not key or not key.isascii() or any(c.isspace() for c in key):
            raise HTTPException(422, "Khóa AI không hợp lệ")
        PROVIDERS[new.provider].try_key(key)
        _write(_where(new.provider), key)
        _write(_folder() / "chosen", new.provider)

    @api.put("/provider", status_code=204)
    def choose(c: Choice) -> None:
        if _read(_where(c.provider)) is None:
            raise HTTPException(409, f"Chưa có khóa {PROVIDERS[c.provider].LABEL}")
        _write(_folder() / "chosen", c.provider)

    @api.delete("/key", status_code=204)
    def drop_key(provider: Provider = "anthropic") -> None:
        _where(provider).unlink(missing_ok=True)

    @api.post("/ask")
    def ask(q: Question) -> dict:
        found = scan.look([q.system, q.messages])
        now = _chosen()
        if key := _read(_where(now)):
            return PROVIDERS[now].ask(key, q.profile, q.system, q.tools, q.messages) | {"found": found, "abroad": True}
        if not q.fake_ok:
            raise HTTPException(409, "Chưa có khóa AI")
        return fake.ask(q.system, q.tools, q.messages) | {"found": found, "abroad": False}

    return api
