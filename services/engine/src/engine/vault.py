"""Khóa mã hóa của bản chạy, nằm ở một volume riêng: không ở trong CSDL, không vào bản sao lưu."""
import os
from pathlib import Path

from login import Box


def open_box(folder: str) -> Box:
    """Lần đầu thì tạo khóa. Hai tiến trình cùng tạo thì cùng dùng khóa của cái tới trước."""
    path = Path(folder) / "instance.key"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".new-{os.getpid()}")
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(Box.new_key())
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(temp, path)
        except FileExistsError:
            pass
        finally:
            temp.unlink()
    return Box(path.read_text().strip())
