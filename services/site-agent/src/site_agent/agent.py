"""Vòng lặp của trạm: hỏi Studio có việc gì, kiểm chữ ký, làm, trả kết quả."""
import inspect
import json
import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from deploy_driver.base import DriverError
from release_signing import InvalidReleaseSignature, SignedRelease, verify

from site_agent import guard
from site_agent.driver import SiteCompose, spec_from, write
from site_agent.site import Site

log = logging.getLogger("site-agent")
VALID_FOR = timedelta(minutes=5)
BEAT_SECONDS = 15
GIVE_UP_SECONDS = 600  # Studio đã thôi chờ từ lâu
AT_ONCE = 8
# Chỉ ba đường này của bản chạy. Hai đường sau tự kiểm chữ ký của nội dung.
REACHABLE = {("GET", "/api/health"), ("POST", "/internal/release"), ("POST", "/internal/command")}


class Agent:
    def __init__(self, folder: Path, site: Site, driver: SiteCompose, studio: httpx.Client, workspace: httpx.Client,
                 facts: Callable[[], dict] = dict):
        self.folder, self.site, self.driver = folder, site, driver
        self.studio, self.workspace, self.facts = studio, workspace, facts
        self.stop = threading.Event()
        self._seen_lock = threading.Lock()
        self.kinds: dict[str, Callable[..., Any]] = {
            "create": self._create, "status": self._status, "stop": self._stop, "destroy": self._destroy,
            "backup": self._backup, "list_backups": self._list_backups, "restore": self._restore, "http": self._http}

    # ---- hỏi việc ----

    def run(self) -> None:
        pause = 1.0
        with ThreadPoolExecutor(AT_ONCE, thread_name_prefix="viec") as pool:
            while not self.stop.is_set():
                try:
                    r = self.studio.post("/api/site/next", json=self.facts(), timeout=60)
                    r.raise_for_status()
                except httpx.HTTPError as e:
                    log.warning("Chưa hỏi được Studio, thử lại sau %.0f giây: %s", pause, _plain(e))
                    self.stop.wait(pause)
                    pause = min(pause * 2, 60)
                    continue
                pause = 1.0
                if r.status_code == 200:
                    pool.submit(self._do, r.json())

    def _do(self, signed: dict) -> None:
        errand = str((signed.get("payload") or {}).get("errand"))
        kind = (signed.get("payload") or {}).get("kind")
        done = threading.Event()
        beating = threading.Thread(target=self._beat, args=(errand, done), daemon=True)
        beating.start()
        started = time.monotonic()
        try:
            answer = {"value": self.work(signed)}
        except DriverError as e:
            answer = {"error": {"type": type(e).__name__, "reason": e.reason[:2000], "code": e.code}}
        except Exception:
            log.exception("Việc %s hỏng", kind)
            answer = {"error": {"type": "DriverError", "reason": "Trạm trên server của khách gặp lỗi lạ. Xem nhật ký của trạm"}}
        finally:
            done.set()
        if kind != "http":
            log.info("%s: %s, %.0f giây", kind, answer["error"]["reason"] if "error" in answer else "xong", time.monotonic() - started)
        self._answer(errand, answer)

    def _beat(self, errand: str, done: threading.Event) -> None:
        while not done.wait(BEAT_SECONDS):
            try:
                self.studio.post(f"/api/site/errands/{errand}/beat", timeout=10)
            except httpx.HTTPError:
                pass  # mất mạng vài phút cũng không dừng việc đang làm

    def _answer(self, errand: str, answer: dict) -> None:
        until, pause = time.monotonic() + GIVE_UP_SECONDS, 1.0
        while time.monotonic() < until and not self.stop.is_set():
            try:
                r = self.studio.post(f"/api/site/errands/{errand}/result", json=answer, timeout=30)
                if r.status_code < 500:
                    return
            except httpx.HTTPError:
                pass
            self.stop.wait(pause)
            pause = min(pause * 2, 30)

    # ---- kiểm rồi làm ----

    def work(self, signed: dict) -> Any:
        payload = self._trusted(signed)
        kind = self.kinds.get(payload["kind"])
        if kind is None:
            raise guard.Refused("Trạm chưa biết làm việc này. Chạy lại lệnh cài để nâng trạm")
        args = payload["args"]
        if "project" in args:
            guard.check_project(args["project"])
        try:
            inspect.signature(kind).bind(**args)
        except TypeError as e:
            raise guard.Refused("Trạm không hiểu nội dung việc. Chạy lại lệnh cài để nâng trạm") from e
        return kind(**args)

    def _trusted(self, signed: dict) -> dict:
        try:
            payload = verify(SignedRelease.model_validate(signed), list(self.site.release_public_keys))
            errand, server, issued = payload["errand"], payload["server"], datetime.fromisoformat(payload["issued_at"])
            payload["kind"], payload["args"]
        except InvalidReleaseSignature as e:
            raise guard.Refused(f"Trạm từ chối: chữ ký không hợp lệ. {e}") from e
        except (ValueError, KeyError, TypeError) as e:
            raise guard.Refused("Trạm từ chối: việc thiếu hoặc sai trường") from e
        if server != self.site.server:
            raise guard.Refused("Trạm từ chối: việc này dành cho server khác")
        if abs(datetime.now(UTC) - issued) > VALID_FOR:
            raise guard.Refused("Trạm từ chối: việc đã quá 5 phút, hoặc đồng hồ của server bị lệch")
        self._once(errand, issued)
        return payload

    def _once(self, errand: str, issued: datetime) -> None:
        """Nhớ các việc còn trong hạn, kể cả qua lần khởi động lại: chép lại một việc cũ cũng không chạy được lần hai."""
        path = self.folder / "seen.json"
        with self._seen_lock:
            seen = json.loads(path.read_text()) if path.exists() else {}
            if errand in seen:
                raise guard.Refused("Trạm từ chối: việc này đã làm rồi")
            oldest = datetime.now(UTC) - 2 * VALID_FOR
            seen = {k: at for k, at in seen.items() if datetime.fromisoformat(at) > oldest}
            write(path, json.dumps({**seen, errand: issued.isoformat()}))

    # ---- từng loại việc ----

    def _create(self, spec: dict, compose: str) -> None:
        wanted = spec_from(spec)
        self.driver.create(wanted, compose=compose)
        # Studio đổi khóa ký thì khóa mới tới đây, trong một việc ký bằng khóa đang được tin.
        if wanted.release_public_keys and wanted.release_public_keys != self.site.release_public_keys:
            self.site = self.site.trusting(wanted.release_public_keys)
            self.site.save(self.folder)

    def _status(self, project: str) -> str:
        return self.driver.status(project)

    def _stop(self, project: str) -> None:
        self.driver.stop(project)

    def _destroy(self, project: str, remove_data: bool) -> None:
        self.driver.destroy(project, remove_data=remove_data)

    def _backup(self, project: str, label: str, keep: str | None) -> str:
        return self.driver.backup(project, label, keep=keep)

    def _list_backups(self, project: str) -> list[dict]:
        return [asdict(b) for b in self.driver.list_backups(project)]

    def _restore(self, project: str, name: str) -> None:
        self.driver.restore(project, name)

    def _http(self, method: str, path: str, body: str, timeout: float) -> dict:
        if (method, path) not in REACHABLE:
            raise guard.Refused(f"Trạm từ chối: không được gọi {method} {path}")
        try:
            r = self.workspace.request(method, path, content=body.encode() or None, timeout=min(timeout, 60),
                                       headers={"content-type": "application/json"} if body else None)
        except httpx.HTTPError as e:
            raise DriverError(f"Bản chạy trên server của khách không trả lời: {_plain(e)}") from e
        return {"status": r.status_code, "body": r.text}


def _plain(e: httpx.HTTPError) -> str:
    if isinstance(e, httpx.HTTPStatusError):
        try:
            return str(e.response.json()["detail"])
        except (ValueError, KeyError, TypeError):
            return f"mã {e.response.status_code}"
    return str(e) or type(e).__name__
