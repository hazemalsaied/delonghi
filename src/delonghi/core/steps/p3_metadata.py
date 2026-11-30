"""P3 — `metadata`: explicit metadata (P3-01 to P3-07).

1. The pages classified `title` or `metadata` by P1 go to the `light` model, with a
   strict JSON schema (P3-02). Values read on a page have the source `page:{n}`.
2. ISBNs are found by regular expression in the same pages and kept only when their
   check digit is valid; ISBNs given by the model are validated the same way (P3-03).
3. XMP and Info values are low-confidence hints, at most 0.4 (P3-04).
4. OpenLibrary (and Google Books if configured) is queried by ISBN, else by title and
   author (P3-05); a failing source does not block the step. External ISBNs only confirm,
   since a record lists every edition of the work. On disagreement the page value wins and the external one is kept in
   `alternatives` (P3-06); an agreeing source is added to `confirmed_by`.
5. Each field is a `Field` (P3-07); a `manual` value is never overwritten (GEN-15).
6. The document kind, book or article, is then determined (P3-08, P3-09).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from pydantic import JsonValue

from delonghi.core import isbn as isbn_codes
from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.document_kind import classify_document
from delonghi.core.errors import (
    InvalidModelOutputError,
    ProviderRequestError,
    TransientError,
    UnsupportedLanguageError,
)
from delonghi.core.models import Diagnosis
from delonghi.core.models.metadata import (
    LIST_FIELDS,
    TEXT_FIELDS,
    YEAR_FIELDS,
    ExplicitMetadata,
    ExtractedMetadata,
    LocatedText,
    LocatedYear,
)
from delonghi.core.models.preanalysis import PageClass, PreanalysisResult
from delonghi.core.models.provenance import Field, FieldAlternative, merge_field
from delonghi.core.naming import usable_xmp_title
from delonghi.core.ports import CallContext, ChatMessage, ExternalRecord, LLMRequest, MetadataQuery
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.text.languages import to_iso639_3
from delonghi.core.text.normalize import normalize

STEP_ID = "P3"
EXPLICIT_FILE = "explicit.json"
PROMPT = ("p3_metadata", 1)
PAGE_CONFIDENCE = 0.8
ISBN_CONFIDENCE = 0.95
HINT_CONFIDENCE = 0.4  # P3-04 ceiling
EXTERNAL_CONFIDENCE = 0.6


def _same(a: JsonValue, b: JsonValue) -> bool:
    if isinstance(a, list) and isinstance(b, list):
        return {normalize(str(x)) for x in a} == {normalize(str(x)) for x in b}
    return normalize(str(a)) == normalize(str(b))


class FieldBuilder:
    """Collects candidate values per field, the page value first (P3-06)."""

    def __init__(self, now: datetime) -> None:
        self.now = now
        self.fields: dict[str, Field] = {}

    def page(
        self, name: str, value: JsonValue, page: int, confidence: float = PAGE_CONFIDENCE
    ) -> None:
        self.fields[name] = Field(
            value=value, source=f"page:{page}", confidence=confidence, updated_at=self.now
        )

    def secondary(self, name: str, value: JsonValue, source: str, confidence: float) -> None:
        """Hint or external value: fills a gap, confirms, or becomes an alternative."""
        if value in (None, "", []):
            return
        current = self.fields.get(name)
        if current is None:
            self.fields[name] = Field(
                value=value, source=source, confidence=confidence, updated_at=self.now
            )
        elif _same(current.value, value):
            if source != current.source and source not in current.confirmed_by:
                current.confirmed_by.append(source)
        elif all(alt.source != source for alt in current.alternatives):
            current.alternatives.append(
                FieldAlternative(value=value, source=source, confidence=confidence)
            )


class MetadataStep:
    id = STEP_ID
    name = "metadata"
    depends_on: tuple[str, ...] = ("P1",)

    def run(self, ctx: StepContext) -> StepResult:
        diagnosis = read_model(ctx.storage, ctx.artifact_of("P0", "diagnosis.json"), Diagnosis)
        pages = read_model(ctx.storage, ctx.artifact_of("P1", "pages.json"), PreanalysisResult)
        source_pages = sorted(
            set(pages.pages_with(PageClass.TITLE) + pages.pages_with(PageClass.METADATA))
        )
        texts = self._texts(ctx, diagnosis, pages, source_pages)
        builder = FieldBuilder(ctx.clock.now())

        if source_pages:
            self._from_pages(ctx, builder, diagnosis, texts)
        self._isbns(builder, texts)
        self._hints(builder, diagnosis)
        queried = self._external(ctx, builder)

        book = ctx.ports.state_store.get_book(ctx.slug)
        existing = book.metadata_explicit if book else {}
        fields = {
            name: merge_field(existing.get(name), field) for name, field in builder.fields.items()
        }
        fields |= {name: field for name, field in existing.items() if name not in fields}
        result = ExplicitMetadata(
            slug=ctx.slug,
            version=ctx.version,
            fields=fields,
            source_pages=source_pages,
            queried=queried,
        )
        path = ctx.artifact(EXPLICIT_FILE)
        write_json(ctx.storage, path, result)
        if book is not None:
            kind = classify_document(  # P3-08, P3-09
                page_count=diagnosis.page_count,
                bookmarks=diagnosis.bookmarks,
                toc_pages=pages.pages_with(PageClass.TOC),
                article_max_pages=ctx.config.steps.metadata.article_max_pages,
            )
            ctx.ports.state_store.save_book(
                book.model_copy(update={"metadata_explicit": fields, "document_kind": kind})
            )
        return StepResult(artifacts=[path])

    # --- sources -------------------------------------------------------------------------------

    @staticmethod
    def _texts(
        ctx: StepContext, diagnosis: Diagnosis, pages: PreanalysisResult, indices: Sequence[int]
    ) -> dict[int, str]:
        """Full text layer when available, else the (OCR) text kept by P1."""
        has_text = {p.index: p.has_text_layer for p in diagnosis.pages}
        stored = {p.index: p.text for p in pages.pages}
        if not indices:
            return {}
        document = ctx.ports.pdf_reader.open(ctx.storage.read(paths.source_pdf(ctx.slug)))
        try:
            return {
                i: document.page_text(i) if has_text.get(i) else stored.get(i, "") for i in indices
            }
        finally:
            document.close()

    def _from_pages(
        self, ctx: StepContext, builder: FieldBuilder, diagnosis: Diagnosis, texts: dict[int, str]
    ) -> None:
        prompts = ctx.prompts or PromptRegistry.from_repository()
        rendered = prompts.get(*PROMPT).render(
            page_count=diagnosis.page_count,
            main_language=diagnosis.main_language,
            pages_text=[{"page_index": i, "text": t} for i, t in sorted(texts.items())],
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
                output_schema=ExtractedMetadata,
            )
        )
        extracted = response.parsed
        if not isinstance(extracted, ExtractedMetadata):
            raise InvalidModelOutputError(f"{rendered.name}: no structured output")
        first_page = min(texts)
        for name in (*TEXT_FIELDS, *YEAR_FIELDS):
            located = getattr(extracted, name)
            if isinstance(located, LocatedText | LocatedYear):
                builder.page(name, located.value, located.page)
        for name in LIST_FIELDS:
            items: list[LocatedText] = getattr(extracted, name)
            if items:
                builder.page(name, [item.value for item in items], items[0].page)
        for name in ("language", "original_language"):
            value = getattr(extracted, name)
            if value:
                builder.page(name, value, first_page)
        in_text = {isbn for text in texts.values() for isbn in isbn_codes.find_isbns(text)}
        model_isbns = [  # P3-03: valid and actually present in the pages
            i
            for i in extracted.isbn
            if isbn_codes.is_valid(i.value) and isbn_codes.to_isbn13(i.value) in in_text
        ]
        if model_isbns:
            builder.page(
                "isbn",
                [isbn_codes.to_isbn13(i.value) for i in model_isbns],
                model_isbns[0].page,
                ISBN_CONFIDENCE,
            )

    @staticmethod
    def _isbns(builder: FieldBuilder, texts: dict[int, str]) -> None:
        """Regular-expression detection with check digit (P3-03)."""
        found: list[str] = []
        first_page: int | None = None
        for index, text in sorted(texts.items()):
            for isbn in isbn_codes.find_isbns(text):
                if isbn not in found:
                    found.append(isbn)
                    first_page = first_page or index
        if not found or first_page is None:
            return
        current = builder.fields.get("isbn")
        merged = list(
            dict.fromkeys(
                [*(current.value if current and isinstance(current.value, list) else []), *found]
            )
        )
        builder.page("isbn", merged, first_page, ISBN_CONFIDENCE)

    @staticmethod
    def _hints(builder: FieldBuilder, diagnosis: Diagnosis) -> None:
        """XMP and Info values as hints of at most 0.4 confidence (P3-04)."""
        dublin = diagnosis.xmp
        author = diagnosis.info.get("Author")
        creators: list[JsonValue] = list(dublin.get("creator", [])) or ([author] if author else [])
        hints: dict[str, JsonValue] = {
            "title": diagnosis.xmp_title or usable_xmp_title(diagnosis.info.get("Title")),
            "authors": creators or None,
            "publisher": _first(dublin.get("publisher")),
            "language": _iso639_3(_first(dublin.get("language"))),
        }
        for name, value in hints.items():
            builder.secondary(name, value, "xmp", HINT_CONFIDENCE)

    @staticmethod
    def _external(ctx: StepContext, builder: FieldBuilder) -> list[str]:
        """OpenLibrary by ISBN, else by title and author (P3-05); failures do not block P3."""
        enabled = set(ctx.config.steps.metadata.enrich)
        isbn_field = builder.fields.get("isbn")
        title_field = builder.fields.get("title")
        authors_field = builder.fields.get("authors")
        queries: list[MetadataQuery] = []
        if isbn_field and isinstance(isbn_field.value, list) and isbn_field.value:
            queries.append(MetadataQuery(isbn=str(isbn_field.value[0])))
        if title_field:
            authors = (
                authors_field.value
                if authors_field and isinstance(authors_field.value, list)
                else []
            )
            queries.append(
                MetadataQuery(title=str(title_field.value), authors=[str(a) for a in authors])
            )
        queried: list[str] = []
        for source in ctx.ports.metadata_sources:
            if source.name not in enabled or not queries:
                continue
            queried.append(source.name)
            for query in queries:
                try:
                    records = source.lookup(query)
                except (TransientError, ProviderRequestError):
                    break  # enrichment is optional: the page values stand
                if records:
                    _merge_record(builder, records[0], f"external:{source.name}")
                    break
        return queried


def _first(values: list[str] | None) -> str | None:
    return values[0] if values else None


def _iso639_3(code: str | None) -> str | None:
    try:
        return to_iso639_3(code) if code and len(code) == 2 else code
    except UnsupportedLanguageError:
        return code


def _merge_record(builder: FieldBuilder, record: ExternalRecord, source: str) -> None:
    current = builder.fields.get("isbn")
    external = {isbn_codes.to_isbn13(i) for i in record.isbn if isbn_codes.is_valid(i)}
    # A record lists every edition of the work: it can only confirm the page ISBN.
    shared = (
        current is not None
        and isinstance(current.value, list)
        and external & {str(v) for v in current.value}
    )
    if current is not None and shared and source not in current.confirmed_by:
        current.confirmed_by.append(source)
    authors: list[JsonValue] = list(record.authors)
    values: dict[str, JsonValue] = {
        "title": record.title,
        "subtitle": record.subtitle,
        "authors": authors or None,
        "publisher": record.publisher,
        "publication_year": record.year,
        "language": record.language,
    }
    for name, value in values.items():
        builder.secondary(name, value, source, EXTERNAL_CONFIDENCE)
