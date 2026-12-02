"""Tests des contrôles post-traduction : respect du glossaire et règle de la forme
d'origine à la première occurrence, consignés dans `issues[]` (P11-05, P11-06)."""

from __future__ import annotations

from delonghi.core.models import GlossaryEntry, ImplicitEntity, Provenance
from delonghi.core.models.provenance import GeneratedBy
from delonghi.core.translation.checks import (
    check_glossary,
    check_original_form,
    check_translation,
)

GENERATED_BY = GeneratedBy(provider="fake", model="fake-model", prompt_version="v1")


def _entity(name: str, original_form: str | None) -> ImplicitEntity:
    return ImplicitEntity(
        name=name,
        original_form=original_form,
        source=Provenance.GENERATED,
        generated_by=GENERATED_BY,
    )


def _glossary_entry(target_lang: str, target_term: str) -> GlossaryEntry:
    return GlossaryEntry(
        source_term="société civile",
        source_lang="fra",
        target_term=target_term,
        target_lang=target_lang,
        note=None,
    )


# --- P11-06 : respect du glossaire -----------------------------------------------------------------


def test_glossary_term_correctly_translated_raises_no_issue() -> None:
    """Vérifie P11-06 : quand le terme cible du glossaire apparaît dans le texte
    traduit, aucune `TranslationIssue` n'est consignée."""
    glossary = [_glossary_entry("eng", "civil society")]
    issues = check_glossary(
        "Le rôle de la société civile est central.",
        "The role of civil society is central.",
        glossary,
        "fra",
        "eng",
    )
    assert issues == []


def test_glossary_term_missing_from_translation_is_reported() -> None:
    """Vérifie P11-06 : quand le terme source du glossaire apparaît dans le texte
    source mais que le terme cible est absent du texte traduit, une `TranslationIssue`
    de code `GLOSSARY_MISS` est consignée."""
    glossary = [_glossary_entry("eng", "civil society")]
    issues = check_glossary(
        "Le rôle de la société civile est central.",
        "The role of the public is central.",
        glossary,
        "fra",
        "eng",
    )
    assert len(issues) == 1
    assert issues[0].code == "GLOSSARY_MISS"


def test_glossary_entry_not_triggered_if_source_term_absent() -> None:
    """Vérifie P11-06 : une entrée de glossaire dont le terme source n'apparaît pas
    dans le texte source ne génère aucune `TranslationIssue`, même si le terme cible
    est également absent de la traduction."""
    glossary = [_glossary_entry("eng", "civil society")]
    issues = check_glossary(
        "Un texte qui ne parle pas du tout du même sujet.",
        "A text about something else entirely.",
        glossary,
        "fra",
        "eng",
    )
    assert issues == []


def test_glossary_entry_ignored_for_a_different_language_pair() -> None:
    """Vérifie P11-06 : une entrée de glossaire dont la paire de langues ne correspond
    pas à `(source_lang, target_lang)` demandée est ignorée."""
    glossary = [_glossary_entry("ara", "المجتمع المدني")]
    issues = check_glossary(
        "Le rôle de la société civile est central.",
        "The role of the public is central.",
        glossary,
        "fra",
        "eng",
    )
    assert issues == []


# --- P11-05 : forme d'origine à la première occurrence seulement --------------------------------


def test_original_form_present_exactly_once_raises_no_issue() -> None:
    """Vérifie P11-05 : quand la forme d'origine apparaît exactement une fois entre
    parenthèses dans le texte traduit, aucune `TranslationIssue` n'est consignée."""
    entities = [_entity("ألكسيس دو توكفيل", "Alexis de Tocqueville")]
    issues = check_original_form(
        "ألكسيس دو توكفيل كان عالم اجتماع.",
        "ألكسيس دو توكفيل (Alexis de Tocqueville) était un sociologue. Il écrivait beaucoup.",
        entities,
    )
    assert issues == []


def test_original_form_missing_is_reported() -> None:
    """Vérifie P11-05, P11-06 : quand la forme d'origine n'apparaît aucune fois dans le
    texte traduit, une `TranslationIssue` de code `ORIGINAL_FORM_MISSING` est consignée."""
    entities = [_entity("ألكسيس دو توكفيل", "Alexis de Tocqueville")]
    issues = check_original_form(
        "ألكسيس دو توكفيل كان عالم اجتماع.",
        "ألكسيس دو توكفيل était un sociologue.",
        entities,
    )
    assert len(issues) == 1
    assert issues[0].code == "ORIGINAL_FORM_MISSING"


def test_original_form_repeated_is_reported() -> None:
    """Vérifie P11-05, P11-06 : quand la forme d'origine est répétée (deux occurrences
    ou plus) dans le texte traduit, une `TranslationIssue` de code
    `ORIGINAL_FORM_REPEATED` est consignée."""
    entities = [_entity("ألكسيس دو توكفيل", "Alexis de Tocqueville")]
    issues = check_original_form(
        "ألكسيس دو توكفيل كان عالم اجتماع. وقد كتب ألكسيس دو توكفيل كثيرا.",
        "ألكسيس دو توكفيل (Alexis de Tocqueville) était un sociologue. "
        "Plus loin, ألكسيس دو توكفيل (Alexis de Tocqueville) écrivait encore.",
        entities,
    )
    assert len(issues) == 1
    assert issues[0].code == "ORIGINAL_FORM_REPEATED"


def test_entity_without_original_form_is_ignored() -> None:
    """Vérifie P11-05 : une entité sans `original_form` (ou identique à `name`) n'est
    jamais signalée, quel que soit le nombre d'occurrences du marqueur."""
    entities = [_entity("Damas", None), _entity("Alep", "Alep")]
    issues = check_original_form(
        "Damas et Alep sont deux villes syriennes.",
        "Damascus and Aleppo are two Syrian cities.",
        entities,
    )
    assert issues == []


def test_entity_whose_name_is_absent_from_source_text_is_ignored() -> None:
    """Vérifie P11-05 : une entité dont le `name` n'apparaît pas dans le texte source
    n'est pas contrôlée, même si le marqueur de forme d'origine apparaît ou non dans le
    texte traduit."""
    entities = [_entity("Personne absente", "Absent Person")]
    issues = check_original_form(
        "Ce texte ne mentionne personne de particulier.",
        "This text mentions no one in particular. (Absent Person) (Absent Person)",
        entities,
    )
    assert issues == []


# --- P11-06 : combinaison glossaire + forme d'origine, sans bloquer -----------------------------


def test_check_translation_combines_glossary_then_original_form_issues() -> None:
    """Vérifie P11-06 : `check_translation` combine les écarts de glossaire puis les
    écarts de forme d'origine, sans lever d'exception (ne bloque jamais l'étape)."""
    glossary = [_glossary_entry("eng", "civil society")]
    entities = [_entity("Tocqueville", "Alexis de Tocqueville")]
    issues = check_translation(
        "La société civile selon Tocqueville est centrale.",
        "The public according to Tocqueville is central.",
        glossary,
        entities,
        "fra",
        "eng",
    )
    assert [issue.code for issue in issues] == ["GLOSSARY_MISS", "ORIGINAL_FORM_MISSING"]
