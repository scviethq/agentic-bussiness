"""Hồ sơ đang dở phải chạy tiếp được sau khi cập nhật phần mềm.

Temporal khôi phục một hồ sơ bằng cách chạy lại mã luồng trên lịch sử đã ghi. Mã mới ra lệnh khác đi thì hồ sơ đó đứng.
Test này cho mã hiện tại chạy lại các lịch sử đã lưu trong `histories/`.

Hỏng ở đây nghĩa là bản cập nhật sẽ làm đứng hồ sơ đang chạy của khách: dùng `workflow.patched` để giữ đường cũ, đừng ghi
đè file. Thêm đường đi mới thì thêm lịch sử mới: `RECORD_HISTORIES=1 uv run pytest services/engine -k record`; file đã có thì giữ nguyên.
"""

import json
import os
import re
from pathlib import Path

import pytest
from temporalio.client import WorkflowHistory
from temporalio.worker import Replayer

from engine.workflow import BusinessRun

HISTORIES = Path(__file__).parent / "histories"
LINES = [{"product_id": "SP-1", "quantity": 2}, {"product_id": "SP-2", "quantity": 1}]


@pytest.mark.parametrize("name", ["straight", "approved", "undone"])
async def test_saved_runs_still_replay(name):
    text = (HISTORIES / f"{name}.json").read_text(encoding="utf-8")
    await Replayer(workflows=[BusinessRun]).replay_workflow(WorkflowHistory.from_json(f"run-{name}", text))


async def straight(office):
    run_id = await office.order(discount=3, items=LINES)
    await office.deliver(await office.waiting_delivery(run_id))
    return run_id, "done"


async def approved(office):
    """Nhắc một lần, hai cấp duyệt, rồi giám đốc cho qua hạn mức nợ."""
    run_id = await office.order(discount=8, customer="KH-1", items=[{"product_id": f"SP-{i}", "quantity": 8} for i in (1, 2, 3)])
    ask = await office.approval(run_id)
    await office.env.sleep(24 * 3600)
    await office.desk.decide(str(ask["id"]), "u_head", "approved")
    await office.approval(run_id, level=1)
    await office.desk.decide(str(ask["id"]), "u_director", "approved")
    waiver = (await office.until(lambda: office.world.sql("SELECT id FROM runtime.approval WHERE status = 'open' AND rule_id IS NOT NULL")))[0]
    await office.desk.decide(str(waiver["id"]), "u_director", "approved", "Khách quen")
    await office.deliver(await office.waiting_delivery(run_id))
    return run_id, "done"


async def undone(office):
    """Nguồn ngừng, chủ thử lại; thiếu hàng, chủ hủy; lùi hết."""
    office.world.fail("order", "create", "before", "down", times=5)
    run_id = await office.order(items=[{"product_id": "SP-1", "quantity": 2}, {"product_id": "SP-2", "quantity": 11}])
    await office.status(run_id, "exception")
    await office.desk.resolve(run_id, "u_owner", "retry", "Đã bật lại")
    await office.until(lambda: office.world.rows("reservation"))
    await office.status(run_id, "exception")
    await office.desk.resolve(run_id, "u_owner", "cancel", "Hết hàng")
    return run_id, "cancelled"


@pytest.mark.skipif("RECORD_HISTORIES" not in os.environ, reason="chỉ chạy khi cần lưu thêm lịch sử")
@pytest.mark.parametrize("play", [straight, approved, undone], ids=lambda f: f.__name__)
async def test_record(office, play):
    file = HISTORIES / f"{play.__name__}.json"
    if file.exists():
        pytest.skip("đã có, không ghi đè")
    run_id, ended = await play(office)
    await office.status(run_id, ended)
    handle = office.env.client.get_workflow_handle(f"run-{run_id}")
    await handle.result()
    text = (await handle.fetch_history()).to_json()
    text = re.sub(r'"identity":\s*"[^"]*"', '"identity": "test"', text)  # tên máy của người lưu
    text = re.sub(r'"stackTrace":\s*"(?:[^"\\]|\\.)*"', '"stackTrace": ""', text)  # đường dẫn trên máy đó
    HISTORIES.mkdir(exist_ok=True)
    file.write_text(json.dumps(json.loads(text), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
