"""Server của khách. Studio không gọi vào đó được, nên worker ghi việc vào sổ rồi chờ trạm trên server tới lấy.

Việc được ký bằng khóa phát hành, chỉ worker có. api và CSDL chỉ chuyển hộ.
"""
import time
import uuid
from collections.abc import Callable
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
import sqlalchemy as sa
from deploy_driver.base import BackupInfo, DriverError, InstanceSpec, RestoreRefused, Status, Untouched, compose_for
from release_signing import sign
from sqlalchemy.orm import Session, sessionmaker

from control.models import Errand, Server

SEEN_WITHIN = timedelta(seconds=90)  # trạm hỏi lại ít nhất mỗi 25 giây
TAKE_SECONDS = 60
LOST_SECONDS = 300  # mạng của khách chập chờn vài phút thì việc trên đó vẫn đang chạy
ERRORS = {e.__name__: e for e in (DriverError, RestoreRefused, Untouched)}


def connected(server: Server) -> bool:
    return server.seen_at is not None and datetime.now(UTC) - server.seen_at < SEEN_WITHIN


def why_not(server: Server) -> str | None:
    """Vì sao chưa giao việc cho server này được. None: giao được."""
    if server.token_hash is None:
        return "Chưa cài lên server của khách. Lấy lệnh cài ở trang doanh nghiệp rồi chạy trên server đó"
    if not connected(server):
        return ("Server của khách đang không kết nối tới Studio. Kiểm tra server còn bật và còn ra được Internet, "
                "rồi thử lại")
    return None


class Desk:
    def __init__(self, sessions: sessionmaker[Session], server_key: str, private_key: str, *,
                 take_seconds: float = TAKE_SECONDS, lost_seconds: float = LOST_SECONDS):
        self.sessions, self.server_key, self.private_key = sessions, server_key, private_key
        self.take_seconds, self.lost_seconds = take_seconds, lost_seconds

    def ask(self, kind: str, args: dict, beat: Callable[[], None] = lambda: None, *, take: float | None = None) -> Any:
        """Giao một việc và chờ kết quả. raise DriverError, hoặc đúng loại lỗi mà driver trên server đã báo."""
        errand = uuid.uuid4()
        payload = {"errand": str(errand), "server": self.server_key, "kind": kind,
                   "issued_at": datetime.now(UTC).isoformat(), "args": args}
        with self.sessions.begin() as s:
            if problem := why_not(s.get(Server, self.server_key)):
                raise DriverError(problem)
            s.add(Errand(id=errand, server_key=self.server_key, signed=sign(payload, self.private_key).model_dump()))
        try:
            result = self._wait(errand, beat, self.take_seconds if take is None else take)
        finally:
            with self.sessions.begin() as s:
                s.execute(sa.delete(Errand).where(Errand.id == errand))
        if error := result.get("error"):
            raise ERRORS.get(error.get("type"), DriverError)(str(error.get("reason"))[:500], error.get("code"))
        return result.get("value")

    def _wait(self, errand: uuid.UUID, beat: Callable[[], None], take: float) -> dict:
        started = time.monotonic()
        age = sa.func.extract("epoch", sa.func.now() - sa.func.coalesce(Errand.beat_at, Errand.created_at))
        while True:
            beat()
            with self.sessions() as s:
                row = s.execute(sa.select(Errand.taken_at, Errand.done_at, Errand.result, age.label("quiet"))
                                .where(Errand.id == errand)).one_or_none()
            if row is None:
                raise DriverError("Việc giao cho server của khách đã bị rút")
            if row.done_at is not None:
                return row.result or {}
            if row.taken_at is None and row.quiet > take and self._withdraw(errand):
                raise DriverError("Server của khách không nhận việc. Trạm trên đó có thể đang bận hoặc vừa mất mạng")
            if row.taken_at is not None and row.quiet > self.lost_seconds:
                raise DriverError("Mất kết nối với server của khách giữa chừng. Việc trên đó có thể vẫn đang chạy")
            time.sleep(0.2 if time.monotonic() - started < 10 else 1)

    def _withdraw(self, errand: uuid.UUID) -> bool:
        """False: trạm vừa kịp nhận."""
        with self.sessions.begin() as s:
            return s.execute(sa.delete(Errand).where(Errand.id == errand, Errand.taken_at.is_(None))).rowcount == 1


class SiteDriver:
    def __init__(self, desk: Desk, bundle_dir: Path):
        self.desk, self.bundle_dir = desk, Path(bundle_dir)

    def create(self, spec: InstanceSpec, beat: Callable[[], None] = lambda: None) -> None:
        compose = compose_for(self.bundle_dir, spec.bundle_version).read_text(encoding="utf-8")
        self.desk.ask("create", {"spec": {**asdict(spec), "release_public_keys": list(spec.release_public_keys)},
                                 "compose": compose}, beat)

    def status(self, project: str) -> Status:
        return self.desk.ask("status", {"project": project}, take=15)

    def holds_port(self, project: str, port: int) -> bool:
        return False  # server của khách không dùng port do Studio cấp

    def stop(self, project: str, beat: Callable[[], None] = lambda: None) -> None:
        self.desk.ask("stop", {"project": project}, beat)

    def destroy(self, project: str, *, remove_data: bool, beat: Callable[[], None] = lambda: None) -> None:
        self.desk.ask("destroy", {"project": project, "remove_data": remove_data}, beat)

    def backup(self, project: str, label: str, beat: Callable[[], None] = lambda: None, keep: str | None = None) -> str:
        return self.desk.ask("backup", {"project": project, "label": label, "keep": keep}, beat)

    def list_backups(self, project: str) -> list[BackupInfo]:
        return [BackupInfo(**b) for b in self.desk.ask("list_backups", {"project": project}, take=15)]

    def restore(self, project: str, name: str, beat: Callable[[], None] = lambda: None) -> None:
        self.desk.ask("restore", {"project": project, "name": name}, beat)


class SiteTransport(httpx.BaseTransport):
    """Gửi một lời gọi HTTP tới bản chạy nhờ trạm, để phần cấp phát gọi mọi bản chạy theo cùng một cách."""

    def __init__(self, desk: Desk):
        self.desk = desk

    def handle_request(self, request: httpx.Request) -> httpx.Response:
        seconds = (request.extensions.get("timeout") or {}).get("read") or 10
        try:
            answer = self.desk.ask("http", {"method": request.method, "path": request.url.raw_path.decode(),
                                            "body": request.read().decode(), "timeout": seconds}, take=15)
        except DriverError as e:
            raise httpx.ConnectError(e.reason, request=request) from e
        return httpx.Response(answer["status"], content=answer["body"].encode(), headers={"content-type": "application/json"},
                              request=request)
