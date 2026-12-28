"""result.sh chạy một lệnh và để kết quả ở /results, cho nơi chỉ biết lệnh xong hay hỏng mà không đọc được đầu ra."""
import base64
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.docker

SCRIPT = Path(__file__).resolve().parents[1] / "backup" / "result.sh"
ID = "a" * 64


def run_in_container(script: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["docker", "run", "--rm", "-v", f"{SCRIPT}:/usr/local/bin/result.sh:ro", "--entrypoint", "sh",
         "postgres:17-alpine", "-c", "mkdir -p /results; " + script], capture_output=True, text=True, timeout=60)


def test_result_has_code_and_both_outputs():
    r = run_in_container(f"""result.sh {ID} sh -c 'echo "một $1"; echo hai >&2; exit 2' x 'a b' >/dev/null; echo "ma=$?"
stat -c %a /results/{ID}; ls -A /results | wc -l; cat /results/{ID}""")
    passed_on, mode, files, code, out, err = r.stdout.splitlines()
    assert (passed_on, mode, files, code) == ("ma=2", "644", "1", "2")
    assert base64.b64decode(out).decode() == "một a b\n" and base64.b64decode(err).decode() == "hai\n"


def test_empty_output_keeps_three_lines():
    r = run_in_container(f"result.sh {ID} true; cat /results/{ID}")
    assert r.stdout == "0\n\n\n"


@pytest.mark.parametrize("bad", ["", "abc", "../" + "a" * 61, "A" * 64])
def test_guessable_or_unsafe_name_refused(bad):
    r = run_in_container(f"result.sh '{bad}' touch /da-chay; echo $?; ls -A /results | wc -l; ls /da-chay")
    assert r.stdout.split() == ["2", "0"]


def test_old_results_are_removed():
    r = run_in_container(f"touch -d '2026-01-01 00:00' /results/cu; touch /results/moi; result.sh {ID} true; ls -A /results")
    assert r.stdout.split() == [ID, "moi"]
