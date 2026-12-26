"""Lệnh `agb` cho đội triển khai. Lát 0 chỉ có `agb blueprint validate` và `upgrade`."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer

from .upgrade import CannotUpgrade, upgrade
from .validate import validate

app = typer.Typer(no_args_is_help=True, add_completion=False)
blueprint_app = typer.Typer(no_args_is_help=True, help="Kiểm và nâng bản thiết kế")
app.add_typer(blueprint_app, name="blueprint")


def _read(file: Path) -> dict:
    return json.loads(file.read_text(encoding="utf-8"))


@blueprint_app.command("validate")
def validate_cmd(
    file: Path,
    as_json: Annotated[bool, typer.Option("--json", help="In kết quả dạng JSON")] = False,
) -> None:
    """Kiểm một bản thiết kế. Thoát 0 khi hợp lệ, 1 khi có lỗi."""
    problems = validate(_read(file))
    if as_json:
        typer.echo(json.dumps({"valid": not problems, "problems": [p.to_dict() for p in problems]}, ensure_ascii=False))
    elif problems:
        for p in problems:
            typer.echo(f"{p.path or '(gốc)'}: {p.message}")
        typer.echo(f"{len(problems)} lỗi", err=True)
    else:
        typer.echo("Hợp lệ")
    raise typer.Exit(1 if problems else 0)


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
