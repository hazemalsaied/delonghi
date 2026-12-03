"""`delonghi translate DOC --node NODE_ID --to LANG [--profile ID]`: translate one
node's summary (P11-07, §11)."""

from __future__ import annotations

from typing import Annotated, Any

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
from delonghi.core.config import SUPPORTED_LANGUAGES
from delonghi.core.errors import ValidationRequiredError
from delonghi.core.models import DocumentState
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p11_translate import translate_target

_VALIDATED_STATES = {
    DocumentState.GENERATION_SCHEDULED,
    DocumentState.GENERATION_RUNNING,
    DocumentState.COMPLETED,
}


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def translate(
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        node: Annotated[str, typer.Option("--node", help="Node or plan-unit id to translate.")],
        to: Annotated[str, typer.Option("--to", help="Target language (ISO 639-3), e.g. eng.")],
        profile: Annotated[
            str, typer.Option("--profile", help="Translation profile id.")
        ] = "default",
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """Translate a single node's summary to one target language (P11-07)."""
        with pipeline_context(runs_dir, config) as pc:
            store = pc.ports.state_store
            book = resolve_document(doc, store)
            if book.state not in _VALIDATED_STATES:
                raise ValidationRequiredError(
                    f"translate: validate {book.slug} before translating a summary"
                )
            job = latest_job(store, book.slug)
            if job is None:
                raise typer.BadParameter(f"no job for {book.slug}", param_hint="DOC")
            if to not in SUPPORTED_LANGUAGES:
                raise typer.BadParameter(
                    f"must be one of {sorted(SUPPORTED_LANGUAGES)}", param_hint="--to"
                )
            ctx = StepContext(
                slug=book.slug,
                version=job.version,
                step_id="P11",
                config=pc.local.config,
                ports=pc.ports,
                prompts=None,
            )
            translation = translate_target(ctx, node, to, profile)

        data: dict[str, Any] = translation.model_dump(mode="json")
        if as_json:
            echo_json(data)
        else:
            typer.echo(translation.text)
