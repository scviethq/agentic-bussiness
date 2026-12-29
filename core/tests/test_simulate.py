from core.simulate import run_tests


def test_all_20_sample_scenarios_pass(minh_phat, small_shop):
    assert len(minh_phat["tests"]) + len(small_shop["tests"]) == 20
    assert run_tests(minh_phat) == [] and run_tests(small_shop) == []


def test_wrong_expectation_is_reported_with_what_came_out(minh_phat):
    minh_phat["tests"]["test_discount_head"]["expect"]["action"] = "auto"
    [message] = run_tests(minh_phat)
    assert "test_discount_head" in message and "approve" in message


def test_scenario_missing_an_answer_says_where(minh_phat):
    del minh_phat["tests"]["test_order_auto"]["answers"]["quote"]
    [message] = run_tests(minh_phat)
    assert "test_order_auto" in message and "$quote.total" in message


def test_blocked_scenario_follows_on_blocked(minh_phat):
    t = minh_phat["tests"]["test_order_auto"]
    t["answers"]["reserve"] = {"outcome": "blocked"}
    t["expect"] = {"end": "stopped", "skips": ["invoice"]}
    assert run_tests(minh_phat) == []


async def test_can_be_called_from_async_code(minh_phat):
    assert run_tests(minh_phat) == []
