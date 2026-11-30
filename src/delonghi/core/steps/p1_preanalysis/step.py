"""P1 — `preanalysis` as a pipeline step (P1-01 to P1-07, spec 1.7.0).

1. The first `n` pages are described (P1-01, P1-04, P1-05) and get thumbnails (P1-07).
2. They are classified: readable pages by one `light` call, unreadable ones by the
   `VisionProvider` from their thumbnail (P1-05, P1-06).
3. If none of them is classified `toc` and the bookmarks are not usable (P4-02), the last
   `m` pages go through the same treatment, with a second `light` call at most (P1-02, P1-06).
4. `01_preanalysis/pages.json` is written.
"""

from __future__ import annotations

import itertools
from collections.abc import Sequence
from typing import Literal, Self

from pydantic import model_validator

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import resolve_head_pages
from delonghi.core.errors import InvalidModelOutputError
from delonghi.core.models import Bookmark, Diagnosis
from delonghi.core.models.preanalysis import (
    AnalyzedPage,
    PageClass,
    PageClassification,
    PageClassificationBatch,
    PageClassificationResult,
    PreanalysisResult,
)
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest, PdfDocument, VisionRequest
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.steps.p1_preanalysis.descriptors import (
    STEP_ID,
    PageDescriptor,
    describe_page,
    write_thumbnails,
)

PAGES_FILE = "pages.json"
TEXT_PROMPT = ("p1_preanalysis", 1)
VISUAL_PROMPT = ("p1_preanalysis_visual", 1)
MIN_BOOKMARKS = 3  # P4-02

Classes = dict[int, list[PageClassification]]


def bookmarks_usable(bookmarks: Sequence[Bookmark]) -> bool:
    """P4-02: at least 3 bookmarks whose target pages are increasing."""
    pages = [b.page for b in bookmarks]
    if len(pages) < MIN_BOOKMARKS or any(p is None for p in pages):
        return False
    return all(a <= b for a, b in itertools.pairwise(pages))  # type: ignore[operator]


def batch_schema(expected: Sequence[int]) -> type[PageClassificationBatch]:
    """`PageClassificationBatch` that must contain exactly the `expected` pages.

    The check is part of the schema, so the provider's AI-04 retry covers it."""
    wanted = sorted(expected)

    class ExpectedPagesBatch(PageClassificationBatch):
        @model_validator(mode="after")
        def _same_pages(self) -> Self:
            received = sorted(p.page_index for p in self.pages)
            if received != wanted:
                raise ValueError(f"classified pages {received}, expected exactly {wanted}")
            return self

    return ExpectedPagesBatch


class PreanalysisStep:
    id = STEP_ID
    name = "preanalysis"
    depends_on: tuple[str, ...] = ("P0",)

    def run(self, ctx: StepContext) -> StepResult:
        diagnosis = read_model(ctx.storage, ctx.artifact_of("P0", "diagnosis.json"), Diagnosis)
        count = diagnosis.page_count
        head_count = min(resolve_head_pages(ctx.config.steps.preanalysis.head_pages, count), count)
        head = list(range(1, head_count + 1))
        document = ctx.ports.pdf_reader.open(ctx.storage.read(paths.source_pdf(ctx.slug)))
        try:
            return self._run(ctx, document, diagnosis, head)
        finally:
            document.close()

    def _run(
        self, ctx: StepContext, document: PdfDocument, diagnosis: Diagnosis, head: list[int]
    ) -> StepResult:
        prompts = ctx.prompts or PromptRegistry.from_repository()
        descriptors, thumbnails, classes = self._analyze(ctx, prompts, document, diagnosis, head)
        tail: list[int] = []
        head_has_toc = any(PageClass.TOC in {c.label for c in classes[i]} for i in head)
        if not head_has_toc and not bookmarks_usable(diagnosis.bookmarks):  # P1-02
            settings = ctx.config.steps.preanalysis
            first = max(head[-1] + 1 if head else 1, diagnosis.page_count - settings.tail_pages + 1)
            tail = list(range(first, diagnosis.page_count + 1))
            more_descriptors, more_thumbnails, more_classes = self._analyze(
                ctx, prompts, document, diagnosis, tail
            )
            descriptors |= more_descriptors
            thumbnails |= more_thumbnails
            classes |= more_classes

        result = PreanalysisResult(
            slug=ctx.slug,
            version=ctx.version,
            page_count=diagnosis.page_count,
            head_pages=len(head),
            tail_pages=len(tail),
            pages=[
                self._analyzed(
                    descriptors[i], "head" if i in head else "tail", classes[i], thumbnails[i]
                )
                for i in head + tail
            ],
        )
        path = ctx.artifact(PAGES_FILE)
        write_json(ctx.storage, path, result)
        return StepResult(artifacts=[path, *thumbnails.values()])

    def _analyze(
        self,
        ctx: StepContext,
        prompts: PromptRegistry,
        document: PdfDocument,
        diagnosis: Diagnosis,
        indices: list[int],
    ) -> tuple[dict[int, PageDescriptor], dict[int, str], Classes]:
        """Describe, thumbnail and classify a group of pages (one `light` call at most)."""
        has_text = {p.index: p.has_text_layer for p in diagnosis.pages}
        descriptors = {
            i: describe_page(
                document, i, has_text_layer=has_text[i], ocr=ctx.ports.ocr_engine, config=ctx.config
            )
            for i in indices
        }
        written = write_thumbnails(
            document, indices, storage=ctx.storage, slug=ctx.slug, version=ctx.version
        )
        thumbnails = dict(zip(indices, written, strict=True))
        readable = [d for d in descriptors.values() if not d.needs_vision]
        classes = self._classify_text(ctx, prompts, diagnosis, readable)
        for index in indices:
            if descriptors[index].needs_vision:
                classes[index] = self._classify_visual(
                    ctx, prompts, diagnosis, index, thumbnails[index]
                )
        return descriptors, thumbnails, classes

    def _classify_text(
        self,
        ctx: StepContext,
        prompts: PromptRegistry,
        diagnosis: Diagnosis,
        descriptors: list[PageDescriptor],
    ) -> Classes:
        """One `light` call for the readable pages of a group (P1-06)."""
        if not descriptors:
            return {}
        rendered = prompts.get(*TEXT_PROMPT).render(
            document_page_count=diagnosis.page_count,
            main_language=diagnosis.main_language,
            pages=[
                d.model_dump(mode="json", exclude={"needs_vision", "ocr_confidence"})
                for d in descriptors
            ],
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
                output_schema=batch_schema([d.index for d in descriptors]),
            )
        )
        if not isinstance(response.parsed, PageClassificationBatch):
            raise InvalidModelOutputError(f"{rendered.name}: no structured output")
        return {p.page_index: p.classes for p in response.parsed.pages}

    def _classify_visual(
        self,
        ctx: StepContext,
        prompts: PromptRegistry,
        diagnosis: Diagnosis,
        index: int,
        thumbnail: str,
    ) -> list[PageClassification]:
        """Classification of an unreadable page from its thumbnail (P1-05)."""
        rendered = prompts.get(*VISUAL_PROMPT).render(
            page_index=index, document_page_count=diagnosis.page_count
        )
        response = ctx.ports.vision.analyze(
            VisionRequest(
                context=CallContext(slug=ctx.slug, version=ctx.version, step=STEP_ID),
                prompt_name=rendered.name,
                prompt_version=rendered.version,
                prompt=f"{rendered.system}\n\n{rendered.user}",
                image=ctx.storage.read(thumbnail),
                media_type="image/webp",
                page_index=index,
                output_schema=PageClassificationResult,
            )
        )
        result = response.parsed
        if not isinstance(result, PageClassificationResult) or result.page_index != index:
            raise InvalidModelOutputError(
                f"{rendered.name}: no classification returned for page {index}"
            )
        return result.classes

    @staticmethod
    def _analyzed(
        descriptor: PageDescriptor,
        position: Literal["head", "tail"],
        classes: list[PageClassification],
        thumbnail: str,
    ) -> AnalyzedPage:
        return AnalyzedPage(
            index=descriptor.index,
            position=position,
            source=descriptor.source,
            text=descriptor.text,
            word_count=descriptor.word_count,
            full_page_image=descriptor.full_page_image,
            numbered_line_ratio=descriptor.numbered_line_ratio,
            keywords=descriptor.keywords,
            ocr_confidence=descriptor.ocr_confidence,
            classified_by="vision" if descriptor.needs_vision else "light",
            classes=classes,
            thumbnail=thumbnail,
        )
