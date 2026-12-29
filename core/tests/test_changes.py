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
