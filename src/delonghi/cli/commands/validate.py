"""`delonghi validate DOC...`: validate one or more documents (SEQ-04, SEQ-05, SEQ-07, SEQ-10)."""

from __future__ import annotations

from typing import Annotated, Any

import typer

from delonghi.cli.pipeline import pipeline_context
from delonghi.cli.resolve import latest_job, resolve_document
from delonghi.cli.runtime import (
    DEFAULT_RUNS_DIR,
    EXIT_ERROR,
    EXIT_PENDING,
    ConfigOption,
    JsonOption,
    RunsDirOption,
    cli_errors,
    echo_json,
)
from delonghi.core.models import DocumentState, Role

_LOCAL_OWNER = "local"


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def validate(
        docs: Annotated[list[str], typer.Argument(help="PDF paths or slugs.")],
        by: Annotated[
            str,
            typer.Option("--by", help="Acting user (SEQ-04). Defaults to the document's owner."),
        ] = "",
        generate: Annotated[
            bool,
            typer.Option(
                "--generate", help="Also run sequence B now, even if its job is off-peak (SEQ-07)."
            ),
        ] = False,
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Validate one or more documents (SEQ-10's grouped validation), each triggering
        sequence B per its job's planning mode (SEQ-07)."""
        results: list[dict[str, Any]] = []
        with pipeline_context(runs_dir, config) as pc:
            store = pc.ports.state_store
            for doc in docs:
                book = resolve_document(doc, store)
                actor = by or book.owner_id
                user = store.get_user(actor)
                is_owner_or_admin = actor == book.owner_id or (
                    user is not None and user.role is Role.ADMIN
                )
                if not is_owner_or_admin:
                    raise typer.BadParameter(
                        f"{actor} is neither the owner of {book.slug} nor an admin (SEQ-04)",
                        param_hint="--by",
                    )
                job = latest_job(store, book.slug)
                if job is None:
                    raise typer.BadParameter(f"no job for {book.slug}", param_hint="DOC")
                report = pc.runner.validate(job.id, by=actor, changed=[])
                if generate and report.state is DocumentState.GENERATION_SCHEDULED:
                    report = pc.runner.run_generation(job.id)
                results.append({"slug": book.slug, "state": report.state.value})

        if as_json:
            echo_json({"results": results})
        else:
            for entry in results:
                typer.echo(f"{entry['slug']}  {entry['state']}")
        if any(r["state"] == DocumentState.FAILED.value for r in results):
            raise typer.Exit(EXIT_ERROR)
        if any(r["state"] == DocumentState.GENERATION_SCHEDULED.value for r in results):
            raise typer.Exit(EXIT_PENDING)
