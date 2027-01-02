import pytest

from core.checks import check
from core.compiler import CompileError, compile_blueprint


def blocking(doc, catalog):
    return [f for f in check(doc, catalog) if f.blocking]


def test_bad_design_is_blocked(bad_case, minh_phat, catalog, patch):
    assert bad_case["expect"] in {f.code for f in blocking(patch(minh_phat, bad_case["set"]), catalog)}


def test_good_design_passes(good_case, minh_phat, catalog, patch):
    assert blocking(patch(minh_phat, good_case["set"]), catalog) == []


def test_design_with_a_warning_still_passes(notice_case, minh_phat, catalog, patch):
    found = check(patch(minh_phat, notice_case["set"]), catalog)
    assert [f for f in found if f.blocking] == []
    hits = [f for f in found if f.code == notice_case["expect"] and notice_case["contains"] in f.message]
    assert len(hits) == notice_case.get("count", 1)


def test_both_examples_pass(minh_phat, small_shop, catalog):
    assert blocking(minh_phat, catalog) == [] and blocking(small_shop, catalog) == []


def test_wrong_shape_stops_the_other_checks(minh_phat, catalog):
    del minh_phat["roles"]
    assert {f.code for f in check(minh_phat, catalog)} == {"schema"}


def test_optional_field_feeding_a_required_input(minh_phat, catalog):
    del minh_phat["workflows"]["wf_quick_order"]["start"]["manual"]["input"]["discount"]["required"]
    [f] = blocking(minh_phat, catalog)
    assert f.code == "K03" and "discount" in f.message and "decide" in f.message


def test_optional_field_of_a_task_feeding_a_required_input(minh_phat, catalog):
    del minh_phat["workflows"]["wf_wholesale_order"]["steps"]["review"]["output"]["discount"]["required"]
    [f] = blocking(minh_phat, catalog)
    assert f.code == "K03" and "review" in f.message


def test_optional_list_cannot_be_looped_over(minh_phat, catalog):
    del minh_phat["workflows"]["wf_quick_order"]["start"]["manual"]["input"]["items"]["required"]
    assert any(f.code == "K03" and "reserve" in f.message and "for_each" in f.message for f in blocking(minh_phat, catalog))


def test_undo_tool_that_cannot_get_its_input(minh_phat, catalog):
    minh_phat["workflows"]["wf_quick_order"]["steps"]["reserve"]["undo"] = "crm.move_visit"
    assert any(f.code == "K03" and "crm.move_visit" in f.message and "visit_id" in f.message for f in blocking(minh_phat, catalog))


def test_compile_gives_what_the_engine_reads(minh_phat, catalog):
    p = compile_blueprint(minh_phat, catalog)
    assert p.params["self_approve_max"] == 5 and p.params["approval_deadline"] == "48h"
    assert set(p.workflows) == {"wf_wholesale_order", "wf_quick_order", "wf_remind_debt_file", "wf_plan_schedule"}
    assert p.ruled_tools >= {"sales.create_order", "inventory.reserve"}
    assert len(p.content_hash) == 64


def test_compile_refuses_a_design_with_errors(minh_phat, catalog):
    minh_phat["rules"]["rule_discount_approval"]["rows"].pop()
    with pytest.raises(CompileError) as e:
        compile_blueprint(minh_phat, catalog)
    assert {f.code for f in e.value.findings} == {"K04"} and "K04" in str(e.value)


def test_field_the_source_cannot_show_is_a_warning(minh_phat, catalog):
    k20 = [f.message for f in check(minh_phat, catalog) if f.code == "K20"]
    assert any("accounting.customer_debt: credit_limit chưa nối tới trường nào" in m for m in k20)
