"""AI: ai được hỏi, vòng lặp, chat và bước đọc của luồng. Model là người đóng thế."""
import json
from types import SimpleNamespace

import httpx
import pytest
from login import Box
from starlette.testclient import TestClient

from ai_gateway.main import app as gateway_app
from engine import agent, ai
from engine.activities import Place
from engine.ai import Ai, AiDown, AiOff
from engine.chat import Chat
from engine.errors import NotAllowed
from engine.reader import Reader, Unreadable
from engine.views import Viewer

from .ai_help import Model, say, use

LAN = Viewer("u_sale", False)
FIND, START = "mi_crm1__crm_find_customer", "start__wf_quick_order"


@pytest.fixture
def box():
    return Box(Box.new_key())


@pytest.fixture
def real(world, engine):
    world.sql("INSERT INTO registry.ai_setting (real_on_at) VALUES (now())")
    world.sql("INSERT INTO registry.source_user VALUES ('u_sale', 'sys_3', '17')")
    return world


@pytest.fixture
def chat(real, engine, box):
    def go(*script):
        model = Model(*script)
        made = Chat(Ai(engine, "http://ai", model.transport()), box)

        def ask(text, conversation=None, who=LAN, **more):
            got = made.ask(who, real.sources, conversation, text, **more)
            if "turn_id" in got:
                made.answer(who, real.sources, got["turn_id"])
                got |= made.read(who, real.sources, got["conversation_id"])
            return got

        made.say, made.model = ask, model
        return made

    return go


def sent(model):
    return json.dumps(model.asked, ensure_ascii=False)


def result(body):
    return json.loads(body["messages"][-1]["content"][0]["content"])


# ---- ai được hỏi, và tiền


def test_real_people_wait_for_the_switch_and_trial_accounts_do_not(world, engine):
    model = Model(say("ừ"), say("ừ"))
    a = Ai(engine, "http://ai", model.transport())
    with pytest.raises(AiOff, match="chưa được bật"):
        a.ask("chat:1", "u_sale", False, "default", "s", [], [{"role": "user", "content": "x"}])
    a.ask("chat:1", "u_sale", True, "default", "s", [], [{"role": "user", "content": "x"}])
    model.key = False
    with pytest.raises(AiOff, match="nhập khóa trước"):
        a.allow_real(True, "u_owner")
    model.key = True
    a.allow_real(True, "u_owner")
    a.ask("chat:2", "u_sale", False, "default", "s", [], [{"role": "user", "content": "x"}])
    assert [m["fake_ok"] for m in model.asked] == [True, False]
    a.drop_key("u_owner")
    assert a.why_off(False) and [r["action"] for r in world.sql("SELECT action FROM audit.entry WHERE action LIKE 'ai.%' ORDER BY id")] == ["ai.real_on", "ai.real_off", "ai.key_removed"]


@pytest.mark.parametrize("over", ["stop", "warn"])
def test_monthly_budget(real, engine, minh_phat, over):
    minh_phat["ai"] |= {"monthly_budget_vnd": 100, "over_budget": over}
    real.publish(minh_phat)
    a = Ai(engine, "http://ai", Model(say("1"), say("2")).transport())
    go = lambda: a.ask("chat:1", None, False, "default", "s", [], [{"role": "user", "content": "x"}])
    go()
    assert a.status() | {"real_on_at": 0} == {"key": True, "models": {}, "down": None, "real_on_at": 0, "spent": 100, "calls": 1, "suspect": 0, "budget": 100, "stops": over == "stop", "near": True}
    if over == "stop":
        with pytest.raises(AiOff, match="hết ngân sách"):
            go()
    else:
        go()


def test_every_call_is_logged_before_it_leaves(real, engine):
    a = Ai(engine, "http://ai", Model(lambda _: real.sql("SELECT status FROM privacy.ai_call") and say("a"), httpx.Response(503, json={"detail": "Đang quá tải"})).transport())
    one, two = {"role": "user", "content": "một"}, {"role": "user", "content": "hai"}
    a.ask("chat:1", None, False, "default", "câu dặn", [], [one])
    with pytest.raises(AiDown, match="quá tải"):
        a.ask("chat:1", None, False, "default", "câu dặn", [], [one, two], logged=1)
    rows = real.sql("SELECT request, status, error, cost_vnd FROM privacy.ai_call ORDER BY at")
    assert rows[0]["request"]["system"] == "câu dặn" and rows[1]["request"] == {"from": 1, "messages": [two]}
    assert [(r["status"], r["error"], r["cost_vnd"]) for r in rows] == [("done", None, 100), ("failed", "Đang quá tải", 0)]


def test_old_talk_is_dropped_but_the_money_stays(chat, world, engine):
    c = chat(say("chào")).say("chào")
    world.sql("UPDATE agent.conversation SET updated_at = now() - interval '181 days'")
    world.sql("UPDATE privacy.ai_call SET at = now() - interval '366 days'")
    ai.tidy(engine)
    assert world.sql("SELECT 1 FROM agent.conversation WHERE id = :i", i=c["conversation_id"]) == []
    assert world.sql("SELECT request, cost_vnd FROM privacy.ai_call") == [{"request": None, "cost_vnd": 100}]


# ---- vòng lặp


def test_the_loop_stops_at_its_limits_and_never_keeps_a_cut_answer():
    answers = iter([use("t", {}, "1"), use("t", {}, "2"), use("t", {}, "3")])
    ask = lambda _: next(answers) | {"cost_vnd": 40, "abroad": True}
    end = agent.run(ask, lambda *_: agent.Answer("x"), [{"role": "user", "content": "h"}], agent.Limits(2, 1000))
    assert (end.how, end.steps, end.cost_vnd) == ("limit", 2, 80) and "hết số bước" in end.problem
    answers = iter([use("t", {}), use("t", {})])
    assert agent.run(ask, lambda *_: agent.Answer("x"), [{"role": "user", "content": "h"}], agent.Limits(9, 40)).steps == 1
    kept = []
    end = agent.run(lambda _: {"stop": "refusal", "content": [{"type": "text", "text": "dở"}], "cost_vnd": 1, "abroad": True}, None, [{"role": "user", "content": "h"}], agent.Limits(9, 40), kept.append)
    assert end.problem == "AI từ chối trả lời câu này" and kept == [] and end.text == ""


@pytest.mark.parametrize("data,why", [({"period": ["2026-12-01"]}, "ngày đầu"), ({"period": ["2026-12-31", "2026-12-01"]}, "ngày đầu"), ({"items": [{"product_id": "A"}]}, "quantity"),
                                      ({"items": [{"product_id": "A", "quantity": 0}]}, "quantity"), ({"n": "3"}, "số"), ({"lạ": 1}, "Không có ô")])
def test_arguments_of_the_wrong_shape(data, why):
    assert why in agent.problem({"period": {"type": "list"}, "items": {"type": "list"}, "n": {"type": "number"}}, data)


# ---- chat


def test_an_answer_uses_codes_abroad_and_names_at_home(chat, real):
    c = chat(use(FIND, {"q": "hai"}), lambda b: say(f"Đó là **{result(b)['rows'][0]['customer_name']}**"))
    got = c.say("Tìm Đại lý Hai giúp tôi")
    [turn] = got["turns"]
    assert (turn["question"], turn["answer"], turn["status"]) == ("Tìm Đại lý Hai giúp tôi", "Đó là **Đại lý Hai**", "done")
    assert "Đại lý Hai" not in sent(c.model) and "Đại lý Hai" not in str(real.sql("SELECT * FROM agent.message")) + str(real.sql("SELECT request, reply FROM privacy.ai_call"))
    [step] = turn["steps"]
    assert (step["label"], step["sources"], step["rows"]) == ("Tìm khách theo tên hoặc mã", ["Bán buôn và khách hàng"], 1) and step["asked"] == [{"label": "Tìm", "value": "hai"}]


def test_the_conversation_only_grows(chat):
    c = chat(use(FIND, {"q": "hai"}), say("xong"), say("chào lại"))
    first = c.say("tìm giúp")
    c.say("cảm ơn", first["conversation_id"])
    one, two, three = (m["messages"] for m in c.model.asked)
    assert two[:1] == one and three[: len(two)] == two and three[1]["content"][0]["type"] == "thinking"
    assert len({json.dumps([m["system"], m["tools"]]) for m in c.model.asked}) == 1


def test_a_cut_turn_does_not_break_the_next(chat, real):
    def crash(_):
        raise RuntimeError("máy chủ tắt")

    c = chat(use(FIND, {"q": "hai"}), say("tiếp"))
    real_run, agent.run = agent.run, lambda ask, tool, *a: real_run(ask, crash_tool, *a)
    crash_tool = lambda *_: crash(None)
    try:
        first = c.say("tìm giúp")
    finally:
        agent.run = real_run
    assert first["turns"][0]["status"] == "failed" and "Hãy hỏi lại" in first["turns"][0]["error"]
    assert c.say("lại nào", first["conversation_id"])["turns"][1]["answer"] == "tiếp"
    assert c.model.asked[-1]["messages"][-1]["content"][0] == {"type": "tool_result", "tool_use_id": "toolu_1", "content": "Bị ngắt giữa chừng, chưa có kết quả", "is_error": True}


def test_only_tools_of_ones_own_roles(chat):
    c = chat(say("a"), say("b"), use("mi_kt1__accounting_list_receivables", {}), say("Tôi không xem được"))
    c.say("x")
    c.say("x", who=Viewer("u_accountant", False))
    mine, theirs = ({t["name"] for t in m["tools"]} for m in c.model.asked[:2])
    assert START in mine and START not in theirs
    assert "mi_kt1__accounting_list_receivables" in theirs - mine and not any("create_order" in t for t in mine | theirs)
    c.say("nợ của khách")
    assert result_error(c.model.asked[-1]) == "Không có tool này"


def result_error(body):
    block = body["messages"][-1]["content"][0]
    assert block["is_error"]
    return block["content"]


def test_a_right_taken_away_counts_in_the_middle_of_a_talk(chat, real):
    c = chat(say("chào"), use(FIND, {"q": "hai"}), say("không xem được"))
    first = c.say("chào")
    real.sql("DELETE FROM registry.user_role WHERE user_id = 'u_sale'")
    c.say("tìm giúp", first["conversation_id"])
    assert "không có quyền" in result_error(c.model.asked[-1])


def test_a_card_writes_nothing_until_pressed(chat, real, engine):
    order = {"customer_id": "KH-2", "items": [{"product_id": "SP-1", "quantity": 2}], "discount": 0}
    c = chat(use(START, order), say("Đang chờ bạn xác nhận"), say("Đã gửi"))
    got = c.say("lên đơn giúp")
    [card] = got["turns"][0]["cards"]
    assert card["status"] == "open" and [x.value for x in card["input"]] == ["Đại lý Hai", [{"name": "Máy bơm 1", "quantity": 2}], 0]
    assert real.sql("SELECT 1 FROM runtime.workflow_run") == [] and "Chưa làm gì" in str(c.model.asked[1]["messages"][-1])
    with pytest.raises(NotAllowed):
        c.decide(Viewer("u_admin", False), card["id"], True)
    want = c.decide(LAN, card["id"], True)
    assert (want["workflow_id"], want["data"]) == ("wf_quick_order", order) and c.decide(LAN, card["id"], True) == want
    with pytest.raises(NotAllowed, match="đã được xác nhận"):
        c.decide(LAN, card["id"], False)
    c.say("rồi", got["conversation_id"])
    assert "Người dùng đã xác nhận thẻ" in str(c.model.asked[-1]["messages"][-1])


def test_a_card_cannot_name_things_that_do_not_exist_and_expires(chat, real):
    lines = [{"product_id": "SP-1", "quantity": 2}]
    c = chat(use(START, {"customer_id": "KH-404", "items": lines, "discount": 0}), use(START, {"customer_id": "KH-2", "items": lines}, "2"),
             use(START, {"customer_id": "KH-2", "items": lines, "discount": 0}, "3"), say("xong"))
    got = c.say("lên đơn")
    assert "KH-404" in result_error(c.model.asked[1]) and "Chưa nhập" in result_error(c.model.asked[2])
    [card] = got["turns"][0]["cards"]
    real.sql("UPDATE agent.card SET created_at = now() - interval '25 hours'")
    with pytest.raises(NotAllowed, match="quá một ngày"):
        c.decide(LAN, card["id"], True)


def test_a_name_shared_by_two_people_is_asked_on_screen(chat, real):
    real.source("customer").seed("customer", [{"customer_id": "KH-9", "name": "Đại lý Hai"}])
    c = chat(say("ừ"))
    got = c.say("nợ của Đại lý Hai")
    [ask] = got["unsure"]
    assert ask["text"] == "Đại lý Hai" and {x["hint"] for x in ask["choices"]} == {"mã KH-2", "mã KH-9"} and c.model.asked == []
    nine = next(x["code"] for x in ask["choices"] if x["hint"] == "mã KH-9")
    got = c.say("nợ của Đại lý Hai", picked={"Đại lý Hai": nine})
    assert nine in sent(c.model) and got["turns"][0]["question"] == "nợ của Đại lý Hai"


def test_a_customer_picked_by_hand(chat):
    c = chat(use(FIND, {"q": "x"}), say("ừ"))
    got = c.say("nợ của @Đại lý Hai", mentions=[{"text": "@Đại lý Hai", "key": "customer_id", "id": "KH-2"}])
    assert got["turns"][0]["question"] == "nợ của Đại lý Hai" and "cus_" in str(c.model.asked[0]["messages"]) and "Đại lý" not in str(c.model.asked[0]["messages"])


def test_polling_costs_nothing_when_nothing_changed(chat, real):
    c = chat(say("ừ"))
    got = c.say("nợ của Đại lý Hai")
    before = real.sql("SELECT count(*) AS n FROM privacy.reveal_log")
    assert c.read(LAN, real.sources, got["conversation_id"], got["version"])["turns"] is None
    assert real.sql("SELECT count(*) AS n FROM privacy.reveal_log") == before


def test_one_question_at_a_time_and_only_ones_own(chat, real):
    c = chat()
    got = c.ask(LAN, real.sources, None, "một")
    with pytest.raises(NotAllowed, match="chờ một chút"):
        c.ask(LAN, real.sources, got["conversation_id"], "hai")
    with pytest.raises(NotAllowed, match="Không có hội thoại"):
        c.read(Viewer("u_admin", False), real.sources, got["conversation_id"])
    c.restarted()
    assert c.read(LAN, real.sources, got["conversation_id"])["turns"][0]["status"] == "failed"
    c.remove(LAN, got["conversation_id"])
    assert c.list(LAN) == []


def test_source_down_means_no_question_leaves(chat, real):
    from adapters import SourceDown

    def down(*_, **__):
        raise SourceDown("mất mạng")

    c = chat(say("ừ"))
    sources, real.sources = real.sources, {**real.sources, "sys_3": SimpleNamespace(read=down)}
    with pytest.raises(SourceDown):
        c.say("nợ của Đại lý Hai")
    real.sources = sources
    assert c.model.asked == []


# ---- bước đọc của luồng

OUTPUT = {"customer_id": {"type": "string"}, "items": {"type": "list"}, "discount": {"type": "percent"}}


@pytest.fixture
def read(real, engine, box):
    def go(*script, message="Đại lý Hai lấy 2 máy bơm B1, gọi 0901234567"):
        model = Model(*script)
        place = Place(real.new_run("wf_wholesale_order"), "ou_trade_sales", "read", 1, 1)
        return model, lambda: Reader(Ai(engine, "http://ai", model.transport()), box)(place, "agent_order_reader", {"message": message}, OUTPUT, real.sources)

    return go


def test_the_reader_hands_back_real_ids(read):
    lines = [{"product_id": "SP-1", "quantity": 2}]
    code = lambda b: result(b)["rows"][0]["customer_name"]
    model, go = read(use(FIND, {"q": "hai"}), lambda b: use("nop_ket_qua", {"customer_id": code(b), "items": lines}, "2"))
    assert go() == {"customer_id": "KH-2", "items": lines, "discount": None}
    assert "Đại lý Hai" not in sent(model) and "0901234567" not in sent(model) and model.asked[0]["profile"] == "strong"


def test_the_reader_is_corrected_reminded_then_gives_up(read):
    model, go = read(say("Khách lấy 2 máy"), use("nop_ket_qua", {"discount": "8%"}), use("nop_ket_qua", {"discount": 8}, "2"))
    assert go()["discount"] == 8 and "phải là số" in result_error(model.asked[2])
    with pytest.raises(Unreadable):
        read(say("a"), say("b"))[1]()


# ---- model giả, đi qua đúng cổng AI


def test_the_fake_model_plays_the_whole_path(world, engine, box, tmp_path, monkeypatch):
    from engine.sources import ViewSources

    monkeypatch.setenv("AI_SECRETS_DIR", str(tmp_path))
    world.sql("UPDATE registry.app_user SET trial = true")
    a = Ai(engine)
    a.http = TestClient(gateway_app())
    c, lan, sources = Chat(a, box), Viewer("u_sale", True), ViewSources(engine, True)
    ask = lambda text: (g := c.ask(lan, sources, None, text), c.answer(lan, sources, g["turn_id"]), c.read(lan, sources, g["conversation_id"]))[2]["turns"][0]
    stock = ask("Tồn kho mặt hàng MAU-01")
    assert stock["fake"] and stock["answer"].startswith("Có ") and stock["steps"][0]["label"] == "Tồn kho theo mặt hàng và kho"
    name = next(r["name"] for r in sources["sys_3"].read("customer"))
    order = ask(f"Lập đơn nhân viên nhập tay cho {name}: 2 MAU-01 chiết khấu 5%")
    assert [x.value for x in order["cards"][0]["input"]][0] == name, order


async def test_what_the_ai_read_reaches_the_person_who_checks_it(temporal, real, engine, box, new_office):
    from engine import work
    from engine.desk import Desk
    from engine.worker import make_worker

    lines = [{"product_id": "SP-1", "quantity": 2}]
    model = Model(use(FIND, {"q": "hai"}), lambda b: use("nop_ket_qua", {"customer_id": result(b)["rows"][0]["customer_name"], "items": lines}, "2"))
    async with make_worker(temporal.client, engine, real.sources, Reader(Ai(engine, "http://ai", model.transport()), box)):
        office = new_office(temporal, Desk(engine, temporal.client), real)
        run_id = await office.desk.start("wf_wholesale_order", "u_admin", "ou_trade_sales", {"message": "Đại lý Hai lấy 2 máy bơm"}, "r1")
        await office.task(run_id)
        [task] = work.run_page(engine, real.sources, "u_admin", run_id)["tasks"]
        assert {k: task["values"].get(k) for k in OUTPUT} == {"customer_id": "KH-2", "items": lines, "discount": None}
    assert "Đại lý Hai" not in sent(model)


async def test_a_step_without_ai_waits_for_the_owner(temporal, world, engine, box, new_office):
    from engine.desk import Desk
    from engine.worker import make_worker

    async with make_worker(temporal.client, engine, world.sources, Reader(Ai(engine, "http://ai", Model().transport()), box)):
        office = new_office(temporal, Desk(engine, temporal.client), world)
        run_id = await office.desk.start("wf_wholesale_order", "u_admin", "ou_trade_sales", {"message": "x"}, "r1")
        assert "chưa được bật" in (await office.task(run_id, "stuck"))["note"]
