"""Khóa mã hóa của bản chạy, nằm ở một volume riêng: không ở trong CSDL, không vào bản sao lưu.

`instance.key` là khóa đang dùng. `old.keys` giữ các khóa đã thay, mỗi dòng một khóa, để bản sao lưu lấy từ trước lúc đổi khóa
khôi phục lại vẫn mở được. api và worker là hai tiến trình: một bên đổi khóa thì bên kia thấy ở lần dùng kế tiếp.
"""
from __future__ import annotations

import os
import secrets
from pathlib import Path

from login import Box

KEY, OLD = "instance.key", "old.keys"


class Vault:
    """Dùng như `Box`. Mã hóa bằng khóa đang dùng, mở được cả thứ đã mã hóa bằng khóa cũ."""

    def __init__(self, folder: str | Path):
        self.folder = Path(folder)
        self._seen: tuple = ()
        self._boxes: list[Box] = []

    def _stamp(self) -> tuple:
        out = []
        for name in (KEY, OLD):
            try:
                s = (self.folder / name).stat()
                out.append((s.st_ino, s.st_mtime_ns, s.st_size))
            except FileNotFoundError:
                out.append(None)
        return tuple(out)

    def _old(self) -> list[str]:
        path = self.folder / OLD
        return path.read_text().split() if path.exists() else []

    def boxes(self) -> list[Box]:
        """Khóa đang dùng đứng đầu."""
        stamp = self._stamp()  # lấy trước khi đọc: file đổi giữa chừng thì lần sau đọc lại
        if stamp != self._seen:
            self._boxes = [Box(k) for k in [(self.folder / KEY).read_text().strip(), *self._old()]]
            self._seen = stamp
        return self._boxes

    def seal(self, text: str, about: str) -> str:
        return self.boxes()[0].seal(text, about)

    def mark(self, text: str) -> str:
        return self.boxes()[0].mark(text)

    def open(self, sealed: str, about: str) -> str | None:
        return next((text for box in self.boxes() if (text := box.open(sealed, about)) is not None), None)

    def turn(self) -> None:
        """Thay khóa. Khóa cũ vào `old.keys` trước, nên dừng ở giữa thì không mất gì."""
        current = (self.folder / KEY).read_text().strip()
        _write(self.folder / OLD, "".join(f"{k}\n" for k in dict.fromkeys([current, *self._old()])))
        _write(self.folder / KEY, Box.new_key())


def _write(path: Path, text: str) -> None:
    temp = path.with_name(f".new-{secrets.token_hex(4)}")  # hai container cùng ghi ở đây, số tiến trình có thể trùng
    fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(temp, path)


def open_box(folder: str) -> Vault:
    """Lần đầu thì tạo khóa. Hai tiến trình cùng tạo thì cùng dùng khóa của cái tới trước."""
    path = Path(folder) / KEY
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".first-{secrets.token_hex(4)}")
        _write(temp, Box.new_key())
        try:
            os.link(temp, path)
        except FileExistsError:
            pass
        finally:
            temp.unlink()
    return Vault(folder)
