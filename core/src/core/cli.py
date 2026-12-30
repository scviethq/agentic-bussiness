"""Lệnh `agb` cho đội triển khai: `agb blueprint validate`, `diff`, `simulate` và `upgrade`."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from blueprint import CannotUpgrade, upgrade

from .catalog import load_catalog
from .changes import changes
from .checks import check
from .simulate import run_tests

KIND = {"added": "Thêm", "changed": "Sửa", "removed": "Bỏ"}
AsJson = Annotated[bool, typer.Option("--json", help="In kết quả dạng JSON")]

app = typer.Typer(no_args_is_help=True, add_completion=False)
blueprint_app = typer.Typer(no_args_is_help=True, help="Kiểm và nâng bản thiết kế")
app.add_typer(blueprint_app, name="blueprint")


def _read(file: Path) -> dict:
    return json.loads(file.read_text(encoding="utf-8"))


@blueprint_app.command("validate")
def validate_cmd(
    file: Path,
    as_json: AsJson = False,
) -> None:
    """Kiểm một bản thiết kế, mọi mã K01 đến K28 đọc được từ file. Thoát 0 khi hợp lệ, 1 khi có lỗi."""
    found = check(_read(file), load_catalog())
    errors = [f for f in found if f.blocking]
    if as_json:
        typer.echo(json.dumps({"valid": not errors, "findings": [asdict(f) for f in found]}, ensure_ascii=False))
    else:
        for f in found:
            typer.echo(f"{'' if f.blocking else 'cảnh báo '}{f.code} {f.message}")
        typer.echo(f"{len(errors)} lỗi" if errors else "Hợp lệ")
    raise typer.Exit(1 if errors else 0)


@blueprint_app.command("diff")
def diff_cmd(old: Path, new: Path, as_json: AsJson = False) -> None:
    """So hai bản thiết kế, mỗi mục khác nhau một dòng."""
    found = changes(_read(old), _read(new))
    if as_json:
        typer.echo(json.dumps([asdict(c) for c in found], ensure_ascii=False))
    else:
        typer.echo("\n".join(f"{KIND[c.kind]} {c.section}{': ' + c.name if c.name else ''}" for c in found) or "Không có gì khác")


@blueprint_app.command("simulate")
def simulate_cmd(
    file: Path,
    test: Annotated[str | None, typer.Option("--test", help="Chỉ chạy kịch bản có mã này")] = None,
    as_json: AsJson = False,
) -> None:
    """Chạy các kịch bản mẫu trong phần `tests`. Thoát 1 khi có kịch bản ra khác mong đợi."""
    doc = _read(file)
    if any(f.blocking and f.code != "K25" for f in check(doc, load_catalog())):
        typer.echo("Bản thiết kế đang có lỗi nên chưa chạy kịch bản được. Xem bằng: agb blueprint validate", err=True)
        raise typer.Exit(1)
    tests = doc.get("tests", {})
    if test is not None and test not in tests:
        typer.echo(f"Không có kịch bản {test}", err=True)
        raise typer.Exit(1)
    found = [{"id": key, "name": t["name"], "problem": next(iter(run_tests({**doc, "tests": {key: t}})), None)}
             for key, t in tests.items() if test in (None, key)]
    wrong = sum(1 for x in found if x["problem"])
    if as_json:
        typer.echo(json.dumps({"passed": not wrong, "tests": found}, ensure_ascii=False))
    else:
        for x in found:
            typer.echo(f"SAI   {x['problem'].removeprefix('Kịch bản ')}" if x["problem"] else f"đúng  {x['name']}")
        typer.echo(f"{len(found)} kịch bản, {wrong} sai")
    raise typer.Exit(1 if wrong else 0)


@blueprint_app.command("upgrade")
def upgrade_cmd(
    file: Path,
    out: Annotated[Path | None, typer.Option("--out", help="Ghi ra file này thay vì in ra màn hình")] = None,
) -> None:
    """Nâng bản thiết kế lên phiên bản schema hiện hành. Không ghi đè file gốc."""
    try:
        new = upgrade(_read(file))
    except CannotUpgrade as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(1) from e
    text = json.dumps(new, ensure_ascii=False, indent=2)
    if out is None:
        typer.echo(text)
    else:
        out.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    app()
