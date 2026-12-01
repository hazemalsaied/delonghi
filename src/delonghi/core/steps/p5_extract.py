"""P5 — `extract`: Docling with Tesseract OCR behind the `Extractor` port
(P5-01 to P5-07, P5-10, ADR-005).

`docling.json` keeps every block exactly as extracted (P5-03), untouched. `pages.jsonl`
holds, per page, the cleaned reading-flow text — repeated headers/footers removed
(P5-04), hyphenation rejoined and normalized to NFC (P5-06) — the printed page number
if one was found (P5-05), and the engine and confidence that produced the page
(P5-07, P5-10).
"""

from __future__ import annotations

from delonghi.core import paths
from delonghi.core.artifacts import write_json, write_jsonl
from delonghi.core.models import DoclingExtraction, ExtractedPage, NumberingSystem, PageText
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.text.cleanup import clean_text, find_printed_page_number, remove_repeated_blocks

STEP_ID = "P5"
DOCLING_FILE = "docling.json"
PAGES_FILE = "pages.jsonl"


class ExtractStep:
    id = STEP_ID
    name = "extract"
    depends_on: tuple[str, ...] = ("P0",)

    def run(self, ctx: StepContext) -> StepResult:
        settings = ctx.config.steps.extract
        data = ctx.storage.read(paths.source_pdf(ctx.slug))
        pages = ctx.ports.extractor.extract(
            data, mode=settings.ocr.mode, languages=ctx.config.languages
        )

        docling_path = ctx.artifact(DOCLING_FILE)
        write_json(
            ctx.storage,
            docling_path,
            DoclingExtraction(slug=ctx.slug, version=ctx.version, pages=pages),
        )

        flow = remove_repeated_blocks(pages) if settings.remove_headers_footers else pages
        entries = [
            self._page_text(original, cleaned)
            for original, cleaned in zip(pages, flow, strict=True)
        ]
        pages_path = ctx.artifact(PAGES_FILE)
        write_jsonl(ctx.storage, pages_path, entries)

        return StepResult(artifacts=[docling_path, pages_path])

    @staticmethod
    def _page_text(original: ExtractedPage, flow: ExtractedPage) -> PageText:
        found = find_printed_page_number(original.blocks)
        raw, system, value = found if found else (None, NumberingSystem.NONE, None)
        return PageText(
            index=original.index,
            text=clean_text("\n".join(block.text for block in flow.blocks)),
            engine=original.engine,
            confidence=original.confidence,
            printed_page_raw=raw,
            printed_page_system=system,
            printed_page_value=value,
        )
