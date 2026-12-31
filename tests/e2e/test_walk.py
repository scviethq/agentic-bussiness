"""Doanh nghiệp mới chỉ khai bằng trang web, không đụng file nào, tới lúc nhân viên thấy màn hình của mình. Cần Chrome và Node."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from .conftest import ORIGIN
from .harness import REPO, SLUG

STUDIO = REPO / "web/studio"
CHROME = Path("/Applications/Google Chrome.app").exists() or shutil.which("google-chrome")
needs_browser = pytest.mark.skipif(not (CHROME and shutil.which("node") and (STUDIO / "node_modules/playwright-core").exists()),
                                   reason="máy này không có Chrome, Node hoặc playwright-core")
pytestmark = [pytest.mark.e2e, needs_browser]


def test_a_new_business_using_only_the_pages(control, worker, tmp_path):
    subprocess.run(["npx", "vite", "build", "--outDir", str(tmp_path / "dist"), "--logLevel", "error"], cwd=STUDIO, check=True, timeout=120)
    given = {"api": str(control.http.base_url).removesuffix("/api/"), "cookie": "; ".join(f"{k}={v}" for k, v in control.http.cookies.items()),
             "origin": ORIGIN, "dist": str(tmp_path / "dist"), "slug": SLUG + "di-thu", "password": "mat-khau-thu-dai", "shots": str(tmp_path)}
    r = subprocess.run(["node", str(REPO / "tests/e2e/walk.mjs"), json.dumps(given)], capture_output=True, text=True, timeout=480)
    assert r.returncode == 0, f"{r.stdout}{r.stderr}ảnh ở {tmp_path}"
    released = control.http.get(f"/businesses/{given['slug']}/releases/1/file").json()
    assert [p["default"] for p in released["params"].values()] == [6]  # số trợ lý đề xuất, sau khi người bấm Nhận, đã đi vào bản phát hành
