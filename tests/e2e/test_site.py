"""Server của khách, chạy thật: file cài thật, trạm thật, và máy thứ hai dựng lại từ bản sao lưu đầy đủ.

Cần image agentic/site-agent:test: deploy/studio/build.sh test. Chạy: uv run pytest tests/e2e/test_site.py -m e2e -q
"""
import json
import os
import re
import subprocess
import time

import httpx
import pytest
from login.second_step import code_at

from .company_login import CLIENT, SECRET, CompanyLogin
from .harness import REPO, SLUG, WORKER, container, docker, free_port, press, project, psql, wait_idle, wait_until

pytestmark = [pytest.mark.e2e, pytest.mark.xdist_group("e2e-site")]
SITE = f"site-{WORKER}"


class Machine:
    """Một server của khách. Các máy trong test dùng chung Docker, nên chỉ một máy được sống tại một thời điểm."""

    def __init__(self, folder, control, backups):
        self.home, self.control, self.backups = folder / "agentic", control, backups
        self.env = {**os.environ, "AGENTIC_HOME": str(self.home), "AGENTIC_IMAGE": "agentic/site-agent:test", "AGENTIC_PROJECT": SITE,
                    "AGENTIC_BIN": str(folder / "bin"), "AGENTIC_STUDIO": f"http://host.docker.internal:{control.http.base_url.port}"}
        self.command = folder / "bin" / "agentic"

    def install(self, slug: str, *extra: str) -> str:
        code = self.control.http.post(f"/businesses/{slug}/site/install").json()["command"].split()[-1]
        script = self.control.http.get("/site/install.sh").text
        r = subprocess.run(["sh", "-s", "--", code, "--sao-luu", str(self.backups), *extra], input=script, env=self.env, capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        wait_until(lambda: self.control.http.get(f"/businesses/{slug}").json()["instance"]["site"]["connected"], timeout=60)
        return r.stdout

    def run(self, *args: str, given: str = "") -> str:
        r = subprocess.run([str(self.command), *args], input=given, capture_output=True, text=True, env=self.env)
        assert r.returncode == 0, r.stdout + r.stderr + self.log()
        return r.stdout

    def log(self) -> str:
        return subprocess.run(["docker", "compose", "-p", SITE, "logs", "--no-log-prefix", "--tail", "60"], capture_output=True, text=True).stdout

    def burn(self, name: str) -> None:
        """Máy hỏng hẳn: mất mọi container, volume và file."""
        for p in (name, SITE):
            docker("compose", "-p", p, "down", "-v", "--remove-orphans", check=False)
        if self.home.exists():
            docker("run", "--rm", "--entrypoint", "sh", "-v", f"{self.home}:/x", "agentic/site-agent:test", "-c", "rm -rf /x/* /x/.[!.]*")


def enter_with_the_company_account(control, slug, site, shots):
    """Hệ thống đăng nhập nằm trong mạng của khách: địa chỉ nội bộ, http. Trên server dùng chung thì bị chặn."""
    company = CompanyLogin("lan@example.vn")
    token = control.http.post(f"/businesses/{slug}/admin-link", json={"email": "thu@example.vn", "name": "Chị Thu"}).json()["link"].rsplit("/", 1)[1]
    with httpx.Client(base_url=site, headers={"Origin": site}, verify=False, timeout=40) as boss:
        def good(r):
            assert r.status_code < 300, r.text
            return r.json()

        try:
            good(boss.post("/api/password", json={"token": token, "password": "mat-khau-thu-dai"}))
            setup = good(boss.post("/api/second-step/setup"))
            good(boss.post("/api/second-step", json={"held": setup["held"], "code": code_at(setup["secret"], int(time.time()) // 30)}))
            good(boss.post("/api/people", json={"email": "lan@example.vn", "name": "Lan", "roles": []}))
            told = good(boss.put("/api/sso/setup", json={"kind": "other", "place": company.issuer, "client_id": CLIENT, "secret": SECRET}))
            assert told["back"] == f"{site}/api/sso/callback"
            r = subprocess.run(["node", str(REPO / "tests/e2e/company-login.mjs"), json.dumps({"site": site, "name": "Lan", "shots": str(shots)})], capture_output=True, text=True, timeout=120)
            assert r.returncode == 0, f"{r.stdout}{r.stderr}ảnh ở {shots}, {boss.get('/api/sso/setup').text}"
            assert good(boss.post("/api/sso/required", json={"on": True}))["linked"] == 1
        finally:
            company.close()


def test_business_on_the_customers_own_server(control, worker, next_images, tmp_path):
    slug = SLUG + "khach"
    name, port = project(slug), free_port()
    page = httpx.Client(base_url=f"https://localhost:{port}", verify=False, timeout=10)
    (tmp_path / "nas").mkdir()
    first, second = (Machine(tmp_path / m, control, tmp_path / "nas") for m in ("may-1", "may-2"))
    r = control.http.post("/businesses", json={"name": "Công ty Khách", "slug": slug, "business_types": ["wholesale"], "modules": ["sales", "inventory"],
                                               "site": {"address": str(page.base_url).rstrip("/"), "in_vietnam": True}})
    assert r.status_code == 201, r.text
    assert control.http.post(f"/businesses/{slug}/publish").status_code == 409  # chưa cài
    try:
        recovery_key = re.search(r"AGE-SECRET-KEY-1\w+", first.install(slug))[0]
        assert control.http.post(f"/businesses/{slug}/publish").status_code == 202
        assert (state := wait_idle(control, slug))["status"] == "running", (state["status_reason"], first.log())

        # Trang mở qua cổng trang; đường gửi lệnh nội bộ thì không. Ngoài cổng đó ra không dịch vụ nào mở cổng.
        health = page.get("/api/health").json()
        assert health["release_version"] == 1 and health["bundle_version"] == "test"
        assert page.post("/internal/release", json={}).status_code == 404
        opened = docker("ps", "--filter", f"label=com.docker.compose.project={name}", "--format", "{{.Ports}}")
        assert "->" not in opened

        enter_with_the_company_account(control, slug, str(page.base_url).rstrip("/"), tmp_path)

        # Đổi khóa mã hóa từ Studio: cả hai tiến trình dùng khóa mới, khóa đăng nhập công ty vẫn mở được.
        secret = lambda: docker("exec", container(name, "worker"), "cat", "/secrets/instance.key")
        before = secret(), psql(name, "SELECT secret_sealed FROM registry.sso")
        r = control.http.post(f"/businesses/{slug}/key")
        assert r.status_code == 200 and r.json()["resealed"] >= 2, r.text  # khóa của công ty, và xác thực hai bước của quản trị
        assert secret() != before[0] and psql(name, "SELECT secret_sealed FROM registry.sso") != before[1]
        assert page.get("/api/sso").json()["on"] is True

        psql(name, "CREATE TABLE cua_khach AS SELECT 'còn'::text v")
        assert "đang chạy" in first.run("status")

        # Nâng cấp hỏng thì lùi, nâng bản tốt thì lên.
        control.ship("next-broken")
        press(control, slug, "upgrade")
        state = wait_idle(control, slug, 500)
        assert state["status"] == "running" and state["bundle_version"] == "test" and "đã lùi về test" in state["status_reason"]
        control.ship("next")
        press(control, slug, "upgrade")
        assert wait_idle(control, slug)["bundle_version"] == "next", first.log()
        assert page.get("/api/health").json()["bundle_version"] == "next"

        # Khôi phục ngay trên server, không cần Studio.
        backups = control.http.get(f"/businesses/{slug}/backups").json()
        assert backups and first.run("backups").split()[0] == backups[0]["name"]
        psql(name, "UPDATE cua_khach SET v = 'nhập nhầm'")
        first.run("restore", backups[0]["name"], "--yes")
        assert psql(name, "SELECT v FROM cua_khach") == "còn"

        # Máy cháy. Máy mới cài bằng lệnh mới, rồi dựng lại từ file trong thư mục sao lưu.
        key_before = docker("exec", container(name, "api"), "cat", "/secrets/instance.key")
        first.run("export")
        first.burn(name)
        file = max((tmp_path / "nas").iterdir())  # trạm cũng tự ghi một bản mỗi ngày; lấy bản mới nhất
        assert b"cua_khach" not in file.read_bytes()
        assert "AGE-SECRET-KEY" in second.install(slug)
        second.run("import", file.name, given=recovery_key + "\n")
        assert psql(name, "SELECT v FROM cua_khach") == "còn"
        assert docker("exec", container(name, "api"), "cat", "/secrets/instance.key") == key_before
        assert page.get("/api/health").json()["release_version"] == 1
        assert page.get("/api/sso").json() == {"on": True, "kind": "other", "required": True}  # khóa ứng dụng còn mở được trên máy mới

        # Studio điều khiển được máy mới như cũ.
        press(control, slug, "pause")
        assert wait_idle(control, slug)["status"] == "paused"
        press(control, slug, "resume")
        assert wait_idle(control, slug)["status"] == "running"
        assert psql(name, "SELECT v FROM cua_khach") == "còn"
    finally:
        first.burn(name)
        second.burn(name)
