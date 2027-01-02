"""Hỏi thăm từng bản chạy năm phút một lần, và nói ra chỗ cần xử lý.

Chạy trong worker, vì chỉ worker có khóa ký lệnh. Bản chạy tự xét mình và trả mã vấn đề; câu chữ nằm ở đây. Những gì bản
chạy không tự biết (không trả lời, bản sao lưu, server của khách) thì worker xét.
"""
import asyncio
import logging
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Annotated
from uuid import UUID

import httpx
import sqlalchemy as sa
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session, sessionmaker
from temporalio.exceptions import ApplicationError

from control.drivers.site import connected
from control.models import Business, Instance, Server, Watch
from control.provisioning.activities import EngineDown, ProvisionActivities

log = logging.getLogger(__name__)

AT_ONCE = 4
MISSES = 3  # một lần không được thì có thể chỉ là đang khởi động lại
BACKUP_EVERY = timedelta(hours=3)  # mỗi lần hỏi danh sách là một lệnh chạy trên server
BACKUP_AGAIN = timedelta(minutes=30)  # đang có vấn đề thì hỏi dày hơn, để hết là biết ngay
BACKUP_OLD = timedelta(hours=26)
SETTLING = timedelta(hours=1)  # vừa chạy lại sau khi dừng lâu thì bản sao lưu mới còn đang làm
DISK_LOW_GB = 5


class Problem(BaseModel):
    code: str = Field(max_length=40)
    since: datetime | None = None
    n: int | None = None
    percent: int | None = None
    stops: bool = False
    gb: float | None = None
    systems: list[Annotated[str, Field(max_length=200)]] = Field(default=[], max_length=30)
    why: str | None = Field(None, max_length=500)


class Answer(BaseModel):
    problems: list[Problem] = Field(max_length=30)


#: Mã → (có chuyện gì, làm gì tiếp).
WORDS: dict[str, tuple[Callable[[Problem], str], str]] = {
    "silent": (lambda p: f"Không hỏi thăm được bản chạy. {p.why or ''}".strip(),
               "Mở trang của doanh nghiệp xem còn lên không. Không lên thì bấm Tạm dừng rồi Chạy lại; server của khách thì nhờ khách kiểm tra máy và mạng."),
    "engine_down": (lambda p: "Bộ máy chạy luồng đang dừng, không hồ sơ nào đi tiếp được.",
                    "Nó tự khởi động lại trong vài phút. Lâu hơn thì bấm Tạm dừng rồi Chạy lại."),
    "runs_stuck": (lambda p: f"{p.n} hồ sơ đang kẹt vì lỗi, chờ người xử lý.",
                   "Chủ doanh nghiệp mở hồ sơ đó ở Việc của tôi để thử lại, bỏ qua bước hoặc hủy."),
    "schedule_stopped": (lambda p: "Lịch chạy tự động đã đứng hơn 30 phút.", "Bấm Tạm dừng rồi Chạy lại. Vẫn đứng thì báo đội kỹ thuật."),
    "schedule_missed": (lambda p: f"{p.n} lần chạy theo lịch trong 24 giờ qua đã bị bỏ, vì server tắt hoặc hệ thống lỗi.",
                        "Xem mục Lịch chạy ở trang doanh nghiệp để biết việc nào. Còn cần thì cho người làm tay."),
    "schedule_nobody": (lambda p: f"{p.n} lần chạy theo lịch trong 24 giờ qua đã bị bỏ, vì chưa ai giữ vai trò làm việc đó.",
                        "Quản trị của doanh nghiệp giao vai trò ở trang Người dùng. Mục Lịch chạy ở trang doanh nghiệp ghi rõ vai trò nào."),
    "connection_broken": (lambda p: f"Không đọc được {', '.join(p.systems) or 'một phần mềm nguồn'}.",
                          "Quản trị của doanh nghiệp mở trang Kết nối để xem lý do, rồi nhập lại khóa nếu khóa đã hết hạn."),
    "ai_down": (lambda p: "AI đang bật cho số liệu thật nhưng không dùng được.", "Quản trị của doanh nghiệp mở trang AI để xem lý do, thường là khóa AI mất hoặc bị khóa."),
    "ai_budget": (lambda p: f"Đã dùng {p.percent}% ngân sách AI của tháng. " + ("Hết ngân sách thì AI ngừng tới đầu tháng sau." if p.stops else "Vượt ngân sách thì AI vẫn chạy tiếp, vì bản thiết kế cho phép."),
                  "Cần thêm thì sửa mức ngân sách trong bản thiết kế rồi phát hành."),
    "sso_broken": (lambda p: "Đăng nhập bằng tài khoản công ty đang hỏng.",
                   "Quản trị của doanh nghiệp mở trang Đăng nhập công ty để xem lý do. Trong lúc đó quản trị vẫn vào được bằng mật khẩu."),
    "backup_old": (lambda p: f"Bản sao lưu hằng ngày gần nhất đã {p.n} giờ." if p.n else "Chưa có bản sao lưu hằng ngày nào.",
                   "Kiểm tra ổ đĩa của server còn trống không, rồi bấm Tạm dừng và Chạy lại."),
    "export_old": (lambda p: f"Bản sao lưu đầy đủ trên server của khách bị hỏng hoặc đã cũ. {p.why or ''}".strip(),
                   "Nhờ khách kiểm tra thư mục sao lưu: còn chỗ trống không, có bị tháo ra không."),
    "disk_low": (lambda p: f"Ổ đĩa server của khách chỉ còn {f'{p.gb:g}'.replace('.', ',')} GB.", "Nhờ khách dọn bớt. Ổ đầy thì CSDL ngừng ghi và bản sao lưu hỏng."),
}


def said(p: Problem) -> tuple[str, str]:
    """(có chuyện gì, làm gì tiếp)"""
    if p.code not in WORDS:
        return f"Bản chạy báo một vấn đề mà Studio này chưa biết: {p.code}.", "Nâng Studio lên bản mới nhất."
    text, todo = WORDS[p.code]
    return text(p), todo


class Watcher:
    def __init__(self, sessions: sessionmaker[Session], activities: ProvisionActivities, webhook: str = "", studio: str = "", http: httpx.Client | None = None):
        self.sessions, self.activities, self.webhook, self.studio = sessions, activities, webhook, studio
        self.http = http or httpx.Client(timeout=10)

    def run_once(self) -> None:
        with self.sessions.begin() as s:
            # Đang nâng cấp thì giữ kết quả cũ; đã dừng hay đã gỡ thì không còn gì để nói.
            s.execute(sa.delete(Watch).where(Watch.instance_id.in_(sa.select(Instance.id).where(Instance.status.in_(["draft", "paused", "removed"])))))
            ids = list(s.scalars(sa.select(Instance.id).where(Instance.status == "running", Instance.operation.is_(None)).order_by(Instance.created_at)))
        with ThreadPoolExecutor(AT_ONCE) as pool:
            list(pool.map(self._safely, ids))

    def _safely(self, instance_id: UUID) -> None:
        try:
            self.look(instance_id)
        except Exception:
            log.exception("hỏi thăm bản chạy %s bị lỗi", instance_id)

    def _ask(self, instance_id: UUID) -> tuple[list[Problem] | None, bool, str | None]:
        """(vấn đề, phần mềm cũ?, vì sao không hỏi được). Vấn đề là None khi không hỏi được."""
        got = self.activities.ask_instance(str(instance_id), "watch.state", {})
        if got["status"] == 200:
            try:
                return Answer.model_validate(got["body"]).problems, False, None
            except ValidationError:
                return None, False, "Bản chạy trả lời sai dạng"
        if got["status"] != 422:
            return None, False, got["problem"]
        try:  # bản từ 0.19.0 trở về trước chưa hiểu lệnh này
            self.activities.wait_healthy(str(instance_id))
        except EngineDown:
            return [Problem(code="engine_down")], True, None
        except Exception:
            return None, True, "Trang của bản chạy không trả lời đúng"
        return [], True, None

    def _newest_backup(self, instance_id: UUID) -> tuple[bool, datetime | None]:
        """(hỏi được không, bản hằng ngày gần nhất)"""
        try:
            names = [b["name"] for b in self.activities.list_backups(str(instance_id))]
        except ApplicationError as e:
            log.warning("chưa hỏi được danh sách sao lưu của %s: %s", instance_id, e)
            return False, None
        found = []
        for name in names:
            try:
                found.append(datetime.strptime(name, "%Y%m%dT%H%M%SZ.sql.gz").replace(tzinfo=UTC))
            except ValueError:
                pass  # bản có nhãn: lấy trước khi nâng cấp hay khôi phục
        return True, max(found, default=None)

    def look(self, instance_id: UUID) -> None:
        now = datetime.now(UTC)
        problems, partial, why = self._ask(instance_id)
        with self.sessions() as s:
            old = s.get(Watch, instance_id)
            due = problems is not None and (old is None or old.backup_asked_at is None or now - old.backup_asked_at > (
                BACKUP_AGAIN if any(p["code"] == "backup_old" for p in old.problems) else BACKUP_EVERY))
        backup = self._newest_backup(instance_id) if due else (False, None)

        with self.sessions.begin() as s:
            inst = s.get(Instance, instance_id)
            if inst is None or inst.status != "running" or inst.operation is not None:
                return  # vừa có thao tác: kết quả này nói về lúc trước đó
            w = s.get(Watch, instance_id) or Watch(instance_id=instance_id, misses=0, problems=[], told=[], partial=False)
            w.asked_at, w.misses = now, 0 if problems is not None else w.misses + 1
            if backup[0]:
                w.backup_asked_at, w.backup_at = now, backup[1]
            if problems is not None:
                w.partial = partial
                problems = problems + self._around(s, inst, w, now)
            elif w.misses >= MISSES:
                # Không hỏi được thì không biết các vấn đề cũ đã hết chưa: giữ nguyên chúng.
                problems = [Problem(code="silent", why=why), *(Problem.model_validate(p) for p in w.problems if p["code"] != "silent")]
            if problems is not None:
                before = {p["code"]: p["since"] for p in w.problems}
                w.problems = [p.model_dump(mode="json") | {"since": before.get(p.code) or (p.since or now).isoformat()} for p in problems]
            s.add(w)
        if self.webhook:
            self._tell(instance_id)

    @staticmethod
    def _around(s: Session, inst: Instance, w: Watch, now: datetime) -> list[Problem]:
        """Những gì bản chạy không tự biết."""
        found = []
        if w.backup_asked_at and now - inst.updated_at > SETTLING and now - (w.backup_at or inst.created_at) > BACKUP_OLD:
            found.append(Problem(code="backup_old", n=w.backup_at and round((now - w.backup_at).total_seconds() / 3600)))
        server = s.get(Server, inst.server_key)
        if server.driver == "site" and connected(server):
            about, free = server.agent, server.agent.get("disk_free_gb")
            last = about.get("last_export_at")
            if about.get("export_problem") or now - (datetime.fromisoformat(last) if last else inst.created_at) > BACKUP_OLD:
                found.append(Problem(code="export_old", why=about.get("export_problem")))
            if free is not None and free < DISK_LOW_GB:
                found.append(Problem(code="disk_low", gb=free))
        return found

    def _tell(self, instance_id: UUID) -> None:
        """Một tin cho những gì mới có và những gì đã hết. Gửi không được thì lần sau gửi lại."""
        with self.sessions() as s:
            w, business = s.execute(sa.select(Watch, Business).join(Instance, Instance.id == Watch.instance_id)
                                    .join(Business, Business.id == Instance.business_id).where(Watch.instance_id == instance_id)).one()
            now = {p["code"]: Problem.model_validate(p) for p in w.problems}
            lines = [f"🔴 {said(p)[0]} {said(p)[1]}" for code, p in now.items() if code not in w.told]
            lines += [f"🟢 Đã hết: {GONE.get(code, code)}." for code in w.told if code not in now]
            if not lines:
                return
            try:
                self.http.post(self.webhook, json={"text": "\n".join([business.name, *lines, f"{self.studio}/#/van-hanh"])}).raise_for_status()
            except httpx.HTTPError as e:
                log.warning("chưa gửi được tin báo: %s", type(e).__name__)  # lời của lỗi có kèm địa chỉ, mà địa chỉ là bí mật
                return
            w.told = list(now)
            s.commit()


#: Mã → tên gọi ngắn, cho tin báo đã hết.
GONE = {"silent": "không trả lời", "engine_down": "bộ máy chạy luồng dừng", "runs_stuck": "hồ sơ kẹt", "schedule_stopped": "lịch đứng",
        "schedule_missed": "lỡ lịch chạy", "schedule_nobody": "lịch thiếu người giữ vai trò", "connection_broken": "không đọc được phần mềm nguồn",
        "ai_down": "AI không dùng được", "ai_budget": "sắp hết ngân sách AI", "sso_broken": "đăng nhập công ty hỏng", "backup_old": "sao lưu cũ",
        "export_old": "sao lưu đầy đủ hỏng", "disk_low": "sắp hết ổ đĩa"}


async def forever(watcher: Watcher, every: float) -> None:
    while True:
        try:
            await asyncio.to_thread(watcher.run_once)
        except Exception:
            log.exception("vòng hỏi thăm bị lỗi, lần sau làm lại")
        await asyncio.sleep(every)
