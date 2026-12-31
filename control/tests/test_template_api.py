"""Doanh nghiệp tạo từ mẫu ngành: chỉ khai phần khác, và lên được bản mẫu mới mà không mất phần đã sửa."""
import copy
import json
import shutil

import pytest
import sqlalchemy as sa

from control import templates

AT = "/api/businesses/tap-hoa-lan"


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    """Kệ mẫu riêng của test. Gọi để đặt thêm bản mới của mẫu bán lẻ."""
    root = tmp_path / "mau"
    shutil.copytree(templates.folder(), root)
    monkeypatch.setenv("TEMPLATES_DIR", str(root))

    def add(version, notes=("Đổi",), locked=(), **edits):
        raw = json.loads((root / "ban-le" / f"{version - 1}.json").read_text(encoding="utf-8"))
        raw |= {"notes": list(notes), "locked": list(locked)}
        for path, value in edits.items():
            *way, last = path.split("__")
            at = raw["doc"]
            for k in way:
                at = at[k]
            at[last] = value
        (root / "ban-le" / f"{version}.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")

    return add


@pytest.fixture
def shop(client, shelf):
    r = client.post("/api/businesses", json={"name": "Tạp hóa Lan", "slug": "tap-hoa-lan", "template": "ban-le"})
    assert r.status_code == 201, r.text
    return r.json()


def row(engine):
    with engine.connect() as c:
        return c.execute(sa.text("SELECT revision, template_key, template_version, doc FROM design.draft")).one()


def edit(client, section, key, **new):
    doc = client.get(f"{AT}/design/doc").json()["doc"]
    now = doc[section].get(key)
    value = None if new == {"gone": True} else {**(now or {}), **new}
    return client.patch(f"{AT}/design/items", json={"edits": [{"section": section, "key": key, "before": now, "value": value}]})


def state(client):
    got = client.get(f"{AT}/template").json()
    return got, {f"{p['section']}/{p['key']}": p["state"] for p in got["parts"] if p["state"] != "same"}


def test_templates_are_listed_with_where_they_come_from(client):
    got = {t["key"]: t for t in client.get("/api/templates").json()}
    assert set(got) == {"san-xuat-ban-buon", "ban-le"}
    assert "chưa đối chiếu với khách thật" in got["ban-le"]["origin"] and got["ban-le"]["todo"]


def test_business_starts_from_the_template(client, shop, engine):
    assert shop["business_types"] == ["retail"] and set(shop["modules"]) == {"sales", "inventory", "accounting"}
    r = row(engine)
    assert (r.template_key, r.template_version) == ("ban-le", "1") and r.doc["business"]["name"] == r.doc["org_units"]["ou_root"]["name"] == "Tạp hóa Lan"
    design = client.get(f"{AT}/design").json()
    assert [f for f in design["findings"] if f["blocking"]] == []
    assert design["template"] == {"key": "ban-le", "name": "Bán lẻ, chuỗi cửa hàng nhỏ", "version": 1, "latest": 1}
    got, differs = state(client)
    assert differs == {} and got["update"] is None and got["todo"]
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT data->>'template_key' FROM audit.entry WHERE action = 'business.created'")).scalar_one() == "ban-le"


@pytest.mark.parametrize("body", [{}, {"template": "khong-co"}, {"template": "../schemas"}, {"template": "ban-le", "modules": ["sales"]},
                                  {"business_types": ["retail"]}])
def test_start_must_be_clear(client, body):
    assert client.post("/api/businesses", json={"name": "A", "slug": "cua-a", **body}).status_code == 422


def test_only_the_difference_shows_and_can_be_taken_back(client, shop):
    assert edit(client, "params", "owner_from", default=3000000).status_code == 200
    assert edit(client, "views", "view_stock_lookup", gone=True).status_code == 200
    assert edit(client, "org_units", "ou_shop3", kind="branch", name="Cửa hàng 3", parent_id="ou_root").status_code == 200
    got, differs = state(client)
    assert differs == {"params/owner_from": "changed", "views/view_stock_lookup": "removed", "org_units/ou_shop3": "added"}
    detail = next(p for p in got["parts"] if p["key"] == "owner_from")["change"]["details"]
    assert detail == [{"where": "Mặc định", "before": "2.000.000", "after": "3.000.000"}]

    parts = [{"section": "params", "key": "owner_from"}, {"section": "views", "key": "view_stock_lookup"}]
    assert client.post(f"{AT}/template/reset", json={"revision": 1, "parts": parts}).status_code == 409
    r = client.post(f"{AT}/template/reset", json={"revision": got["revision"], "parts": parts})
    assert r.status_code == 200 and state(client)[1] == {"org_units/ou_shop3": "added"}
    r = client.post(f"{AT}/template/reset", json={"revision": r.json()["revision"], "parts": [{"section": "org_units", "key": "ou_shop3"}]})
    assert r.status_code == 422 and "không nằm trong mẫu" in r.json()["detail"]


def test_new_template_version_keeps_what_the_business_changed(client, shop, shelf, engine):
    edit(client, "params", "owner_from", default=3000000)
    edit(client, "org_units", "ou_shop3", kind="branch", name="Cửa hàng 3", parent_id="ou_root")
    shelf(2, notes=["Mức duyệt chi lên 5 triệu"], params__owner_from__default=5000000)
    shelf(3, notes=["Đổi tên quy tắc"], rules__rule_spend__name="Duyệt khoản chi")
    assert client.get(f"{AT}/design").json()["template"]["latest"] == 3
    got, _ = state(client)
    assert got["update"]["version"] == 3 and got["update"]["notes"] == ["Mức duyệt chi lên 5 triệu", "Đổi tên quy tắc"]
    steps = {s["key"]: s for s in got["update"]["steps"]}
    assert {k: s["kind"] for k, s in steps.items()} == {"owner_from": "ask", "rule_spend": "take"} and steps["owner_from"]["both"] is False
    assert steps["owner_from"]["theirs"]["details"][0]["after"] == "5.000.000" and steps["owner_from"]["mine"]["details"][0]["after"] == "3.000.000"

    send = {"revision": got["revision"], "version": 3}
    r = client.post(f"{AT}/template/upgrade", json=send)
    assert r.status_code == 422 and "Khoản chi phải có chủ duyệt" in r.json()["detail"]["message"] and row(engine).template_version == "1"
    assert client.post(f"{AT}/template/upgrade", json=send | {"version": 2}).status_code == 409
    keep = send | {"choices": [{"section": "params", "key": "owner_from", "choice": "mine"}]}
    r = client.post(f"{AT}/template/upgrade", json=keep)
    assert r.status_code == 200 and r.json()["update"] is None and r.json()["following"]["version"] == 3
    now = row(engine)
    assert now.template_version == "3" and now.doc["params"]["owner_from"]["default"] == 3000000 and "ou_shop3" in now.doc["org_units"]
    assert now.doc["rules"]["rule_spend"]["name"] == "Duyệt khoản chi"
    assert client.post(f"{AT}/template/upgrade", json=keep | {"revision": now.revision}).status_code == 409
    with engine.connect() as c:
        said = c.execute(sa.text("SELECT data FROM audit.entry WHERE action = 'template.upgraded'")).scalar_one()
    assert (said["from_version"], said["to_version"], said["choices"]) == (1, 3, {"params/owner_from": "mine"})


def test_release_remembers_its_template(client, shop, engine):
    assert client.post(f"{AT}/publish").status_code == 202
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT template_key, template_version FROM design.release")).one() == ("ban-le", "1")


def test_locked_parts_cannot_be_changed_by_any_road(client, shelf, engine):
    shelf(2, locked=["params/owner_from"])
    client.post("/api/businesses", json={"name": "Tạp hóa Lan", "slug": "tap-hoa-lan", "template": "ban-le"})
    before = row(engine)
    changed = copy.deepcopy(before.doc)
    changed["params"]["owner_from"]["default"] = 9
    for r in (edit(client, "params", "owner_from", default=9), client.put(f"{AT}/design/file", json={"revision": 1, "doc": changed}),
              client.post(f"{AT}/design/example", json={"revision": 1})):
        assert r.status_code == 422 and "khóa “Khoản chi phải có chủ duyệt”" in r.json()["detail"]["message"]
    assert row(engine) == before
    assert edit(client, "rules", "rule_spend", name="Duyệt chi lớn").status_code == 200  # phần không khóa vẫn sửa được
    assert [p["key"] for p in state(client)[0]["parts"] if p["locked"]] == ["owner_from"]
    r = client.put(f"{AT}/template", json={"revision": 2, "key": None})
    assert r.status_code == 200 and r.json()["following"] is None
    assert edit(client, "params", "owner_from", default=9).status_code == 200


def test_existing_business_can_follow_a_template_later(client, business, shelf, engine):
    at = "/api/businesses/duc-anh"
    assert client.get(f"{at}/template").json() == {"revision": 1, "following": None, "todo": [], "parts": [], "update": None}
    before = row(engine).doc
    r = client.put(f"{at}/template", json={"revision": 1, "key": "ban-le"})
    assert r.status_code == 200 and row(engine).doc == before and {p["state"] for p in r.json()["parts"]} >= {"removed", "changed"}
    r = client.put(f"{at}/template", json={"revision": 2, "key": "ban-le", "replace": True})
    assert r.status_code == 200 and {p["state"] for p in r.json()["parts"]} == {"same"}
    assert row(engine).doc["business"]["name"] == "Công ty Đức Anh"
    assert client.put(f"{at}/template", json={"revision": 3, "key": "la"}).status_code == 422


def test_following_a_template_with_locks_needs_the_same_content(client, business, shelf, engine):
    shelf(2, locked=["params/owner_from"])
    r = client.put("/api/businesses/duc-anh/template", json={"revision": 1, "key": "ban-le"})
    assert r.status_code == 422 and row(engine).template_key is None


def test_template_this_studio_does_not_have_is_left_alone(client, shop, engine):
    """Studio lùi bản: file của bản mẫu mới không còn. Vẫn sửa và phát hành được."""
    with engine.begin() as c:
        c.execute(sa.text("UPDATE design.draft SET template_version = '99'"))
    assert client.get(f"{AT}/template").json()["following"] is None and client.get(f"{AT}/design").json()["template"] is None
    assert edit(client, "params", "owner_from", default=3000000).status_code == 200
    assert client.post(f"{AT}/publish").status_code == 202 and row(engine).template_version == "99"
