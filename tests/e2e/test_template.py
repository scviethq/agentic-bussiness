"""Mô hình kinh doanh thứ hai: cửa hàng bán lẻ tạo từ mẫu ngành, chạy trên đúng bộ máy của bên sản xuất, không sửa lõi."""
import json
import subprocess
from pathlib import Path

import pytest

from .conftest import ORIGIN
from .harness import REPO, SLUG, wait_idle
from .test_walk import STUDIO, needs_browser

pytestmark = pytest.mark.e2e
ASKS = "cần Chủ cửa hàng duyệt"


def test_retail_from_a_template_to_a_newer_template(control, worker, env):
    slug = SLUG + "ban-le"
    at = f"/businesses/{slug}"

    def call(method: str, path: str, status: int = 200, **body) -> dict:
        r = control.http.request(method, f"{at}/{path}", json=body or None, timeout=60)
        assert r.status_code == status, r.text
        return r.json()

    def publish() -> None:
        call("POST", "publish", 202)
        inst = wait_idle(control, slug)
        assert (inst["status"], inst["status_reason"]) == ("running", None)

    def trial(amount: int) -> str:
        got = call("POST", "trial", workflow_id="wf_spend", values={"amount": amount, "purpose": "Mua túi giấy"})
        story = "\n".join(x["text"] for x in got["lines"])
        assert got["status"] == "done", story
        return story

    assert control.http.post("/businesses", json={"name": "Tạp hóa Thử", "slug": slug, "template": "ban-le"}).status_code == 201
    publish()
    assert ASKS not in trial(1_500_000) and ASKS in trial(2_500_000)

    ours = call("GET", "design/doc")["doc"]["params"]["owner_from"]
    call("PATCH", "design/items", edits=[{"section": "params", "key": "owner_from", "before": ours, "value": ours | {"default": 3_000_000}}])
    folder = Path(env["TEMPLATES_DIR"], "ban-le")
    newer = json.loads((folder / "1.json").read_text(encoding="utf-8"))
    newer["notes"] = ["Nâng mức chi phải có chủ duyệt", "Đổi tên luồng"]
    newer["doc"]["params"]["owner_from"]["default"] = 5_000_000
    newer["doc"]["workflows"]["wf_spend"]["name"] = "Đề nghị chi"
    (folder / "2.json").write_text(json.dumps(newer, ensure_ascii=False), encoding="utf-8")
    try:
        found = call("GET", "template")
        assert {s["key"]: s["kind"] for s in found["update"]["steps"]} == {"owner_from": "ask", "wf_spend": "take"}
        call("POST", "template/upgrade", revision=found["revision"], version=2,
             choices=[{"section": "params", "key": "owner_from", "choice": "mine"}])
        publish()
        assert ASKS not in trial(2_500_000) and ASKS in trial(3_500_000)
        assert call("GET", "releases/2/file")["workflows"]["wf_spend"]["name"] == "Đề nghị chi"
    finally:
        (folder / "2.json").unlink()


@needs_browser
def test_template_pages(control, env, tmp_path):
    subprocess.run(["npx", "vite", "build", "--outDir", str(tmp_path / "dist"), "--logLevel", "error"], cwd=STUDIO, check=True, timeout=120)
    given = {"api": str(control.http.base_url).removesuffix("/api/"), "cookie": "; ".join(f"{k}={v}" for k, v in control.http.cookies.items()),
             "origin": ORIGIN, "dist": str(tmp_path / "dist"), "slug": SLUG + "theo-mau", "templates": env["TEMPLATES_DIR"], "shots": str(tmp_path)}
    try:
        r = subprocess.run(["node", str(REPO / "tests/e2e/walk-template.mjs"), json.dumps(given)], capture_output=True, text=True, timeout=120)
    finally:
        Path(env["TEMPLATES_DIR"], "ban-le/2.json").unlink(missing_ok=True)
    assert r.returncode == 0, f"{r.stdout}{r.stderr}ảnh ở {tmp_path}"
