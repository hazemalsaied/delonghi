"""`delonghi step STEP DOC`: run a single step of a document's latest job (§11).

A sequence-B step (P9 to P13) needs the document validated first (§5.2): unlike
`SequenceRunner`, `Orchestrator.run_step` does not check this on its own.
"""

from __future__ import annotations

from typing import Annotated, Any

import typer

from delonghi.cli.pipeline import pipeline_context
from delonghi.cli.resolve import latest_job, resolve_document
from delonghi.cli.runtime import (
    DEFAULT_RUNS_DIR,
    EXIT_ERROR,
    ConfigOption,
    JsonOption,
    RunsDirOption,
    cli_errors,
    echo_json,
)
from delonghi.core.errors import ValidationRequiredError
from delonghi.core.models import DocumentState, StepStatus
from delonghi.core.steps import SEQUENCE_B

_VALIDATED_STATES = {
    DocumentState.GENERATION_SCHEDULED,
    DocumentState.GENERATION_RUNNING,
    DocumentState.COMPLETED,
}


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def step(
        step_id: Annotated[str, typer.Argument(help="Step id, e.g. P3.", metavar="STEP")],
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Run a single step of a document's latest job."""
        with pipeline_context(runs_dir, config) as pc:
            book = resolve_document(doc, pc.ports.state_store)
            if step_id in SEQUENCE_B and book.state not in _VALIDATED_STATES:
                raise ValidationRequiredError(
                    f"{step_id}: validate {book.slug} before running a sequence-B step"
                )
            job = latest_job(pc.ports.state_store, book.slug)
            if job is None:
                raise typer.BadParameter(f"no job for {book.slug}", param_hint="DOC")
            outcome = pc.orchestrator.run_step(job.id, step_id)

        data: dict[str, Any] = outcome.model_dump(mode="json")
        if as_json:
            echo_json(data)
        else:
            error = f"  [{outcome.error.code}]" if outcome.error else ""
            typer.echo(f"{outcome.step}  {outcome.status.value}{error}")
        if outcome.status is StepStatus.FAILED:
            raise typer.Exit(EXIT_ERROR)
