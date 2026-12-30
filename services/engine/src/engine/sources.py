"""Mỗi component system lấy số liệu ở đâu. Tùy người lập hồ sơ hay người đang xem (`people.WORLD`):

- Studio chạy thử: bảng tính thì đọc file đã nạp, phần mềm khác là nguồn giả.
- Tài khoản thử: một bộ số liệu mẫu, ghi thêm được.
- Người thật: chỉ nguồn thật. Chưa nối thì nói là chưa nối, không bao giờ đưa số giả.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping

import sqlalchemy as sa
from adapters import Adapter
from adapters.demo import SampleAdapter
from adapters.fake import FakeSources
from adapters.spreadsheet import SpreadsheetAdapter

from . import people
from .releases import NoRelease, current


def drop_abandoned(engine: sa.Engine) -> None:
    """Bỏ các lần đọc thử file mà người nạp không bấm nhận."""
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM mirror.load WHERE status = 'checked' AND checked_at < now() - interval '1 hour'"))


class Sources(Mapping[str, Adapter]):
    """Hỏi bản phát hành mới nhất mỗi lần, nên đổi một hệ thống sang Excel là có hiệu lực ngay."""

    def __init__(self, engine: sa.Engine, url: str, connect: Callable[[str], Adapter | None] = lambda _: None):
        """`connect(hệ thống)`: kết nối quản trị đã khai, None là chưa khai."""
        self.engine, self.fake, self.connect = engine, FakeSources(url), connect

    def __getitem__(self, system_id: str) -> Adapter:
        try:
            system = current(self.engine).program.doc["systems"].get(system_id, {})
        except NoRelease:
            system = {}
        if system.get("connection", {}).get("platform") == "spreadsheet":
            return SpreadsheetAdapter(self.engine, system_id)
        return self.fake[system_id]

    def of_run(self, run_id: str) -> Mapping[str, Adapter]:
        with self.engine.connect() as c:
            world = people.world_of_run(c, run_id)
        return self if world == "studio" else ViewSources(self.engine, world == "sample", self.connect)

    def real(self) -> Mapping[str, Adapter]:
        return ViewSources(self.engine, False, self.connect)

    def __iter__(self) -> Iterator[str]:
        return iter(())

    def __len__(self) -> int:
        return 0

    def prepare(self) -> None:
        self.fake.prepare()

    def close(self) -> None:
        self.fake.close()


class ViewSources(Mapping[str, Adapter]):
    """Nguồn cho tài khoản thử và người thật, ở màn hình cũng như trong luồng."""

    def __init__(self, engine: sa.Engine, trial: bool, connect: Callable[[str], Adapter | None] = lambda _: None):
        """`connect(hệ thống)`: kết nối quản trị đã khai, None là chưa khai."""
        self.engine, self.connect, self.demo, self._made = engine, connect, None, {}
        if trial:
            with engine.connect() as c:
                self.demo = SampleAdapter(engine, c.execute(sa.text("SELECT u.id FROM registry.app_user u JOIN registry.account a ON a.user_id = u.id WHERE u.trial")).scalars())

    def __getitem__(self, system_id: str) -> Adapter:
        if self.demo:
            return self.demo
        system = current(self.engine).program.doc["systems"].get(system_id, {})
        if system.get("connection", {}).get("platform") == "spreadsheet":
            return SpreadsheetAdapter(self.engine, system_id)
        if system_id not in self._made:  # một khối hỏi nhiều lần, chỉ mở khóa một lần
            self._made[system_id] = self.connect(system_id) if system.get("connection", {}).get("platform") == "odoo" else None
        if self._made[system_id] is None:
            raise KeyError(system_id)
        return self._made[system_id]

    def __iter__(self) -> Iterator[str]:
        return iter(())

    def __len__(self) -> int:
        return 0
