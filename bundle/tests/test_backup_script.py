"""Chạy backup.sh thật trong đúng image của dịch vụ backup, thay pg_dump bằng bản luôn hỏng."""
import subprocess
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.docker

SCRIPT = Path(__file__).resolve().parents[1] / "backup" / "backup.sh"

SETUP = r"""
mkdir -p /fake /backups
for d in 1 2 3 4 5 6 7; do echo "tot $d" | gzip > /backups/2026120${d}T000000Z.sql.gz; done
printf '#!/bin/sh\nexit 0\n' > /fake/pg_isready
printf '#!/bin/sh\necho "nửa chừng"; exit 1\n' > /fake/pg_dump
chmod +x /fake/*; export PATH=/fake:$PATH
"""


def run_in_container(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "run", "--rm", "-v", f"{SCRIPT}:/usr/local/bin/backup.sh:ro", "--entrypoint", "sh",
         "postgres:17-alpine", "-c", SETUP + script], capture_output=True, text=True, timeout=60)


def test_failing_dump_never_replaces_good_backups():
    r = run_in_container("BACKUP_INTERVAL_SECONDS=1 timeout 4 backup.sh >/dev/null 2>/tmp/err; "
                         "grep -c 'sao lưu thất bại' /tmp/err; ls -A /backups; "
                         "for f in /backups/*.sql.gz; do gunzip -c $f; done")
    failures, *rest = r.stdout.splitlines()
    assert int(failures) >= 2
    assert rest == [f"2026120{d}T000000Z.sql.gz" for d in range(1, 8)] + [f"tot {d}" for d in range(1, 8)]


def test_backup_now_reports_failure():
    r = run_in_container('backup.sh now; echo "ma=$?"; ls -A /backups | wc -l')
    code, count = r.stdout.splitlines()
    assert code != "ma=0" and int(count) == 7


def test_labelled_backups_do_not_push_out_daily_ones():
    r = run_in_container(r"""
printf '#!/bin/sh\necho x\n' > /fake/pg_dump
for d in 1 2 3 4 5; do echo x | gzip > /backups/2026111${d}T000000Z-nang-cap.sql.gz; done
echo x | gzip > /backups/20261111T000000Z-go.sql.gz
backup.sh now nang-cap >/dev/null
backup.sh now >/dev/null
backup.sh list | cut -f1 | sed 's/^[0-9]*T[0-9]*Z//' | sort | uniq -c | awk '{print $1, $2}'
backup.sh list | head -1 | cut -f2""")
    *groups, size = r.stdout.splitlines()
    assert groups == ["1 -go.sql.gz", "3 -nang-cap.sql.gz", "7 .sql.gz"], r.stderr
    assert int(size) > 0


@pytest.mark.parametrize("label", ["../x", "Hoa", "a b", "-x"])
def test_bad_label_refused(label):
    r = run_in_container(f"backup.sh now '{label}'; echo $?; ls -A /backups | wc -l")
    code, count = r.stdout.split()
    assert code == "2" and int(count) == 7


def test_loop_stops_at_once_when_asked():
    """Mọi thao tác tạm dừng, gỡ đều phải chờ dịch vụ này tắt. Chạy thật dưới dạng tiến trình số 1."""
    cid = subprocess.run(["docker", "run", "-d", "--rm", "-v", f"{SCRIPT}:/usr/local/bin/backup.sh:ro",
                          "--entrypoint", "backup.sh", "-e", "PGHOST=127.0.0.1", "postgres:17-alpine"],
                         capture_output=True, text=True, check=True).stdout.strip()
    time.sleep(1)
    begin = time.monotonic()
    subprocess.run(["docker", "stop", "-t", "9", cid], capture_output=True, check=True)
    assert time.monotonic() - begin < 5


def test_unknown_command_refused():
    assert run_in_container("backup.sh lits; echo $?").stdout.strip() == "2"


def test_file_being_restored_is_not_rotated_away():
    """Khôi phục sao lưu trước đã; bản sao lưu đó không được xóa mất chính file người dùng vừa chọn."""
    r = run_in_container(r"""
printf '#!/bin/sh\necho x\n' > /fake/pg_dump
for d in 1 2 3; do echo x | gzip > /backups/2026111${d}T000000Z-khoi-phuc.sql.gz; done
backup.sh now khoi-phuc 20261111T000000Z-khoi-phuc.sql.gz >/dev/null
backup.sh list | cut -f1 | grep -c khoi-phuc
ls /backups/20261111T000000Z-khoi-phuc.sql.gz""")
    assert r.stdout.split() == ["4", "/backups/20261111T000000Z-khoi-phuc.sql.gz"], r.stderr


def test_restarting_does_not_push_out_daily_backups():
    """Nâng cấp, chạy lại đều khởi động lại dịch vụ này: bảy lần trong một ngày không được đẩy hết bản hằng ngày."""
    r = run_in_container(r"""
printf '#!/bin/sh\necho x\n' > /fake/pg_dump
for i in 1 2 3; do timeout 1 backup.sh; sleep 0.2; done
ls /backups | wc -l; ls /backups | grep -c 2026120""")
    assert r.stdout.split() == ["7", "7"], r.stderr
    r = run_in_container(r"""
printf '#!/bin/sh\necho x\n' > /fake/pg_dump
touch -d '2026-12-01 00:00:00' /backups/*; timeout 2 backup.sh; ls /backups | grep -vc 2026120""")
    assert r.stdout.split()[-1] == "1", r.stderr  # đã quá hạn: sao lưu ngay
