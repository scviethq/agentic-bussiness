"""Kiểm gói Compose trước khi chạy.

Trạm cầm socket Docker, nên chạy một gói lạ cũng như cho người lạ quyền root. Ở đây là danh sách những gì được phép; thứ
không có trong danh sách thì từ chối, kể cả khi gói đã được ký.
"""
import re

import yaml
from deploy_driver.base import DriverError, InstanceSpec

TOP = {"name", "services", "volumes"}
SERVICE = {"image", "command", "entrypoint", "environment", "volumes", "depends_on", "healthcheck", "mem_limit", "restart",
           "tmpfs", "stop_grace_period"}
OWN = {f"${{IMAGE_PREFIX:-agentic}}/instance-{name}:${{BUNDLE_VERSION:?}}" for name in ("api", "web", "backup")}
OTHERS = re.compile(r"(postgres|temporalio/(server|admin-tools)):[A-Za-z0-9._-]+")
VOLUME = re.compile(r"([a-z][a-z0-9-]*):/[A-Za-z0-9/._-]+(:ro)?")
TMPFS = {"/var/lib/postgresql/data"}
PROJECT = re.compile(r"biz-[a-z][a-z0-9-]{1,60}")
VERSION = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")


class Refused(DriverError):
    """Trạm không làm việc này, và chưa đụng tới bản đang chạy."""


def check_project(project: str) -> None:
    if not isinstance(project, str) or not PROJECT.fullmatch(project):
        raise Refused("Trạm từ chối: tên bản chạy không hợp lệ")


def check_spec(spec: InstanceSpec, image_prefix: str) -> None:
    check_project(spec.project)
    if spec.image_prefix != image_prefix:
        raise Refused(f"Trạm từ chối: kho image {spec.image_prefix} khác với kho lúc cài, {image_prefix}")
    if not VERSION.fullmatch(spec.bundle_version):
        raise Refused("Trạm từ chối: số phiên bản không hợp lệ")


def check_compose(text: str) -> dict:
    """Trả gói đã đọc. raise Refused, kèm chỗ không được phép."""
    try:
        compose = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise Refused("Trạm từ chối: gói không đọc được") from e
    if not isinstance(compose, dict) or not isinstance(compose.get("services"), dict) or "web" not in compose["services"]:
        raise Refused("Trạm từ chối: gói thiếu dịch vụ web")
    if extra := [k for k in compose if k not in TOP and not str(k).startswith("x-")]:
        raise Refused(f"Trạm từ chối: gói có mục lạ {', '.join(map(str, extra))}")
    volumes = compose.get("volumes") or {}
    if any(v for v in volumes.values()):
        raise Refused("Trạm từ chối: volume trong gói không được có tùy chọn")
    for name, service in compose["services"].items():
        _check_service(name, service, set(volumes))
    return compose


def _check_service(name: str, service: dict, volumes: set[str]) -> None:
    def no(why: str) -> Refused:
        return Refused(f"Trạm từ chối: dịch vụ {name} {why}")

    if not isinstance(service, dict):
        raise no("để trống")
    if extra := sorted(set(service) - SERVICE):
        raise no(f"có mục không được phép: {', '.join(extra)}")
    image = service.get("image")
    if image not in OWN and not OTHERS.fullmatch(str(image)):
        raise no(f"dùng image lạ {image}")
    for volume in service.get("volumes") or []:
        found = VOLUME.fullmatch(volume) if isinstance(volume, str) else None
        if not found or found[1] not in volumes:
            raise no(f"gắn {volume}, chỉ được gắn volume của chính gói")
    if extra := set(service.get("tmpfs") or []) - TMPFS:
        raise no(f"có tmpfs không được phép: {', '.join(sorted(extra))}")


def images(compose: dict, spec: InstanceSpec) -> list[str]:
    """Tên đầy đủ của mọi image trong gói."""
    def full(image: str) -> str:
        return image.replace("${IMAGE_PREFIX:-agentic}", spec.image_prefix).replace("${BUNDLE_VERSION:?}", spec.bundle_version)

    return sorted({full(s["image"]) for s in compose["services"].values()})
