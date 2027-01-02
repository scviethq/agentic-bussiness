import json

import pytest
import sqlalchemy as sa
from blueprint import load_example

from control import design_api

DESIGN = "/api/businesses/duc-anh/design"


@pytest.fixture
def minh_phat():
    return load_example("minh-phat")


@pytest.fixture
def upload(client, business):
    def put(doc, revision=1):
        return client.put(f"{DESIGN}/file", json={"revision": revision, "doc": doc})

    return put


def draft(engine):
    with engine.connect() as c:
        return c.execute(sa.text("SELECT revision, schema_version, doc FROM design.draft")).one()


def test_new_business_has_no_blocking_error(client, business):
    d = client.get(DESIGN).json()
    assert d["revision"] == 1 and d["releases"] == [] and d["changes"] == [] and d["sources"] == "fake"
    assert [f for f in d["findings"] if f["blocking"]] == []


def test_upload_replaces_the_draft_and_keeps_the_name(client, upload, minh_phat, engine):
    r = upload(minh_phat)
    assert r.status_code == 200 and r.json()["revision"] == 2 and not [f for f in r.json()["findings"] if f["blocking"]]
    row = draft(engine)
    assert row.revision == 2 and row.doc["rules"] == minh_phat["rules"] and row.doc["business"]["name"] == "Công ty Đức Anh"
    with engine.connect() as c:
        actor, data = c.execute(sa.text("SELECT actor, data FROM audit.entry WHERE action = 'design.replaced'")).one()
    assert actor == "admin@example.vn" and data["revision"] == 2 and data["from"] == "file" and len(data["content_hash"]) == 64


def test_older_schema_is_upgraded(upload, engine):
    doc = draft(engine).doc | {"schema_version": "1.2"}
    assert upload(doc).status_code == 200 and draft(engine).schema_version == draft(engine).doc["schema_version"] == "1.3"


def test_broken_shape_is_refused_and_draft_kept(upload, minh_phat, engine):
    before = draft(engine)
    del minh_phat["org_units"]
    r = upload(minh_phat)
    assert r.status_code == 422 and "org_units" in json.dumps(r.json()["detail"]["problems"])
    assert draft(engine) == before


@pytest.mark.parametrize("doc", [{}, {"schema_version": "9.9"}, {"schema_version": "1.3", "business": "x"}])
def test_other_json_files_are_refused(upload, doc):
    r = upload(doc)
    assert r.status_code == 422 and r.json()["detail"]["message"]


@pytest.mark.parametrize("name", ["a\u0000b", "a\ud800b"])
def test_characters_the_database_cannot_hold(upload, client, minh_phat, name):
    minh_phat["org_units"]["ou_group"]["name"] = name
    r = client.put(f"{DESIGN}/file", content=json.dumps({"revision": 1, "doc": minh_phat}),
                   headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and "ký tự" in r.json()["detail"]["message"]


def test_wrong_design_is_still_saved_as_a_draft(upload, minh_phat, engine):
    minh_phat["params"]["self_approve_max"]["default"] = 8
    found = upload(minh_phat).json()["findings"]
    assert {f["code"] for f in found} == {"K25"} and found[0]["blocking"] and "Kịch bản" in found[0]["message"]
    assert draft(engine).revision == 2


def test_two_people_uploading(client, upload, minh_phat, engine):
    minh_phat["org_units"]["ou_group"]["name"] = "Của người trước"
    assert upload(minh_phat).status_code == 200
    minh_phat["org_units"]["ou_group"]["name"] = "Của người sau"
    r = upload(minh_phat)
    assert r.status_code == 409
    assert r.json()["detail"] == "Đã có người sửa bản thiết kế này. Hãy tải bản mới nhất xuống rồi sửa lại"
    assert draft(engine).doc["org_units"]["ou_group"]["name"] == "Của người trước"
    assert client.post(f"{DESIGN}/example", json={"revision": 1}).status_code == 409


def test_file_bigger_than_one_megabyte(upload, minh_phat):
    minh_phat["business"]["description"] = "x" * 1_100_000
    r = upload(minh_phat)
    assert r.status_code == 413 and "1 MB" in r.json()["detail"]


def test_download_then_upload_unchanged(client, upload, minh_phat):
    upload(minh_phat)
    r = client.get(f"{DESIGN}/file")
    assert r.headers["content-disposition"] == 'attachment; filename="duc-anh-ban-nhap.json"'
    assert "Đọc yêu cầu của đại lý" in r.text  # người mở ra đọc được
    assert upload(r.json(), revision=2).status_code == 200 and client.get(f"{DESIGN}/file").json() == r.json()


def test_example_replaces_the_draft(client, business, engine):
    r = client.post(f"{DESIGN}/example", json={"revision": 1})
    assert r.status_code == 200 and not [f for f in r.json()["findings"] if f["blocking"]]
    assert "wf_wholesale_order" in draft(engine).doc["workflows"] and draft(engine).doc["business"]["name"] == "Công ty Đức Anh"


def test_changes_are_against_the_running_release(client, upload, minh_phat, set_status, engine):
    upload(minh_phat)
    client.post("/api/businesses/duc-anh/publish")
    assert client.get(DESIGN).json()["changes"] == []  # chưa bản nào được nhận nên chưa có gì để so
    with engine.begin() as c:
        c.execute(sa.text("UPDATE design.deployment SET result = 'accepted v1'"))
    set_status("running")
    minh_phat["params"]["self_approve_max"]["default"] = 7
    d = upload(minh_phat, revision=2).json()
    assert d["changes"] == [{"section": "params", "name": "Mức chiết khấu tự duyệt", "kind": "changed",
                             "details": [{"where": "Mặc định", "before": "5", "after": "7"}], "more": 0}]
    [release] = d["releases"]
    assert (release["version"], release["created_by"], release["running"]) == (1, "admin@example.vn", True)
    old = client.get("/api/businesses/duc-anh/releases/1/file")
    assert old.json()["params"]["self_approve_max"]["default"] == 5
    assert old.headers["content-disposition"] == 'attachment; filename="duc-anh-ban-1.json"'
    assert client.get("/api/businesses/duc-anh/releases/2/file").status_code == 404


# ---- chạy thử

TRIAL = "/api/businesses/duc-anh/trial"
ORDER = {"workflow_id": "wf_quick_order", "values": {"discount": 6}}


@pytest.fixture
def running(client, upload, minh_phat, set_instance, engine):
    """Đang chạy bản 1 của Minh Phát, phần mềm 0.4.0."""
    upload(minh_phat)
    client.post("/api/businesses/duc-anh/publish")
    with engine.begin() as c:
        c.execute(sa.text("UPDATE design.deployment SET result = 'accepted v1'"))
    set_instance(status="running", operation=None, bundle_version="0.4.0")


def test_trial_offers_the_flows_of_the_running_release(client, running):
    client.post(f"{DESIGN}/example", json={"revision": 2})
    assert client.get(TRIAL).json() == {"available": True, "reason": None, "flows": [
        {"workflow_id": "wf_quick_order", "name": "Đơn nhân viên nhập tay", "fields": [
            {"name": "discount", "label": "Chiết khấu, ghi 0 nếu không có", "type": "percent", "required": True}]},
        {"workflow_id": "wf_plan_schedule", "name": "Xếp lịch sản xuất", "fields": []}], "customer_from_file": False}


def test_trial_needs_a_real_customer_when_debts_come_from_a_file(client, upload, minh_phat, engine):
    minh_phat["module_instances"]["mi_kt1"]["data"]["receivable"] = {"mode": "synced", "every": "1d", "master": True, "system_id": "sys_5"}
    upload(minh_phat)
    client.post("/api/businesses/duc-anh/publish")
    with engine.begin() as c:
        c.execute(sa.text("UPDATE design.deployment SET result = 'accepted v1'"))
    assert client.get(TRIAL).json()["customer_from_file"] is True


def test_trial(client, running, starter, instance_id, engine):
    r = client.post(TRIAL, json=ORDER)
    assert (r.status_code, r.json()) == (200, {"status": "done", "lines": [{"at": "2026-12-29T09:30:00Z", "step": None, "text": "Hồ sơ hoàn tất"}]})
    assert starter.trials == [(instance_id, "wf_quick_order", {"discount": 6})] and type(starter.trials[0][2]["discount"]) is int
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT data FROM audit.entry WHERE action = 'trial.run'")).scalar_one() == ORDER


@pytest.mark.parametrize("columns, why", [
    ({"status": "paused"}, "Bản chạy đang tạm dừng"), ({"status": "error"}, "Bản chạy đang bị lỗi"),
    ({"operation": "release"}, "thao tác khác"), ({"bundle_version": "0.3.0"}, "Nâng cấp")])
def test_trial_not_available(client, running, set_instance, starter, columns, why):
    set_instance(**columns)
    offer = client.get(TRIAL).json()
    assert offer["available"] is False and why in offer["reason"]
    r = client.post(TRIAL, json=ORDER)
    assert (r.status_code, r.json()["detail"]) == (409, offer["reason"]) and starter.trials == []


def test_trial_before_the_first_release(client, business):
    offer = client.get(TRIAL).json()
    assert offer["available"] is False and offer["flows"] == [] and "chưa phát hành" in offer["reason"]


def test_trial_of_a_design_without_flows(client, business, set_instance, engine):
    client.post("/api/businesses/duc-anh/publish")
    with engine.begin() as c:
        c.execute(sa.text("UPDATE design.deployment SET result = 'accepted v1'"))
    set_instance(status="running", operation=None, bundle_version="0.4.0")
    offer = client.get(TRIAL).json()
    assert offer["available"] is False and "chưa có luồng nào chạy thử được" in offer["reason"]


@pytest.mark.parametrize("body", [{"workflow_id": "wf_wholesale_order", "values": {}}, {"workflow_id": "wf_quick_order", "values": {"discount": "sáu"}},
                                  {"workflow_id": "wf_quick_order", "values": {"discount": 1e300}}])
def test_trial_wrong_request(client, running, starter, body):
    assert client.post(TRIAL, json=body).status_code == 422 and starter.trials == []


def test_trial_problem_is_shown(client, running, starter):
    from control.provisioning.starter import InstanceRefused

    starter.fail_with(InstanceRefused("Chiết khấu phải là số từ 0 đến 100"))
    r = client.post(TRIAL, json=ORDER)
    assert r.status_code == 503 and "Chiết khấu phải là số từ 0 đến 100" in r.json()["detail"]


def test_quoted_number_is_a_finding_and_can_be_corrected(client, upload, minh_phat):
    minh_phat["tests"]["test_discount_head"]["input"]["order_value"] = "40000000"
    r = upload(minh_phat)
    assert r.status_code == 200 and [f["code"] for f in r.json()["findings"] if f["blocking"]] == ["K25"]
    minh_phat["tests"]["test_discount_head"]["input"]["order_value"] = 40000000
    r = upload(minh_phat, revision=client.get(DESIGN).json()["revision"])
    assert r.status_code == 200 and not [f for f in r.json()["findings"] if f["blocking"]]


def test_a_check_that_crashes_does_not_lock_the_page(client, upload, minh_phat, monkeypatch):
    def broken(*_):
        raise RecursionError("quá sâu")

    monkeypatch.setattr(design_api, "check", broken)
    assert upload(minh_phat).status_code == 200
    [f] = client.get(DESIGN).json()["findings"]
    assert f["blocking"] and "Chưa kiểm được bản thiết kế này" in f["message"]
    r = client.post("/api/businesses/duc-anh/publish")
    assert r.status_code == 422 and r.json()["detail"]["message"] == "Bản thiết kế còn 1 lỗi phải sửa"


# ---- sửa từng phần tử


@pytest.fixture
def edit(client, business):
    def patch(*edits):
        return client.patch(f"{DESIGN}/items", json={"edits": list(edits)})

    return patch


def unit(name):
    return {"kind": "department", "name": name, "parent_id": "ou_root"}


def add(key, value, section="org_units", before=None):
    return {"section": section, "key": key, "before": before, "value": value}


def test_two_people_edit_different_items(client, edit, engine):
    seen = client.get(f"{DESIGN}/doc").json()["doc"]["org_units"]["ou_root"]
    assert edit(add("ou_sales", unit("Kinh doanh"))).status_code == 200
    r = edit(add("ou_root", seen | {"order": 1}, before=seen))  # người này mở trang từ trước khi có phòng Kinh doanh
    assert r.status_code == 200 and r.json()["revision"] == 3
    assert set(draft(engine).doc["org_units"]) == {"ou_root", "ou_sales"} and draft(engine).doc["org_units"]["ou_root"]["order"] == 1


def test_same_item_edited_twice_is_a_conflict_and_a_repeat_is_not(edit, engine):
    old, mine, theirs = unit("Kinh doanh"), unit("Kinh doanh 1"), unit("Kinh doanh 2")
    edit(add("ou_sales", old))
    assert edit(add("ou_sales", theirs, before=old)).status_code == 200
    r = edit(add("ou_sales", mine, before=old))
    assert r.status_code == 409 and "Kinh doanh 2" in r.json()["detail"]
    again = edit(add("ou_sales", theirs, before=old))  # mạng đứt, bấm lưu lại
    assert again.status_code == 200 and again.json()["revision"] == 3 == draft(engine).revision


def test_edits_are_all_or_nothing(edit, engine):
    before = draft(engine)
    r = edit(add("ou_sales", unit("Kinh doanh")), add("ou_bad", {"kind": "không có"}))
    assert r.status_code == 422 and "ou_bad" in json.dumps(r.json()["detail"]["problems"]) and draft(engine) == before
    assert edit(add("ou_sales", unit("a\u0000b"))).status_code == 422
    assert edit(add(None, unit("x"))).status_code == 422 and edit(add("x", {}, section="business")).status_code == 422
    assert edit(add("x", {}, section="schema_version")).status_code == 422
    assert draft(engine) == before


def test_removing_a_used_item_is_saved_but_blocks_publishing(client, edit, engine):
    doc = draft(engine).doc
    other = add("sys_2", {"no": 2, "name": "Kho"}, section="systems")
    r = edit(other, add("sys_1", None, section="systems", before=doc["systems"]["sys_1"]))
    assert r.status_code == 200 and "sys_1" not in r.json()["doc"]["systems"]
    assert [f for f in client.get(DESIGN).json()["findings"] if f["blocking"]]


def test_the_business_name_cannot_be_changed_here(edit, engine):
    was = draft(engine).doc["business"]
    r = edit({"section": "business", "before": was, "value": was | {"name": "Tên khác", "expected_users": "11-50"}})
    assert r.status_code == 200 and r.json()["doc"]["business"] == was | {"expected_users": "11-50"}
