"""Nạp file thẳng vào bản chạy bằng đường dẫn dùng một lần. Mọi số liệu ở đây là bịa."""
import hashlib
import json
import logging
from urllib.parse import quote

import pytest
import sqlalchemy as sa

from instance_api.db import make_engine

from .test_commands import command  # noqa: F401

PLACE = {"system_id": "sys_5", "entity": "receivable"}
CSV = "Mã khách,Tên khách,Dư nợ,Hạn mức nợ\nDL-1,Đại lý Bí Mật,90000000,100000000\nDL-2,Đại lý Hai,5000000,20000000\n"
MAPPING = {"customer_id": "Mã khách", "amount": "Dư nợ", "credit_limit": "Hạn mức nợ"}


@pytest.fixture
def say(client, command):  # noqa: F811
    return lambda name, **args: client.post("/internal/command", json=command(command=name, args=args))


@pytest.fixture
def released(client, signer, engine):
    from blueprint import load_example

    with engine.begin() as c:
        c.execute(sa.text("TRUNCATE mirror.load, registry.upload_link CASCADE"))
    doc = load_example("minh-phat")
    doc["module_instances"]["mi_kt1"]["data"]["receivable"] = {"mode": "synced", "every": "1d", "master": True, "system_id": "sys_5"}
    assert client.post("/internal/release", json=signer(blueprint=doc)).status_code == 200


@pytest.fixture
def link(say, released):
    made = []

    def make(**place):
        token = f"token-{len(made)}"
        made.append(token)
        r = say("upload.link", token_hash=hashlib.sha256(token.encode()).hexdigest(), by="lan@example.vn", **(PLACE | place))
        return token if r.status_code == 200 else r

    return make


@pytest.fixture
def send(client):
    def go(token, text=CSV, mapping=None, name="công nợ.csv"):
        head = {"X-Upload-Token": token, "X-File-Name": quote(name)}
        if mapping is not None:
            head["X-Mapping"] = quote(json.dumps(mapping, ensure_ascii=False))
        return client.post("/api/uploads/check", content=text.encode() if isinstance(text, str) else text, headers=head)

    return go


@pytest.fixture
def accept(client):
    return lambda token, load_id: client.post("/api/uploads/accept", json={"load_id": load_id}, headers={"X-Upload-Token": token})


@pytest.fixture
def current(engine):
    def read():
        with engine.connect() as c:
            return c.execute(sa.text("SELECT r.data FROM mirror.row r JOIN mirror.load l ON l.id = r.load_id WHERE l.status = 'current' "
                                     "ORDER BY r.data->>'customer_id'")).scalars().all()

    return read


def test_what_this_link_is_for(client, link):
    r = client.get("/api/uploads/target", headers={"X-Upload-Token": link()})
    got = r.json()
    assert (got["business"], got["label"], got["system"], got["previous"]) == ("Công ty Thử", "Công nợ phải thu", "Bảng chỉ tiêu kinh doanh", None)
    assert [(f["name"], f["label"], f["required"]) for f in got["fields"]][:2] == [("customer_id", "Mã khách", True), ("amount", "Số tiền còn nợ", True)]


def test_first_time_asks_for_the_missing_column(link, send):
    got = send(link()).json()
    assert got["columns"] == ["Mã khách", "Tên khách", "Dư nợ", "Hạn mức nợ"] and got["load_id"] is None
    assert got["mapping"] == {"customer_id": "Mã khách", "credit_limit": "Hạn mức nợ"} and "Số tiền còn nợ" in got["problem"]


def test_check_then_accept(link, send, accept, current):
    token = link()
    got = send(token, mapping=MAPPING).json()
    assert (got["rows"], got["totals"], got["errors"], got["problem"]) == (
        2, [{"label": "Số tiền còn nợ", "value": 95_000_000, "before": None}, {"label": "Hạn mức nợ", "value": 120_000_000, "before": None}], [], None)
    assert current() == []  # trước khi bấm nhận thì chưa có gì đổi
    assert accept(token, got["load_id"]).status_code == 200
    assert current() == [{"customer_id": "DL-1", "amount": 90_000_000, "credit_limit": 100_000_000},
                         {"customer_id": "DL-2", "amount": 5_000_000, "credit_limit": 20_000_000}]


def load(link, send, accept, text=CSV):
    token = link()
    r = send(token, text, MAPPING).json()
    assert accept(token, r["load_id"]).status_code == 200, r
    return r


def test_new_load_replaces_the_old_and_shows_the_change(link, send, accept, current, engine):
    load(link, send, accept)
    second = load(link, send, accept, "Mã khách,Dư nợ,Hạn mức nợ\nDL-3,1000000,1\n")
    assert (second["previous"]["rows"], second["totals"][0]) == (2, {"label": "Số tiền còn nợ", "value": 1_000_000, "before": 95_000_000})
    assert [r["customer_id"] for r in current()] == ["DL-3"]
    for _ in range(4):
        load(link, send, accept)
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT status, count(*) FROM mirror.load GROUP BY 1 ORDER BY 1")).all() == [("current", 1), ("old", 2)]


def test_mapping_is_remembered(link, send, accept):
    load(link, send, accept)
    got = send(link()).json()
    assert got["mapping"] == MAPPING and got["load_id"]


def test_one_bad_row_refuses_the_whole_file(link, send, accept, current):
    load(link, send, accept)
    got = send(link(), CSV + "DL-3,Đại lý Ba,bí mật 123,1\n", MAPPING)
    assert got.json()["errors"] == [{"line": 4, "column": "Dư nợ", "reason": "không phải số tiền, hoặc viết không rõ"}]
    assert got.json()["load_id"] is None and "bí mật" not in got.text and len(current()) == 2


@pytest.mark.parametrize("text, why", [("", "tiêu đề"), ("Mã khách,Dư nợ\n", "không có dòng"), (b"x" * 5_000_001, "5 MB")])
def test_empty_or_huge_file_is_refused(link, send, text, why):
    r = send(link(), text, MAPPING)
    assert r.status_code == 422 and why in r.json()["detail"]


def test_token_expired_used_or_wrong(link, send, accept, engine):
    used = link()
    done = send(used, mapping=MAPPING).json()["load_id"]
    accept(used, done)
    late = link()
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.upload_link SET expires_at = now() - interval '1 second' WHERE used_at IS NULL"))
    answers = [send(t, mapping=MAPPING) for t in (used, late, "bịa".encode(), "")] + [accept(used, done)]
    assert {(r.status_code, r.json()["detail"]) for r in answers} == {(403, "Đường dẫn này đã hết hạn hoặc đã dùng rồi. Hãy lấy đường dẫn mới trong Studio")}


def test_link_cannot_accept_a_load_of_another_link(link, send, accept, current):
    mine = send(link(), mapping=MAPPING).json()["load_id"]
    r = accept(link(), mine)
    assert r.status_code == 409 and current() == []
    assert accept(link(), "la").status_code == 422


def test_file_contents_never_reach_the_log(link, send, accept, engine, caplog):
    caplog.set_level(logging.DEBUG)
    load(link, send, accept)
    send(link(), CSV + "DL-3,x,hỏng,1\n", MAPPING)
    said = " ".join(r.getMessage() for r in caplog.records)
    assert "Bí Mật" not in said and "DL-1" not in said and "90000000" not in said
    with engine.connect() as c:
        kept = c.execute(sa.text("SELECT string_agg(data::text, ' ') FROM audit.entry WHERE action = 'file.loaded'")).scalar_one()
    assert "DL-1" not in kept


def test_a_database_error_does_not_print_the_rows(link, send, engine, caplog):
    """Hết chỗ hay mất kết nối giữa lúc ghi: người nạp thấy câu dễ hiểu, log không có dòng nào của file."""
    token = link()
    with engine.begin() as c:
        c.execute(sa.text("ALTER TABLE mirror.row ADD CONSTRAINT hong CHECK (data->>'customer_id' <> 'DL-1')"))
    try:
        r = send(token, mapping=MAPPING)
    finally:
        with engine.begin() as c:
            c.execute(sa.text("ALTER TABLE mirror.row DROP CONSTRAINT hong"))
    assert r.status_code == 503 and "DL-1" not in r.text
    assert "DL-1" not in caplog.text and "90000000" not in caplog.text


def test_errors_hide_what_was_being_written(database_url):
    with pytest.raises(sa.exc.DBAPIError) as e, make_engine(database_url).begin() as c:
        c.execute(sa.text("SELECT CAST(:x AS integer)"), {"x": "BIMAT"})
    assert "[SQL parameters hidden" in str(e.value)


def test_link_command_needs_a_spreadsheet_system(link):
    for place in ({"system_id": "sys_1"}, {"entity": "stock"}, {"entity": "khong_co"}):
        r = link(**place)
        assert r.status_code == 409 and "không lấy từ file" in r.json()["detail"]


def test_what_the_studio_sees(say, link, send, accept):
    before = say("files.state").json()
    assert {(f["system_id"], f["entity"], f["label"], len(f["loads"])) for f in before} == {
        ("sys_5", "receivable", "Công nợ phải thu", 0), ("sys_5", "sales_target", "Chỉ tiêu bán hàng", 0)}
    load(link, send, accept)
    [debts] = [f for f in say("files.state").json() if f["entity"] == "receivable"]
    [one] = debts["loads"]
    assert (one["rows"], one["loaded_by"], one["current"], one["totals"][0]["value"], debts["every"]) == (2, "lan@example.vn", True, 95_000_000, "1d")
