"""Đổi con số, nạp file và nâng cấp trên bản chạy thật, đi đúng đường của người dùng."""
import json
import subprocess
from urllib.parse import quote

import httpx
import pytest

from .harness import REPO, SLUG, container, docker, press, project, psql, wait_idle, wait_until

pytestmark = pytest.mark.e2e
SERVICES = ("db", "api", "temporal", "worker", "ai-gateway", "web", "backup")
ASKS = "cần Trưởng phòng duyệt"
DEBTS = "Danh sách công nợ,,\nMã khách,Số tiền còn nợ,Hạn mức nợ\nDL-01,90.000.000,100.000.000\nDL-02,0,1.000.000.000\n"


class Shop:
    """Một doanh nghiệp trên Studio, nhìn từ phía một tài khoản."""

    def __init__(self, http: httpx.Client, slug: str):
        self.http, self.slug = http, slug

    def call(self, method: str, path: str, status: int = 200, **body):
        r = self.http.request(method, f"/businesses/{self.slug}/{path}", json=body or None, timeout=60)
        assert r.status_code == status, r.text
        return r.json()

    def publish(self) -> None:
        self.call("POST", "publish", 202)
        inst = wait_idle(self, self.slug)  # chỉ cần `http`, như `control`
        assert (inst["status"], inst["status_reason"]) == ("running", None)

    def trial(self, discount: float, **more) -> str:
        got = self.call("POST", "trial", workflow_id="wf_quick_order", values={"discount": discount}, **more)
        return got["status"] + "\n" + "\n".join(x["text"] for x in got["lines"])

    def number(self, param: str) -> dict:
        return next(p for p in self.call("GET", "config")["state"]["params"] if p["param"] == param)

    def debts(self) -> dict:
        """Lần nạp công nợ gần nhất."""
        return next(f for f in self.call("GET", "files")["files"] if f["entity"] == "receivable")["loads"][0]

    def boxes(self) -> dict[str, str]:
        return {s: docker("inspect", "-f", "{{.Id}} {{.State.StartedAt}}", container(project(self.slug), s)) for s in SERVICES}


def open_shop(control, name: str, change=lambda doc: None) -> Shop:
    shop = Shop(control.http, SLUG + name)
    assert control.http.post("/businesses", json={"name": f"Công ty {shop.slug}", "slug": shop.slug, "business_types": ["wholesale"],
                                                  "modules": ["sales"]}).status_code == 201
    draft = shop.call("POST", "design/example", revision=1)
    doc = shop.call("GET", "design/file")
    change(doc)
    shop.call("PUT", "design/file", revision=draft["revision"], doc=doc)
    shop.publish()
    return shop


@pytest.fixture
def colleague(control, env):
    """Tài khoản thứ hai, đặt mật khẩu bằng đường dẫn như người thật."""
    made = control.http.post("/users", json={"email": "binh@example.vn", "name": "Bình", "is_admin": True})
    assert made.status_code == 201, made.text
    http = httpx.Client(base_url=control.http.base_url, headers=control.http.headers, timeout=40)
    token = made.json()["link"].rsplit("/", 1)[1]
    http.post("/password", json={"token": token, "password": env["TEST_PASSWORD"]}).raise_for_status()
    yield http
    http.close()


def debts_from_a_file(doc: dict) -> None:
    doc["module_instances"]["mi_kt1"]["data"]["receivable"] = {"mode": "synced", "every": "1d", "master": True, "system_id": "sys_5"}
    for fact in ("debt", "credit_limit"):
        doc["rules"]["rule_credit_limit"]["facts"][fact]["max_age"] = "2d"


@pytest.mark.xdist_group("e2e-numbers")
def test_number_file_and_restore(control, worker, colleague):
    shop = open_shop(control, "numbers", debts_from_a_file)
    before = shop.boxes()

    # Chưa nạp file thì quy tắc nợ chặn, không coi như khách không nợ.
    assert "chưa nạp" in shop.trial(3, customer_id="DL-02").lower()
    link = shop.call("POST", "files/link", system_id="sys_5", entity="receivable")
    page, token = link["url"].split("#")
    shown = httpx.get(page)
    assert shown.status_code == 200 and "no-store" in shown.headers["cache-control"] and "default-src 'none'" in shown.headers["content-security-policy"]
    upload = httpx.Client(base_url=page.rsplit("/", 1)[0] + "/api/uploads", headers={"X-Upload-Token": token}, timeout=30)
    checked = upload.post("/check", content=DEBTS.encode(), headers={"X-File-Name": quote("công nợ.csv")})
    assert checked.status_code == 200 and (checked.json()["rows"], checked.json()["error_count"]) == (2, 0), checked.text
    assert upload.post("/accept", json={"load_id": checked.json()["load_id"]}).status_code == 200
    assert upload.get("/target").status_code == 403  # dùng một lần
    load = shop.debts()
    assert (load["rows"], load["loaded_by"], load["current"]) == (2, "admin@example.vn", True)

    # Khách sát hạn mức: đơn 30 triệu phải có Giám đốc.
    assert "Giám đốc" in shop.trial(3, customer_id="DL-01")
    story = shop.trial(6, customer_id="DL-02")
    assert story.startswith("done") and ASKS in story and "Giám đốc" not in story

    # Hai người đổi mức tự duyệt từ 5 thành 7.
    asked = shop.call("POST", "config", changes=[{"param": "self_approve_max", "value": 7}], reason="Khuyến mãi", base=0)
    no = asked["state"]["versions"][0]["no"]
    assert asked["state"]["versions"][0]["status"] == "waiting" and ASKS in shop.trial(6, customer_id="DL-02")
    shop.call("POST", f"config/{no}/decision", 409, approve=True, note="")
    Shop(colleague, shop.slug).call("POST", f"config/{no}/decision", approve=True, note="")
    story = shop.trial(6, customer_id="DL-02")
    assert story.startswith("done") and ASKS not in story and f"cấu hình số {no}" in story
    assert shop.boxes() == before  # không dựng lại container nào

    # Khôi phục thì con số quay về lúc sao lưu.
    saved = docker("exec", container(project(shop.slug), "backup"), "backup.sh", "now").rsplit("/", 1)[1]
    shop.call("POST", "config", changes=[{"param": "big_order", "value": 300_000_000}], reason="Thử", base=no)
    assert shop.number("big_order")["value"] == 300_000_000
    press(control, shop.slug, "restore", backup=saved, confirm_name=f"Công ty {shop.slug}")
    inst = wait_idle(control, shop.slug)
    assert (inst["status"], inst["status_reason"]) == ("running", None)
    assert (shop.number("big_order")["value"], shop.number("self_approve_max")["value"]) == (200_000_000, 7)
    assert shop.debts()["rows"] == 2
    assert "duty_debt_file" in {d["duty_id"] for d in shop.call("GET", "schedule")["state"]["duties"]}


@pytest.fixture(scope="session")
def old_images(tmp_path_factory):
    """Image 0.5.0 đóng gói từ đúng mã nguồn của tag, để thử nâng cấp từ bản đang chạy ở khách."""
    if docker("images", "-q", "agentic/instance-api:0.5.0") and docker("images", "-q", "agentic/instance-web:0.5.0"):
        return
    src = tmp_path_factory.mktemp("v0.5.0")
    archive = subprocess.run(["git", "archive", "v0.5.0"], cwd=REPO, capture_output=True, check=True).stdout
    subprocess.run(["tar", "x", "-C", str(src)], input=archive, check=True)
    subprocess.run([str(src / "bundle/build.sh"), "0.5.0"], check=True, capture_output=True)


DESK = """
import asyncio, json, os, sys, uuid
from datetime import UTC, datetime
from temporalio.client import Client
from engine.desk import Desk
from engine.worker import open_database

async def main():
    desk = Desk(open_database(os.environ["DATABASE_URL"]), await Client.connect(os.environ["TEMPORAL_ADDRESS"]))
    print(json.dumps(await work(desk)))

%s
asyncio.run(main())
"""
START = """
async def work(desk):
    items = [{"product_id": "THU-1", "quantity": 2}]
    return await desk.start("wf_quick_order", "thu:role_sales_rep:ou_trade_sales", "ou_trade_sales",
                            {"customer_id": "KHACH-THU", "items": items, "discount": 8}, str(uuid.uuid4()))
"""
APPROVE = """
async def work(desk):
    await desk.decide("%s", "thu:role_dept_head:ou_trade_sales", "approved")
"""
DELIVER = """
async def work(desk):
    await desk.receive_event(str(uuid.uuid4()), "inventory.delivered", "mi_kho1", %s, datetime.now(UTC))
"""


@pytest.mark.xdist_group("e2e-from-050")
def test_upgrade_from_050_with_a_run_in_progress(control, worker, old_images):
    control.ship("0.5.0")
    old = json.loads(subprocess.run(["git", "show", "v0.5.0:schemas/blueprint/v1/examples/minh-phat.json"], cwd=REPO, capture_output=True, check=True).stdout)
    shop = open_shop(control, "from-050", lambda doc: doc.update(old | {"business": doc["business"]}))
    name = project(shop.slug)

    def desk(work: str):
        r = subprocess.run(["docker", "exec", "-i", container(name, "worker"), "python", "-"], input=DESK % work, capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-2000:]
        return json.loads(r.stdout.splitlines()[-1])

    def wait_sql(sql: str) -> str:
        wait_until(lambda: psql(name, sql), timeout=60, every=0.5)
        return psql(name, sql)

    assert shop.trial(3).startswith("done")  # nạp người thử và hàng thử
    assert "Nâng cấp" in shop.call("POST", "admin-link", 409, email="thu@example.vn", name="Thu")["detail"]
    run_id = desk(START)
    approval = wait_sql(f"SELECT id FROM runtime.approval WHERE run_id = '{run_id}' AND status = 'open'")

    control.ship("test")
    press(control, shop.slug, "upgrade")
    inst = wait_idle(control, shop.slug)
    assert (inst["status"], inst["bundle_version"], inst["status_reason"]) == ("running", "test", None)
    assert shop.number("self_approve_max")["value"] == 5
    assert shop.call("POST", "admin-link", email="thu@example.vn", name="Thu")["hours"] == 72

    desk(APPROVE % approval)
    match = wait_sql(f"SELECT match FROM runtime.event_wait WHERE run_id = '{run_id}' AND seen_at IS NULL")
    desk(DELIVER % match)
    wait_sql(f"SELECT 1 FROM runtime.workflow_run WHERE id = '{run_id}' AND status = 'done'")
    assert "cấu hình số" not in shop.trial(8) and shop.trial(3).startswith("done")
