from core.changes import Change, changes


def test_change_one_number(minh_phat, patch):
    new = patch(minh_phat, [(("params", "self_approve_max", "default"), 7)])
    assert changes(minh_phat, new) == [Change("params", "Mức chiết khấu tự duyệt", "changed")]


def test_key_order_is_not_a_change(minh_phat):
    assert changes(minh_phat, {k: minh_phat[k] for k in reversed(minh_phat)}) == []


def test_positions_and_schema_link_are_not_changes(minh_phat, patch):
    assert changes(minh_phat, patch(minh_phat, [(("layout", "sys_1", "x"), 1), (("$schema",), None)])) == []


def test_added_removed_and_renamed(minh_phat, patch):
    new = patch(minh_phat, [(("rules", "rule_cash_limit"), None), (("roles", "role_new"), {"label": "Kế toán trưởng"}),
                            (("systems", "sys_1", "name"), "Kho mới")])
    old_name = minh_phat["rules"]["rule_cash_limit"]["name"]
    assert set(changes(minh_phat, new)) == {Change("rules", old_name, "removed"), Change("roles", "Kế toán trưởng", "added"),
                                            Change("systems", "Kho mới", "changed")}


def test_whole_section_new_and_single_blocks(minimal_doc, minh_phat):
    """Bản chạy đầu tiên chỉ có khung, chưa có phần quy tắc nào. "business" và "ai" là một mục, không phải danh sách."""
    found = changes(minimal_doc(), minh_phat)
    assert len([c for c in found if c.section == "rules" and c.kind == "added"]) == len(minh_phat["rules"])
    assert Change("ai", "", "added") in found and Change("business", "", "changed") in found


def test_item_without_a_name_uses_its_code(minimal_doc, patch):
    new = patch(minimal_doc(), [(("module_instances", "mi_ban1", "code"), "BAN-02")])
    assert changes(minimal_doc(), new) == [Change("module_instances", "BAN-02", "changed")]


def details(old, new):
    (one,) = changes(old, new)
    return [(d.where, d.before, d.after) for d in one.details]


def test_details_use_the_words_on_the_pages(minh_phat, patch):
    assert details(minh_phat, patch(minh_phat, [(("params", "self_approve_max", "default"), 7.5)])) == [("Mặc định", "5", "7,5")]
    role = ("roles", "role_sales_rep")
    assert details(minh_phat, patch(minh_phat, [((*role, "scope"), "unit"), ((*role, "enabled"), False)])) == [
        ("Phạm vi được xem", "hồ sơ của mình", "đơn vị"), ("Đang dùng", "có", "không")]


def test_details_show_names_instead_of_ids(minh_phat, patch):
    new = patch(minh_phat, [(("roles", "role_sales_rep", "menu", "view_my_kpi"), None), (("roles", "role_sales_rep", "menu", "view_receivables"), {"order": 9})])
    said = details(minh_phat, new)
    assert ("Menu › Công nợ đại lý", None, "Thứ tự: 9") in said and said[-1][0] == "Menu › KPI của tôi" and said[-1][2] is None
    assert not any("view_" in str(x) for x in said)
    new = patch(minh_phat, [(("rules", "rule_discount_approval", "rows", 1, "when", "order_value", "gt"), 5_000_000)])
    assert details(minh_phat, new)[0][1:] == (minh_phat["params"]["big_order"]["label"], "5.000.000")


def test_details_are_capped(minh_phat, patch):
    steps = minh_phat["workflows"]["wf_wholesale_order"]["steps"]
    blocks = {f"b{i}": {"label": f"Ô {i}"} for i in range(30)}
    (one,) = changes(patch(minh_phat, [(("workflows", "wf_wholesale_order", "steps"), {**steps, **blocks})]), minh_phat)
    assert len(one.details) == 20 and one.more == 10


def test_full_tells_everything_about_a_new_item(minh_phat, patch):
    rule = {**minh_phat["rules"]["rule_discount_approval"], "name": "Mới"}
    (one,) = changes(minh_phat, patch(minh_phat, [(("rules", "rule_moi"), rule)]), full=True)
    said = {d.where: d.after for d in one.details}
    assert said["Dòng › thứ 1 › Kết quả › Các cấp duyệt › thứ 1 › thứ 1 › Vai trò"] == minh_phat["roles"]["role_company_director"]["label"]
    assert all(d.before is None for d in one.details) and one.more == 0


def test_a_part_that_has_a_field_called_name(minh_phat, patch):
    """Ô tên là "name" có thể chứa cả một nhóm, ví dụ cột của tên khách trong phần mềm nguồn. Đó không phải tên của phần tử."""
    feed = {"mode": "live", "fields": {"name": {"table": "res.partner", "field": "name"}}}
    [change] = changes(minh_phat, patch(minh_phat, [(("module_instances", "mi_crm1", "data", "customer"), feed)]), full=True)
    assert any(d.after and "res.partner" in d.after for d in change.details) and all(isinstance(d.where, str) for d in change.details)


def test_numbers_of_a_scenario_are_called_by_name(minh_phat, patch):
    [change] = changes(minh_phat, patch(minh_phat, [(("tests", "test_new_limit", "params"), {"big_order": 1000, "self_approve_max": 7})]))
    assert ("Tham số › Đơn giá trị lớn", None, "1.000") in [(d.where, d.before, d.after) for d in change.details]
