"""Lệnh `agb` cho đội triển khai. Hiện có `agb blueprint validate` và `upgrade`."""

from __future__ import annotations

import json
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

import typer

from blueprint import CannotUpgrade, upgrade

from .catalog import load_catalog
from .checks import check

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
