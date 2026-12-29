import json

import pytest
import sqlalchemy as sa
from blueprint import load_example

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
    assert d["changes"] == [{"section": "params", "name": "Mức chiết khấu tự duyệt", "kind": "changed"}]
    [release] = d["releases"]
    assert (release["version"], release["created_by"], release["running"]) == (1, "admin@example.vn", True)
    old = client.get("/api/businesses/duc-anh/releases/1/file")
    assert old.json()["params"]["self_approve_max"]["default"] == 5
    assert old.headers["content-disposition"] == 'attachment; filename="duc-anh-ban-1.json"'
    assert client.get("/api/businesses/duc-anh/releases/2/file").status_code == 404
