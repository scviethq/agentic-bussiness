"""Gửi biểu mẫu, duyệt, xem hồ sơ, đi qua đường HTTP. Luồng thật chạy ở tests/e2e/test_workspace.py."""
import json
import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
import sqlalchemy as sa

from .test_people import REP, add, app, boss, browser, empty, invite, released  # noqa: F401

HEAD = {"role_id": "role_dept_head", "org_unit_id": "ou_trade_sales"}
FORM = "/api/views/view_quick_order/methods/create"


class Quiet:
    """Temporal nhận lệnh nhưng không chạy gì."""

    async def start_workflow(self, *a, **k):
        return None

    def get_workflow_handle(self, *_):
        return self

    async def signal(self, *a, **k):
        return None


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    from engine.desk import Desk

    async def desk(state):
        return Desk(state.engine, Quiet())

    monkeypatch.setattr("instance_api.work_api._desk", desk)


@pytest.fixture
def lan(boss, browser, released):  # noqa: F811
    return add(boss, browser, trial=True, roles=[REP])[0]


def order(b, **more):
    customer, product = b.get("/api/pick/customer_id").json()[0], b.get("/api/pick/product_id", params={"q": "mẫu c"}).json()[0]
    return {"request_id": str(uuid.uuid4()), "org_unit_id": "ou_trade_sales",
            "data": {"customer_id": customer["id"], "items": [{"product_id": product["id"], "quantity": 2}], "discount": 0}} | more


def test_trial_account_gets_a_form_it_can_send(lan):
    [send] = lan.get("/api/me/menu").json()["views"]["view_quick_order"]["methods"]
    assert send["cannot"] is None and [f["key"] for f in send["fields"]] == ["customer_id", "items", "discount"]


def test_send_once(lan, engine):
    body = order(lan)
    first, again = lan.post(FORM, json=body), lan.post(FORM, json=body)
    assert first.status_code == 200 and first.json() == again.json()
    run = lan.get(f"/api/runs/{first.json()['run_id']}").json()
    assert (run["title"], run["requester"], run["sample"]) == ("Đơn nhân viên nhập tay", "Lan", True)
    assert [x["value"] for x in run["input"]][1] == [{"name": "Hàng mẫu C", "quantity": 2}]
    assert [r["id"] for r in lan.get("/api/work").json()["mine"]] == [first.json()["run_id"]]
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM runtime.workflow_run")).scalar_one() == 1


def test_preview(lan):
    body = order(lan)
    assert lan.post(f"{FORM}/preview", json=body).json() == {"figures": [{"label": "Tính giá trị đơn", "type": "money", "value": 5_600_000}], "approval": None, "problem": None}


def test_strangers_see_nothing(lan, boss, browser):  # noqa: F811
    run_id = lan.post(FORM, json=order(lan)).json()["run_id"]
    other, _ = add(boss, browser, "nam@example.vn", trial=True, roles=[REP])
    head, _ = add(boss, browser, "binh@example.vn", roles=[HEAD])  # người thật không thấy hồ sơ thử
    for b in (other, head, boss):
        assert b.get(f"/api/runs/{run_id}").status_code == 404
        assert b.post(f"/api/runs/{run_id}/cancel", json={"reason": "x"}).status_code == 404
    assert lan.get(f"/api/runs/{uuid.uuid4()}").status_code == 404 and lan.get("/api/runs/x").status_code == 422
    assert boss.get("/api/pick/customer_id").status_code == 403  # quản trị không kèm quyền xem số liệu
    assert boss.post(FORM, json=order(lan)).status_code == 409
    assert lan.post(f"/api/approvals/{uuid.uuid4()}", json={"decision": "approved"}).status_code == 409
    assert lan.post(f"/api/tasks/{uuid.uuid4()}", json={"data": {}}).status_code == 409


def test_real_person_cannot_send_yet(boss, browser, released, lan):  # noqa: F811
    real, _ = add(boss, browser, "that@example.vn", roles=[REP])
    [send] = real.get("/api/me/menu").json()["views"]["view_quick_order"]["methods"]
    assert "Chưa ghi được vào" in send["cannot"]
    refused = real.post(FORM, json=order(lan))
    assert refused.status_code == 409 and "Chưa ghi được vào" in refused.json()["detail"]


def test_cancel_and_bad_input(lan):
    run_id = lan.post(FORM, json=order(lan)).json()["run_id"]
    assert lan.post(f"/api/runs/{run_id}/cancel", json={"reason": " "}).status_code == 409
    assert lan.post(f"/api/runs/{run_id}/cancel", json={"reason": "Nhập nhầm"}).status_code == 204
    assert lan.get(f"/api/runs/{run_id}").json()["cancelling"]
    assert lan.post(f"/api/runs/{run_id}/pretend").status_code == 409
    bad = order(lan)
    bad["data"]["discount"] = 120
    assert "từ 0 đến 100" in lan.post(FORM, json=bad).json()["detail"]
    assert lan.post(FORM, json=order(lan) | {"data": {"x": "a" * 6000}}).status_code == 422


def test_other_site_cannot_post(lan):
    assert lan.post(FORM, json=order(lan), headers={"origin": "https://khac.example.vn"}).status_code == 403


def test_delegation(boss, browser, released):  # noqa: F811
    head, _ = add(boss, browser, "binh@example.vn", trial=True, roles=[HEAD])
    _, nam = add(boss, browser, "nam@example.vn", trial=True, roles=[REP])
    add(boss, browser, "that@example.vn", roles=[REP])
    page = head.get("/api/delegations").json()
    assert [r["name"] for r in page["roles"]] == ["Trưởng phòng, Phòng Kinh doanh"] and [p["id"] for p in page["people"]] == [nam]
    today = date.today()
    ask = {"to_user": nam, **HEAD, "first_day": str(today), "last_day": str(today + timedelta(days=2))}
    assert head.post("/api/delegations", json=ask).status_code == 204
    [row] = head.get("/api/delegations").json()["current"]
    assert row["mine"] and head.delete(f"/api/delegations/{row['id']}").status_code == 204
    assert head.get("/api/delegations").json()["current"] == []


def test_counts_before_any_release(boss, browser):  # noqa: F811
    b, _ = add(boss, browser)
    assert b.get("/api/work/counts").json() == {"tasks": 0, "approvals": 0, "notices": 0}


PLANNER = {"role_id": "role_planner", "org_unit_id": "ou_group"}
MOVE = "/api/views/view_schedule/methods/move/write"


def waiting_job(b):
    rows = b.get("/api/views/view_schedule/blocks/plan", params={"filters": json.dumps({"week": [str(date.today()), str(date.today() + timedelta(days=14))]})}).json()["rows"]
    return next(r for r in rows if r["status"] == "waiting")


def moved(row, **more):
    start = (datetime.now(UTC) + timedelta(days=3)).replace(microsecond=0).isoformat()
    return {"request_id": str(uuid.uuid4()), "data": {"job_id": row["id"], "machine_id": "Máy sơn 3", "planned_start": start} | more}


def test_move_a_job(boss, browser, released, engine):  # noqa: F811
    planner, _ = add(boss, browser, trial=True, roles=[PLANNER])
    [move] = [m for m in planner.get("/api/me/menu").json()["views"]["view_schedule"]["methods"] if m["kind"] == "write"]
    assert (move["event"], move["cannot"]) == ("drag", None) and [(f["key"], f["label"], f["type"]) for f in move["fields"]] == [("machine_id", "Máy", "string"), ("planned_start", "Bắt đầu", "datetime")]
    row = waiting_job(planner)
    body = moved(row)
    for _ in range(2):  # bấm hai lần
        r = planner.post(MOVE, json=body)
        assert r.status_code == 204, r.text
    after = next(r for r in planner.get("/api/views/view_job_board/blocks/board").json()["rows"] if r["id"] == row["id"])
    assert after["machine_name"] == "Máy sơn 3" and datetime.fromisoformat(after["planned_start"]) == datetime.fromisoformat(body["data"]["planned_start"])
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM runtime.tool_call WHERE wrote")).scalar_one() == 1
        assert c.execute(sa.text("SELECT count(*) FROM audit.entry WHERE action = 'tool.write'")).scalar_one() == 1


def test_moves_the_server_turns_down(boss, browser, released, lan):  # noqa: F811
    planner, _ = add(boss, browser, "ke@example.vn", trial=True, roles=[PLANNER])
    row = waiting_job(planner)
    said = lambda b, body, where=MOVE: (r := b.post(where, json=body), r.status_code, r.json().get("detail", ""))[1:]
    assert said(planner, moved(row, planned_start="2020-01-01T08:00:00+07:00")) == (409, f"Giờ bắt đầu mới của lệnh {row['job_code']} đã qua")
    assert said(planner, moved(row, planned_start="mai"))[1] == "Bắt đầu phải là ngày và giờ"
    assert said(planner, moved(row, tool="sales.cancel_order"))[1] == "Không có ô tool"
    assert said(lan, moved(row)) == (409, "Bạn không có thao tác này")  # nhân viên kinh doanh
    assert said(planner, moved(row), MOVE.replace("move", "propose"))[0] == 409  # nút khác loại
    real, _ = add(boss, browser, "that@example.vn", roles=[PLANNER])
    assert "Chưa ghi được vào" in said(real, moved(row))[1]
