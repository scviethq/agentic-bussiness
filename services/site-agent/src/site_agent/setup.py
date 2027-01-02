"""Cài trạm: đổi mã cài lấy khóa, rồi ghi các file mà docker compose trên server cần."""
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from deploy_driver.base import DriverError
from deploy_driver.local_compose import env_quote

from site_agent.driver import write
from site_agent.export import new_recovery_key
from site_agent.site import STUDIO, Site

COMPOSE = """# Trạm và cổng trang của nền tảng trên server này. Do lệnh cài ghi ra; sửa tay sẽ bị ghi đè ở lần cài sau.
name: {project}
services:
  agent:
    image: ${{AGENT_IMAGE:?}}
    command: ["run"]
    volumes:
      - .:/site
      - ${{BACKUP_DIR:?}}:/export
      - /var/run/docker.sock:/var/run/docker.sock
    networks: [default, front]
    extra_hosts: ["host.docker.internal:host-gateway"]
    mem_limit: 256m
    restart: unless-stopped
    logging: {{driver: json-file, options: {{max-size: 10m, max-file: "3"}}}}
  front:
    image: caddy:2-alpine
    ports: ["{port}:{port}"]
    volumes:
      - ./Caddyfile:/etc/caddy/Caddyfile:ro
      - ./chung-chi:/certs:ro
      - front-data:/data
    networks: [front]
    mem_limit: 128m
    restart: unless-stopped
    logging: {{driver: json-file, options: {{max-size: 10m, max-file: "3"}}}}
networks:
  front: {{name: {network}}}
volumes:
  front-data:
"""

CADDY = """{{
	admin off
	auto_https disable_redirects
{trust}}}
{address} {{
{tls}	@internal path /internal/*
	respond @internal 404
	reverse_proxy workspace:80 {{
		header_up X-Real-IP {{client_ip}}
	}}
}}
"""
TRUST = "\tservers {\n\t\ttrusted_proxies static private_ranges\n\t}\n"


def caddyfile(address: str, *, proxy_port: int | None, own_cert: bool) -> tuple[str, int]:
    """(nội dung, cổng mở trên server). Sau proxy của khách thì cổng trang chạy http, proxy lo chứng chỉ."""
    if proxy_port:
        return CADDY.format(trust=TRUST, address=f"http://:{proxy_port}", tls=""), proxy_port
    tls = "\ttls /certs/cert.pem /certs/key.pem\n" if own_cert else "\ttls internal\n"
    return CADDY.format(trust="", address=address, tls=tls), urlsplit(address).port or 443


def join(studio: str, code: str, transport: httpx.BaseTransport | None = None) -> dict:
    if not STUDIO.fullmatch(studio):
        raise DriverError("Địa chỉ Studio phải là https")
    try:
        r = httpx.Client(transport=transport).post(f"{studio}/api/site/join", json={"code": code}, timeout=30)
    except httpx.HTTPError as e:
        raise DriverError(f"Không gọi được Studio ở {studio}: {e}") from e
    if r.status_code != 200:
        try:
            raise DriverError(str(r.json()["detail"]))
        except (ValueError, KeyError, TypeError):
            raise DriverError(f"Studio trả lời mã {r.status_code}") from None
    return r.json()


def install(folder: Path, studio: str, code: str, *, agent_image: str, backup_dir: str, proxy_port: int | None = None,
            project: str = "agentic-site", transport: httpx.BaseTransport | None = None) -> tuple[Site, str | None]:
    """Trả (site, khóa khôi phục). Khóa khôi phục chỉ có ở lần cài đầu; không lưu ở đâu trên server."""
    known = join(studio, code, transport)
    recovery_key = None
    if (folder / "site.json").exists():
        recipient = Site.load(folder).recovery_recipient
    else:
        recovery_key, recipient = new_recovery_key()
    network = "agentic-front" if project == "agentic-site" else f"{project}-front"
    site = Site(studio=studio, server=known["server"], token=known["token"], address=known["address"],
                image_prefix=known["image_prefix"], release_public_keys=tuple(known["release_public_keys"]),
                recovery_recipient=recipient, network=network)
    (folder / "chung-chi").mkdir(parents=True, exist_ok=True)
    own_cert = all((folder / "chung-chi" / n).exists() for n in ("cert.pem", "key.pem"))
    text, port = caddyfile(site.address, proxy_port=proxy_port, own_cert=own_cert)
    write(folder / "Caddyfile", text)
    write(folder / "compose.yaml", COMPOSE.format(project=project, port=port, network=network))
    write(folder / ".env", f"AGENT_IMAGE={env_quote(agent_image)}\nBACKUP_DIR={env_quote(backup_dir)}\n")
    site.save(folder)
    return site, recovery_key
