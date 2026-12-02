"""Post-translation checks (P11-06): glossary compliance and the named-entity
original-form rule (P11-05). Findings are returned as `TranslationIssue`s to attach
to the `Translation` — the step never raises on one, a deviation is consigned, not
blocking (P11-06).

The named-entity check cannot match the *translated* surface form of an entity (it is
chosen by the model), so it only checks entities whose document-language `name`
(P10-03) is found verbatim in the *source* text: for those, the original form in
parentheses must appear exactly once in the translation, never zero or more than
once.
"""

from __future__ import annotations

from collections.abc import Sequence

from delonghi.core.models.thematic import ImplicitEntity
from delonghi.core.models.translation import GlossaryEntry, TranslationIssue


def check_glossary(
    source_text: str,
    translated_text: str,
    glossary: Sequence[GlossaryEntry],
    source_lang: str,
    target_lang: str,
) -> list[TranslationIssue]:
    """P11-06: a glossary entry whose source term appears in the source text, but
    whose target term is missing from the translation."""
    issues: list[TranslationIssue] = []
    for entry in glossary:
        if entry.source_lang != source_lang or entry.target_lang != target_lang:
            continue
        if entry.source_term in source_text and entry.target_term not in translated_text:
            issues.append(
                TranslationIssue(
                    code="GLOSSARY_MISS",
                    detail=f"{entry.source_term!r}: expected target term {entry.target_term!r}",
                )
            )
    return issues


def check_original_form(
    source_text: str, translated_text: str, entities: Sequence[ImplicitEntity]
) -> list[TranslationIssue]:
    """P11-05: the original form must follow the first occurrence, and only it."""
    issues: list[TranslationIssue] = []
    for entity in entities:
        if not entity.original_form or entity.original_form == entity.name:
            continue
        if entity.name not in source_text:
            continue
        count = translated_text.count(f"({entity.original_form})")
        if count == 0:
            issues.append(
                TranslationIssue(
                    code="ORIGINAL_FORM_MISSING",
                    detail=f"{entity.name}: original form {entity.original_form!r} not found",
                )
            )
        elif count > 1:
            issues.append(
                TranslationIssue(
                    code="ORIGINAL_FORM_REPEATED",
                    detail=(
                        f"{entity.name}: original form {entity.original_form!r} "
                        f"repeated {count} times"
                    ),
                )
            )
    return issues


def check_translation(
    source_text: str,
    translated_text: str,
    glossary: Sequence[GlossaryEntry],
    entities: Sequence[ImplicitEntity],
    source_lang: str,
    target_lang: str,
) -> list[TranslationIssue]:
    """P11-06: every issue found for one translated item."""
    return check_glossary(
        source_text, translated_text, glossary, source_lang, target_lang
    ) + check_original_form(source_text, translated_text, entities)
