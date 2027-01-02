import json
import threading
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from release_signing import generate_keypair, sign

from site_agent import agent as agent_module
from site_agent import guard
from site_agent.agent import Agent
from site_agent.site import Site

PRIVATE, PUBLIC = generate_keypair()
SPEC = {"project": "biz-duc-anh-live", "instance_id": "i", "business_name": "Đức Anh", "port": None, "bundle_version": "0.19.0",
        "release_public_keys": [PUBLIC], "image_prefix": "agentic", "url": "https://erp"}


class Compose:
    def __init__(self):
        self.calls = []

    def create(self, spec, compose):
        self.calls.append(("create", spec.project))

    def stop(self, project):
        self.calls.append(("stop", project))


def make(folder, studio=None, workspace=None):
    site = Site("https://studio", "khach-duc-anh", "t", "https://erp", "agentic", (PUBLIC,), "age1")
    site.save(folder)
    client = lambda handler: httpx.Client(base_url="http://x", transport=httpx.MockTransport(handler or (lambda r: httpx.Response(204))))  # noqa: E731
    return Agent(folder, site, Compose(), client(studio), client(workspace))


@pytest.fixture
def agent(tmp_path):
    return make(tmp_path)


def errand(kind="stop", args=None, key=PRIVATE, **change):
    payload = {"errand": str(uuid.uuid4()), "server": "khach-duc-anh", "kind": kind, "issued_at": datetime.now(UTC).isoformat(),
               "args": {"project": "biz-duc-anh-live"} if args is None else args, **change}
    return sign(payload, key).model_dump()


def test_a_good_errand_is_done_once(agent):
    e = errand()
    agent.work(e)
    with pytest.raises(guard.Refused, match="đã làm rồi"):
        agent.work(e)
    assert agent.driver.calls == [("stop", "biz-duc-anh-live")]


def test_replay_is_refused_after_a_restart(tmp_path):
    e = errand()
    make(tmp_path).work(e)
    again = make(tmp_path)
    with pytest.raises(guard.Refused, match="đã làm rồi"):
        again.work(e)
    assert again.driver.calls == []


def changed(e):
    e["payload"]["args"] = {"project": "biz-khac-live"}
    return e


@pytest.mark.parametrize("e, said", [
    (lambda: errand(key=generate_keypair()[0]), "chữ ký"),
    (lambda: changed(errand()), "chữ ký"),
    (lambda: errand(server="khach-khac"), "server khác"),
    (lambda: errand(issued_at=(datetime.now(UTC) - timedelta(minutes=6)).isoformat()), "5 phút"),
    (lambda: errand(issued_at=(datetime.now(UTC) + timedelta(minutes=6)).isoformat()), "5 phút"),
    (lambda: errand(kind="shell"), "chưa biết"),
    (lambda: errand(args={"project": "biz-duc-anh-live", "la": 1}), "không hiểu"),
    (lambda: errand(args={"project": "agentic-site"}), "tên bản chạy"),
    (lambda: {"payload": {}, "signature": "x", "key_id": "y"}, "từ chối"),
    (lambda: sign({"command": "trial"}, PRIVATE).model_dump(), "thiếu hoặc sai trường"),  # lệnh gửi cho bản chạy cũng ký khóa này
])
def test_refused_before_docker_is_touched(agent, e, said):
    with pytest.raises(guard.Refused, match=said):
        agent.work(e())
    assert agent.driver.calls == []


def test_new_signing_key_is_learned_from_a_trusted_errand(agent, tmp_path):
    private2, public2 = generate_keypair()
    agent.work(errand("create", {"spec": {**SPEC, "release_public_keys": [PUBLIC, public2]}, "compose": "x"}))
    agent.work(errand(key=private2))
    assert Site.load(tmp_path).release_public_keys == (PUBLIC, public2)


@pytest.mark.parametrize("method, path", [("GET", "/api/me"), ("POST", "/api/health"), ("GET", "/internal/results/x"), ("POST", "http://db:5432/")])
def test_only_three_doors_of_the_instance(tmp_path, method, path):
    called = []
    a = make(tmp_path, workspace=lambda r: called.append(r) or httpx.Response(200))
    with pytest.raises(guard.Refused, match="không được gọi"):
        a.work(errand("http", {"method": method, "path": path, "body": "", "timeout": 5}))
    assert called == []


def test_http_answer_is_passed_on(tmp_path):
    a = make(tmp_path, workspace=lambda r: httpx.Response(422, json={"got": json.loads(r.content)}))
    assert a.work(errand("http", {"method": "POST", "path": "/internal/release", "body": '{"a": 1}', "timeout": 5})) == {"status": 422, "body": '{"got":{"a":1}}'}


def test_answer_is_sent_again_until_it_arrives(tmp_path, monkeypatch):
    tries = []

    def studio(r):
        tries.append(json.loads(r.content))
        if len(tries) == 1:
            raise httpx.ConnectError("mất mạng")
        return httpx.Response(502 if len(tries) == 2 else 204)

    a = make(tmp_path, studio)
    monkeypatch.setattr(a.stop, "wait", lambda s: False)
    a._do(errand())
    assert tries == [{"value": None}] * 3


def test_keeps_asking_when_studio_is_down(tmp_path, monkeypatch):
    asked, waits = [], []

    def studio(r):
        asked.append(r)
        if len(asked) == 5:
            a.stop.set()
        raise httpx.ConnectError("x")

    a = make(tmp_path, studio)
    monkeypatch.setattr(a.stop, "wait", waits.append)
    a.run()
    assert waits == [1, 2, 4, 8, 16]


def test_long_work_keeps_beating(tmp_path, monkeypatch):
    beats, gate = [], threading.Event()

    def studio(r):
        if r.url.path.endswith("/beat"):
            beats.append(1)
            if len(beats) == 2:
                gate.set()
        return httpx.Response(204)

    monkeypatch.setattr(agent_module, "BEAT_SECONDS", 0.05)
    a = make(tmp_path, studio)
    a.driver.stop = lambda project: gate.wait(5)
    a._do(errand())
    assert len(beats) >= 2
