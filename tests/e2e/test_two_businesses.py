"""Tạo hai doanh nghiệp thật. Chạy: uv run pytest tests/e2e -m e2e -n 5 --dist loadgroup -q"""
import subprocess

import pytest

from .harness import container, create_and_publish, docker, health, instance, networks, project, psql, wait_until

pytestmark = [pytest.mark.e2e, pytest.mark.xdist_group("e2e-create")]


def test_two_businesses_isolated_and_survive_control_shutdown(control, worker):
    slugs = [create_and_publish(control, "a"), create_and_publish(control, "b")]
    wait_until(lambda: all(instance(control, s)["status"] == "running" for s in slugs), timeout=300)
    url_a, url_b = (instance(control, s)["url"] for s in slugs)
    a, b = map(project, slugs)

    ha, hb = health(url_a), health(url_b)
    assert url_a != url_b and ha["instance_id"] != hb["instance_id"]
    assert ha["release_version"] == hb["release_version"] == 1
    assert (ha["business_name"], hb["business_name"]) == tuple(f"Công ty {s}" for s in slugs)

    # Hai mạng khác nhau, db không mở port ra ngoài.
    assert not networks(a, "db").keys() & networks(b, "db").keys()
    assert docker("inspect", "-f", "{{json .HostConfig.PortBindings}}", container(a, "db")) in ("{}", "null")

    # Ghi ở A: B không thấy. Từ trong A không nối được tới db của B, còn db của chính A thì nối được.
    psql(a, "CREATE TABLE chi_o_a (x int)")
    assert psql(b, "SELECT to_regclass('chi_o_a') IS NULL") == "t"
    connect = "import socket,sys; s=socket.socket(); s.settimeout(3); sys.exit(s.connect_ex((sys.argv[1], 5432)) != 0)"

    def reaches(ip: str) -> bool:
        return subprocess.run(["docker", "exec", container(a, "api"), "python", "-c", connect, ip],
                              capture_output=True).returncode == 0

    assert reaches(*networks(a, "db").values())
    assert not reaches(*networks(b, "db").values())

    # Tắt trung tâm: cả hai vẫn mở được.
    control.kill()
    worker.kill()
    assert health(url_a)["status"] == health(url_b)["status"] == "ok"


def test_worker_killed_mid_provision_resumes_without_duplicates(control, worker):
    slug = create_and_publish(control, "c")
    name = project(slug)
    wait_until(lambda: docker("ps", "-aq", "--filter", f"label=com.docker.compose.project={name}"), timeout=120, every=0.2)
    assert instance(control, slug)["status"] == "provisioning"
    worker.kill()
    worker.restart()
    # Đủ thời gian, vì heartbeat phát hiện worker chết sau 30 giây.
    wait_until(lambda: instance(control, slug)["status"] == "running", timeout=300)
    for service in ("db", "api", "web", "backup"):
        container(name, service)  # đúng một container mỗi dịch vụ
    assert health(instance(control, slug)["url"])["release_version"] == 1
    assert control.http.get(f"/businesses/{slug}").json()["release_version"] == 1
