"""Từ nút mời ở Studio tới màn hình của nhân viên, đi qua nginx của bản chạy thật."""
import json
import time
import uuid

import httpx
import pytest
from login.second_step import code_at

from .harness import container, docker, project
from .test_numbers import open_shop

pytestmark = pytest.mark.e2e
PASSWORD = "mat-khau-thu-dai"
REP = {"role_id": "role_sales_rep", "org_unit_id": "ou_trade_sales"}

HEAD = {"role_id": "role_dept_head", "org_unit_id": "ou_trade_sales"}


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


def until(look, seconds=40, show=lambda: ""):
    give_up = time.monotonic() + seconds
    while time.monotonic() < give_up:
        if got := look():
            return got
        time.sleep(0.5)
    raise AssertionError(f"chờ mãi không thấy {show()}")


def order_through_two_people(sale: httpx.Client, head: httpx.Client):
    """Lan gửi đơn chiết khấu 8%, trưởng phòng duyệt, kho báo giao xong: đơn hiện ở "Đơn của tôi", hồ sơ hoàn tất."""
    data = {"customer_id": good(sale.get("/api/pick/customer_id"))[0]["id"], "items": [{"product_id": good(sale.get("/api/pick/product_id?q=mẫu b"))[0]["id"], "quantity": 1}], "discount": 8}
    assert good(sale.get("/api/me/menu"))["views"]["view_quick_order"]["methods"][0]["cannot"] is None
    form = "/api/views/view_quick_order/methods/create"
    assert good(sale.post(f"{form}/preview", json={"org_unit_id": REP["org_unit_id"], "data": data}))["approval"] == "Trưởng phòng"
    run = good(sale.post(form, json={"request_id": str(uuid.uuid4()), "org_unit_id": REP["org_unit_id"], "data": data}))["run_id"]
    [ask] = until(lambda: good(head.get("/api/work"))["approvals"])
    assert sale.post(f"/api/approvals/{ask['id']}", json={"decision": "approved"}).status_code == 409  # không tự duyệt
    assert head.post(f"/api/approvals/{ask['id']}", json={"decision": "approved"}).status_code == 204
    until(lambda: good(sale.get(f"/api/runs/{run}"))["can_pretend"])
    orders = good(sale.get("/api/views/view_my_orders/blocks/list"))["rows"]
    assert 1_104_000 in {r["amount"] for r in orders}
    assert sale.post(f"/api/runs/{run}/pretend").status_code == 204
    until(lambda: good(sale.get(f"/api/runs/{run}"))["status"] == "done")
    story = " | ".join(x["text"] for x in good(sale.get(f"/api/runs/{run}"))["lines"])
    assert "chạy bước “" in story and "sales." not in story and "inventory." not in story
    assert "đã giao và xuất hóa đơn" in good(sale.get("/api/work"))["notices"][0]["text"]


def ask_ai(sale: httpx.Client):
    """Chưa có khóa nên model giả trả lời. Thẻ chỉ thành hồ sơ khi người bấm."""
    customer = good(sale.get("/api/pick/customer_id"))[0]
    asked = good(sale.post("/api/ai/ask", json={"text": "Lập đơn nhân viên nhập tay cho @X: 1 MAU-02 chiết khấu 2%", "mentions": [{"text": "@X", "key": "customer_id", "id": customer["id"]}]}))
    path = f"/api/ai/conversations/{asked['conversation_id']}"
    until(lambda: not good(sale.get(path))["running"])
    [turn] = good(sale.get(path))["turns"]
    [card] = turn["cards"]
    assert turn["fake"] and card["input"][0]["value"] == customer["name"], turn
    assert card["input"][1]["value"][0]["quantity"] == 1, card
    run = good(sale.post(f"/api/ai/cards/{card['id']}", json={"yes": True}))["run_id"]
    until(lambda: good(sale.get(f"/api/runs/{run}"))["can_pretend"], show=lambda: sale.get(f"/api/runs/{run}").text)  # không quá 5% nên chạy thẳng tới bước chờ giao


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

    def staff(email: str, trial: bool, role: dict = REP) -> httpx.Client:
        made = good(boss.post("/api/people", json={"email": email, "name": "Lan", "trial": trial, "roles": [role]}))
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

    order_through_two_people(trial, staff("truong-phong@example.vn", True, HEAD))

    # Luồng ghi vào Odoo bằng khóa mà trang Kết nối đã lưu, nên worker phải mở được cùng một khóa mã hóa.
    keys = set()
    for service in ("api", "worker"):
        mounts = json.loads(docker("inspect", "-f", "{{json .Mounts}}", container(project(shop.slug), service)))
        assert [m["Type"] for m in mounts if m["Destination"] == "/secrets"] == ["volume"]
        keys.add(docker("exec", container(project(shop.slug), service), "sha256sum", "/secrets/instance.key"))
    assert len(keys) == 1

    ask_ai(trial)
    refused = real.post("/api/ai/ask", json={"text": "tồn kho"})
    assert refused.status_code == 409 and "chưa được bật" in refused.text
    # Cổng AI không có mật khẩu database, không gắn khóa dịch mã, và không mở ra ngoài.
    [seen] = json.loads(docker("inspect", container(project(shop.slug), "ai-gateway")))
    assert [m["Destination"] for m in seen["Mounts"]] == ["/ai-secrets"] and not seen["HostConfig"]["PortBindings"]
    assert not any(e.startswith("DATABASE_URL") or "postgresql" in e or "PASSWORD" in e for e in seen["Config"]["Env"])
    for service in ("api", "worker"):
        assert "/ai-secrets" not in docker("inspect", "-f", "{{json .Mounts}}", container(project(shop.slug), service))
