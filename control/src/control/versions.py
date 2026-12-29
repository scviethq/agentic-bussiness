"""So số phiên bản phần mềm."""
import re


def numbers(version: str) -> tuple[int, ...] | None:
    """None: phiên bản đặt tên bằng chữ, như "test"."""
    if not re.fullmatch(r"\d+(\.\d+)*", version):
        return None
    parts = [int(x) for x in version.split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def is_newer(target: str, current: str) -> bool:
    """Nâng cấp chỉ đi tới. Phiên bản đặt tên bằng chữ thì không so được thứ tự, chỉ biết khác nhau."""
    a, b = numbers(target), numbers(current)
    return target != current if a is None or b is None else a > b
