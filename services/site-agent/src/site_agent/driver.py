"""Chạy gói của bản chạy trên server của khách, bằng Docker Compose."""
import json
import os
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from typing import IO

from deploy_driver.base import DriverError, InstanceSpec, Untouched
from deploy_driver.local_compose import LocalComposeDriver, command_env

from site_agent import guard

# Bản chạy vào mạng của cổng trang dưới tên "workspace". Không mở cổng nào của chính nó.
OVERLAY = """services:
  web:
    networks:
      default: {{}}
      front: {{aliases: [workspace]}}
networks:
  front: {{name: {network}, external: true}}
"""


def write(path: Path, text: str) -> None:
    """Ghi trọn rồi mới đổi tên; chỉ chủ máy đọc được."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".ghi-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    except BaseException:
        Path(temp).unlink(missing_ok=True)
        raise


class SiteCompose(LocalComposeDriver):
    def __init__(self, folder: Path, image_prefix: str, network: str = "agentic-front"):
        super().__init__(bundle_dir=folder, runtime_dir=Path(folder) / "instances")
        self.image_prefix, self.network = image_prefix, network

    def projects(self) -> list[str]:
        return sorted(p.parent.name for p in self.runtime_dir.glob("*/spec.json"))

    def spec(self, project: str) -> InstanceSpec:
        return spec_from(json.loads((self._project_dir(project) / "spec.json").read_text(encoding="utf-8")))

    def compose_text(self, project: str) -> str:
        return (self._project_dir(project) / "compose.yaml").read_text(encoding="utf-8")

    def _own_values(self, spec: InstanceSpec) -> dict[str, str]:
        return {"ALLOW_PRIVATE_SOURCES": "1"}  # phần mềm nguồn của khách thường nằm ngay trong mạng công ty

    def _compose(self, project: str, env_path: Path | None) -> list[str]:
        cmd = ["docker", "compose", "-p", project]
        if env_path is not None:
            folder = self._project_dir(project)
            cmd += ["-f", str(folder / "compose.yaml"), "-f", str(folder / "front.yaml"), "--env-file", str(env_path)]
        return cmd

    def create(self, spec: InstanceSpec, beat: Callable[[], None] = lambda: None, compose: str | None = None) -> None:
        """compose: gói của phiên bản này; để trống là gói đang dùng."""
        guard.check_spec(spec, self.image_prefix)
        text = compose if compose is not None else self.compose_text(spec.project)
        found = guard.check_compose(text)
        lock = self._acquire_lock(spec.project, beat)
        try:
            self._pull(guard.images(found, spec), lock, beat)
            folder = self._project_dir(spec.project)
            write(folder / "compose.yaml", text)
            write(folder / "front.yaml", OVERLAY.format(network=self.network))
            write(folder / "spec.json", json.dumps(asdict(spec), ensure_ascii=False))
            self._run(self._up_command(spec, self._write_env(spec)), lock, beat)
        finally:
            os.close(lock)

    def _pull(self, images: list[str], lock: int, beat: Callable[[], None]) -> None:
        """Tải đủ trước khi đụng tới bản đang chạy: thiếu image thì compose vẫn dừng bản cũ rồi mới báo lỗi."""
        for image in images:
            if subprocess.run(["docker", "image", "inspect", image], capture_output=True).returncode == 0:
                continue
            try:
                self._run(["docker", "pull", "-q", image], lock, beat)
            except DriverError as e:
                raise Untouched(f"Không tải được {image}. {e.reason}"[:500]) from e

    def pipe(self, project: str, args: list[str], *, into: IO[bytes] | None = None, out: IO[bytes] | None = None) -> None:
        """Chạy "docker compose <args>", nối thẳng file vào và ra. Dùng cho bản sao lưu, không đọc hết vào bộ nhớ."""
        r = subprocess.run([*self._compose(project, self._env_path(project)), *args], stdin=into or subprocess.DEVNULL,
                           stdout=out or subprocess.DEVNULL, stderr=subprocess.PIPE, env=command_env())
        if r.returncode != 0:
            raise DriverError(r.stderr.decode(errors="replace").strip()[-500:] or f"Lệnh thoát với mã {r.returncode}", r.returncode)


def spec_from(raw: dict) -> InstanceSpec:
    try:
        return InstanceSpec(**{**raw, "release_public_keys": tuple(raw["release_public_keys"])})
    except (TypeError, KeyError) as e:
        raise guard.Refused("Trạm từ chối: nội dung việc thiếu hoặc sai trường. Chạy lại lệnh cài để nâng trạm") from e
