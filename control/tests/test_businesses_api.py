import json

import blueprint
import pytest
import sqlalchemy as sa


def test_create_business_with_vietnamese_name(client):  # Điểm soát 1
    r = client.post("/api/businesses", json={"name": "Công ty Đức Anh", "slug": "duc-anh",
                                             "business_types": ["wholesale"], "modules": ["sales", "inventory"]})
    assert r.status_code == 201 and r.json()["instance"]["status"] == "draft"
    assert r.json() == {
        "slug": "duc-anh", "name": "Công ty Đức Anh", "business_types": ["wholesale"],
        "modules": ["sales", "inventory"], "can_purge": True, "release_version": 0, "running_version": None,
        "instance": {"status": "draft", "status_reason": None, "url": None, "operation": None, "server": "local",
                     "bundle_version": "0.1.0", "latest_version": "0.1.0", "upgrade_available": False,
                     "removed_at": None,
                     "purge_after": None, "purged_at": None, "site": None},
    }


def test_name_is_trimmed(client):
    r = client.post("/api/businesses", json={"name": "  Công ty Thử  ", "slug": "cong-ty-thu",
                                             "business_types": ["retail"], "modules": ["sales"]})
    assert r.status_code == 201 and r.json()["name"] == "Công ty Thử"


@pytest.mark.parametrize("name", ["", "   ", "x" * 121, "A\x00B", "A\nB", "A\u2028B", "A\ud800"])
def test_bad_name_422(client, name):
    # json.dumps để gửi được cả ký tự hỏng; httpx tự mã hóa thì đã lỗi ở phía gửi.
    r = client.post("/api/businesses", content=json.dumps({"name": name, "slug": "cong-ty-thu",
                                                           "business_types": ["retail"], "modules": ["sales"]}),
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and "Tên doanh nghiệp" in r.json()["detail"][0]["msg"]


@pytest.mark.parametrize("slug", ["Cong Ty", "a", "-abc", "abc-", "api", "đức-anh", "www", "studio", "coolify", "traefik", "a" * 33, "abc\n"])
def test_invalid_or_reserved_slug_422(client, slug):  # Điểm soát 1
    r = client.post("/api/businesses", json={"name": "Công ty Thử", "slug": slug,
                                             "business_types": ["retail"], "modules": ["sales"]})
    assert r.status_code == 422


@pytest.mark.parametrize("email", ["khong-phai-email", "a\x00@b.vn", "a\ud800@b.vn"])
def test_bad_admin_email_422(client, email):
    r = client.post("/api/businesses", content=json.dumps({
        "name": "Công ty Thử", "slug": "cong-ty-thu", "admin_email": email,
        "business_types": ["retail"], "modules": ["sales"]}),
                    headers={"Content-Type": "application/json"})
    assert r.status_code == 422 and "Email quản trị" in r.json()["detail"][0]["msg"]


def test_duplicate_slug_409_message(client, create_business):  # Điểm soát 1
    create_business(slug="duc-anh")
    r = client.post("/api/businesses", json={"name": "Công ty khác", "slug": "duc-anh",
                                             "business_types": ["retail"], "modules": ["sales"]})
    assert r.status_code == 409 and r.json()["detail"] == "Tên miền con này đã được dùng"


@pytest.mark.parametrize("field,value", [
    ("modules", []), ("modules", ["khong_co"]), ("modules", ["sales", "sales"]),
    ("business_types", []), ("business_types", ["khong_co"]),
])
def test_unknown_module_or_empty_modules_422(client, field, value):
    body = {"name": "Công ty Thử", "slug": "cong-ty-thu", "business_types": ["retail"], "modules": ["sales"]}
    body[field] = value
    r = client.post("/api/businesses", json=body)
    assert r.status_code == 422
    assert client.get("/api/businesses").json() == []


def test_draft_matches_blueprint_schema(client, create_business, session):
    create_business(modules=("sales", "inventory", "warranty"))
    doc, schema_version, revision = session.execute(sa.text(
        "SELECT d.doc, d.schema_version, d.revision FROM design.draft d "
        "JOIN registry.business b ON b.id = d.business_id WHERE b.slug = 'duc-anh'"
    )).one()
    assert blueprint.validate(doc) == [] and revision == 1 and schema_version == blueprint.CURRENT_VERSION
    assert doc["org_units"] == {"ou_root": {"kind": "company", "name": "Công ty Đức Anh", "parent_id": None}}
    assert doc["systems"] == {"sys_1": {"no": 1, "name": "Phần mềm chính"}}
    assert {k: (v["type"], v["code"]) for k, v in doc["module_instances"].items()} == {
        "mi_ban1": ("sales", "BAN-01"), "mi_kho1": ("inventory", "KHO-01"), "mi_bhs1": ("warranty", "BHS-01")}
    assert doc["business"]["structure"] == "small_company" and doc["roles"] == {}


def test_list_and_get(client, create_business):
    create_business(slug="duc-anh")
    create_business(slug="minh-an", name="Công ty Minh An")
    assert [b["slug"] for b in client.get("/api/businesses").json()] == ["duc-anh", "minh-an"]
    assert client.get("/api/businesses/minh-an").json()["name"] == "Công ty Minh An"
    assert client.get("/api/businesses/khong-co").status_code == 404


def test_catalog_lists_seeded_keys(client):
    cat = client.get("/api/catalog").json()
    bt = [x["key"] for x in cat["business_types"]]
    mt = [x["key"] for x in cat["module_types"]]
    assert {"mfg_make_to_order", "wholesale", "retail", "warranty_repair"} <= set(bt) and len(bt) == 11
    assert mt == ["crm", "sales", "purchasing", "inventory", "manufacturing", "warranty", "projects",
                  "accounting", "hr", "assets"]
    assert cat["module_types"][1] == {"key": "sales", "label": "Bán hàng", "code_prefix": "BAN"}


def test_creator_becomes_a_member(client, create_business, session):
    create_business()
    row = session.execute(sa.text(
        'SELECT u.email, m.can_edit, m.can_publish, m.can_operate FROM identity.business_member m '
        'JOIN identity."user" u ON u.id = m.user_id')).one()
    assert row == ("admin@example.vn", True, True, True)


def test_catalog_for_the_design_pages(client):
    known = client.get("/api/catalog/design").json()
    types = {x["key"] for x in client.get("/api/catalog").json()["module_types"]}
    odoo = next(p for p in known["platforms"] if p["key"] == "odoo")
    assert odoo["kind"] == "api" and odoo["entities"]["customer"]["fields"]["name"] == {"table": "res.partner", "field": "name"}
    assert odoo["personal"]["res.partner"]["phone"] == "phone"
    assert known["entities"]["customer"]["shared"] and known["entities"]["customer"]["module_type"] == "crm"
    assert {e["module_type"] for e in known["entities"].values()} <= types
    for t in known["role_templates"]:
        assert {t["source_module_type"], *t["access"], *(d[1] for d in t["duties"])} - {None} <= types
    assert {t["module_type"] for t in known["view_templates"]} | {t["module_type"] for t in known["read_tools"].values()} <= types
