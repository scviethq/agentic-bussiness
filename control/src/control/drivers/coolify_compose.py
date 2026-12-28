"""Đổi bundle/compose.yaml thành bản Coolify nhận. Không có file Compose thứ hai viết tay."""
import copy
import re
from dataclasses import dataclass

import yaml

HOST_RE = re.compile(r"[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+")
PASSWORD = "${SERVICE_PASSWORD_64_DB}"  # Coolify tự sinh giá trị và giữ nguyên qua mọi lần sửa


@dataclass(frozen=True)
class Route:
    """Traefik trên server nhận khách vào. Mặc định khớp proxy của chính Coolify; server có Traefik riêng thì khai lại."""

    network: str | None = None
    entrypoint: str = "https"
    cert_resolver: str = "letsencrypt"


def _labels(router: str, host: str, route: Route) -> list[str]:
    r = f"traefik.http.routers.{router}"
    return [
        "traefik.enable=true",
        *([f"traefik.docker.network={route.network}"] if route.network else []),
        f"{r}.rule=Host(`{host}`)",
        f"{r}.entrypoints={route.entrypoint}",
        f"{r}.tls=true",
        f"{r}.tls.certresolver={route.cert_resolver}",
        f"traefik.http.services.{router}.loadbalancer.server.port=80",
    ]


def render(compose: dict, project: str, host: str, route: Route) -> str:
    if not HOST_RE.fullmatch(host):
        raise ValueError(f"Tên miền không hợp lệ: {host!r}")
    out = {k: v for k, v in copy.deepcopy(compose).items() if k != "name" and not k.startswith("x-")}
    for service in out["services"].values():
        for key in ("build", "ports"):
            service.pop(key, None)
    # Tên dịch vụ thành tên miền trên mọi mạng nó vào. Để nguyên "web" thì app khác trên mạng của Traefik gọi "web" của
    # nó có thể trúng bản chạy này, nên đặt theo tên dự án.
    web = out["services"][project] = out["services"].pop("web")
    web["labels"] = _labels(project, host, route)
    if route.network:
        web["networks"] = [route.network]
        out["networks"] = {route.network: {"external": True}}
    text = yaml.safe_dump(out, sort_keys=False, allow_unicode=True, width=10_000)
    return text.replace("${DB_PASSWORD:?}", PASSWORD)
