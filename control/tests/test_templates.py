import copy
import hashlib
import json

import blueprint
import pytest
from core.simulate import test_results as run_tests

from control import design_api, templates
from control.templates import ABSENT, Template, compare, merge, plan, upgraded

#: Bản mẫu đã ra thì không sửa: doanh nghiệp đang theo nó cần đúng nội dung này để biết mình đã đổi gì. Muốn đổi thì thêm số mới.
SHIPPED = {
    ("ban-le", "1"): "42d6f9cf83e2f7ccc6d2aa27687b535af4916904bad6442e5eeb355e148c39a2",
    ("san-xuat-ban-buon", "1"): "56950db1e423d08b222b106ef3fc64680bd495974d72bd89f62f50e82c753582",
    ("san-xuat-ban-buon", "2"): "2223b83808830b23b17f9d2bfc56c09c6f1b0f69314a79b4fa1f8aa6df28d425",
}


def every():
    return [(p.parent.name, p.stem) for p in sorted(templates.folder().glob("*/*.json"))]


@pytest.mark.parametrize(("key", "version"), every())
def test_shipped_template_is_ready_to_use(key, version):
    path = templates.folder() / key / f"{version}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    t = templates.find(key, version)
    doc = t.fill("Công ty Thử")
    assert raw["doc"]["business"]["name"] not in json.dumps({k: v for k, v in doc.items() if k != "business"}, ensure_ascii=False)
    assert blueprint.validate(doc) == [] and [f for f in design_api.findings(doc) if f.blocking] == []
    ran = run_tests(doc)
    assert set(ran) == set(doc["tests"]) and not any(ran.values())
    assert "data_objects" not in doc and not any("connection" in s for s in doc["systems"].values())
    assert '"tax_code"' not in json.dumps(doc) and '"table"' not in json.dumps(doc["module_instances"])
    assert t.description != "…" and t.origin != "…" and t.todo and (t.version == 1 or t.notes)
    assert t.locked <= set(templates.parts(doc))
    assert [int(p.stem) for p in templates._versions(key)] == list(range(1, len(templates._versions(key)) + 1))
    assert hashlib.sha256(path.read_bytes()).hexdigest() == SHIPPED.get((key, version)), "Bản mẫu đã ra bị sửa; hãy thêm số mới"


@pytest.mark.parametrize(("key", "version"), every())
def test_business_may_set_its_own_numbers_without_breaking_the_scenarios(key, version):
    doc = templates.find(key, version).fill("Công ty Thử")
    for p in doc["params"].values():
        if isinstance(p["default"], (int, float)):
            p["default"] = p["default"] * 1.5
    assert not any(run_tests(doc).values())


def test_industries_share_no_rule_or_flow():
    """Hai mô hình khác hẳn nhau mà cùng chạy trên một lõi."""
    a, b = (templates.find(k).doc for k in ("san-xuat-ban-buon", "ban-le"))
    assert not set(a["rules"]) & set(b["rules"]) and not set(a["workflows"]) & set(b["workflows"])


@pytest.fixture
def one():
    return templates.find("ban-le", 1)


def newer(t: Template, *edits, locked=()) -> Template:
    doc = copy.deepcopy(t.doc)
    for *path, last, value in edits:
        at = doc
        for k in path:
            at = at.setdefault(k, {})
        if value is None:
            del at[last]
        else:
            at[last] = value
    return Template(t.key, t.version + 1, t.name, t.description, t.origin, t.todo, ("Đổi",), frozenset(locked), doc)


def test_fresh_copy_differs_nowhere_whatever_its_name(one):
    found = compare(one, one.fill("Tạp hóa Lan"))
    assert {d.state for d in found} == {"same"} and len(found) > 20


def test_compare_tells_changed_added_and_removed(one):
    doc = one.fill("Tạp hóa Lan")
    doc["params"]["owner_from"]["default"] = 3000000
    doc["org_units"]["ou_shop3"] = {"kind": "branch", "name": "Cửa hàng 3", "parent_id": "ou_root"}
    del doc["views"]["view_stock_lookup"]
    doc["business"]["working_time"]["end"] = "22:00"
    doc["layout"] = {"sys_1": {"x": 1, "y": 2}}
    found = {d.part: d for d in compare(one, doc) if d.state != "same"}
    assert {p: d.state for p, d in found.items()} == {("params", "owner_from"): "changed", ("org_units", "ou_shop3"): "added",
                                                       ("views", "view_stock_lookup"): "removed", ("business", "working_time"): "changed"}
    price = found["params", "owner_from"]
    assert price.name == "Khoản chi phải có chủ duyệt" and [(d.before, d.after) for d in price.change.details] == [("2.000.000", "3.000.000")]
    hours = found["business", "working_time"]
    assert hours.name == "Giờ làm việc" and [(d.before, d.after) for d in hours.change.details] == [("21:00", "22:00")]


@pytest.mark.parametrize(("base", "mine", "theirs", "out"), [
    (1, 1, 2, (2, True)), (1, 2, 1, (2, True)), (1, 2, 2, (2, True)), (1, 2, 3, (2, False)),
    ({"a": 1, "b": 1}, {"a": 2, "b": 1}, {"a": 1, "b": 3}, ({"a": 2, "b": 3}, True)),
    ({"a": 1}, {"a": 1, "x": 1}, {"a": 1, "y": 1}, ({"a": 1, "x": 1, "y": 1}, True)),
    ({"a": 1, "b": 1}, {"b": 1}, {"a": 1, "b": 2}, ({"b": 2}, True)),
    ({"a": 1, "b": 1}, {"b": 1}, {"a": 2, "b": 1}, ({"b": 1}, False)),
    ([1], [1, 2], [1, 3], ([1, 2], False)),
    ({"a": 1}, ABSENT, {"a": 2}, (ABSENT, False)), ({"a": 1}, {"a": 2}, ABSENT, ({"a": 2}, False)),
    (ABSENT, {"a": 1}, {"b": 2}, ({"a": 1, "b": 2}, True)),
])
def test_three_way_merge(base, mine, theirs, out):
    assert merge(base, mine, theirs) == out


def test_new_version_updates_what_the_business_never_touched(one):
    two = newer(one, ("params", "owner_from", "default", 5000000), ("rules", "rule_spend", "name", "Duyệt khoản chi"), ("views", "view_stock_lookup", None),
                ("params", "wait", {"label": "Thời hạn duyệt", "type": "duration", "default": "1d", "tier": "business"}))
    doc = one.fill("Tạp hóa Lan")
    doc["params"]["owner_from"]["default"] = 3000000
    doc["org_units"]["ou_shop3"] = {"kind": "branch", "name": "Cửa hàng 3", "parent_id": "ou_root"}
    steps = {s.part: s for s in plan(doc, one, two)}
    assert {p: s.kind for p, s in steps.items()} == {("params", "owner_from"): "ask", ("rules", "rule_spend"): "take",
                                                     ("views", "view_stock_lookup"): "take", ("params", "wait"): "take"}
    ask = steps["params", "owner_from"]
    assert ask.both is ABSENT and [d.after for d in ask.theirs.details] == ["5.000.000"] and [d.after for d in ask.mine.details] == ["3.000.000"]

    out, waiting = upgraded(doc, one, two, {})
    assert [s.part for s in waiting] == [("params", "owner_from")]
    out, waiting = upgraded(doc, one, two, {("params", "owner_from"): "mine"})
    assert waiting == [] and out["params"]["owner_from"]["default"] == 3000000 and "ou_shop3" in out["org_units"]
    assert out["rules"]["rule_spend"]["name"] == "Duyệt khoản chi" and "view_stock_lookup" not in out["views"] and "wait" in out["params"]
    assert out["business"]["name"] == "Tạp hóa Lan" and doc["rules"]["rule_spend"]["name"] == "Duyệt chi"
    assert upgraded(doc, one, two, {("params", "owner_from"): "theirs"})[0]["params"]["owner_from"]["default"] == 5000000
    # Đã giữ của mình rồi thì bản mẫu sau, nếu không đụng chỗ ấy, không hỏi lại.
    assert plan(out, two, newer(two)) == []


def test_edits_to_different_fields_can_be_combined(one):
    two = newer(one, ("params", "owner_from", "label", "Mức chi cần chủ duyệt"))
    doc = one.fill("Lan")
    doc["params"]["owner_from"]["default"] = 3000000
    [step] = plan(doc, one, two)
    assert step.kind == "ask" and step.both["label"] == "Mức chi cần chủ duyệt" and step.both["default"] == 3000000
    out, waiting = upgraded(doc, one, two, {step.part: "both"})
    assert waiting == [] and out["params"]["owner_from"] == step.both


def test_combining_is_not_offered_when_both_changed_the_same_field(one):
    two = newer(one, ("params", "owner_from", "default", 5000000))
    doc = one.fill("Lan")
    doc["params"]["owner_from"]["default"] = 3000000
    assert len(upgraded(doc, one, two, {("params", "owner_from"): "both"})[1]) == 1


def test_part_removed_by_the_business_stays_removed_unless_the_template_changed_it(one):
    doc = one.fill("Lan")
    del doc["views"]["view_stock_lookup"]
    assert plan(doc, one, newer(one, ("rules", "rule_spend", "name", "X")))[0].part == ("rules", "rule_spend")
    [step] = plan(doc, one, newer(one, ("views", "view_stock_lookup", "label", "Xem kho")))
    assert step.kind == "ask" and step.mine.kind == "removed" and step.both is ABSENT


def test_newly_locked_part_goes_back_to_the_template(one):
    two = newer(one, locked=[("params", "owner_from"), ("rules", "rule_spend")])
    doc = one.fill("Lan")
    doc["params"]["owner_from"]["default"] = 3000000
    assert templates.broken_locks(two, doc) == ["Khoản chi phải có chủ duyệt"]
    [step] = plan(doc, one, two)
    assert step.kind == "lock" and step.theirs is None and step.mine.details[0].after == "3.000.000"
    out, waiting = upgraded(doc, one, two, {step.part: "mine"})
    assert waiting == [] and templates.broken_locks(two, out) == []


def test_picture_places_come_along_but_are_never_moved(one):
    two = newer(one, ("layout", {"sys_1": {"x": 9, "y": 9}, "wf_spend": {"decide": {"x": 1, "y": 1}}, "wf_gone": {}}))
    doc = one.fill("Lan") | {"layout": {"sys_1": {"x": 1, "y": 2}}}
    assert upgraded(doc, one, two, {})[0]["layout"] == {"sys_1": {"x": 1, "y": 2}, "wf_spend": {"decide": {"x": 1, "y": 1}}}


def test_extract_leaves_nothing_of_the_customer():
    source = blueprint.load_example("minh-phat")
    text = json.dumps(templates.extract(source), ensure_ascii=False)
    assert not [w for w in ("Minh Phát", "netsuite", "odoo", "kiotviet", "0100000001", "custitem_floor_price", "calendar.event") if w in text]
    assert source == blueprint.load_example("minh-phat")


def test_unknown_template_is_simply_missing(monkeypatch, tmp_path):
    assert templates.find("ban-le", 99) is None and templates.find("../schemas") is None and templates.find(None) is None
    monkeypatch.setenv("TEMPLATES_DIR", str(tmp_path))
    assert templates.latest() == []


def test_any_design_can_be_compared_with_any_template(one):
    """Gắn nhầm mẫu của ngành khác thì trang vẫn phải mở được."""
    for name in ("minh-phat", "cua-hang-nho"):
        doc = blueprint.load_example(name)
        for t in templates.latest():
            found = compare(t, doc)
            assert all((d.change is None) == (d.state == "same") for d in found)
            assert {s.part for s in plan(doc, t, newer(t, ("business", "expected_users", "1-10")))} <= {("business", "expected_users")}
