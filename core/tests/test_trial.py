from core.trial import TrialField, TrialFlow, trial_flows


SCHEDULE = TrialFlow("wf_plan_schedule", "Xếp lịch sản xuất", [])


def test_flows_a_person_can_try(minh_phat):
    """Đơn đọc từ tin nhắn cần AI nên chưa chạy thử được. Đại lý và mặt hàng thì hệ thống tự điền."""
    assert trial_flows(minh_phat) == [
        TrialFlow("wf_quick_order", "Đơn nhân viên nhập tay", [TrialField("discount", "Chiết khấu, ghi 0 nếu không có", "percent", True)]), SCHEDULE]


def test_small_shop(small_shop):
    assert trial_flows(small_shop) == [TrialFlow("wf_spend", "Đề nghị chi tiền", [TrialField("amount", "Số tiền", "money", True)])]


def test_agent_inside_a_subflow_counts(minh_phat):
    minh_phat["workflows"]["wf_quick_order"]["steps"]["quote"] = {"type": "subflow", "workflow_id": "wf_wholesale_order", "with": {}, "next": "decide"}
    assert trial_flows(minh_phat) == [SCHEDULE]


def test_flow_that_only_starts_by_itself(minh_phat):
    minh_phat["workflows"]["wf_quick_order"]["start"] = {"event": {}}
    assert trial_flows(minh_phat) == [SCHEDULE]


def test_design_without_flows(minimal_doc):
    assert trial_flows(minimal_doc()) == []
