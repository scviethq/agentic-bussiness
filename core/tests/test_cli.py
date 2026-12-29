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
