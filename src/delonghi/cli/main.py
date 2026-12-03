"""Entry point of the `delonghi` command."""

from __future__ import annotations

from importlib.metadata import version
from typing import Annotated

import typer

app = typer.Typer(
    name="delonghi",
    help="Delonghi: PDF book and document ingestion pipeline (French, English, Arabic).",
    no_args_is_help=True,
    add_completion=False,
)


def _print_version(value: bool) -> None:
    if value:
        typer.echo(f"delonghi {version('delonghi')}")
        raise typer.Exit()


@app.callback()
def main(
    show_version: Annotated[
        bool,
        typer.Option(
            "--version",
            help="Show the version and exit.",
            callback=_print_version,
            is_eager=True,
        ),
    ] = False,
) -> None:
    """Delonghi: PDF book and document ingestion pipeline (French, English, Arabic)."""


def _register_commands() -> None:
    from delonghi.cli.commands import (
        analyze,
        artifacts,
        batch,
        export,
        generate,
        review,
        run,
        schema,
        status,
        step,
        toc,
        translate,
        usage,
        validate,
    )

    for module in (
        status,
        artifacts,
        usage,
        schema,
        analyze,
        batch,
        step,
        review,
        validate,
        toc,
        run,
        generate,
        translate,
        export,
    ):
        module.register(app)


_register_commands()
