"""Hỏi model AI qua `ai-gateway`: ai được hỏi, còn tiền không, và ghi lại đúng những gì đã gửi.

Nơi gọi chỉ được đưa nội dung đã chuyển thành mã (`privacy`). Tiến trình này không có khóa của nhà cung cấp AI.
"""

from __future__ import annotations

import os
import uuid

import httpx
import sqlalchemy as sa
from core.compiler import Program

from . import trace
from .releases import NoRelease, current

WARN_AT = 0.8
OFF = "AI chưa được bật cho số liệu thật. Quản trị của doanh nghiệp bật ở trang AI"
MONTH = "date_trunc('month', now() AT TIME ZONE 'Asia/Ho_Chi_Minh') AT TIME ZONE 'Asia/Ho_Chi_Minh'"


class AiOff(Exception):
    """Chưa bật, hết ngân sách, hay khóa hỏng: thử lại cũng vậy. Lời viết cho người dùng đọc."""


class AiDown(Exception):
    """Thử lại sau thì có thể được."""


class Ai:
    def __init__(self, engine: sa.Engine, url: str | None = None, transport: httpx.BaseTransport | None = None):
        self.engine = engine
        self.http = httpx.Client(base_url=url or os.environ.get("AI_GATEWAY_URL", "http://ai-gateway:8000"), transport=transport)

    def _call(self, method: str, path: str, json: dict | None = None, timeout: float = 600) -> httpx.Response:
        try:
            r = self.http.request(method, path, json=json, timeout=timeout)
        except httpx.HTTPError as e:
            raise AiDown("Chưa nối được tới phần AI, hãy thử lại sau ít phút") from e
        if r.is_success:
            return r
        try:
            said = r.json()["detail"]
        except (ValueError, KeyError, TypeError):
            said = None
        said = said if isinstance(said, str) else f"Phần AI trả lỗi {r.status_code}"
        raise (AiOff if r.status_code in (409, 422) else AiDown)(said)

    # ---- quản trị

    def has_key(self) -> bool:
        return self._call("GET", "/status", timeout=5).json()["key"]

    def put_key(self, key: str, by: str) -> None:
        self._call("PUT", "/key", {"key": key}, timeout=60)
        with self.engine.begin() as c:
            trace.audit(c, by, "ai.key_saved")

    def drop_key(self, by: str) -> None:
        self.allow_real(False, by)
        self._call("DELETE", "/key", timeout=5)
        with self.engine.begin() as c:
            trace.audit(c, by, "ai.key_removed")

    def allow_real(self, on: bool, by: str) -> None:
        if on and not self.has_key():
            raise AiOff("Chưa có khóa AI, hãy nhập khóa trước")
        with self.engine.begin() as c:
            c.execute(sa.text("INSERT INTO registry.ai_setting (real_on_at, real_on_by) VALUES (CASE WHEN :on THEN now() END, :u) "
                              "ON CONFLICT (one) DO UPDATE SET real_on_at = excluded.real_on_at, real_on_by = excluded.real_on_by"), {"on": on, "u": by})
            trace.audit(c, by, "ai.real_on" if on else "ai.real_off")

    def status(self) -> dict:
        try:
            gateway, down = self._call("GET", "/status", timeout=5).json(), None
        except (AiDown, AiOff) as e:
            gateway, down = {"key": False, "models": {}}, str(e)
        with self.engine.connect() as c:
            real_on = c.execute(sa.text("SELECT real_on_at FROM registry.ai_setting")).scalar()
            used = c.execute(sa.text(f"SELECT coalesce(sum(cost_vnd), 0) AS spent, count(*) FILTER (WHERE abroad) AS calls, "
                                     f"count(*) FILTER (WHERE abroad AND found <> '{{}}') AS suspect FROM privacy.ai_call WHERE at >= {MONTH}")).mappings().one()
        budget, stop = self._budget()
        return {**gateway, "down": down, "real_on_at": real_on, "spent": round(used["spent"]), "calls": used["calls"], "suspect": used["suspect"], "budget": budget,
                "stops": stop, "near": budget is not None and used["spent"] >= WARN_AT * budget}

    # ---- hỏi

    def why_off(self, trial: bool) -> str | None:
        """Tài khoản thử lúc nào cũng hỏi được: số liệu mẫu, và chưa có khóa thì model giả trả lời."""
        if trial:
            return None
        with self.engine.connect() as c:
            return None if c.execute(sa.text("SELECT real_on_at FROM registry.ai_setting")).scalar() else OFF

    def _budget(self) -> tuple[int | None, bool]:
        try:
            declared = current(self.engine).program.doc.get("ai", {})
        except NoRelease:
            declared = {}
        return declared.get("monthly_budget_vnd"), declared.get("over_budget") == "stop"

    def ask(self, place: str, user_id: str | None, trial: bool, profile: str, system: str, tools: list[dict], messages: list[dict], logged: int = 0) -> dict:
        """`logged`: số tin đầu tiên đã có trong nhật ký của nơi này. Raise AiOff, AiDown."""
        if why := self.why_off(trial):
            raise AiOff(why)
        budget, stop = self._budget()
        new, call_id = {"from": logged, "messages": messages[logged:]}, uuid.uuid4()
        if not logged:
            new |= {"system": system, "tools": tools}
        with self.engine.begin() as c:
            if stop and budget is not None and c.execute(sa.text(f"SELECT coalesce(sum(cost_vnd), 0) FROM privacy.ai_call WHERE at >= {MONTH}")).scalar_one() >= budget:
                raise AiOff("Đã dùng hết ngân sách AI của tháng này. Màn hình và luồng không dùng AI vẫn chạy bình thường")
            c.execute(sa.text("INSERT INTO privacy.ai_call (id, place, user_id, world, profile, request) VALUES (:i, :p, :u, :w, :f, CAST(:r AS jsonb))"),
                      {"i": call_id, "p": place, "u": user_id, "w": world(trial), "f": profile, "r": trace.as_json(new)})
        try:
            got = self._call("POST", "/ask", {"profile": profile, "system": system, "tools": tools, "messages": messages, "fake_ok": trial}).json()
        except (AiOff, AiDown) as e:
            self._ended(call_id, "failed", error=str(e))
            raise
        self._ended(call_id, "done", **got)
        return got

    def _ended(self, call_id: uuid.UUID, status: str, error: str | None = None, content: list | None = None, stop: str | None = None, **got) -> None:
        with self.engine.begin() as c:
            c.execute(sa.text("UPDATE privacy.ai_call SET status = :s, error = :e, reply = CAST(:r AS jsonb), model = :m, abroad = :a, tokens = CAST(:t AS jsonb), "
                              "cost_vnd = :v, found = CAST(:f AS jsonb), ended_at = clock_timestamp() WHERE id = :i"),
                      {"i": call_id, "s": status, "e": error, "r": None if content is None else trace.as_json({"stop": stop, "content": content}), "m": got.get("model"),
                       "a": got.get("abroad"), "t": trace.as_json(got.get("tokens")), "v": got.get("cost_vnd", 0), "f": trace.as_json(got.get("found") or {})})


def world(trial: bool) -> str:
    return "sample" if trial else "real"


def tidy(engine: sa.Engine) -> None:
    """Bỏ hội thoại và nội dung nhật ký đã quá hạn BA khai. Tiền và số lần gọi thì giữ, để cộng ngân sách."""
    try:
        program: Program = current(engine).program
    except NoRelease:
        return
    declared = program.doc.get("ai", {})
    with engine.begin() as c:
        if days := declared.get("conversation_retention_days"):
            c.execute(sa.text("WITH gone AS (DELETE FROM agent.conversation WHERE updated_at < now() - make_interval(days => :d) RETURNING id) "
                              "DELETE FROM privacy.shown WHERE place IN (SELECT 'chat:' || id FROM gone)"), {"d": days})
        if days := declared.get("call_log_retention_days"):
            c.execute(sa.text("UPDATE privacy.ai_call SET request = NULL, reply = NULL WHERE request IS NOT NULL AND at < now() - make_interval(days => :d)"), {"d": days})
