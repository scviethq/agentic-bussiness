import json

from typer.testing import CliRunner

from core.cli import app

runner = CliRunner()


def write(tmp_path, doc, name="bp.json"):
    p = tmp_path / name
    p.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return p


def test_validate_ok_exit_0(tmp_path, minimal_doc):
    r = runner.invoke(app, ["blueprint", "validate", str(write(tmp_path, minimal_doc()))])
    assert r.exit_code == 0, r.output


def test_validate_bad_exit_1_and_json(tmp_path, minimal_doc):
    doc = minimal_doc()
    doc["business"]["name"] = ""
    r = runner.invoke(app, ["blueprint", "validate", str(write(tmp_path, doc)), "--json"])
    assert r.exit_code == 1
    data = json.loads(r.stdout)
    assert data["valid"] is False and data["findings"][0]["code"] == "schema" and "business.name" in data["findings"][0]["message"]


def test_validate_ok_json(tmp_path, minimal_doc):
    r = runner.invoke(app, ["blueprint", "validate", str(write(tmp_path, minimal_doc())), "--json"])
    assert r.exit_code == 0 and json.loads(r.stdout) == {"valid": True, "findings": []}


def test_upgrade_prints_to_stdout_and_does_not_overwrite(tmp_path, minimal_doc):
    src = write(tmp_path, minimal_doc("1.2"))
    before = src.read_text(encoding="utf-8")
    r = runner.invoke(app, ["blueprint", "upgrade", str(src)])
    assert r.exit_code == 0 and json.loads(r.stdout)["schema_version"] == "1.3"
    assert src.read_text(encoding="utf-8") == before


def test_upgrade_out_file(tmp_path, minimal_doc):
    src, out = write(tmp_path, minimal_doc("1.2")), tmp_path / "new.json"
    r = runner.invoke(app, ["blueprint", "upgrade", str(src), "--out", str(out)])
    assert r.exit_code == 0 and json.loads(out.read_text(encoding="utf-8"))["schema_version"] == "1.3"


def test_upgrade_impossible_exit_1(tmp_path, minimal_doc):
    r = runner.invoke(app, ["blueprint", "upgrade", str(write(tmp_path, minimal_doc("0.9")))])
    assert r.exit_code == 1


def test_diff(tmp_path, minh_phat):
    old = write(tmp_path, minh_phat, "old.json")
    minh_phat["params"]["self_approve_max"]["default"] = 7
    del minh_phat["workflows"]["wf_remind_debt_file"]
    new = write(tmp_path, minh_phat, "new.json")
    r = runner.invoke(app, ["blueprint", "diff", str(old), str(new)])
    assert r.exit_code == 0 and r.output.splitlines() == ["Sửa params: Mức chiết khấu tự duyệt", "Bỏ workflows: Nhắc nạp file công nợ"]
    assert runner.invoke(app, ["blueprint", "diff", str(old), str(old)]).output.strip() == "Không có gì khác"
    got = json.loads(runner.invoke(app, ["blueprint", "diff", str(old), str(new), "--json"]).stdout)
    assert got[0] == {"section": "params", "name": "Mức chiết khấu tự duyệt", "kind": "changed",
                      "details": [{"where": "Mặc định", "before": "5", "after": "7"}], "more": 0}


def test_simulate(tmp_path, minh_phat):
    file = write(tmp_path, minh_phat)
    r = runner.invoke(app, ["blueprint", "simulate", str(file)])
    assert r.exit_code == 0 and "18 kịch bản, 0 sai" in r.output and "đúng  Chiết khấu 8%: Trưởng phòng duyệt" in r.output
    r = runner.invoke(app, ["blueprint", "simulate", str(file), "--test", "test_discount_head", "--json"])
    assert json.loads(r.stdout) == {"passed": True, "tests": [{"id": "test_discount_head", "name": "Chiết khấu 8%: Trưởng phòng duyệt", "problem": None}]}


def test_simulate_wrong_exit_1(tmp_path, minh_phat):
    minh_phat["params"]["self_approve_max"]["default"] = 9
    r = runner.invoke(app, ["blueprint", "simulate", str(write(tmp_path, minh_phat))])
    assert r.exit_code == 1 and "SAI   “Chiết khấu 8%" in r.output and "mong đợi cần duyệt, thực tế tự duyệt" in r.output


def test_simulate_unknown_test_or_broken_design(tmp_path, minh_phat):
    r = runner.invoke(app, ["blueprint", "simulate", str(write(tmp_path, minh_phat)), "--test", "test_x"])
    assert r.exit_code == 1 and "Không có kịch bản test_x" in r.output
    minh_phat["workflows"]["wf_quick_order"]["first"] = "khong_co"
    r = runner.invoke(app, ["blueprint", "simulate", str(write(tmp_path, minh_phat))])
    assert r.exit_code == 1 and "validate" in r.output
