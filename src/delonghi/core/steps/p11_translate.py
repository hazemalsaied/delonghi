"""P11 — `translate`: titles, TOC titles, summaries, themes and subjects translated
for the multilingual index — never the full document text (P11-01, P11-02, GEN-02,
ADR-010).

`TranslateStep.run` is the full per-document pass: default targets are the two other
languages of {fra, eng, ara} (`resolve_translation_targets`, P11-03); an undetermined
main language with `targets: auto` makes it refuse rather than guess
(`UndeterminedLanguageError`) instead of translating — explicit targets still apply.
One model call per target language batches every item together, so the glossary and
named-entities instructions are shared context for the whole call, not repeated per
item (mirrors P9-04's prefix-sharing rationale).

`translate_target` is the narrower capability behind P11-07: translate a single
plan-unit or level's summary (its `target_id`, e.g. a tree node's id) to one language
with a chosen profile — the capability a future CLI/API `translate --node` command
(T-038) will call, instead of the full per-document `run`.

After translation, `delonghi.core.translation.checks` looks for glossary misses and
P11-05 violations and records them in `issues[]`, without failing the step (P11-06).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import SupportedLanguage, TranslateConfig, resolve_translation_targets
from delonghi.core.errors import InvalidModelOutputError, SummaryNotFoundError
from delonghi.core.models import (
    ImplicitEntity,
    ImplicitMetadata,
    ImplicitMetadataResult,
    SummaryResult,
    Translation,
    TranslationBatch,
    TranslationProfile,
    TranslationResult,
    TranslationTargetType,
    VerifiedToc,
)
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.provenance import GeneratedBy
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext, StepResult
from delonghi.core.translation.checks import check_translation
from delonghi.core.translation.profiles import load_profile

STEP_ID = "P11"
TRANSLATE_PROMPT = ("p11_translate", 1)


@dataclass(frozen=True)
class _Item:
    id: str
    target_type: TranslationTargetType
    target_id: str
    text: str


def _field_value(explicit: ExplicitMetadata, name: str, default: object) -> object:
    field = explicit.fields.get(name)
    return field.value if field is not None else default


def _title(explicit: ExplicitMetadata, fallback: str) -> str:
    return str(_field_value(explicit, "title", fallback))


def _named_entities(metadata: ImplicitMetadata) -> list[ImplicitEntity]:
    """Entities subject to the P11-05 original-form rule: persons, organizations,
    places and works — not themes/subjects/disciplines/keywords/periods, which are
    concepts, not named entities (P10-03)."""
    return [*metadata.persons, *metadata.organizations, *metadata.places, *metadata.works]


def _items(
    title: str, verified: VerifiedToc, summaries: SummaryResult, implicit: ImplicitMetadataResult
) -> list[_Item]:
    items = [_Item("title", TranslationTargetType.TITLE, "title", title)]
    items += [
        _Item(f"toc:{entry.id}", TranslationTargetType.TOC_ENTRY, entry.id, entry.title)
        for entry in verified.entries
    ]
    items += [
        _Item(f"summary:{s.target_id}", TranslationTargetType.SUMMARY, s.target_id, s.text)
        for s in summaries.summaries
    ]
    items += [
        _Item(f"theme:{theme.name}", TranslationTargetType.THEME, theme.name, theme.name)
        for theme in implicit.metadata.themes
    ]
    items += [
        _Item(f"subject:{subject.name}", TranslationTargetType.SUBJECT, subject.name, subject.name)
        for subject in implicit.metadata.subjects
    ]
    return items


def _translate_batch(
    ctx: StepContext,
    prompts: PromptRegistry,
    settings: TranslateConfig,
    items: Sequence[_Item],
    source_lang: str,
    target_lang: str,
    profile: TranslationProfile,
    entities: Sequence[ImplicitEntity],
) -> list[Translation]:
    if not items:
        return []
    rendered = prompts.get(*TRANSLATE_PROMPT).render(
        source_language=source_lang,
        target_language=target_lang,
        profile_instructions=profile.instructions,
        glossary=[
            {
                "source_term": g.source_term,
                "target_term": g.target_term,
                "note": g.note,
            }
            for g in profile.glossary
            if g.source_lang == source_lang and g.target_lang == target_lang
        ],
        entities=[
            {"name": e.name, "original_form": e.original_form}
            for e in entities
            if e.original_form and e.original_form != e.name
        ],
        items=[{"id": item.id, "text": item.text} for item in items],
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
            output_schema=TranslationBatch,
        )
    )
    if not isinstance(response.parsed, TranslationBatch):
        raise InvalidModelOutputError(f"{rendered.name}: no structured output")
    texts_by_id = {t.id: t.text for t in response.parsed.translations}
    generated_by = GeneratedBy(
        provider=response.provider, model=response.model, prompt_version=rendered.version
    )

    translations = []
    for item in items:
        text = texts_by_id.get(item.id)
        if text is None:
            raise InvalidModelOutputError(f"{rendered.name}: missing translation for {item.id!r}")
        issues = check_translation(
            item.text, text, profile.glossary, entities, source_lang, target_lang
        )
        translations.append(
            Translation(
                id=f"{target_lang}:{item.id}",
                target_type=item.target_type,
                target_id=item.target_id,
                source_lang=source_lang,
                target_lang=target_lang,
                text=text,
                profile_id=profile.id,
                issues=issues,
                generated_by=generated_by,
            )
        )
    return translations


class TranslateStep:
    id = STEP_ID
    name = "translate"
    depends_on: tuple[str, ...] = ("P3", "P6", "P9", "P10")

    def run(self, ctx: StepContext) -> StepResult:
        settings: TranslateConfig = ctx.config.steps.translate
        verified = read_model(ctx.storage, ctx.artifact_of("P6", "verified.json"), VerifiedToc)
        summaries = read_model(ctx.storage, ctx.artifact_of("P9", "summaries.json"), SummaryResult)
        implicit = read_model(
            ctx.storage, ctx.artifact_of("P10", "implicit.json"), ImplicitMetadataResult
        )
        explicit = read_model(ctx.storage, ctx.artifact_of("P3", "explicit.json"), ExplicitMetadata)

        book = ctx.ports.state_store.get_book(ctx.slug)
        main_language = (book.main_language if book is not None else None) or "und"
        targets = resolve_translation_targets(settings.targets, main_language)

        title = _title(explicit, ctx.slug)
        entities = _named_entities(implicit.metadata)
        items = _items(title, verified, summaries, implicit)
        profile = load_profile(settings.profile)
        prompts = ctx.prompts or PromptRegistry.from_repository()

        artifacts = []
        for target_lang in targets:
            translations = _translate_batch(
                ctx, prompts, settings, items, main_language, target_lang, profile, entities
            )
            path = ctx.artifact(f"{target_lang}.json")
            write_json(
                ctx.storage,
                path,
                TranslationResult(
                    slug=ctx.slug, version=ctx.version, lang=target_lang, translations=translations
                ),
            )
            artifacts.append(path)
        return StepResult(artifacts=artifacts)


def translate_target(
    ctx: StepContext,
    target_id: str,
    target_lang: SupportedLanguage,
    profile_id: str = "default",
) -> Translation:
    """P11-07: translate a single node's/unit's summary to one target language with
    a chosen profile, independently of a full `TranslateStep.run`.

    Updates (or creates) that language's `11_translations/{lang}.json` artifact in
    place: the returned `Translation` replaces any earlier entry for the same
    `target_id`, every other entry is kept untouched.
    """
    settings: TranslateConfig = ctx.config.steps.translate
    summaries = read_model(ctx.storage, ctx.artifact_of("P9", "summaries.json"), SummaryResult)
    implicit = read_model(
        ctx.storage, ctx.artifact_of("P10", "implicit.json"), ImplicitMetadataResult
    )
    summary = next((s for s in summaries.summaries if s.target_id == target_id), None)
    if summary is None:
        raise SummaryNotFoundError(f"no summary for node {target_id!r}")

    book = ctx.ports.state_store.get_book(ctx.slug)
    main_language = (book.main_language if book is not None else None) or "und"
    profile = load_profile(profile_id)
    prompts = ctx.prompts or PromptRegistry.from_repository()
    item = _Item(
        id=f"summary:{summary.target_id}",
        target_type=TranslationTargetType.SUMMARY,
        target_id=summary.target_id,
        text=summary.text,
    )
    entities = _named_entities(implicit.metadata)
    translations = _translate_batch(
        ctx, prompts, settings, [item], main_language, target_lang, profile, entities
    )
    translation = translations[0]

    path = ctx.artifact_of(STEP_ID, f"{target_lang}.json")
    existing = (
        read_model(ctx.storage, path, TranslationResult).translations
        if ctx.storage.exists(path)
        else []
    )
    merged = [t for t in existing if t.target_id != target_id] + [translation]
    write_json(
        ctx.storage,
        path,
        TranslationResult(
            slug=ctx.slug, version=ctx.version, lang=target_lang, translations=merged
        ),
    )
    return translation
