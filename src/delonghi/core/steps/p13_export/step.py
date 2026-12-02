"""P13 — `export`: orchestrates the enabled formats (P13-01) and publishes the
`book.ingested`/`book.updated` event (P13-08).

Two `book.json` paths exist (§6.2): the per-version export artifact
(`v{n}/13_export/book.json`, P13-02) and the document-level canonical pointer
(`runs/{slug}/book.json`) this step also refreshes when `json` is enabled — the
latter is what `book_uri` in the published event names, independent of any one
run's version. `chunks_uri` on `Book` is updated to the export's own JSONL (not
P12's internal one) once `jsonl` is produced, since that is the copy meant for
external consumers. `tei` (P13-05 to P13-07) is a later ticket's job: if present in
the configured formats it is silently skipped here, not an error.
"""

from __future__ import annotations

from delonghi.core import paths
from delonghi.core.artifacts import read_model
from delonghi.core.config import ExportConfig
from delonghi.core.errors import DocumentNotFoundError
from delonghi.core.events import publish_book_event
from delonghi.core.models import StructureTree, SummaryResult, VerifiedToc
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.steps.p13_export.json_export import export_json, export_jsonl
from delonghi.core.steps.p13_export.markdown_export import export_markdown

STEP_ID = "P13"


def _translated_languages(ctx: StepContext) -> list[str]:
    prefix = paths.step_dir(ctx.slug, ctx.version, "P11")
    return sorted(
        path.rsplit("/", 1)[-1].removesuffix(".json")
        for path in ctx.ports.storage.list(prefix)
        if path.endswith(".json")
    )


class ExportStep:
    id = STEP_ID
    name = "export"
    depends_on: tuple[str, ...] = ("P3", "P6", "P7", "P9", "P11", "P12")

    def run(self, ctx: StepContext) -> StepResult:
        settings: ExportConfig = ctx.config.steps.export
        book = ctx.ports.state_store.get_book(ctx.slug)
        if book is None:
            raise DocumentNotFoundError(f"no book for slug {ctx.slug!r}")

        languages = sorted(
            {*([book.main_language] if book.main_language else []), *_translated_languages(ctx)}
        )
        book = book.model_copy(update={"languages": languages, "current_version": ctx.version})

        artifacts: list[str] = []
        if "jsonl" in settings.formats:
            chunks_path = ctx.artifact_of("P12", "chunks.jsonl")
            export_path = ctx.artifact("chunks.jsonl")
            export_jsonl(ctx.storage, chunks_path, export_path)
            artifacts.append(export_path)
            book = book.model_copy(update={"chunks_uri": export_path})

        if "json" in settings.formats:
            export_path = ctx.artifact("book.json")
            export_json(ctx.storage, export_path, book)
            ctx.storage.write(paths.book_json(ctx.slug), ctx.storage.read(export_path))
            artifacts.append(export_path)

        if "markdown" in settings.formats:
            explicit = read_model(
                ctx.storage, ctx.artifact_of("P3", "explicit.json"), ExplicitMetadata
            )
            verified = read_model(ctx.storage, ctx.artifact_of("P6", "verified.json"), VerifiedToc)
            tree = read_model(ctx.storage, ctx.artifact_of("P7", "tree.json"), StructureTree)
            summaries = read_model(
                ctx.storage, ctx.artifact_of("P9", "summaries.json"), SummaryResult
            )
            text = export_markdown(book, explicit, verified, tree, summaries.summaries)
            export_path = ctx.artifact("book.md")
            ctx.storage.write(export_path, text.encode("utf-8"))
            artifacts.append(export_path)

        ctx.ports.state_store.save_book(book)
        publish_book_event(
            ctx.ports.event_publisher,
            ctx.ports.clock,
            slug=ctx.slug,
            version=ctx.version,
            book_uri=paths.book_json(ctx.slug),
            chunks_uri=book.chunks_uri,
            languages=languages,
            changed=book.validation.changed,
        )
        return StepResult(artifacts=artifacts)
