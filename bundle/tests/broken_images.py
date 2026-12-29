"""Các phiên bản giả dựng từ :test, để thử nâng cấp: next chạy tốt; các bản next-... còn lại phải bị lùi.

Bản nào cũng thêm một migration, nên khi lùi bản thì CSDL đã ở phiên bản mới hơn image cũ. next-replaced thay migration
9999_next bằng một migration khác tên: CSDL đã qua next-broken thì không nhận bản này được.
"""
import subprocess
from collections.abc import Iterable
from pathlib import Path

LAST = max(p.stem for p in (Path(__file__).parents[1] / "api/migrations/versions").glob("*.py"))
MIGRATION = rf"""from alembic import op\nrevision = "9999_next"\ndown_revision = "{LAST}"\nbranch_labels = None\ndepends_on = None\ndef upgrade():\n    op.execute("CREATE TABLE design.them_boi_next (x int)")\ndef downgrade():\n    pass\n"""
EXTRA = {
    "next": "RUN true",
    "next-replaced": "RUN sed -i s/9999_next/9999_khac/ /app/bundle/api/migrations/versions/9999_next.py",
    "next-broken": r"RUN printf '#!/bin/sh\necho hong co y >&2\nexit 1\n' > /opt/venv/bin/uvicorn",
    "next-no-worker": r"RUN printf 'raise SystemExit(1)\n' > /opt/venv/lib/python3.12/site-packages/engine/main.py",
    "next-old-schema": """RUN sed -i 's/"blueprint_versions": READABLE_VERSIONS/"blueprint_versions": ["0.9"]/' """
                       "/opt/venv/lib/python3.12/site-packages/instance_api/main.py "
                       "&& grep -q '0.9' /opt/venv/lib/python3.12/site-packages/instance_api/main.py",
}


def build(prefix: str = "agentic", tags: Iterable[str] = EXTRA) -> None:
    for tag in tags:
        dockerfile = (f"FROM {prefix}/instance-api:test\nUSER root\n"
                      f"RUN printf '{MIGRATION}' > /app/bundle/api/migrations/versions/9999_next.py\n"
                      f"{EXTRA[tag]}\nUSER app\nENV BUNDLE_VERSION={tag}\n")
        r = subprocess.run(["docker", "build", "-q", "-t", f"{prefix}/instance-api:{tag}", "-"], input=dockerfile,
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[-3000:]
        for name in ("web", "backup"):
            subprocess.run(["docker", "tag", f"{prefix}/instance-{name}:test", f"{prefix}/instance-{name}:{tag}"],
                           check=True)
