"""`delonghi run DOC [--from STEP] [--to STEP]`: run sequence A for an already-ingested
document, or a sub-range of it (up to validation, SEQ-01, SEQ-02, §11).

A sequence-B step (P9 to P13) needs the document validated first (§5.2): unlike
`SequenceRunner`, `Orchestrator.run_steps` does not check this on its own.
"""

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
from delonghi.core.errors import ValidationRequiredError
from delonghi.core.models import DocumentState
from delonghi.core.sequences import SEQUENCE_A, SEQUENCE_B

_PENDING_STATES = {DocumentState.AWAITING_VALIDATION, DocumentState.GENERATION_SCHEDULED}
_VALIDATED_STATES = {
    DocumentState.GENERATION_SCHEDULED,
    DocumentState.GENERATION_RUNNING,
    DocumentState.COMPLETED,
}
_ALL_STEPS = SEQUENCE_A + SEQUENCE_B


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def run(
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        from_step: Annotated[
            str | None, typer.Option("--from", help="Resume from this step id, e.g. P3.")
        ] = None,
        to_step: Annotated[
            str | None, typer.Option("--to", help="Stop after this step id, e.g. P6.")
        ] = None,
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Run sequence A for a document already ingested, or a sub-range of it."""
        with pipeline_context(runs_dir, config) as pc:
            store = pc.ports.state_store
            book = resolve_document(doc, store)
            job = latest_job(store, book.slug)
            if job is None:
                raise typer.BadParameter(f"no job for {book.slug}", param_hint="DOC")
            if from_step is None and to_step is None:
                report_state = pc.runner.run_analysis(job.id).state
                alerts: list[Any] = []
            else:
                start = from_step or SEQUENCE_A[0]
                if start not in _ALL_STEPS:
                    raise typer.BadParameter(f"unknown step: {start}", param_hint="--from")
                if start in SEQUENCE_B and book.state not in _VALIDATED_STATES:
                    raise ValidationRequiredError(
                        f"{start}: validate {book.slug} before running a sequence-B step"
                    )
                # Resume within the step's own sequence only: a sequence-A resume must
                # not run into sequence-B steps (not validated yet, possibly not even
                # implemented), and a sequence-B resume has no reason to loop back to A.
                sequence = SEQUENCE_B if start in SEQUENCE_B else SEQUENCE_A
                steps = sequence[sequence.index(start) :]
                if to_step is not None:
                    if to_step not in sequence:
                        raise typer.BadParameter(
                            f"unknown step, or not in {start}'s sequence: {to_step}",
                            param_hint="--to",
                        )
                    steps = steps[: steps.index(to_step) + 1]
                outcomes = pc.orchestrator.run_steps(job.id, list(steps))
                book = store.get_book(book.slug)  # type: ignore[assignment]
                report_state = book.state
                alerts = [o.model_dump(mode="json") for o in outcomes if o.error]

        data: dict[str, Any] = {"slug": book.slug, "state": report_state.value}
        if as_json:
            echo_json(data)
        else:
            typer.echo(f"{book.slug}  {report_state.value}")
        if report_state is DocumentState.FAILED or alerts:
            raise typer.Exit(EXIT_ERROR)
        if report_state in _PENDING_STATES:
            raise typer.Exit(EXIT_PENDING)
