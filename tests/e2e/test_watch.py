"""Worker thật đi hỏi thăm một bản chạy thật: đang ổn, bộ máy dừng, rồi chạy lại."""
from pathlib import Path

import pytest

from .harness import Process, container, create_and_publish, docker, instance, project, wait_until

pytestmark = [pytest.mark.e2e, pytest.mark.xdist_group("e2e-create")]


def test_studio_sees_an_engine_stop_and_come_back(control, env):
    worker = Process(["control.worker"], {**env, "WATCH_EVERY_SECONDS": "3"}, Path(env["LOG_DIR"], "worker-watch.log"))
    try:
        slug = create_and_publish(control, "nhin")
        wait_until(lambda: instance(control, slug)["status"] == "running", timeout=300)

        def row():
            return next(r for r in control.http.get("/watch").json() if r["slug"] == slug)

        def codes():
            return [p["code"] for p in row()["problems"]]

        wait_until(lambda: row()["asked_at"], timeout=30)
        assert (codes(), row()["partial"], row()["late"]) == ([], False, False)
        docker("stop", container(project(slug), "worker"))
        wait_until(lambda: codes() == ["engine_down"], timeout=90)
        docker("start", container(project(slug), "worker"))
        wait_until(lambda: codes() == [], timeout=90)
        control.http.post(f"/businesses/{slug}/pause").raise_for_status()
        wait_until(lambda: instance(control, slug)["status"] == "paused", timeout=120)
        wait_until(lambda: row()["asked_at"] is None, timeout=30)
    finally:
        worker.kill()
