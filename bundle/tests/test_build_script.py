import subprocess
import uuid
from pathlib import Path

import pytest

pytestmark = pytest.mark.docker

BUILD = Path(__file__).resolve().parents[1] / "build.sh"


def test_published_version_is_never_rebuilt():
    """Một số phiên bản đã đẩy lên kho thì nội dung không đổi nữa: lùi bản mới có nghĩa."""
    name = f"test-registry-{uuid.uuid4().hex[:8]}"
    subprocess.run(["docker", "run", "-d", "--rm", "--name", name, "-p", "127.0.0.1:0:5000", "registry:2"],
                   capture_output=True, check=True)
    try:
        port = subprocess.run(["docker", "port", name, "5000"], capture_output=True, text=True, check=True
                              ).stdout.strip().rsplit(":", 1)[1]
        cmd = [str(BUILD), "9.9.9", "--prefix", f"localhost:{port}/agentic", "--push"]
        first = subprocess.run(cmd, capture_output=True, text=True)
        assert first.returncode == 0, first.stderr[-2000:]
        second = subprocess.run(cmd, capture_output=True, text=True)
        assert second.returncode != 0 and "đã có trên kho" in second.stderr
    finally:
        subprocess.run(["docker", "rm", "-fv", name], capture_output=True)
        subprocess.run(["docker", "image", "rm", *[f"localhost:{port}/agentic/instance-{x}:9.9.9"
                                                    for x in ("api", "web", "backup")]], capture_output=True)


@pytest.mark.parametrize("script", [BUILD, BUILD.parents[1] / "deploy/studio/build.sh"], ids=["bundle", "studio"])
@pytest.mark.parametrize("version", ["", "có dấu", "-x", "a/b"])
def test_bad_version_refused(script, version):
    r = subprocess.run([str(script), version], capture_output=True, text=True)
    assert r.returncode != 0 and "phiên bản" in r.stderr
