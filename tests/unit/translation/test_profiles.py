"""Tests des profils de traduction : chargement d'un profil repository (P11-04),
erreurs de configuration, et export/import CSV du glossaire (P11-04)."""

from __future__ import annotations

from pathlib import Path

import pytest

from delonghi.core.errors import ConfigError
from delonghi.core.models import GlossaryEntry
from delonghi.core.translation.profiles import glossary_from_csv, glossary_to_csv, load_profile

# --- P11-04 : chargement du profil par défaut du dépôt ------------------------------------------


def test_default_profile_has_the_expected_fields() -> None:
    """Vérifie P11-04 : un profil de traduction comporte `id`, `name`, `owner`, `shared`,
    `instructions`, `glossary[]` et `model` ; le profil `default` du dépôt les porte tous."""
    profile = load_profile("default")

    assert profile.id == "default"
    assert profile.name
    assert profile.owner
    assert profile.shared is True
    assert profile.instructions.strip() != ""
    assert profile.model == "strong"
    assert len(profile.glossary) == 2


def test_default_profile_glossary_covers_fra_to_ara_and_fra_to_eng() -> None:
    """Vérifie P11-04 : le glossaire du profil `default` comporte une entrée fra→ara et
    une entrée fra→eng pour « société civile »."""
    profile = load_profile("default")

    by_target_lang = {entry.target_lang: entry for entry in profile.glossary}
    assert by_target_lang["ara"].source_term == "société civile"
    assert by_target_lang["ara"].source_lang == "fra"
    assert by_target_lang["ara"].target_term == "المجتمع المدني"
    assert by_target_lang["eng"].source_term == "société civile"
    assert by_target_lang["eng"].target_term == "civil society"


# --- P11-04 : erreurs de configuration ------------------------------------------------------------


def test_missing_profile_file_raises_config_error(tmp_path: Path) -> None:
    """Vérifie P11-04 : charger un identifiant de profil sans fichier YAML correspondant
    lève une `ConfigError` plutôt que de renvoyer un profil vide ou de lever une erreur
    de bas niveau non typée."""
    with pytest.raises(ConfigError):
        load_profile("does-not-exist", root=tmp_path)


def test_invalid_yaml_profile_raises_config_error(tmp_path: Path) -> None:
    """Vérifie P11-04 : un fichier de profil au contenu invalide (non conforme au
    schéma `TranslationProfile`) lève une `ConfigError`."""
    (tmp_path / "broken.yaml").write_text("id: broken\nname: Cassé\n", encoding="utf-8")

    with pytest.raises(ConfigError):
        load_profile("broken", root=tmp_path)


def test_profile_id_mismatch_raises_config_error(tmp_path: Path) -> None:
    """Vérifie P11-04 : si le champ `id` du fichier chargé ne correspond pas à
    l'identifiant demandé, une `ConfigError` est levée plutôt que d'accepter un profil
    chargé sous le mauvais nom."""
    (tmp_path / "custom.yaml").write_text(
        "id: other-id\nname: Custom\nowner: alice\nshared: false\nmodel: strong\n"
        "instructions: 'x'\nglossary: []\n",
        encoding="utf-8",
    )

    with pytest.raises(ConfigError):
        load_profile("custom", root=tmp_path)


def test_matching_profile_id_loads_successfully(tmp_path: Path) -> None:
    """Vérifie P11-04 : un profil dont le champ `id` correspond à l'identifiant demandé
    se charge normalement depuis un répertoire personnalisé."""
    (tmp_path / "custom.yaml").write_text(
        "id: custom\nname: Custom\nowner: alice\nshared: false\nmodel: strong\n"
        "instructions: 'Consignes.'\nglossary: []\n",
        encoding="utf-8",
    )

    profile = load_profile("custom", root=tmp_path)

    assert profile.id == "custom"
    assert profile.owner == "alice"
    assert profile.shared is False
    assert profile.instructions == "Consignes."
    assert profile.glossary == []


# --- P11-04 : export / import CSV du glossaire ---------------------------------------------------


def test_glossary_to_csv_has_the_expected_header_and_rows() -> None:
    """Vérifie P11-04 : l'export CSV du glossaire porte l'en-tête
    `source_term,source_lang,target_term,target_lang,note` et une ligne par entrée, la
    note étant une chaîne vide quand elle est absente."""
    entries = [
        GlossaryEntry(
            source_term="société civile",
            source_lang="fra",
            target_term="civil society",
            target_lang="eng",
            note=None,
        ),
        GlossaryEntry(
            source_term="État",
            source_lang="fra",
            target_term="State",
            target_lang="eng",
            note="majuscule intentionnelle",
        ),
    ]

    csv_text = glossary_to_csv(entries)
    lines = csv_text.splitlines()

    assert lines[0] == "source_term,source_lang,target_term,target_lang,note"
    assert "société civile,fra,civil society,eng," in lines[1]
    assert "État,fra,State,eng,majuscule intentionnelle" in lines[2]


def test_glossary_csv_round_trip_preserves_entries() -> None:
    """Vérifie P11-04 : exporter puis réimporter un glossaire via CSV redonne des
    entrées identiques (round-trip exact), y compris quand `note` est absente."""
    entries = [
        GlossaryEntry(
            source_term="société civile",
            source_lang="fra",
            target_term="المجتمع المدني",
            target_lang="ara",
            note=None,
        ),
        GlossaryEntry(
            source_term="État",
            source_lang="fra",
            target_term="State",
            target_lang="eng",
            note="majuscule intentionnelle",
        ),
    ]

    round_tripped = glossary_from_csv(glossary_to_csv(entries))

    assert round_tripped == entries


def test_glossary_from_csv_empty_note_becomes_none() -> None:
    """Vérifie P11-04 : une note vide dans le CSV importé redonne `note=None`, et non
    une chaîne vide."""
    csv_text = "source_term,source_lang,target_term,target_lang,note\nx,fra,y,eng,\n"

    [entry] = glossary_from_csv(csv_text)

    assert entry.note is None
