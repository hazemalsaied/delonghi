"""P10 — `thematic`: implicit (thematic) metadata from the verified TOC and the
general summary (P10-01 to P10-05).

A single model call derives `themes`/`subjects`/`disciplines`/`keywords`/`periods`
(plain strings) and the named entities `persons`/`organizations`/`places`/`works`
(with their `original_form`/`original_language` when known) from exactly two
sources: the verified table of contents (`verified.json`, P6) and the `book`-level
summary (`summaries.json`, P9) — never the raw document text (P10-02). Every value
produced is labelled `generated` with `generated_by` (P10-04, GEN-17).

Implicit metadata is user-editable (P10-05): on a rerun, any entry the previous run
(or a human) marked `manual` is kept as-is and never replaced by a freshly generated
one (GEN-15) — only the `generated` entries are refreshed.
"""

from __future__ import annotations

from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import ThematicConfig
from delonghi.core.errors import InvalidModelOutputError
from delonghi.core.models import (
    ImplicitEntity,
    ImplicitMetadata,
    ImplicitMetadataProposal,
    ImplicitMetadataResult,
    NamedEntityDraft,
    Provenance,
    SummaryLevel,
    SummaryResult,
    VerifiedToc,
)
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.provenance import GeneratedBy
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext, StepResult

STEP_ID = "P10"
IMPLICIT_FILE = "implicit.json"
PROMPT = ("p10_thematic", 1)

_LIST_FIELDS = (
    "themes",
    "subjects",
    "disciplines",
    "keywords",
    "periods",
    "places",
    "persons",
    "organizations",
    "works",
)


def _field_value(explicit: ExplicitMetadata, name: str, default: object) -> object:
    field = explicit.fields.get(name)
    return field.value if field is not None else default


def _title_and_authors(explicit: ExplicitMetadata, fallback_title: str) -> tuple[str, str]:
    title = _field_value(explicit, "title", fallback_title)
    authors = _field_value(explicit, "authors", [])
    authors_text = (
        ", ".join(str(a) for a in authors) if isinstance(authors, list) and authors else "?"
    )
    return str(title), authors_text


def _toc_outline(verified: VerifiedToc) -> str:
    return "\n".join("  " * (entry.level - 1) + f"- {entry.title}" for entry in verified.entries)


def _book_summary(summaries: SummaryResult) -> str:
    return next((s.text for s in summaries.summaries if s.level is SummaryLevel.BOOK), "")


def _wrap_strings(values: list[str], generated_by: GeneratedBy) -> list[ImplicitEntity]:
    return [
        ImplicitEntity(name=value, source=Provenance.GENERATED, generated_by=generated_by)
        for value in values
    ]


def _wrap_entities(
    values: list[NamedEntityDraft], generated_by: GeneratedBy
) -> list[ImplicitEntity]:
    return [
        ImplicitEntity(
            name=value.name,
            original_form=value.original_form,
            original_language=value.original_language,
            type=value.type,
            source=Provenance.GENERATED,
            generated_by=generated_by,
        )
        for value in values
    ]


def _merge_manual(existing: ImplicitMetadata, generated: ImplicitMetadata) -> ImplicitMetadata:
    """P10-05/GEN-15: a `manual` entry survives a rerun; `generated` ones are refreshed."""
    merged = {
        field: [e for e in getattr(existing, field) if e.source is Provenance.MANUAL]
        + getattr(generated, field)
        for field in _LIST_FIELDS
    }
    return ImplicitMetadata(**merged)


class ThematicStep:
    id = STEP_ID
    name = "thematic"
    depends_on: tuple[str, ...] = ("P3", "P6", "P9")

    def run(self, ctx: StepContext) -> StepResult:
        settings: ThematicConfig = ctx.config.steps.thematic
        verified = read_model(ctx.storage, ctx.artifact_of("P6", "verified.json"), VerifiedToc)
        summaries = read_model(ctx.storage, ctx.artifact_of("P9", "summaries.json"), SummaryResult)
        explicit = read_model(ctx.storage, ctx.artifact_of("P3", "explicit.json"), ExplicitMetadata)

        book = ctx.ports.state_store.get_book(ctx.slug)
        language = (book.main_language if book is not None else None) or "und"
        title, authors = _title_and_authors(explicit, ctx.slug)
        prompts = ctx.prompts or PromptRegistry.from_repository()

        rendered = prompts.get(*PROMPT).render(
            title=title,
            authors=authors,
            main_language=language,
            toc_outline=_toc_outline(verified),
            book_summary=_book_summary(summaries),
        )
        response = ctx.ports.llm[settings.model].complete(
            LLMRequest(
                context=CallContext(slug=ctx.slug, version=ctx.version, step=STEP_ID),
                prompt_name=rendered.name,
                prompt_version=rendered.version,
                messages=[
                    ChatMessage(role="system", content=rendered.system),
                    ChatMessage(role="user", content=rendered.user),
                ],
                output_schema=ImplicitMetadataProposal,
            )
        )
        if not isinstance(response.parsed, ImplicitMetadataProposal):
            raise InvalidModelOutputError(f"{rendered.name}: no structured output")
        draft = response.parsed
        generated_by = GeneratedBy(
            provider=response.provider, model=response.model, prompt_version=rendered.version
        )

        generated = ImplicitMetadata(
            themes=_wrap_strings(draft.themes, generated_by),
            subjects=_wrap_strings(draft.subjects, generated_by),
            disciplines=_wrap_strings(draft.disciplines, generated_by),
            keywords=_wrap_strings(draft.keywords, generated_by),
            periods=_wrap_strings(draft.periods, generated_by),
            places=_wrap_entities(draft.places, generated_by),
            persons=_wrap_entities(draft.persons, generated_by),
            organizations=_wrap_entities(draft.organizations, generated_by),
            works=_wrap_entities(draft.works, generated_by),
        )
        existing = book.metadata_implicit if book is not None else None
        metadata = _merge_manual(existing, generated) if existing is not None else generated

        path = ctx.artifact(IMPLICIT_FILE)
        write_json(
            ctx.storage,
            path,
            ImplicitMetadataResult(slug=ctx.slug, version=ctx.version, metadata=metadata),
        )
        if book is not None:
            ctx.ports.state_store.save_book(book.model_copy(update={"metadata_implicit": metadata}))
        return StepResult(artifacts=[path])
