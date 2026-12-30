"""Đường đi của BA: dùng mẫu, phát hành, chạy thử, đổi một con số, phát hành lại, quay về bản cũ."""
import pytest

from .harness import SLUG, container, docker, project, wait_idle

pytestmark = [pytest.mark.e2e, pytest.mark.xdist_group("e2e-design")]
SERVICES = ("db", "api", "temporal", "worker", "ai-gateway", "web", "backup")
ASKS = "cần Trưởng phòng duyệt"


def test_from_example_to_a_changed_rule_and_back(control, worker):
    slug = SLUG + "design"
    at = f"/businesses/{slug}"

    def call(method: str, path: str, status: int = 200, **body) -> dict:
        r = control.http.request(method, f"{at}/{path}", json=body or None, timeout=60)
        assert r.status_code == status, r.text
        return r.json()

    def publish(**body) -> None:
        call("POST", "publish", 202, **body)
        inst = wait_idle(control, slug)
        assert (inst["status"], inst["status_reason"]) == ("running", None)

    def trial(discount: float) -> str:
        got = call("POST", "trial", workflow_id="wf_quick_order", values={"discount": discount})
        story = "\n".join(x["text"] for x in got["lines"])
        assert got["status"] == "done", story
        return story

    def boxes() -> dict[str, str]:
        return {s: docker("inspect", "-f", "{{.Id}} {{.State.StartedAt}}", container(project(slug), s)) for s in SERVICES}

    assert control.http.post("/businesses", json={"name": "Công ty thử", "slug": slug, "business_types": ["wholesale"],
                                                  "modules": ["sales"]}).status_code == 201
    draft = call("POST", "design/example", revision=1)
    publish()
    before = boxes()
    story = trial(6)
    assert ASKS in story and "bản phát hành số 1" in story

    doc = call("GET", "design/file")
    doc["params"]["self_approve_max"]["default"] = 7
    draft = call("PUT", "design/file", revision=draft["revision"], doc=doc)
    assert [c["name"] for c in draft["changes"]] == ["Mức chiết khấu tự duyệt"]
    assert ASKS in trial(6)  # sửa nháp chưa đổi gì ở bản đang chạy
    publish()
    story = trial(6)
    assert ASKS not in story and "bản phát hành số 2" in story

    publish(version=1, reason="Quay về mức cũ")
    story = trial(6)
    assert ASKS in story and "bản phát hành số 1" in story
    assert boxes() == before
    assert control.http.get(at).json()["running_version"] == 1
