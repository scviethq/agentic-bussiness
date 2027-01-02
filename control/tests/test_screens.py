from datetime import datetime

import blueprint
import pytest
from core.catalog import load_catalog
from core.checks import check
from core.worktime import LOCAL

from control import screens

NOW = datetime(2026, 12, 30, 9, tzinfo=LOCAL)
DESIGN = "/api/businesses/duc-anh/design"


@pytest.fixture
def doc():
    return blueprint.load_example("minh-phat")


@pytest.mark.parametrize("view_id", blueprint.load_example("minh-phat")["views"])
def test_every_screen_of_the_example_can_be_previewed(doc, view_id):
    for b in screens.preview(doc, view_id, NOW)["blocks"]:
        if b["kind"] == "form":
            assert "bản chạy" in b["reason"]
        else:
            assert b["reason"] is None and b["rows"], b["key"]
        assert b["missing"] == []


def test_says_what_the_running_system_would_lack(doc):
    for m in doc["module_instances"].values():
        m.get("data", {}).pop("order", None)
    assert screens.preview(doc, "view_my_orders", NOW)["blocks"][0]["missing"] == ["Đơn bán"]


def test_a_broken_block_does_not_hide_the_others(doc):
    blocks = doc["views"]["view_receivables"]["blocks"]
    blocks["by_age"]["source"] = {"tool": "sales.list_orders", "with": {"period": "$filters.khong_co"}}
    blocks["list"]["source"] = {"tool": "accounting.match_receipt"}
    got = {b["key"]: b for b in screens.preview(doc, "view_receivables", NOW)["blocks"]}
    assert got["overdue_total"]["rows"] and "thiếu bộ lọc" in got["by_age"]["reason"] and "bản sau" in got["list"]["reason"]


def test_templates_and_tools_only_offer_what_runs(doc):
    tools = screens.read_tools()
    assert "accounting.customer_debt" not in tools and "sales.create_order" not in tools
    assert tools["sales.list_orders"]["filters"] == ["period"] and tools["sales.list_orders"]["fields"]["customer_name"]["format"] == "person"
    for name, t in tools.items():
        for key, f in t["fields"].items():
            assert f["label"] != key, f"{name}.{key} chưa có tên tiếng Việt"
    for t in screens.view_templates():
        assert "module_instance_id" not in t["view"]
        assert not any("module_instance_id" in str(b) for b in t["view"]["blocks"].values()), "mẫu trỏ tới phân hệ của bản ví dụ"
        assert not any(m["run"].get("tool", "manufacturing.reschedule_job") != "manufacturing.reschedule_job" for m in t["view"].get("methods", {}).values())
        mi = next(k for k, m in doc["module_instances"].items() if m["type"] == t["module_type"])
        doc["views"][t["id"]] = {**t["view"], "module_instance_id": mi}
    assert blueprint.validate(doc) == [] and [f for f in check(doc, load_catalog()) if f.blocking] == []


def test_preview_of_the_draft(client, business):
    client.post(f"{DESIGN}/example", json={"revision": 1})
    got = client.get(f"{DESIGN}/preview/view_my_orders").json()
    assert got["label"] == "Đơn của tôi" and len(got["range"]) == 2 and got["blocks"][0]["rows"]
    assert client.get(f"{DESIGN}/preview/view_khong_co").status_code == 404
