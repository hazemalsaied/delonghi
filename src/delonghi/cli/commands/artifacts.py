"""`delonghi artifacts DOC [--step STEP] [--open] [--version N]` (CLI-05)."""

from __future__ import annotations

from typing import Annotated, Any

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
from delonghi.core import paths

FOLDER_TO_STEP = {folder: step for step, folder in paths.STEP_DIRS.items()}


def register(app: typer.Typer) -> None:
    @app.command()
    @cli_errors
    def artifacts(
        doc: Annotated[str, typer.Argument(help="PDF path or slug.")],
        step: Annotated[str | None, typer.Option("--step", help="Only this step (P0…P13).")] = None,
        open_: Annotated[
            bool, typer.Option("--open", help="Print the content of the step's files.")
        ] = False,
        version: Annotated[
            int | None, typer.Option("--version", min=1, help="Ingestion version.")
        ] = None,
        config: ConfigOption = None,
        runs_dir: RunsDirOption = DEFAULT_RUNS_DIR,
        as_json: JsonOption = False,
    ) -> None:
        """List the artifacts of a document, or print those of one step."""
        if step is not None and step not in paths.STEP_DIRS:
            raise typer.BadParameter(f"unknown step {step}", param_hint="--step")
        if open_ and as_json:
            raise typer.BadParameter(
                "--open prints raw content and cannot be combined with --json", param_hint="--open"
            )
        if open_ and step is None:
            raise typer.BadParameter("--open needs --step", param_hint="--open")
        with local_context(runs_dir, config) as ctx:
            book = resolve_document(doc, ctx.store)
            chosen = version or book.current_version
            job = latest_job(ctx.store, book.slug, chosen)
            statuses = {s.step: s.status.value for s in job.steps} if job else {}
            prefix = paths.version_dir(book.slug, chosen)
            rows: list[dict[str, Any]] = []
            for path in ctx.storage.list(prefix):
                relative = path[len(prefix) :]
                folder = relative.split("/", 1)[0] if "/" in relative else None
                step_id = FOLDER_TO_STEP.get(folder) if folder else None
                if step is not None and step_id != step:
                    continue
                info = ctx.storage.info(path)
                rows.append(
                    {
                        "step": step_id,
                        "status": statuses.get(step_id) if step_id else None,
                        "file": relative,
                        "size": info.size,
                        "date": info.updated_at.isoformat(),
                    }
                )
            if open_:
                for row in rows:
                    typer.echo(f"# {row['file']}")
                    typer.echo(
                        ctx.storage.read(prefix + row["file"]).decode("utf-8", errors="replace")
                    )
                return
        if as_json:
            echo_json(rows)
            return
        for row in rows:
            typer.echo(
                f"{row['step'] or '-':<4} {row['status'] or '-':<9} {row['size']:>9}  {row['date']}  {row['file']}"
            )
