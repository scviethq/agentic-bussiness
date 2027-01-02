"""agentic-site: lệnh chạy trên server của khách. Người dùng gọi qua lệnh `agentic` mà bản cài đặt ra."""
import argparse
import getpass
import logging
import os
import shutil
import signal
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import httpx
from deploy_driver.base import DriverError, RestoreRefused

from site_agent import setup
from site_agent.agent import Agent
from site_agent.driver import SiteCompose
from site_agent.export import Daily, export, rebuild
from site_agent.site import Site

FOLDER, OUT = Path(os.environ.get("SITE_DIR", "/site")), Path(os.environ.get("SITE_EXPORT_DIR", "/export"))
VERSION = os.environ.get("AGENT_VERSION", "")
GB = 1024**3


def parts() -> tuple[Site, SiteCompose]:
    if not (FOLDER / "site.json").exists():
        raise DriverError("Server này chưa cài. Lấy lệnh cài trên Studio")
    site = Site.load(FOLDER)
    return site, SiteCompose(FOLDER, site.image_prefix, site.network)


def workspace() -> httpx.Client:
    return httpx.Client(base_url="http://workspace:80")


def _memory() -> dict:
    try:
        rows = dict(line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines())
        return {"memory_free_gb": round(int(rows["MemAvailable"].split()[0]) * 1024 / GB, 1),
                "memory_total_gb": round(int(rows["MemTotal"].split()[0]) * 1024 / GB, 1)}
    except (OSError, KeyError, ValueError):
        return {}


def facts(daily: Daily) -> dict:
    disk, state = shutil.disk_usage(FOLDER), daily.state()
    return {"version": VERSION, "disk_free_gb": round(disk.free / GB, 1), "disk_total_gb": round(disk.total / GB, 1),
            **_memory(), "last_export_at": state.get("exported_at"), "export_problem": state.get("problem")}


def _run(args) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    site, driver = parts()
    daily = Daily(FOLDER, driver, site.recovery_recipient, OUT)
    studio = httpx.Client(base_url=site.studio, headers={"Authorization": f"Bearer {site.token}"})
    agent = Agent(FOLDER, site, driver, studio, workspace(), lambda: facts(daily))
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: agent.stop.set())
    threading.Thread(target=daily.run, args=(agent.stop,), daemon=True).start()
    logging.info("Trạm của %s, hỏi việc ở %s", site.server, site.studio)
    agent.run()
    return 0


def _setup(args) -> int:
    site, key = setup.install(FOLDER, args.studio, args.code, agent_image=args.image, backup_dir=args.backup_dir,
                              proxy_port=args.proxy, project=args.project)
    print(f"Đã nối với Studio. Trang của doanh nghiệp sẽ ở {site.address}")
    if key:
        print("\n  KHÓA KHÔI PHỤC, chỉ hiện một lần. Chép ra giấy hoặc két mật khẩu, không để trên server này:\n"
              f"\n    {key}\n\n  Mất khóa này thì không mở được bản sao lưu đầy đủ khi server hỏng.\n")
    return 0


def _only(driver: SiteCompose) -> str:
    found = driver.projects()
    if not found:
        raise DriverError("Server này chưa có bản chạy nào. Phát hành từ Studio trước")
    return found[0]


def wait_healthy(client: httpx.Client, seconds: int = 240) -> dict:
    until = time.monotonic() + seconds
    while True:
        try:
            health = client.get("/api/health", timeout=5).json()
            if health.get("status") == "ok" and health.get("engine", "ok") == "ok":
                return health
        except (httpx.HTTPError, ValueError):
            pass
        if time.monotonic() > until:
            raise DriverError("Bản chạy chưa trả lời. Xem `docker ps` và nhật ký của dịch vụ api")
        time.sleep(2)


def _status(args) -> int:
    site, driver = parts()
    words = {"running": "đang chạy", "unhealthy": "có dịch vụ đang hỏng", "stopped": "đang dừng", "missing": "chưa có"}
    for project in driver.projects():
        print(f"{project}: {words[driver.status(project)]}, phiên bản {driver.spec(project).bundle_version}")
    state = Daily(FOLDER, driver, "", OUT).state()
    at = datetime.fromisoformat(state["exported_at"]).astimezone() if state.get("exported_at") else None
    print(f"Trang: {site.address}\nSao lưu đầy đủ gần nhất: {at:%H:%M %d/%m/%Y}" if at else f"Trang: {site.address}\nChưa có bản sao lưu đầy đủ")
    if state.get("problem"):
        print(f"Lần sao lưu đầy đủ vừa rồi hỏng: {state['problem']}")
    return 0


def _backups(args) -> int:
    _, driver = parts()
    for b in driver.list_backups(_only(driver)):
        print(f"{b.name}\t{b.size / 1024**2:.1f} MB")
    return 0


def _confirm(args, question: str) -> None:
    if not args.yes and input(f"{question} Gõ CO để tiếp tục: ").strip() != "CO":
        raise DriverError("Đã dừng, chưa đổi gì")


def _restore(args) -> int:
    _, driver = parts()
    project = _only(driver)
    _confirm(args, f"Thay toàn bộ dữ liệu hiện tại bằng bản {args.name}. Dữ liệu nhập sau bản đó sẽ không còn.")
    safety = driver.backup(project, "khoi-phuc", keep=args.name)
    print(f"Đã sao lưu dữ liệu hiện tại: {safety}")
    driver.restore(project, args.name)
    driver.create(driver.spec(project))
    wait_healthy(workspace())
    print("Khôi phục xong, trang đã mở lại được")
    return 0


def _export(args) -> int:
    site, driver = parts()
    print(f"Đã ghi {export(driver, _only(driver), site.recovery_recipient, OUT).name} vào thư mục sao lưu")
    return 0


def _import(args) -> int:
    _, driver = parts()
    file = OUT / Path(args.file).name
    if not file.exists():
        raise DriverError(f"Không thấy {file.name} trong thư mục sao lưu. Chép file vào đó rồi chạy lại")
    key = sys.stdin.readline() if not sys.stdin.isatty() else getpass.getpass("Khóa khôi phục: ")
    rebuild(driver, file, key)
    wait_healthy(workspace())
    print("Dựng lại xong, trang đã mở được")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentic")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("run", help="Vòng lặp của trạm").set_defaults(do=_run)
    p = commands.add_parser("setup", help="Do lệnh cài gọi")
    p.add_argument("--studio", required=True)
    p.add_argument("--code", required=True)
    p.add_argument("--image", required=True)
    p.add_argument("--backup-dir", required=True)
    p.add_argument("--proxy", type=int)
    p.add_argument("--project", default="agentic-site")
    p.set_defaults(do=_setup)
    commands.add_parser("status", help="Tình trạng bản chạy và bản sao lưu").set_defaults(do=_status)
    commands.add_parser("backups", help="Các bản sao lưu dữ liệu đang giữ").set_defaults(do=_backups)
    p = commands.add_parser("restore", help="Lùi dữ liệu về một bản sao lưu")
    p.add_argument("name")
    p.add_argument("--yes", action="store_true")
    p.set_defaults(do=_restore)
    commands.add_parser("export", help="Ghi ngay một bản sao lưu đầy đủ").set_defaults(do=_export)
    p = commands.add_parser("import", help="Dựng lại trên máy mới từ một bản sao lưu đầy đủ")
    p.add_argument("file")
    p.set_defaults(do=_import)
    args = parser.parse_args(argv)
    try:
        return args.do(args)
    except RestoreRefused as e:
        print(f"Chưa đổi gì. {e.reason}", file=sys.stderr)
    except DriverError as e:
        print(e.reason, file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
