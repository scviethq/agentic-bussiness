"""Chạy backup.sh thật trong đúng image của dịch vụ backup, thay pg_dump bằng bản luôn hỏng."""
import subprocess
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
