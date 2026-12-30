"""Đếm lần đăng nhập sai."""
import math
import threading
import time

WINDOW_SECONDS = 15 * 60
PER_EMAIL, PER_ADDRESS = 5, 30


class Attempts:
    """Đếm lần đăng nhập sai trong bộ nhớ: api chỉ chạy một tiến trình, khởi động lại thì đếm lại từ đầu.

    Khóa theo cặp email và địa chỉ, để người ngoài gõ sai không khóa được chủ tài khoản đang ngồi chỗ khác.
    """

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self._lock = threading.Lock()
        self._times: dict[tuple[str, ...], list[float]] = {}

    def start(self, email: str, address: str) -> int:
        """Ghi một lần thử, trước khi băm, để nhiều lần thử song song vẫn bị đếm. Trả số giây phải chờ, 0 là được thử."""
        with self._lock:
            now = self.clock()
            self._times = {k: kept for k, v in self._times.items()
                           if (kept := [t for t in v if t > now - WINDOW_SECONDS])}
            keys = {(email, address): PER_EMAIL, (address,): PER_ADDRESS}
            full = [self._times[k][-most] for k, most in keys.items() if len(self._times.get(k, [])) >= most]
            if full:
                return math.ceil(max(full) + WINDOW_SECONDS - now)
            for k in keys:
                self._times.setdefault(k, []).append(now)
            return 0

    def undo(self, email: str, address: str) -> None:
        """Lần thử vừa rồi chưa được kiểm mật khẩu, nên không tính."""
        with self._lock:
            for k in ((email, address), (address,)):
                if self._times.get(k):
                    self._times[k].pop()

    def succeeded(self, email: str, address: str) -> None:
        with self._lock:
            self._times.pop((email, address), None)
            if self._times.get((address,)):
                self._times[(address,)].pop()
