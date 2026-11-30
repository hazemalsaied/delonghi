"""`delonghi schema --out DIR`: write the JSON Schemas (DATA-02, CFG-03)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from delonghi.cli.runtime import (
    DEFAULT_RUNS_DIR,
    ConfigOption,
    RunsDirOption,
    cli_errors,
    load_cli_config,
)
from delonghi.core.schema_export import render_schemas


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def schema(
        out: Annotated[Path, typer.Option("--out", help="Output directory.")] = Path("schemas/v1"),
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
    ) -> None:
        """Write the book, chunk and config JSON Schemas."""
        load_cli_config(config)
        out.mkdir(parents=True, exist_ok=True)
        for name, content in render_schemas().items():
            (out / name).write_text(content, encoding="utf-8")
            typer.echo(f"wrote {out / name}")
