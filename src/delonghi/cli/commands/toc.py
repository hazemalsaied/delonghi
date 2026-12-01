"""`delonghi toc DOC --edit`: show a document's TOC, or edit it in `$EDITOR` and
revalidate it (SEQ-06, §11)."""

from __future__ import annotations

import json
from typing import Annotated

import click
import typer

from delonghi.cli.pipeline import pipeline_context
from delonghi.cli.resolve import latest_job, resolve_document
from delonghi.cli.runtime import (
    DEFAULT_RUNS_DIR,
    ConfigOption,
    JsonOption,
    RunsDirOption,
    cli_errors,
    echo_json,
)
from delonghi.core.models import TocEntry


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def toc(
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        edit: Annotated[
            bool, typer.Option("--edit", help="Edit the TOC in $EDITOR and revalidate it (SEQ-06).")
        ] = False,
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Show a document's TOC, or edit it in `$EDITOR` and revalidate it (re-runs
        P7 and P8, SEQ-06)."""
        with pipeline_context(runs_dir, config) as pc:
            store = pc.ports.state_store
            book = resolve_document(doc, store)
            toc_entries = book.toc
            state = book.state.value
            if edit:
                job = latest_job(store, book.slug)
                if job is None:
                    raise typer.BadParameter(f"no job for {book.slug}", param_hint="DOC")
                initial = json.dumps(
                    [e.model_dump(mode="json") for e in book.toc], indent=2, ensure_ascii=False
                )
                edited = click.edit(initial, extension=".json")
                if edited is not None and edited.strip() != initial.strip():
                    entries = [TocEntry.model_validate(e) for e in json.loads(edited)]
                    report = pc.runner.revise_toc(job.id, entries)
                    refreshed = store.get_book(book.slug)
                    toc_entries = refreshed.toc if refreshed is not None else entries
                    state = report.state.value

        if as_json:
            echo_json(
                {
                    "slug": book.slug,
                    "state": state,
                    "toc": [e.model_dump(mode="json") for e in toc_entries],
                }
            )
            return
        typer.echo(f"{book.slug}  {state}")
        for entry in toc_entries:
            status = entry.status.value if entry.status else "?"
            typer.echo(
                f"  [{status}] {'  ' * (entry.level - 1)}{entry.title}  (p. {entry.pdf_page})"
            )
