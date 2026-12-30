"""Từ nút mời ở Studio tới màn hình của nhân viên, đi qua nginx của bản chạy thật."""
import json
import time

import httpx
import pytest
from login.second_step import code_at

from .harness import container, docker, project
from .test_numbers import open_shop

pytestmark = pytest.mark.e2e
PASSWORD = "mat-khau-thu-dai"
REP = {"role_id": "role_sales_rep", "org_unit_id": "ou_trade_sales"}


@pytest.fixture
def browser():
    opened = []

    def new(site: str) -> httpx.Client:
        opened.append(httpx.Client(base_url=site, headers={"Origin": site}, timeout=40))
        return opened[-1]

    yield new
    for b in opened:
        b.close()


def good(r: httpx.Response):
    assert r.status_code < 300, f"{r.status_code} {r.text}"
    return r.json()


def test_from_invite_to_screen(control, worker, browser):
    shop = open_shop(control, "man-hinh")
    link = shop.call("POST", "admin-link", email="thu@example.vn", name="Chị Thu")["link"]
    site, token = link.split("/#/dat-mat-khau/")

    page = httpx.get(site)
    assert "Công ty" in page.text and "frame-ancestors" in page.headers["content-security-policy"]
    script = page.text.split('src="', 1)[1].split('"', 1)[0]
    assert httpx.get(site + script).headers["content-type"].split(";")[0] in {"text/javascript", "application/javascript"}

    boss = browser(site)
    assert boss.get("/api/people").status_code == 401
    assert good(boss.post("/api/password", json={"token": token, "password": PASSWORD}))["next"] == "setup"
    assert boss.get("/api/people").status_code in {401, 403}  # chưa xong bước hai thì chưa vào được
    setup = good(boss.post("/api/second-step/setup"))
    code = code_at(setup["secret"], int(time.time()) // 30)
    assert good(boss.post("/api/second-step", json={"held": setup["held"], "code": code}))["next"] is None

    def staff(email: str, trial: bool) -> httpx.Client:
        made = good(boss.post("/api/people", json={"email": email, "name": "Lan", "trial": trial, "roles": [REP]}))
        b = browser(site)
        good(b.post("/api/password", json={"token": made["token"], "password": PASSWORD}))
        return b

    def first_table(b: httpx.Client) -> httpx.Response:
        view = good(b.get("/api/me/menu"))["views"]["view_my_orders"]
        block = next(b["key"] for b in view["blocks"] if b["kind"] == "table")
        return b.get(f"/api/views/view_my_orders/blocks/{block}", params={"filters": json.dumps({})})

    trial, real = staff("thu-nghiem@example.vn", True), staff("lan@example.vn", False)
    seen = good(first_table(trial))
    assert seen["rows"] and seen["sample"]
    refused = first_table(real)
    assert good(refused)["rows"] == [] and "Chưa có kết nối tới" in refused.text
    assert trial.get("/api/people").status_code == 403

    mounts = json.loads(docker("inspect", "-f", "{{json .Mounts}}", container(project(shop.slug), "api")))
    assert [m["Type"] for m in mounts if m["Destination"] == "/secrets"] == ["volume"]
