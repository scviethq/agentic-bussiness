"""Lệnh chạy thử, đúng như người dùng gõ. Cần Temporal và PostgreSQL của dev/compose.yaml."""

import subprocess
import sys


def test_demo_tells_the_whole_story():
    got = subprocess.run([sys.executable, "-m", "engine.demo", "--discount", "8"], capture_output=True, text=True, timeout=60)
    assert got.returncode == 0, got.stderr
    said = [line[10:] if line[2:3] == ":" else line for line in got.stdout.splitlines()]
    for want in ("Lan bắt đầu “Đơn nhân viên nhập tay”, theo bản phát hành số 1",
                 "Xét chiết khấu: Quy tắc “Thẩm quyền duyệt chiết khấu” (Quy chế bán hàng, mục 4.2), dòng 3, bản phát hành số 1: cần Trưởng phòng duyệt",
                 "Theo cấp của quy tắc: Bình duyệt: Đồng ý, chạy thử", "Hồ sơ hoàn tất",
                 "Ở phần mềm nguồn: 1 đơn bán", "Ở phần mềm nguồn: 1 hóa đơn"):
        assert want in said, got.stdout


def test_demo_refuses_a_silly_discount():
    got = subprocess.run([sys.executable, "-m", "engine.demo", "--discount", "150"], capture_output=True, text=True, timeout=60)
    assert got.returncode == 1 and "từ 0 đến 100" in got.stderr and "Traceback" not in got.stderr
