"""Bản sao lưu đầy đủ: một file mã hóa, đủ để dựng lại bản chạy trên máy khác.

Trong file có CSDL, khóa của bản chạy (bản sao lưu hằng ngày cố ý không có), gói và cấu hình. Không có khóa của trạm: máy mới
cài bằng lệnh cài mới. File mã hóa bằng khóa công khai; khóa khôi phục để mở chỉ khách giữ, không nằm trên server.
"""
import json
import logging
import os
import re
import tarfile
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pyrage
from deploy_driver.base import DriverError

from site_agent import guard
from site_agent.driver import SiteCompose, spec_from, write

log = logging.getLogger("site-agent")
KEEP = 7
EVERY = timedelta(days=1)
RETRY = timedelta(hours=1)
LABEL = "day-du"
NAME = re.compile(r"(biz-[a-z0-9-]+)-\d{8}T\d{6}Z\.age")
VAULTS = {"api": "/secrets", "ai-gateway": "/ai-secrets"}
STATE = "export.json"


def new_recovery_key() -> tuple[str, str]:
    """(khóa khôi phục, khóa công khai)"""
    key = pyrage.x25519.Identity.generate()
    return str(key), str(key.to_public())


def export(driver: SiteCompose, project: str, recipient: str, out: Path) -> Path:
    """Ghi một file vào thư mục khách chọn, rồi bỏ các file cũ hơn bảy file gần nhất."""
    dump = driver.backup(project, LABEL)
    services = guard.check_compose(driver.compose_text(project))["services"]
    with tempfile.TemporaryDirectory(dir=driver.bundle_dir, prefix=".xuat-") as tmp:
        folder = Path(tmp)
        with (folder / "dump").open("wb") as f:
            driver.pipe(project, ["exec", "-T", "backup", "cat", f"/backups/{dump}"], out=f)
        for service, vault in VAULTS.items():
            if service in services:
                with (folder / f"{service}.tar").open("wb") as f:
                    driver.pipe(project, ["exec", "-T", "--user", "root", service, "tar", "-C", vault, "-cf", "-", "."], out=f)
        write(folder / "about.json", json.dumps({"dump": dump, "project": project, "password": _password(driver, project)}))
        write(folder / "compose.yaml", driver.compose_text(project))
        write(folder / "spec.json", (driver._project_dir(project) / "spec.json").read_text(encoding="utf-8"))
        with tarfile.open(folder / "all.tar", "w") as tar:
            for path in sorted(folder.iterdir()):
                if path.name != "all.tar":
                    tar.add(path, arcname=path.name)
        target = out / f"{project}-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.age"
        part = target.with_suffix(".part")
        try:
            with (folder / "all.tar").open("rb") as src, part.open("wb") as dst:
                pyrage.encrypt_io(src, dst, [pyrage.x25519.Recipient.from_str(recipient)])
                dst.flush()
                os.fsync(dst.fileno())
            os.replace(part, target)
        finally:
            part.unlink(missing_ok=True)
    mine = sorted((p for p in out.iterdir() if (m := NAME.fullmatch(p.name)) and m[1] == project), reverse=True)
    for old in mine[KEEP:]:
        old.unlink()
    return target


def _password(driver: SiteCompose, project: str) -> str:
    return driver._read_env(project)["DB_PASSWORD"]


def rebuild(driver: SiteCompose, file: Path, recovery_key: str, say=print) -> str:
    """Dựng lại bản chạy từ một file, trên máy chưa có bản chạy đó."""
    try:
        identity = pyrage.x25519.Identity.from_str(recovery_key.strip())
    except pyrage.IdentityError as e:
        raise DriverError("Khóa khôi phục không đúng dạng. Nó bắt đầu bằng AGE-SECRET-KEY-1") from e
    with tempfile.TemporaryDirectory(dir=driver.bundle_dir, prefix=".nhap-") as tmp:
        folder = Path(tmp)
        try:
            with file.open("rb") as src, (folder / "all.tar").open("wb") as dst:
                pyrage.decrypt_io(src, dst, [identity])
        except pyrage.DecryptError as e:
            raise DriverError("Không mở được file: sai khóa khôi phục, hoặc file hỏng") from e
        with tarfile.open(folder / "all.tar") as tar:
            tar.extractall(folder, filter="data")
        about = json.loads((folder / "about.json").read_text(encoding="utf-8"))
        spec = spec_from(json.loads((folder / "spec.json").read_text(encoding="utf-8")))
        compose = (folder / "compose.yaml").read_text(encoding="utf-8")
        # Ai biết khóa công khai cũng làm được một file như thế này, nên vẫn kiểm như gói từ Studio gửi tới.
        guard.check_spec(spec, driver.image_prefix)
        services = guard.check_compose(compose)["services"]
        if spec.project in driver.projects():
            raise DriverError(f"Máy này đã có {spec.project}. Muốn lùi dữ liệu thì dùng lệnh restore")
        if not re.fullmatch(r"[A-Za-z0-9_-]{20,200}", about["password"]):
            raise DriverError("File thiếu mật khẩu CSDL")
        say("Dựng bản chạy")
        write(driver._env_path(spec.project), f'DB_PASSWORD="{about["password"]}"\n')
        driver.create(spec, compose=compose)
        say("Nạp khóa và dữ liệu")
        for service, vault in VAULTS.items():
            if service in services and (folder / f"{service}.tar").exists():
                with (folder / f"{service}.tar").open("rb") as f:
                    driver.pipe(spec.project, ["exec", "-T", "--user", "root", service, "tar", "-C", vault, "-xf", "-"], into=f)
        if not re.fullmatch(r"\d{8}T\d{6}Z(-[a-z]+)*\.sql\.gz", about["dump"]):
            raise DriverError("Tên bản sao lưu trong file không hợp lệ")
        with (folder / "dump").open("rb") as f:
            driver.pipe(spec.project, ["exec", "-T", "backup", "sh", "-c", f"cat > /backups/{about['dump']}"], into=f)
        driver.restore(spec.project, about["dump"])
        say("Khởi động lại")
        driver.create(spec)
    return spec.project


class Daily:
    """Mỗi ngày một file. Hỏng thì một giờ sau thử lại, và Studio thấy lý do."""

    def __init__(self, folder: Path, driver: SiteCompose, recipient: str, out: Path):
        self.folder, self.driver, self.recipient, self.out = folder, driver, recipient, out

    def state(self) -> dict:
        path = self.folder / STATE
        return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}

    def due(self, now: datetime) -> bool:
        state = self.state()
        tried = state.get("tried_at")
        wait = RETRY if state.get("problem") else EVERY
        return tried is None or now - datetime.fromisoformat(tried) >= wait

    def once(self) -> None:
        """Bản chạy chưa có hoặc đang tạm dừng thì thôi, không tính là hỏng."""
        now = datetime.now(UTC)
        if not self.due(now):
            return
        running = [p for p in self.driver.projects() if self.driver.status(p) == "running"]
        if not running:
            return
        state = {**self.state(), "tried_at": now.isoformat(), "problem": None}
        try:
            for project in running:
                export(self.driver, project, self.recipient, self.out)
            state["exported_at"] = datetime.now(UTC).isoformat()
        except (DriverError, OSError) as e:
            state["problem"] = (getattr(e, "reason", None) or str(e))[:300]
        write(self.folder / STATE, json.dumps(state, ensure_ascii=False))

    def run(self, stop) -> None:
        while not stop.wait(60):
            try:
                self.once()
            except Exception:
                log.exception("Sao lưu đầy đủ hỏng")
                time.sleep(60)
