"""Entry point of the `delonghi` command."""

from __future__ import annotations

import logging
import sys
from importlib.metadata import version
from typing import Annotated

import typer

from delonghi.core.logging import configure_logging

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
    """Delonghi: PDF book and document ingestion pipeline (French, English, Arabic).

    NFR-40: the same structured handler as the workers and the API. Without it, the
    records the core emits during a local run fall onto `logging.lastResort` as free
    text, so a step's failure reads differently depending on where it ran — and a local
    run is precisely where one reproduces a failure seen in production.

    The command's own output goes through `typer.echo`, not through the logs: the
    journal is for diagnosis, stdout for the answer.
    """
    # `WARNING` on stderr: the command reports its own progress on stdout, so the
    # journal stays for what went wrong and never corrupts output that is piped.
    configure_logging(level=logging.WARNING, stream=sys.stderr)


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
