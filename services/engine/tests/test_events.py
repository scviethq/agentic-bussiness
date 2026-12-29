"""Sự kiện từ phần mềm nguồn: tới sớm, tới trùng, tới nhầm."""


async def test_delivered_before_we_started_waiting(office, world):
    """Kho báo giao xong khi luồng còn đang giữ hàng; báo trùng hai lần. Vẫn một hóa đơn."""
    run_id = await office.order(items=[{"product_id": "SP-1", "quantity": 2}, {"product_id": "SP-2", "quantity": 11}])
    await office.status(run_id, "exception")  # kẹt vì thiếu hàng, chưa tới bước chờ
    order_id = world.rows("order")[0]["order_id"]
    await office.deliver(order_id, "ev-1")
    await office.deliver(order_id, "ev-1")
    await office.desk.resolve(run_id, "u_owner", "skip", "Kho đã giao đủ từ kho khác", {"all_reserved": True})
    await office.status(run_id, "done")
    await office.deliver(order_id, "ev-2")
    assert len(world.rows("einvoice")) == 1


async def test_two_sources_may_use_the_same_event_number(office, world):
    from datetime import UTC, datetime

    run_id = await office.order()
    order_id = await office.waiting_delivery(run_id)
    await office.desk.receive_event("17", "sales.order_confirmed", "mi_ban1", {"order_id": order_id}, datetime.now(UTC))
    await office.deliver(order_id, "17")
    await office.status(run_id, "done")


async def test_one_delivery_ends_one_wait(office, world, minh_phat):
    """Hai bước cùng chờ một loại sự kiện: một lần giao không tính cho cả hai."""
    steps = minh_phat["workflows"]["wf_quick_order"]["steps"]
    steps["again"] = {**steps["deliver"], "name": "Chờ đợt giao thứ hai"}
    steps["deliver"] = {**steps["deliver"], "on": {"received": "again", "expired": "stuck"}}
    world.publish(minh_phat)
    run_id = await office.order()
    order_id = await office.waiting_delivery(run_id)
    await office.deliver(order_id)
    await office.until(lambda: world.sql("SELECT 1 FROM runtime.event_wait WHERE step = 'again'"), "bước chờ thứ hai")
    await office.env.sleep(5)
    assert world.rows("einvoice") == []
    await office.deliver(order_id)
    await office.status(run_id, "done")


async def test_event_for_another_order_is_ignored(office, world):
    first, second = await office.order(), await office.order(customer="KH-1")
    await office.waiting_delivery(first)
    await office.waiting_delivery(second)
    orders = {o["customer_id"]: o["order_id"] for o in world.rows("order")}
    await office.deliver("DH-khong-co")
    await office.deliver(orders["KH-1"])
    await office.status(second, "done")
    assert office.run(first)["status"] == "running"
    assert len(world.rows("einvoice")) == 1


async def test_nothing_delivered_in_two_weeks_asks_a_person(office, world):
    run_id = await office.order()
    await office.waiting_delivery(run_id)
    await office.env.sleep(15 * 24 * 3600)
    assert "Chờ kho giao xong: quá hạn" in (await office.status(run_id, "exception"))["reason"]
    assert world.rows("einvoice") == []
