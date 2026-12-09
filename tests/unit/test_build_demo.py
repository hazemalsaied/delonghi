"""Tests de `scripts/build_demo.py` : export statique des documents de démonstration.

Le script pré-génère, pour Firebase Hosting, le catalogue et les artefacts dont le
lecteur a besoin, afin qu'aucun écran accessible au `viewer` n'appelle l'API (UI-03,
NFR-03). Il ne doit exporter que ce qui est visible d'un `viewer` (NFR-30), et le texte
intégral comme les chunks d'un document `copyrighted` ne doivent apparaître nulle part
dans la sortie (NFR-31).

Contrat fixé par ces tests, à fournir par l'implémentation :

- `build_demo(state_store, storage, destination: Path) -> list[str]` (slugs triés) ;
- `main() -> None` pour la ligne de commande ;
- `is_public_demo` : **la fonction de l'API**, pas une copie (voir le test d'identité) ;
- sortie : `catalog.json` (liste des documents visibles, triée par slug, même forme que
  `GET /public/books`), `books/{slug}.json` (même forme que `GET /public/books/{slug}`)
  et `files/{chemin logique}` pour chaque artefact copié verbatim.

Les artefacts attendus sont exactement ceux que le lecteur charge d'après
`web/src/api/artifactFiles.ts` : `05_extract/pages.jsonl`, `12_chunks/chunks.jsonl`,
`01_preanalysis/pages.json`, `source.pdf`, la couverture et sa vignette
(`Book.cover.uri`, `Book.cover.thumb_uri`) et les vignettes de pages citées par les
pages de préanalyse (`AnalyzedPage.thumbnail`, utilisées par l'écran de couverture).
Rien de plus : ni `usage.jsonl`, ni `config.yaml`, ni les artefacts des autres étapes.

Hors réseau par construction : seuls les faux de `tests/fakes/` sont utilisés (QA-06).
"""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest

from delonghi.api.routes import public as routes_public
from delonghi.core import paths
from delonghi.core.models import Book
from delonghi.core.models.book import Cover
from delonghi.core.models.enums import RightsLevel
from delonghi.core.models.preanalysis import (
    AnalyzedPage,
    PageClass,
    PageClassification,
    PreanalysisResult,
)
from delonghi.core.models.provenance import Provenance
from scripts import build_demo
from tests.fakes.infrastructure import FakeClock, FakeStateStore, FakeStorage

DEMO_SLUG = "voyage-au-centre-de-la-terre-aa11bb22"
OTHER_DEMO_SLUG = "almanach-des-marees-00112233"
HIDDEN_SLUG = "manuel-sous-droits-dd44ee55"

HIDDEN_FULL_TEXT = "Ce paragraphe sous droits ne doit jamais quitter le stockage."
HIDDEN_CHUNK_TEXT = "Chunk confidentiel du manuel sous droits."

NETWORK_MODULES = frozenset(
    {
        "aiohttp",
        "firebase_admin",
        "google",
        "httpx",
        "langfuse",
        "openai",
        "requests",
        "socket",
        "urllib",
        "urllib3",
    }
)


def make_book(
    slug: str,
    *,
    is_demo: bool,
    rights_level: RightsLevel,
    version: int = 1,
) -> Book:
    """Un document complet (couverture et chunks) dans l'état attendu par le lecteur."""
    return Book(
        slug=slug,
        sha256="b" * 64,
        original_filename=f"{slug}.pdf",
        owner_id="owner-1",
        is_demo=is_demo,
        rights_level=rights_level,
        current_version=version,
        page_count=2,
        cover=Cover(
            uri=paths.step_file(slug, version, "P2", "cover.webp"),
            thumb_uri=paths.step_file(slug, version, "P2", "cover_thumb.webp"),
            source_page=1,
            source=Provenance.EXTRACTED,
        ),
        chunks_uri=paths.step_file(slug, version, "P12", "chunks.jsonl"),
        chunk_count=1,
    )


def reader_files(slug: str, version: int = 1) -> dict[str, str]:
    """Les chemins logiques des artefacts que le lecteur charge, par rôle."""
    return {
        "pages": paths.step_file(slug, version, "P5", "pages.jsonl"),
        "chunks": paths.step_file(slug, version, "P12", "chunks.jsonl"),
        "preanalysis": paths.step_file(slug, version, "P1", "pages.json"),
        "source_pdf": paths.source_pdf(slug),
        "cover": paths.step_file(slug, version, "P2", "cover.webp"),
        "cover_thumb": paths.step_file(slug, version, "P2", "cover_thumb.webp"),
        "thumbnail": paths.step_file(slug, version, "P1", f"thumbs/{paths.page_name(1, 'webp')}"),
    }


def write_artifacts(
    storage: FakeStorage,
    slug: str,
    *,
    version: int = 1,
    page_text: str = "Texte de la page un.",
    chunk_text: str = "Chunk de la page un.",
) -> dict[str, str]:
    """Écrit les artefacts du lecteur, plus des artefacts hors périmètre du lecteur."""
    files = reader_files(slug, version)
    page = {
        "index": 1,
        "text": page_text,
        "engine": "docling",
        "confidence": 0.98,
        "printed_page_raw": None,
    }
    storage.write(files["pages"], (json.dumps(page, ensure_ascii=False) + "\n").encode())
    chunk = {"id": f"{slug}-c1", "slug": slug, "version": version, "text": chunk_text}
    storage.write(files["chunks"], (json.dumps(chunk, ensure_ascii=False) + "\n").encode())
    preanalysis = PreanalysisResult(
        slug=slug,
        version=version,
        page_count=2,
        head_pages=1,
        tail_pages=0,
        pages=[
            AnalyzedPage(
                index=1,
                position="head",
                source="text_layer",
                text=page_text,
                word_count=4,
                full_page_image=False,
                numbered_line_ratio=0.0,
                classified_by="light",
                classes=[
                    PageClassification(label=PageClass.TITLE, confidence=0.9, justification="titre")
                ],
                thumbnail=files["thumbnail"],
            )
        ],
    )
    storage.write(files["preanalysis"], preanalysis.model_dump_json().encode())
    storage.write(files["source_pdf"], b"%PDF-1.7 " + slug.encode())
    storage.write(files["cover"], b"WEBP-cover-" + slug.encode())
    storage.write(files["cover_thumb"], b"WEBP-thumb-" + slug.encode())
    storage.write(files["thumbnail"], b"WEBP-page-" + slug.encode())
    # Artefacts que le lecteur ne charge pas : ils ne doivent pas être exportés.
    storage.write(paths.usage_jsonl(slug, version), b'{"step":"P5"}\n')
    storage.write(paths.config_yaml(slug, version), b"locale: fr\n")
    storage.write(paths.step_file(slug, version, "P9", "summaries.json"), b"{}")
    return files


def produced_files(destination: Path) -> dict[str, bytes]:
    """Tous les fichiers produits, par chemin relatif POSIX."""
    return {
        path.relative_to(destination).as_posix(): path.read_bytes()
        for path in sorted(destination.rglob("*"))
        if path.is_file()
    }


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage(FakeClock())


@pytest.fixture
def state_store() -> FakeStateStore:
    return FakeStateStore()


def test_public_domain_demo_is_exported_with_its_artifacts(
    state_store: FakeStateStore, storage: FakeStorage, tmp_path: Path
) -> None:
    """Vérifie UI-03, NFR-03, NFR-30 : un document de démonstration du domaine public est
    exporté en JSON statiques, avec exactement les artefacts que le lecteur charge."""
    book = make_book(DEMO_SLUG, is_demo=True, rights_level=RightsLevel.PUBLIC_DOMAIN)
    state_store.save_book(book)
    files = write_artifacts(storage, DEMO_SLUG)

    exported = build_demo.build_demo(state_store, storage, tmp_path / "demo")

    assert exported == [DEMO_SLUG]
    destination = tmp_path / "demo"
    expected_json = json.loads(book.model_dump_json())
    assert json.loads((destination / "catalog.json").read_text(encoding="utf-8")) == [expected_json]
    assert (
        json.loads((destination / "books" / f"{DEMO_SLUG}.json").read_text(encoding="utf-8"))
        == expected_json
    )
    produced = produced_files(destination)
    assert set(produced) == {
        "catalog.json",
        f"books/{DEMO_SLUG}.json",
        *(f"files/{path}" for path in files.values()),
    }
    for path in files.values():
        assert produced[f"files/{path}"] == storage.read(path)


def test_copyrighted_demo_is_never_exported(
    state_store: FakeStateStore, storage: FakeStorage, tmp_path: Path
) -> None:
    """Vérifie NFR-30, NFR-31 : un document `copyrighted` n'est pas exporté, même marqué
    `is_demo: true` par un administrateur."""
    state_store.save_book(
        make_book(HIDDEN_SLUG, is_demo=True, rights_level=RightsLevel.COPYRIGHTED)
    )
    write_artifacts(storage, HIDDEN_SLUG)

    exported = build_demo.build_demo(state_store, storage, tmp_path / "demo")

    assert exported == []
    assert json.loads((tmp_path / "demo" / "catalog.json").read_text(encoding="utf-8")) == []
    assert not (tmp_path / "demo" / "books" / f"{HIDDEN_SLUG}.json").exists()


def test_non_demo_document_is_not_exported(
    state_store: FakeStateStore, storage: FakeStorage, tmp_path: Path
) -> None:
    """Vérifie NFR-30 : un document du domaine public mais `is_demo: false` reste privé."""
    state_store.save_book(
        make_book(HIDDEN_SLUG, is_demo=False, rights_level=RightsLevel.PUBLIC_DOMAIN)
    )
    write_artifacts(storage, HIDDEN_SLUG)

    exported = build_demo.build_demo(state_store, storage, tmp_path / "demo")

    assert exported == []
    assert json.loads((tmp_path / "demo" / "catalog.json").read_text(encoding="utf-8")) == []
    assert set(produced_files(tmp_path / "demo")) == {"catalog.json"}


def test_hidden_document_text_and_chunks_appear_in_no_produced_file(
    state_store: FakeStateStore, storage: FakeStorage, tmp_path: Path
) -> None:
    """Vérifie NFR-31 : ni le texte intégral ni les chunks d'un document non exportable
    n'apparaissent dans un fichier produit, même quand un document de démonstration
    valide est exporté dans la même exécution."""
    state_store.save_book(
        make_book(DEMO_SLUG, is_demo=True, rights_level=RightsLevel.PUBLIC_DOMAIN)
    )
    write_artifacts(storage, DEMO_SLUG)
    state_store.save_book(
        make_book(HIDDEN_SLUG, is_demo=True, rights_level=RightsLevel.COPYRIGHTED)
    )
    write_artifacts(storage, HIDDEN_SLUG, page_text=HIDDEN_FULL_TEXT, chunk_text=HIDDEN_CHUNK_TEXT)

    build_demo.build_demo(state_store, storage, tmp_path / "demo")

    for relative, content in produced_files(tmp_path / "demo").items():
        assert HIDDEN_FULL_TEXT.encode() not in content, relative
        assert HIDDEN_CHUNK_TEXT.encode() not in content, relative
        assert HIDDEN_SLUG.encode() not in content, relative


def test_catalog_is_sorted_and_serialisation_is_the_shared_one(
    state_store: FakeStateStore, storage: FakeStorage, tmp_path: Path
) -> None:
    """Vérifie UI-03 : le catalogue est trié par slug et sérialisé comme les autres
    exports (`indent=2`, `ensure_ascii=False`, `sort_keys=True`)."""
    for slug in (DEMO_SLUG, OTHER_DEMO_SLUG):
        state_store.save_book(make_book(slug, is_demo=True, rights_level=RightsLevel.PUBLIC_DOMAIN))
        write_artifacts(storage, slug)

    exported = build_demo.build_demo(state_store, storage, tmp_path / "demo")

    assert exported == sorted([DEMO_SLUG, OTHER_DEMO_SLUG])
    text = (tmp_path / "demo" / "catalog.json").read_text(encoding="utf-8")
    catalog = json.loads(text)
    assert [entry["slug"] for entry in catalog] == sorted([DEMO_SLUG, OTHER_DEMO_SLUG])
    assert text == json.dumps(catalog, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def test_two_runs_on_the_same_state_produce_identical_bytes(
    state_store: FakeStateStore, storage: FakeStorage, tmp_path: Path
) -> None:
    """Vérifie UI-03 : la sortie est déterministe — deux exécutions sur le même état
    produisent les mêmes fichiers, octet pour octet."""
    for slug in (DEMO_SLUG, OTHER_DEMO_SLUG):
        state_store.save_book(make_book(slug, is_demo=True, rights_level=RightsLevel.LICENSED))
        write_artifacts(storage, slug)

    first = build_demo.build_demo(state_store, storage, tmp_path / "first")
    second = build_demo.build_demo(state_store, storage, tmp_path / "second")

    assert first == second
    assert produced_files(tmp_path / "first") == produced_files(tmp_path / "second")


def test_missing_destination_is_created_and_empty_state_writes_an_empty_catalog(
    state_store: FakeStateStore, storage: FakeStorage, tmp_path: Path
) -> None:
    """Vérifie UI-03, NFR-03 : une destination inexistante est créée, et un état sans
    document de démonstration (OPEN-03 non tranché) produit un catalogue vide sans
    échouer."""
    destination = tmp_path / "absent" / "demo"
    assert not destination.exists()

    exported = build_demo.build_demo(state_store, storage, destination)

    assert exported == []
    assert destination.is_dir()
    assert json.loads((destination / "catalog.json").read_text(encoding="utf-8")) == []


def test_visibility_rule_is_the_one_the_api_applies() -> None:
    """Vérifie NFR-30 : le script applique la règle de visibilité de l'API elle-même et
    non une copie — un changement de la règle casse les deux ou aucun."""
    assert build_demo.is_public_demo is routes_public._is_public_demo


@pytest.mark.parametrize("is_demo", [True, False])
@pytest.mark.parametrize("rights", list(RightsLevel))
def test_export_agrees_with_the_api_rule_for_every_combination(
    state_store: FakeStateStore,
    storage: FakeStorage,
    tmp_path: Path,
    is_demo: bool,
    rights: RightsLevel,
) -> None:
    """Vérifie NFR-30 : un document est exporté si et seulement si l'API le rend visible
    à un `viewer` (`is_demo` et `rights_level` parmi `public_domain`/`licensed`)."""
    book = make_book(DEMO_SLUG, is_demo=is_demo, rights_level=rights)
    state_store.save_book(book)
    write_artifacts(storage, DEMO_SLUG)

    exported = build_demo.build_demo(state_store, storage, tmp_path / "demo")

    assert (exported == [DEMO_SLUG]) is routes_public._is_public_demo(book)


def test_script_imports_no_network_or_provider_module() -> None:
    """Vérifie NFR-03 : l'export n'appelle ni l'API, ni un modèle, ni le réseau — le
    module n'importe aucune bibliothèque réseau, cloud ou fournisseur."""
    source = Path(build_demo.__file__).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module is not None:
            imported.add(node.module.split(".")[0])
    assert imported & NETWORK_MODULES == set()


def test_command_line_entry_point_exists() -> None:
    """Vérifie UI-03 : le script est exécutable en ligne de commande pour publier la
    démonstration (`main()`), en plus d'être appelable comme fonction."""
    assert callable(build_demo.main)
