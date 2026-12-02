"""Tests de l'étape P11 — traduction pour l'index : éléments traduits, langues cibles,
profils et glossaires, règle de la forme d'origine, consignation des écarts sans
blocage, références complètes de chaque traduction, et traduction ciblée d'un nœud
(P11-01 à P11-08, GEN-02)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.errors import (
    InvalidModelOutputError,
    SummaryNotFoundError,
    UndeterminedLanguageError,
)
from delonghi.core.models import (
    Book,
    GeneratedBy,
    ImplicitEntity,
    ImplicitMetadata,
    ImplicitMetadataResult,
    NodeKind,
    Provenance,
    Summary,
    SummaryLevel,
    SummaryResult,
    TocEntry,
    Translation,
    TranslationBatch,
    TranslationItemDraft,
    TranslationResult,
    TranslationTargetType,
    VerifiedToc,
)
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.provenance import Field
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p11_translate import TranslateStep, translate_target
from tests.fakes import FakeLLMProvider, fake_registry

SLUG = "republique-syrienne-a71c0e94"
NOW = datetime(2026, 1, 1, tzinfo=UTC)
_ID_RE = re.compile(r'"id":\s*"([^"]+)"')


def _field(value: object) -> Field:
    return Field(value=value, source="page:1", updated_at=NOW)


def _metadata(title: str = "La République syrienne") -> ExplicitMetadata:
    return ExplicitMetadata(
        slug=SLUG,
        version=1,
        fields={
            "title": _field(title),
            "authors": _field(["Michel Seurat"]),
            "language": _field("fra"),
        },
    )


def _toc(titles: list[str]) -> VerifiedToc:
    return VerifiedToc(
        entries=[
            TocEntry(
                id=f"e{i}",
                title=title,
                level=1,
                kind=NodeKind.CHAPTER,
                source=Provenance.EXTRACTED,
            )
            for i, title in enumerate(titles)
        ]
    )


def _summaries(items: list[tuple[str, SummaryLevel, str]]) -> SummaryResult:
    return SummaryResult(
        slug=SLUG,
        version=1,
        summaries=[
            Summary(
                id=f"s-{target_id}",
                target_id=target_id,
                level=level,
                language="fra",
                text=text,
                generated_by=GeneratedBy(provider="fake", model="fake-model", prompt_version="v1"),
            )
            for target_id, level, text in items
        ],
    )


def _entity(name: str, original_form: str | None = None) -> ImplicitEntity:
    return ImplicitEntity(
        name=name,
        original_form=original_form,
        source=Provenance.GENERATED,
        generated_by=GeneratedBy(provider="fake", model="fake-model", prompt_version="v1"),
    )


def _implicit(
    *,
    themes: list[str] | None = None,
    subjects: list[str] | None = None,
    persons: list[ImplicitEntity] | None = None,
) -> ImplicitMetadataResult:
    return ImplicitMetadataResult(
        slug=SLUG,
        version=1,
        metadata=ImplicitMetadata(
            themes=[_entity(n) for n in (themes or [])],
            subjects=[_entity(n) for n in (subjects or [])],
            persons=persons or [],
        ),
    )


def _setup(
    *,
    targets: object = "auto",
    profile: str = "default",
    toc_titles: list[str] | None = None,
    summaries: SummaryResult | None = None,
    implicit: ImplicitMetadataResult | None = None,
    main_language: str | None = "fra",
    title: str = "La République syrienne",
) -> tuple[StepContext, Ports, FakeLLMProvider]:
    registry = fake_registry()
    config = load_config({"steps": {"translate": {"targets": targets, "profile": profile}}})
    ports = build_ports(config, registry)
    strong = ports.llm["strong"]
    assert isinstance(strong, FakeLLMProvider)
    ports.state_store.save_book(
        Book(
            slug=SLUG,
            sha256="a" * 64,
            original_filename="x.pdf",
            owner_id="u1",
            main_language=main_language,
        )
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P3", "explicit.json"), _metadata(title))
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P6", "verified.json"),
        _toc(toc_titles if toc_titles is not None else []),
    )
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P9", "summaries.json"),
        summaries
        if summaries is not None
        else _summaries([("book", SummaryLevel.BOOK, "Résumé général du livre.")]),
    )
    write_json(
        ports.storage,
        paths.step_file(SLUG, 1, "P10", "implicit.json"),
        implicit if implicit is not None else _implicit(themes=["autoritarisme"]),
    )
    ctx = StepContext(
        slug=SLUG,
        version=1,
        step_id="P11",
        config=config,
        ports=ports,
        prompts=PromptRegistry.from_repository(),
    )
    return ctx, ports, strong  # type: ignore[return-value]


def _result(ports: Ports, lang: str) -> TranslationResult:
    path = paths.step_file(SLUG, 1, "P11", f"{lang}.json")
    return read_model(ports.storage, path, TranslationResult)


def _user(call: object) -> str:
    return next(m.content for m in call.messages if m.role == "user")  # type: ignore[attr-defined]


def _system(call: object) -> str:
    return next(m.content for m in call.messages if m.role == "system")  # type: ignore[attr-defined]


def _sent_item_ids(call: object) -> set[str]:
    # `json.loads('"' + raw + '"')` undoes any `\uXXXX` escaping `tojson` may apply.
    return {json.loads(f'"{raw}"') for raw in _ID_RE.findall(_user(call))}


def _batch(ids_texts: dict[str, str]) -> TranslationBatch:
    return TranslationBatch(
        translations=[TranslationItemDraft(id=i, text=t) for i, t in ids_texts.items()]
    )


# --- STEP-01 : contrat de l'étape ----------------------------------------------------------------


def test_step_identity_and_dependencies() -> None:
    """Vérifie P11-01 (contrat de l'étape) : identifiant `P11`, dépendances `P3`, `P6`,
    `P9`, `P10`."""
    assert TranslateStep.id == "P11"
    assert TranslateStep.depends_on == ("P3", "P6", "P9", "P10")


# --- P11-01, P11-02, GEN-02 : éléments traduits, jamais le texte intégral -----------------------


def test_sent_items_cover_title_toc_entries_summaries_themes_and_subjects() -> None:
    """Vérifie P11-01 : les éléments envoyés au modèle couvrent exactement le titre,
    chaque entrée de la TDM vérifiée, chaque résumé, chaque thème et chaque sujet, et
    rien de plus."""
    ctx, _ports, strong = _setup(
        targets=["eng"],
        toc_titles=["Chapitre Un", "Chapitre Deux"],
        summaries=_summaries(
            [
                ("u01", SummaryLevel.UNIT, "Résumé du chapitre un."),
                ("book", SummaryLevel.BOOK, "Résumé général du livre."),
            ]
        ),
        implicit=_implicit(themes=["autoritarisme"], subjects=["révolution syrienne"]),
    )
    expected_ids = {
        "title",
        "toc:e0",
        "toc:e1",
        "summary:u01",
        "summary:book",
        "theme:autoritarisme",
        "subject:révolution syrienne",
    }
    strong.script([_batch({i: f"TR_{i}" for i in expected_ids})])

    TranslateStep().run(ctx)

    assert len(strong.calls) == 1
    call = strong.calls[0]
    assert call.prompt_name == "p11_translate"
    assert _sent_item_ids(call) == expected_ids


def test_full_document_text_is_never_read_or_transmitted() -> None:
    """Vérifie P11-02, GEN-02 : l'étape ne traduit pas le texte intégral du document ;
    elle réussit sans qu'aucun artefact de texte brut (`docling.json`, P5) n'existe."""
    ctx, ports, strong = _setup(targets=["eng"])
    strong.script([_batch({"title": "x", "summary:book": "y", "theme:autoritarisme": "z"})])

    TranslateStep().run(ctx)

    assert not ports.storage.exists(paths.step_file(SLUG, 1, "P5", "docling.json"))


# --- P11-03 : langues cibles -----------------------------------------------------------------------


def test_default_auto_targets_are_the_other_two_of_the_supported_set() -> None:
    """Vérifie P11-03 : par défaut (`targets: auto`), les langues cibles sont les deux
    autres langues de {fra, eng, ara} que la langue principale `fra`, soit `eng` et
    `ara`."""
    ctx, ports, strong = _setup(targets="auto", main_language="fra")
    strong.script(
        [
            _batch({"title": "t1", "summary:book": "s1", "theme:autoritarisme": "th1"}),
            _batch({"title": "t2", "summary:book": "s2", "theme:autoritarisme": "th2"}),
        ]
    )

    result = TranslateStep().run(ctx)

    assert len(strong.calls) == 2
    assert {
        lang
        for lang in ("eng", "ara")
        if ports.storage.exists(paths.step_file(SLUG, 1, "P11", f"{lang}.json"))
    } == {"eng", "ara"}
    assert set(result.artifacts) == {
        paths.step_file(SLUG, 1, "P11", "eng.json"),
        paths.step_file(SLUG, 1, "P11", "ara.json"),
    }


def test_undetermined_main_language_with_auto_targets_raises() -> None:
    """Vérifie P11-03 : langue principale `und` avec des cibles `auto` fait échouer
    l'étape avec `UndeterminedLanguageError` plutôt que de traduire vers une langue
    absurde."""
    ctx, _ports, _strong = _setup(targets="auto", main_language="und")

    with pytest.raises(UndeterminedLanguageError):
        TranslateStep().run(ctx)


def test_explicit_targets_are_applied_even_with_undetermined_main_language() -> None:
    """Vérifie P11-03 : des cibles explicites restent appliquées même si la langue
    principale du document est indéterminée (`und`)."""
    ctx, _ports, strong = _setup(targets=["eng"], main_language="und")
    strong.script([_batch({"title": "t", "summary:book": "s", "theme:autoritarisme": "th"})])

    result = TranslateStep().run(ctx)

    assert result.artifacts == [paths.step_file(SLUG, 1, "P11", "eng.json")]


def test_main_language_is_filtered_out_of_explicit_targets() -> None:
    """Vérifie P11-03 : la langue principale elle-même est filtrée des cibles
    explicites, même si elle y figure."""
    ctx, _ports, strong = _setup(targets=["fra", "eng"], main_language="fra")
    strong.script([_batch({"title": "t", "summary:book": "s", "theme:autoritarisme": "th"})])

    result = TranslateStep().run(ctx)

    assert result.artifacts == [paths.step_file(SLUG, 1, "P11", "eng.json")]


# --- P11-04 : profil et glossaire transmis au modèle --------------------------------------------


def test_profile_instructions_and_glossary_are_forwarded_to_the_prompt() -> None:
    """Vérifie P11-04 : les instructions du profil et les entrées du glossaire
    correspondant à la paire de langues sont transmises au modèle."""
    ctx, _ports, strong = _setup(
        targets=["eng"],
        summaries=_summaries([("book", SummaryLevel.BOOK, "La société civile est au cœur.")]),
    )
    strong.script([_batch({"title": "t", "summary:book": "s", "theme:autoritarisme": "th"})])

    TranslateStep().run(ctx)

    [call] = strong.calls
    full_text = _system(call) + _user(call)
    assert "Traduction fidèle et neutre" in full_text
    assert "société civile" in full_text
    assert "civil society" in full_text


# --- P11-05, P11-06 : forme d'origine et glossaire, consignés sans bloquer -----------------------


def test_missing_original_form_is_recorded_as_an_issue_without_blocking() -> None:
    """Vérifie P11-05, P11-06 : si la forme d'origine d'une entité nommée n'apparaît
    pas dans le texte traduit, une `TranslationIssue` de code `ORIGINAL_FORM_MISSING`
    est consignée sur la traduction concernée, sans faire échouer l'étape."""
    ctx, ports, strong = _setup(
        targets=["eng"],
        summaries=_summaries([("book", SummaryLevel.BOOK, "Tocqueville l'a bien montré.")]),
        implicit=_implicit(persons=[_entity("Tocqueville", "Alexis de Tocqueville")]),
    )
    strong.script([_batch({"title": "t", "summary:book": "Tocqueville showed it well."})])

    result = TranslateStep().run(ctx)

    translations = _result(ports, "eng").translations
    summary_translation = next(t for t in translations if t.target_id == "book")
    assert any(issue.code == "ORIGINAL_FORM_MISSING" for issue in summary_translation.issues)
    assert result.artifacts  # the step still completed


def test_original_form_present_once_raises_no_issue() -> None:
    """Vérifie P11-05 : quand la forme d'origine est reprise exactement une fois entre
    parenthèses, aucune `TranslationIssue` n'est consignée pour cette entité."""
    ctx, ports, strong = _setup(
        targets=["eng"],
        summaries=_summaries([("book", SummaryLevel.BOOK, "Tocqueville l'a bien montré.")]),
        implicit=_implicit(persons=[_entity("Tocqueville", "Alexis de Tocqueville")]),
    )
    strong.script(
        [_batch({"title": "t", "summary:book": "Tocqueville (Alexis de Tocqueville) showed it."})]
    )

    TranslateStep().run(ctx)

    translations = _result(ports, "eng").translations
    summary_translation = next(t for t in translations if t.target_id == "book")
    assert summary_translation.issues == []


def test_glossary_miss_is_recorded_as_an_issue_without_blocking() -> None:
    """Vérifie P11-06 : quand le terme cible du glossaire n'apparaît pas dans un texte
    traduit alors que le terme source apparaît dans le texte source, une
    `TranslationIssue` de code `GLOSSARY_MISS` est consignée sans bloquer l'étape."""
    ctx, ports, strong = _setup(
        targets=["ara"],
        summaries=_summaries([("book", SummaryLevel.BOOK, "La société civile est centrale.")]),
    )
    strong.script(
        [
            _batch(
                {
                    "title": "t",
                    "summary:book": "النص المترجم بدون المصطلح المطلوب.",
                    "theme:autoritarisme": "th",
                }
            )
        ]
    )

    result = TranslateStep().run(ctx)

    translations = _result(ports, "ara").translations
    summary_translation = next(t for t in translations if t.target_id == "book")
    assert any(issue.code == "GLOSSARY_MISS" for issue in summary_translation.issues)
    assert result.artifacts


# --- P11-08 : références complètes de chaque traduction ----------------------------------------


def test_translation_carries_full_source_references() -> None:
    """Vérifie P11-08 : chaque traduction référence son élément source (`target_id`,
    `target_type`, `source_lang`, `target_lang`, `profile_id`, `generated_by`)."""
    ctx, ports, strong = _setup(
        targets=["eng"],
        toc_titles=["Chapitre Un"],
        summaries=_summaries([("book", SummaryLevel.BOOK, "Résumé.")]),
        implicit=_implicit(themes=["autoritarisme"], subjects=["révolution syrienne"]),
    )
    strong.script(
        [
            _batch(
                {
                    "title": "The Syrian Republic",
                    "toc:e0": "Chapter One",
                    "summary:book": "Summary.",
                    "theme:autoritarisme": "authoritarianism",
                    "subject:révolution syrienne": "Syrian revolution",
                }
            )
        ]
    )

    TranslateStep().run(ctx)

    translations = {t.target_id: t for t in _result(ports, "eng").translations}
    title = translations["title"]
    assert title.target_type is TranslationTargetType.TITLE
    assert title.source_lang == "fra"
    assert title.target_lang == "eng"
    assert title.profile_id == "default"
    assert title.generated_by is not None
    assert title.generated_by.provider == strong.provider
    assert title.generated_by.model == strong.model
    assert title.generated_by.prompt_version == "v1"
    assert title.id

    toc_translation = translations["e0"]
    assert toc_translation.target_type is TranslationTargetType.TOC_ENTRY

    summary_translation = translations["book"]
    assert summary_translation.target_type is TranslationTargetType.SUMMARY

    theme_translation = translations["autoritarisme"]
    assert theme_translation.target_type is TranslationTargetType.THEME

    subject_translation = translations["révolution syrienne"]
    assert subject_translation.target_type is TranslationTargetType.SUBJECT


def test_result_artifact_is_a_translation_result_per_language() -> None:
    """Vérifie P11-08 : l'artefact `11_translations/{lang}.json` est un
    `TranslationResult` portant `slug`, `version`, `lang` et la liste des
    traductions."""
    ctx, ports, strong = _setup(targets=["eng"])
    strong.script([_batch({"title": "t", "summary:book": "s", "theme:autoritarisme": "th"})])

    TranslateStep().run(ctx)

    result = _result(ports, "eng")
    assert result.slug == SLUG
    assert result.version == 1
    assert result.lang == "eng"
    assert len(result.translations) == 3


# --- Sortie du modèle invalide --------------------------------------------------------------------


def test_non_translation_batch_output_raises() -> None:
    """Vérifie l'étape : si la réponse structurée n'est pas une `TranslationBatch`,
    une `InvalidModelOutputError` est levée plutôt que d'être acceptée silencieusement."""
    ctx, _ports, strong = _setup(targets=["eng"])
    strong.script(
        [
            Summary(
                id="not-a-batch",
                target_id="book",
                level=SummaryLevel.BOOK,
                language="fra",
                text="x",
                generated_by=GeneratedBy(provider="fake", model="fake-model", prompt_version="v1"),
            )
        ]
    )

    with pytest.raises(InvalidModelOutputError):
        TranslateStep().run(ctx)


def test_missing_item_id_in_the_response_raises() -> None:
    """Vérifie l'étape : si l'identifiant d'un item envoyé est absent de la réponse du
    modèle, une `InvalidModelOutputError` est levée plutôt que d'écrire une traduction
    incomplète."""
    ctx, _ports, strong = _setup(targets=["eng"])
    # "summary:book" and "theme:autoritarisme" are missing from the reply.
    strong.script([_batch({"title": "t"})])

    with pytest.raises(InvalidModelOutputError):
        TranslateStep().run(ctx)


# --- P11-07 : traduction du résumé d'un seul nœud ------------------------------------------------


def test_translate_target_translates_only_the_matching_summary() -> None:
    """Vérifie P11-07 : `translate_target` traduit uniquement le résumé dont
    `target_id` correspond, vers une langue et avec un profil choisis, sans relancer
    toute l'étape P11."""
    ctx, _ports, strong = _setup(
        targets=["eng"],
        summaries=_summaries(
            [
                ("u01", SummaryLevel.UNIT, "Résumé du chapitre un."),
                ("book", SummaryLevel.BOOK, "Résumé général du livre."),
            ]
        ),
    )
    strong.script([_batch({"summary:u01": "Summary of chapter one."})])

    translation = translate_target(ctx, "u01", "eng", profile_id="default")

    assert translation.target_id == "u01"
    assert translation.target_lang == "eng"
    assert translation.target_type is TranslationTargetType.SUMMARY
    assert translation.text == "Summary of chapter one."
    [call] = strong.calls
    assert _sent_item_ids(call) == {"summary:u01"}


def test_translate_target_unknown_target_id_raises_summary_not_found() -> None:
    """Vérifie P11-07 : demander la traduction d'un `target_id` sans résumé
    correspondant lève une `SummaryNotFoundError` (code `SUMMARY_NOT_FOUND`)."""
    ctx, _ports, _strong = _setup(
        targets=["eng"], summaries=_summaries([("book", SummaryLevel.BOOK, "Résumé.")])
    )

    with pytest.raises(SummaryNotFoundError) as exc_info:
        translate_target(ctx, "does-not-exist", "eng", profile_id="default")
    assert exc_info.value.code == "SUMMARY_NOT_FOUND"


def test_translate_target_replaces_existing_entry_and_keeps_others() -> None:
    """Vérifie P11-07 : `translate_target` remplace toute entrée existante ayant le
    même `target_id` dans l'artefact de la langue, et conserve les autres entrées
    inchangées."""
    ctx, ports, strong = _setup(
        targets=["eng"],
        summaries=_summaries(
            [
                ("u01", SummaryLevel.UNIT, "Résumé du chapitre un."),
                ("book", SummaryLevel.BOOK, "Résumé général du livre."),
            ]
        ),
    )
    existing = TranslationResult(
        slug=SLUG,
        version=1,
        lang="eng",
        translations=[
            Translation(
                id="old-u01",
                target_type=TranslationTargetType.SUMMARY,
                target_id="u01",
                source_lang="fra",
                target_lang="eng",
                text="OLD TRANSLATION",
                profile_id="default",
                generated_by=GeneratedBy(provider="fake", model="fake-model", prompt_version="v0"),
            ),
            Translation(
                id="unrelated-book",
                target_type=TranslationTargetType.SUMMARY,
                target_id="book",
                source_lang="fra",
                target_lang="eng",
                text="UNRELATED",
                profile_id="default",
                generated_by=GeneratedBy(provider="fake", model="fake-model", prompt_version="v0"),
            ),
        ],
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P11", "eng.json"), existing)
    strong.script([_batch({"summary:u01": "NEW TRANSLATION"})])

    translate_target(ctx, "u01", "eng", profile_id="default")

    translations = {t.target_id: t for t in _result(ports, "eng").translations}
    assert len(translations) == 2
    assert translations["u01"].text == "NEW TRANSLATION"
    assert translations["book"].text == "UNRELATED"
