"""`delonghi usage DOC [--by step|model]`: aggregated usage ledger (CLI-05, USE-05)."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

import typer

from delonghi.cli.resolve import resolve_document
from delonghi.cli.runtime import (
    DEFAULT_RUNS_DIR,
    ConfigOption,
    JsonOption,
    RunsDirOption,
    cli_errors,
    echo_json,
    local_context,
)
from delonghi.core.usage import aggregate, summarize


class By(StrEnum):
    STEP = "step"
    MODEL = "model"


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def usage(
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        by: Annotated[By, typer.Option("--by", help="Aggregation dimension.")] = By.STEP,
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Show the model usage and cost of a document."""
        with local_context(runs_dir, config) as ctx:
            book = resolve_document(doc, ctx.store)
            records = ctx.ledger.list_records(slug=book.slug)
        totals = aggregate(records, by.value)
        if as_json:
            echo_json({key: value.model_dump(mode="json") for key, value in totals.items()})
            return
        for key, value in totals.items():
            typer.echo(f"{key:<32} {value.calls:>5} calls  {value.cost_usd:>10.4f} USD")
        total = summarize(records).total
        typer.echo(f"{'total':<32} {total.calls:>5} calls  {total.cost_usd:>10.4f} USD")
