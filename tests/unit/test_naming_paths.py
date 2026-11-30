"""Tests du slug (§6.1) et de l'arborescence des artefacts (§6.2)."""

from __future__ import annotations

import re

import pytest
from hypothesis import given
from hypothesis import strategies as st
from pydantic import ValidationError

from delonghi.core import paths
from delonghi.core.models import Book
from delonghi.core.naming import (
    find_duplicate,
    make_base,
    make_slug,
    usable_xmp_title,
)
from tests.fakes import FakeStateStore, FakeStorage

SHA_A = "a71c0e94" + "0" * 56
SHA_B = "3f9a2c1b" + "1" * 56
SHA_C = "00ff12ab" + "2" * 56


# --- NAM-01 à NAM-04 : slug -----------------------------------------------------------------


def test_normative_example_latin() -> None:
    """Vérifie NAM-01, NAM-03 : exemple normatif « De la démocratie en Amérique (Tome 1).pdf »."""
    slug = make_slug(filename="De la démocratie en Amérique (Tome 1).pdf", sha256=SHA_A)
    assert slug == "de-la-democratie-en-amerique-tome-1-a71c0e94"


def test_normative_example_arabic() -> None:
    """Vérifie NAM-01, NAM-03 : exemple normatif arabe, translittéré par `anyascii`."""
    slug = make_slug(filename="الحرية والدولة.pdf", sha256=SHA_B)
    # Sortie figée d'anyascii 0.3.3 : une mise à jour de la bibliothèque peut la changer.
    assert slug == "lhryh-wldwlh-3f9a2c1b"


def test_normative_example_empty_base() -> None:
    """Vérifie NAM-01, NAM-04 : un nom sans caractère exploitable donne `document`."""
    assert make_slug(filename="???.pdf", sha256=SHA_C) == "document-00ff12ab"


def test_hash_suffix_is_lowercase_first_eight_hex() -> None:
    """Vérifie NAM-01 : le suffixe est fait des 8 premiers caractères hexadécimaux du SHA-256, en minuscules."""
    assert make_slug(filename="x.pdf", sha256="ABCDEF12" + "0" * 56).endswith("-abcdef12")


@pytest.mark.parametrize("sha", ["abc", "z" * 64, "a" * 63])
def test_invalid_sha256_is_rejected(sha: str) -> None:
    """Vérifie NAM-01 : un SHA-256 invalide est refusé."""
    with pytest.raises(ValueError):
        make_slug(filename="x.pdf", sha256=sha)


def test_truncation_on_hyphen_boundary() -> None:
    """Vérifie NAM-03 : un titre de 200 caractères est tronqué à 60 caractères sur une frontière de tiret."""
    title = " ".join(["histoire"] * 22)[:200]
    base = make_base(title)

    assert len(base) <= 60
    assert not base.endswith("-")
    assert base == "-".join(["histoire"] * 6)  # 6 × 8 + 5 = 53 caractères


def test_truncation_of_a_single_long_word() -> None:
    """Vérifie NAM-03 : un mot unique plus long que 60 caractères est coupé à 60."""
    assert make_base("a" * 200) == "a" * 60


def test_exact_boundary_is_kept() -> None:
    """Vérifie NAM-03 : une coupe qui tombe juste avant un tiret garde le mot entier."""
    title = "b" * 60 + " suite"
    assert make_base(title) == "b" * 60


def test_base_normalisation_steps() -> None:
    """Vérifie NAM-03 : minuscules, suites hors [a-z0-9] remplacées par un tiret, tirets extrêmes retirés."""
    assert make_base("  --L'Être & le Néant__ (1943)!! ") == "l-etre-le-neant-1943"


def test_only_pdf_extension_is_removed_from_filename() -> None:
    """Vérifie NAM-02 : seule l'extension `.pdf` est retirée du nom de fichier, pas un numéro de version."""
    assert make_slug(filename="Rapport v1.2.PDF", sha256=SHA_A) == "rapport-v1-2-a71c0e94"
    assert make_slug(filename="dossier/Rapport v1.2", sha256=SHA_A) == "rapport-v1-2-a71c0e94"


def test_slug_cannot_be_reassigned() -> None:
    """Vérifie NAM-05 : le slug d'un document ne peut pas être modifié après sa création."""
    book = Book(
        slug="titre-errone-a71c0e94", sha256=SHA_A, original_filename="x.pdf", owner_id="u1"
    )

    with pytest.raises(ValidationError, match="frozen"):
        book.slug = "titre-corrige-a71c0e94"
    assert book.slug == "titre-errone-a71c0e94"


def test_original_filename_is_required_and_kept_verbatim() -> None:
    """Vérifie NAM-06 : le nom de fichier original est obligatoire et conservé tel quel."""
    name = "De la démocratie en Amérique (Tome 1).pdf"
    book = Book(
        slug="de-la-democratie-en-amerique-tome-1-a71c0e94",
        sha256=SHA_A,
        original_filename=name,
        owner_id="u1",
    )

    assert Book.model_validate_json(book.model_dump_json()).original_filename == name
    with pytest.raises(ValidationError, match="original_filename"):
        Book.model_validate({"slug": book.slug, "sha256": SHA_A, "owner_id": "u1"})


def test_xmp_title_is_preferred_when_usable() -> None:
    """Vérifie NAM-02 : le titre XMP est préféré au nom de fichier s'il est exploitable."""
    slug = make_slug(filename="scan_0042.pdf", sha256=SHA_A, xmp_title="Le Petit Prince")
    assert slug == "le-petit-prince-a71c0e94"


@pytest.mark.parametrize(
    "title",
    [None, "", "   ", "???", "Untitled", "Sans titre", "Microsoft Word - these.docx", "scan.pdf"],
)
def test_unusable_xmp_title_falls_back_to_filename(title: str | None) -> None:
    """Vérifie NAM-02 : un titre XMP vide, générique ou en forme de nom de fichier est ignoré."""
    assert usable_xmp_title(title) is None
    slug = make_slug(filename="Le Petit Prince.pdf", sha256=SHA_A, xmp_title=title)
    assert slug == "le-petit-prince-a71c0e94"


def test_usable_xmp_title_is_stripped() -> None:
    """Vérifie NAM-02 : un titre XMP exploitable est conservé, sans espaces superflus."""
    assert usable_xmp_title("  Vol de nuit ") == "Vol de nuit"


@given(st.text(max_size=300), st.text(alphabet="0123456789abcdef", min_size=64, max_size=64))
def test_slug_property(title: str, sha: str) -> None:
    """Vérifie NAM-01, NAM-03 : tout slug ne contient que [a-z0-9-] et se termine par 8 caractères hexadécimaux."""
    slug = make_slug(filename=f"{title}.pdf", sha256=sha, xmp_title=title)

    assert re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*-[0-9a-f]{8}", slug)
    assert len(slug) <= 60 + 9


# --- NAM-07 : doublons ------------------------------------------------------------------------


def test_duplicate_is_detected_for_same_user_only() -> None:
    """Vérifie NAM-07 : un SHA-256 déjà connu pour le même utilisateur est signalé comme doublon."""
    store = FakeStateStore()
    book = Book(
        slug="le-petit-prince-a71c0e94",
        sha256=SHA_A,
        original_filename="Le Petit Prince.pdf",
        owner_id="u1",
    )
    store.save_book(book)

    assert find_duplicate(store, owner_id="u1", sha256=SHA_A) == book
    assert find_duplicate(store, owner_id="u1", sha256=SHA_A.upper()) == book
    assert find_duplicate(store, owner_id="u2", sha256=SHA_A) is None
    assert find_duplicate(store, owner_id="u1", sha256=SHA_B) is None


# --- NAM-10 à NAM-12 : arborescence -----------------------------------------------------------

SLUG = "le-petit-prince-a71c0e94"

EXPECTED_STEP_DIRS = {
    "P0": "00_ingest",
    "P1": "01_preanalysis",
    "P2": "02_cover",
    "P3": "03_metadata",
    "P4": "04_toc",
    "P5": "05_extract",
    "P6": "06_toc",
    "P7": "07_structure",
    "P8": "08_summary_plan",
    "P9": "09_summaries",
    "P10": "10_thematic",
    "P11": "11_translations",
    "P12": "12_chunks",
    "P13": "13_export",
}


def test_step_dir_example() -> None:
    """Vérifie NAM-10, NAM-11 : `step_dir('slug', 2, 'P5')` vaut `runs/slug/v2/05_extract/`."""
    assert paths.step_dir("slug-0000abcd", 2, "P5") == "runs/slug-0000abcd/v2/05_extract/"


@pytest.mark.parametrize(("step", "folder"), sorted(EXPECTED_STEP_DIRS.items()))
def test_every_step_dir_matches_tree(step: str, folder: str) -> None:
    """Vérifie NAM-10, NAM-11 : chaque étape a le dossier de l'arborescence, préfixé par son numéro."""
    assert paths.step_dir(SLUG, 1, step) == f"runs/{SLUG}/v1/{folder}/"
    assert folder.startswith(f"{int(step[1:]):02d}_")


def test_document_level_files() -> None:
    """Vérifie NAM-10 : fichiers au niveau du document et de la version."""
    assert paths.document_dir(SLUG) == f"runs/{SLUG}/"
    assert paths.source_pdf(SLUG) == f"runs/{SLUG}/source.pdf"
    assert paths.book_json(SLUG) == f"runs/{SLUG}/book.json"
    assert paths.version_dir(SLUG, 3) == f"runs/{SLUG}/v3/"
    assert paths.config_yaml(SLUG, 3) == f"runs/{SLUG}/v3/config.yaml"
    assert paths.usage_jsonl(SLUG, 3) == f"runs/{SLUG}/v3/usage.jsonl"


def test_step_file_and_page_names() -> None:
    """Vérifie NAM-10 : fichiers d'étape et noms de page `p{NNNN}` sur 4 chiffres à partir de 1."""
    assert paths.step_file(SLUG, 1, "P5", "pages.jsonl") == f"runs/{SLUG}/v1/05_extract/pages.jsonl"
    assert paths.page_name(7, "png") == "p0007.png"
    assert paths.page_name(12, "png", k=2) == "p0012_2.png"
    assert (
        paths.step_file(SLUG, 1, "P1", f"thumbs/{paths.page_name(1, 'webp')}")
        == f"runs/{SLUG}/v1/01_preanalysis/thumbs/p0001.webp"
    )


@pytest.mark.parametrize(
    "call",
    [
        lambda: paths.step_dir("Bad Slug", 1, "P0"),
        lambda: paths.step_dir(SLUG, 0, "P0"),
        lambda: paths.step_dir(SLUG, 1, "P14"),
        lambda: paths.step_file(SLUG, 1, "P0", "../escape.json"),
        lambda: paths.step_file(SLUG, 1, "P0", "/abs.json"),
        lambda: paths.page_name(0, "png"),
        lambda: paths.page_name(1, ".PNG"),
    ],
)
def test_invalid_path_inputs_are_rejected(call: object) -> None:
    """Vérifie NAM-10 : slug, version, étape, nom de fichier et index de page invalides sont refusés."""
    assert callable(call)
    with pytest.raises(ValueError):
        call()


def test_next_version_starts_at_one() -> None:
    """Vérifie NAM-12 : un document sans version commence en v1."""
    assert paths.next_version(FakeStorage(), SLUG) == 1


def test_next_version_preserves_existing_versions() -> None:
    """Vérifie NAM-12 : la version suivante est v{n+1} et les versions antérieures restent intactes."""
    storage = FakeStorage()
    storage.write(paths.step_file(SLUG, 1, "P0", "diagnosis.json"), b"v1")
    storage.write(paths.step_file(SLUG, 2, "P0", "diagnosis.json"), b"v2")
    storage.write(paths.step_file(SLUG, 10, "P0", "diagnosis.json"), b"v10")
    storage.write(paths.source_pdf(SLUG), b"%PDF")
    storage.write(paths.step_file("autre-doc-00000000", 30, "P0", "diagnosis.json"), b"x")
    before = dict(storage.files)

    assert paths.next_version(storage, SLUG) == 11
    assert storage.files == before
