import pytest
from core.simulate import run_tests


def test_all_22_sample_scenarios_pass(minh_phat, small_shop):
    assert len(minh_phat["tests"]) + len(small_shop["tests"]) == 22
    assert run_tests(minh_phat) == [] and run_tests(small_shop) == []


def test_wrong_expectation_is_reported_with_what_came_out(minh_phat):
    minh_phat["tests"]["test_discount_head"]["expect"]["levels"] = [["role_company_director"]]
    assert run_tests(minh_phat) == ["Kịch bản “Chiết khấu 8%: Trưởng phòng duyệt”: mong đợi Giám đốc công ty duyệt, "
                                    "thực tế Trưởng phòng duyệt"]


def test_failed_scenario_reads_as_vietnamese(minh_phat):
    minh_phat["params"]["self_approve_max"]["default"] = 8
    assert run_tests(minh_phat)[0] == ("Kịch bản “Chiết khấu 8%: Trưởng phòng duyệt”: mong đợi cần duyệt, thực tế tự duyệt")


def test_failed_hard_rule_and_flow_read_as_vietnamese(minh_phat):
    tests = minh_phat["tests"]
    tests["test_credit_ok"]["expect"]["triggered"] = True
    tests["test_order_expired"]["expect"] = {"end": "done", "visits": ["order"], "skips": ["approve"]}
    minh_phat["tests"] = {k: tests[k] for k in ("test_credit_ok", "test_order_expired")}
    credit, order = run_tests(minh_phat)
    assert credit.endswith(": mong đợi quy tắc chặn, thực tế không chặn")
    assert order.endswith(": mong đợi kết thúc ở “done”, thực tế ở “stopped”; không đi qua bước “Tạo đơn bán”; "
                          "vẫn đi qua bước “Theo cấp của quy tắc”")


def test_scenario_missing_an_answer_says_where(minh_phat):
    del minh_phat["tests"]["test_order_auto"]["answers"]["quote"]
    [message] = run_tests(minh_phat)
    assert minh_phat["tests"]["test_order_auto"]["name"] in message and "$quote.total" in message


def test_blocked_scenario_follows_on_blocked(minh_phat):
    t = minh_phat["tests"]["test_order_auto"]
    t["answers"]["reserve"] = {"outcome": "blocked"}
    t["expect"] = {"end": "stopped", "skips": ["invoice"]}
    assert run_tests(minh_phat) == []


async def test_can_be_called_from_async_code(minh_phat):
    assert run_tests(minh_phat) == []


@pytest.mark.parametrize(("path", "value"), [
    (("test_discount_head", "input", "order_value"), "40000000"), (("test_credit_ok", "facts", "debt"), "chín mươi triệu"),
    (("test_credit_ok", "facts", "credit_limit"), [1]), (("test_discount_edge", "input", "discount"), "năm")])
def test_wrongly_typed_value_is_a_finding_not_a_crash(minh_phat, path, value):
    """BA sửa file bằng tay: một con số nằm trong dấu ngoặc kép là lỗi rất hay gặp."""
    test, part, name = path
    minh_phat["tests"][test][part][name] = value
    [message] = run_tests(minh_phat)
    assert message.startswith(f"Kịch bản “{minh_phat['tests'][test]['name']}”: không chạy được") and "sai kiểu" in message
