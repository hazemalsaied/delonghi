"""`delonghi review DOC`: TOC, low-confidence pages, summary plan and alerts."""

from __future__ import annotations

from typing import Annotated

import typer

from delonghi.cli.resolve import latest_job, resolve_document
from delonghi.cli.runtime import (
    DEFAULT_RUNS_DIR,
    ConfigOption,
    JsonOption,
    RunsDirOption,
    cli_errors,
    echo_json,
    local_context,
)
from delonghi.core.review import review_summary


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def review(
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Show the TOC, low-confidence pages, summary plan and alerts of a document."""
        with local_context(runs_dir, config) as ctx:
            book = resolve_document(doc, ctx.store)
            job = latest_job(ctx.store, book.slug)
            version = job.version if job else book.current_version
            summary = review_summary(ctx.storage, book, version)

        if as_json:
            echo_json(summary.model_dump(mode="json"))
            return
        typer.echo(f"{summary.slug}  {summary.state.value}")
        typer.echo("TOC:")
        for entry in summary.toc:
            status = entry.status.value if entry.status else "?"
            typer.echo(
                f"  [{status}] {'  ' * (entry.level - 1)}{entry.title}  (p. {entry.pdf_page})"
            )
        if summary.low_confidence_pages:
            pages: str = ", ".join(str(p) for p in summary.low_confidence_pages)
            typer.echo(f"Low-confidence pages: {pages}")
        if summary.plan is not None:
            typer.echo(f"Plan: {summary.plan.strategy.value}, {len(summary.plan.units)} unit(s)")
            for unit in summary.plan.units:
                typer.echo(f"  {unit.id} [{unit.kind.value}] {unit.title} ({unit.tokens} tokens)")
        if summary.alerts:
            typer.echo("Alerts:")
            for alert in summary.alerts:
                typer.echo(f"  [{alert.code}] {alert.message}")
