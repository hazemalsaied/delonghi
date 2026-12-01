"""P4 — `toc_draft`: table of contents, first pass (P4-01 to P4-09).

Strategies, in order (P4-01):
1. `bookmarks` when the PDF has at least 3 bookmarks with increasing target pages (P4-02);
2. `visual` when the main language is `ara` (P4-03);
3. `textual` otherwise, by the `light` model on the pages classified `toc`; below
   `visual_fallback_min_score` the visual strategy is also applied and the better of the
   two results is kept (P4-04).
The visual strategy is `VisionTocStrategy` (P4-05) by default; `visual=None` disables it.
An empty result for a book gives an empty TOC with status `review` and reason
`TOC_NOT_FOUND` (P4-08). For an article the step is `skipped` (P4-09).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, Protocol

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.errors import ConfigError, InvalidModelOutputError
from delonghi.core.models import (
    Bookmark,
    Diagnosis,
    DocumentKind,
    DraftEntry,
    NumberingSystem,
    Provenance,
    StepStatus,
    TocDraft,
    TocDraftResult,
    TocEntry,
)
from delonghi.core.models.preanalysis import PageClass, PreanalysisResult
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest, VisionRequest
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.steps.p1_preanalysis.step import bookmarks_usable
from delonghi.core.text.numerals import parse_page_number
from delonghi.core.toc.score import quality_score

STEP_ID = "P4"
DRAFT_FILE = "draft.json"
TEXTUAL_PROMPT = ("p4_toc_textual", 1)
VISUAL_PROMPT = ("p4_toc_visual", 1)
TOC_NOT_FOUND = "TOC_NOT_FOUND"
Strategy = Literal["bookmarks", "textual", "visual"]


class VisualTocStrategy(Protocol):
    """Reproduces the TOC from images of the `toc` pages (P4-05, T-023)."""

    def __call__(self, ctx: StepContext, toc_pages: Sequence[int]) -> list[TocEntry]: ...


def entry_from_draft(index: int, draft: DraftEntry) -> TocEntry:
    """P4-06 entry: the printed page string, its numbering system and value."""
    value, system = parse_page_number(draft.declared_page_raw or "")
    return TocEntry(
        id=f"t{index:03d}",
        title=draft.title,
        level=draft.level,
        kind=draft.kind,
        declared_page_raw=draft.declared_page_raw,
        declared_page_system=system,
        declared_page_value=value,
        source=Provenance.EXTRACTED,
    )


def entries_from_bookmarks(bookmarks: Sequence[Bookmark]) -> list[TocEntry]:
    """Bookmarks give the PDF page directly; there is no printed page string."""
    return [
        TocEntry(
            id=f"t{i:03d}",
            title=b.title,
            level=b.level,
            declared_page_system=NumberingSystem.NONE,
            pdf_page=b.page,
            source=Provenance.EXTRACTED,
        )
        for i, b in enumerate(bookmarks, start=1)
    ]


class VisionTocStrategy:
    """`visual` strategy (P4-05): each `toc` page captured as a 200 dpi PNG in
    `04_toc/pages/`, then reproduced by the `VisionProvider` as structured entries."""

    dpi = 200

    def __call__(self, ctx: StepContext, toc_pages: Sequence[int]) -> list[TocEntry]:
        if not toc_pages:
            return []
        diagnosis = read_model(ctx.storage, ctx.artifact_of("P0", "diagnosis.json"), Diagnosis)
        prompts = ctx.prompts or PromptRegistry.from_repository()
        drafts: list[DraftEntry] = []
        document = ctx.ports.pdf_reader.open(ctx.storage.read(paths.source_pdf(ctx.slug)))
        try:
            for page in toc_pages:
                image = document.render(page, dpi=self.dpi)
                ctx.storage.write(ctx.artifact(f"pages/{paths.page_name(page, 'png')}"), image)
                drafts += self._read(ctx, prompts, diagnosis.main_language, page, image)
        finally:
            document.close()
        return [entry_from_draft(i, d) for i, d in enumerate(drafts, start=1)]

    @staticmethod
    def _read(
        ctx: StepContext, prompts: PromptRegistry, language: str, page: int, image: bytes
    ) -> list[DraftEntry]:
        rendered = prompts.get(*VISUAL_PROMPT).render(main_language=language, page_index=page)
        response = ctx.ports.vision.analyze(
            VisionRequest(
                context=CallContext(slug=ctx.slug, version=ctx.version, step=STEP_ID),
                prompt_name=rendered.name,
                prompt_version=rendered.version,
                prompt=f"{rendered.system}\n\n{rendered.user}".strip(),
                image=image,
                media_type="image/png",
                page_index=page,
                output_schema=TocDraft,
            )
        )
        if not isinstance(response.parsed, TocDraft):
            raise InvalidModelOutputError(f"{rendered.name}: no structured output for page {page}")
        return response.parsed.entries


DEFAULT_VISUAL = VisionTocStrategy()


class TocDraftStep:
    id = STEP_ID
    name = "toc_draft"
    depends_on: tuple[str, ...] = ("P1", "P3")

    def __init__(self, visual: VisualTocStrategy | None = DEFAULT_VISUAL) -> None:
        self.visual = visual

    def run(self, ctx: StepContext) -> StepResult:
        book = ctx.ports.state_store.get_book(ctx.slug)
        if book is not None and book.document_kind is DocumentKind.ARTICLE:
            return StepResult(
                status=StepStatus.SKIPPED, message="article: no table of contents (P4-09)"
            )
        diagnosis = read_model(ctx.storage, ctx.artifact_of("P0", "diagnosis.json"), Diagnosis)
        pages = read_model(ctx.storage, ctx.artifact_of("P1", "pages.json"), PreanalysisResult)
        toc_pages = pages.pages_with(PageClass.TOC)
        count = diagnosis.page_count
        candidates: dict[Strategy, list[TocEntry]] = {}

        if bookmarks_usable(diagnosis.bookmarks):  # P4-02
            candidates["bookmarks"] = entries_from_bookmarks(diagnosis.bookmarks)
        elif diagnosis.main_language == "ara":  # P4-03
            candidates["visual"] = self._visual(ctx, toc_pages)
        else:  # P4-04
            candidates["textual"] = self._textual(ctx, diagnosis, pages, toc_pages)
            threshold = ctx.config.steps.toc.draft.visual_fallback_min_score
            if quality_score(candidates["textual"], count) < threshold and toc_pages:
                candidates["visual"] = self._visual(ctx, toc_pages)

        scores = {name: quality_score(entries, count) for name, entries in candidates.items()}
        strategy: Strategy = max(scores, key=lambda name: scores[name])
        entries = candidates[strategy]
        result = TocDraftResult(
            slug=ctx.slug,
            version=ctx.version,
            strategy=strategy if entries else "none",
            score=scores[strategy],
            candidate_scores={str(name): value for name, value in scores.items()},
            toc_pages=toc_pages,
            entries=entries,
        )
        status: Literal[StepStatus.DONE, StepStatus.REVIEW] = StepStatus.DONE
        if not entries:  # P4-08 (a book: articles are skipped above)
            result = result.model_copy(update={"status": "review", "reason": TOC_NOT_FOUND})
            status = StepStatus.REVIEW
        path = ctx.artifact(DRAFT_FILE)
        write_json(ctx.storage, path, result)
        return StepResult(status=status, artifacts=[path], message=result.reason)

    def _visual(self, ctx: StepContext, toc_pages: Sequence[int]) -> list[TocEntry]:
        if self.visual is None:
            raise ConfigError("the visual TOC strategy is not configured (P4-05)")
        return self.visual(ctx, toc_pages)

    @staticmethod
    def _textual(
        ctx: StepContext, diagnosis: Diagnosis, pages: PreanalysisResult, toc_pages: Sequence[int]
    ) -> list[TocEntry]:
        if not toc_pages:
            return []
        has_text = {p.index: p.has_text_layer for p in diagnosis.pages}
        stored = {p.index: p.text for p in pages.pages}
        document = ctx.ports.pdf_reader.open(ctx.storage.read(paths.source_pdf(ctx.slug)))
        try:
            texts = [
                {
                    "page_index": i,
                    "text": document.page_text(i) if has_text.get(i) else stored.get(i, ""),
                }
                for i in toc_pages
            ]
        finally:
            document.close()
        prompts = ctx.prompts or PromptRegistry.from_repository()
        rendered = prompts.get(*TEXTUAL_PROMPT).render(
            main_language=diagnosis.main_language, toc_pages_text=texts
        )
        response = ctx.ports.llm["light"].complete(
            LLMRequest(
                context=CallContext(slug=ctx.slug, version=ctx.version, step=STEP_ID),
                prompt_name=rendered.name,
                prompt_version=rendered.version,
                messages=[
                    ChatMessage(role="system", content=rendered.system),
                    ChatMessage(role="user", content=rendered.user),
                ],
                output_schema=TocDraft,
            )
        )
        if not isinstance(response.parsed, TocDraft):
            raise InvalidModelOutputError(f"{rendered.name}: no structured output")
        return [entry_from_draft(i, d) for i, d in enumerate(response.parsed.entries, start=1)]
