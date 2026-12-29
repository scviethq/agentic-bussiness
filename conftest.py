"""Đóng gói image :test một lần cho cả phiên, chỉ khi có test cần Docker."""
import subprocess
from pathlib import Path

# Nạp trước gói trùng tên với thư mục chứa nó. Pytest đặt tên file test theo đường dẫn (`core.tests.test_checks`)
# và tự tạo một gói rỗng tên `core` nếu gói thật chưa được nạp; khi đó `import core.checks` trong test sẽ hỏng.
import adapters  # noqa: F401
import core  # noqa: F401
import modules  # noqa: F401
import pytest

REPO = Path(__file__).resolve().parent


@pytest.fixture(scope="session", autouse=True)
def bundle_images(request):
    if any(item.get_closest_marker(m) for item in request.session.items for m in ("docker", "e2e")):
        r = subprocess.run([str(REPO / "bundle" / "build.sh"), "test"], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-3000:]
