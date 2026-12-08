"""Vérifie les lectures d'un document (T-057) : `GET /books/{slug}/summaries`,
`GET /books/{slug}/chunks` et `GET /books/{slug}/exports/{format}`.

`GET /books/{slug}/toc` et `GET /books/{slug}/summary-plan` sont livrées par T-058,
avec les routes d'écriture qu'elles accompagnent.

Aucun appel réseau (QA-06) : le stockage est `FakeSignedStorage`, dont `signed_url`
imite la seule méthode que `GcsStorage` ajoute au port `Storage` (NFR-20).

Conventions retenues pour l'implémentation (routes non encore écrites) :

- `GET /books/{slug}/summaries` répond la liste des `Summary` du document.
- `GET /books/{slug}/chunks` pagine par curseur : paramètres `limit` et `cursor`,
  réponse `{"items": [Chunk…], "next_cursor": str | null}`. Les chunks sont lus
  dans l'artefact JSONL désigné par `Book.chunks_uri` (P12-08) : le `StateStore`
  n'en connaît que le nombre et le chemin.
- `GET /books/{slug}/exports/{format}` répond
  `{"format": str, "path": str, "signed_url": str}` — jamais les octets (NFR-20).
  Formats de P13-01 : `json` → `book.json`, `jsonl` → `chunks.jsonl`,
  `markdown` → `book.md`, `tei` → `book.tei.xml`, dans `v{n}/13_export/`.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from delonghi.core import paths
from delonghi.core.models import (
    Chunk,
    GeneratedBy,
    Summary,
)
from delonghi.core.models.enums import (
    DocumentState,
    RightsLevel,
    SummaryLevel,
)
from tests.fakes import FakeStateStore
from tests.unit.api.conftest import FakeSignedStorage, auth_header, register_book, register_user

SLUG = "livre-57000002"
OWNER = "owner-1"
VERSION = 1

EXPORT_FILES = {
    "json": "book.json",
    "jsonl": "chunks.jsonl",
    "markdown": "book.md",
    "tei": "book.tei.xml",
}
"""Formats de P13-01 et nom de leur artefact dans `13_export/`."""


def _generated_by() -> GeneratedBy:
    return GeneratedBy(provider="deepseek", model="deepseek-v4", prompt_version="1")


# --------------------------------------------------------------------------- #
# GET /books/{slug}/summaries                                                 #
# --------------------------------------------------------------------------- #


def test_get_summaries_returns_the_summaries_of_the_document(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie P9-05, GEN-17 : les résumés sont lisibles avec l'étiquette de leur
    générateur, que l'interface signale comme contenu généré."""
    register_user(fake_state_store, OWNER)
    register_book(
        fake_state_store,
        SLUG,
        OWNER,
        state=DocumentState.COMPLETED,
        summaries=[
            Summary(
                id="s1",
                target_id="u01",
                level=SummaryLevel.UNIT,
                language="fra",
                text="Résumé de l'unité.",
                generated_by=_generated_by(),
            ),
            Summary(
                id="s2",
                target_id="book",
                level=SummaryLevel.BOOK,
                language="fra",
                text="Résumé du livre.",
                generated_by=_generated_by(),
            ),
        ],
    )

    response = client.get(f"/books/{SLUG}/summaries", headers=auth_header(OWNER))

    assert response.status_code == 200, response.text
    body = response.json()
    assert [item["id"] for item in body] == ["s1", "s2"]
    assert body[0]["generated_by"]["model"] == "deepseek-v4"


# --------------------------------------------------------------------------- #
# GET /books/{slug}/chunks — P12-08, pagination par curseur                   #
# --------------------------------------------------------------------------- #

CHUNK_COUNT = 5


def _chunk(index: int) -> Chunk:
    return Chunk(
        id=f"c{index}",
        slug=SLUG,
        version=VERSION,
        node_id=f"{SLUG}/n01",
        node_path=["Chapitre 1"],
        page_start=index,
        page_end=index,
        char_start=(index - 1) * 100,
        char_end=index * 100,
        tokens=50,
        language="fra",
        text=f"texte {index}",
        text_with_titles=f"Chapitre 1\ntexte {index}",
        text_hash="b" * 64,
        rights_level=RightsLevel.COPYRIGHTED,
    )


def _with_chunks(state_store: FakeStateStore, storage: FakeSignedStorage) -> str:
    register_user(state_store, OWNER)
    chunks_uri = paths.step_file(SLUG, VERSION, "P12", "chunks.jsonl")
    body = "\n".join(_chunk(i).model_dump_json() for i in range(1, CHUNK_COUNT + 1))
    storage.write(chunks_uri, body.encode("utf-8"))
    register_book(
        state_store,
        SLUG,
        OWNER,
        state=DocumentState.COMPLETED,
        chunks_uri=chunks_uri,
        chunk_count=CHUNK_COUNT,
    )
    return chunks_uri


def test_get_chunks_paginates_with_a_cursor(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie P12-08 : les chunks sont paginés par curseur — la deuxième page reprend
    exactement là où la première s'arrête, et la dernière se termine sans curseur."""
    _with_chunks(fake_state_store, fake_storage)

    first = client.get(f"/books/{SLUG}/chunks", params={"limit": 2}, headers=auth_header(OWNER))
    assert first.status_code == 200, first.text
    assert [item["id"] for item in first.json()["items"]] == ["c1", "c2"]
    cursor = first.json()["next_cursor"]
    assert cursor

    second = client.get(
        f"/books/{SLUG}/chunks",
        params={"limit": 2, "cursor": cursor},
        headers=auth_header(OWNER),
    )
    assert second.status_code == 200, second.text
    assert [item["id"] for item in second.json()["items"]] == ["c3", "c4"]
    cursor = second.json()["next_cursor"]
    assert cursor

    last = client.get(
        f"/books/{SLUG}/chunks",
        params={"limit": 2, "cursor": cursor},
        headers=auth_header(OWNER),
    )
    assert last.status_code == 200, last.text
    assert [item["id"] for item in last.json()["items"]] == ["c5"]
    assert last.json()["next_cursor"] is None


def test_get_chunks_reads_the_jsonl_artifact(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie P12-08 : les chunks viennent de l'artefact JSONL du stockage et non d'un
    index — sans l'artefact, la route ne peut rien renvoyer (404)."""
    chunks_uri = _with_chunks(fake_state_store, fake_storage)
    del fake_storage.files[chunks_uri]

    response = client.get(f"/books/{SLUG}/chunks", headers=auth_header(OWNER))

    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "ARTIFACT_NOT_FOUND"


def test_get_chunks_returns_the_complete_chunk(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie P12-04, P12-05 : un chunk renvoyé porte bien les champs du modèle du
    noyau, tels qu'ils ont été écrits dans le JSONL."""
    _with_chunks(fake_state_store, fake_storage)

    response = client.get(f"/books/{SLUG}/chunks", params={"limit": 1}, headers=auth_header(OWNER))

    assert response.status_code == 200, response.text
    item = response.json()["items"][0]
    assert Chunk.model_validate(item) == _chunk(1)


# --------------------------------------------------------------------------- #
# GET /books/{slug}/exports/{format} — P13-01, NFR-20                         #
# --------------------------------------------------------------------------- #

SECRET_CONTENT = "contenu-de-l-export-jamais-renvoye"


def _with_exports(
    state_store: FakeStateStore, storage: FakeSignedStorage, formats: tuple[str, ...]
) -> dict[str, str]:
    register_user(state_store, OWNER)
    register_book(state_store, SLUG, OWNER, state=DocumentState.COMPLETED)
    written: dict[str, str] = {}
    for fmt in formats:
        path = paths.step_file(SLUG, VERSION, "P13", EXPORT_FILES[fmt])
        storage.write(path, json.dumps({"marker": SECRET_CONTENT}).encode("utf-8"))
        written[fmt] = path
    return written


@pytest.mark.parametrize("fmt", sorted(EXPORT_FILES))
def test_get_export_returns_a_signed_url_and_never_the_bytes(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_storage: FakeSignedStorage,
    fmt: str,
) -> None:
    """Vérifie NFR-20, P13-01 : chaque format activé est téléchargé par une URL signée
    à durée limitée, jamais en octets bruts dans la réponse."""
    paths_by_format = _with_exports(fake_state_store, fake_storage, tuple(EXPORT_FILES))

    response = client.get(f"/books/{SLUG}/exports/{fmt}", headers=auth_header(OWNER))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["format"] == fmt
    assert body["path"] == paths_by_format[fmt]
    assert body["signed_url"] == fake_storage.signed_url(paths_by_format[fmt])
    assert SECRET_CONTENT not in response.text


def test_get_export_refuses_an_unknown_format(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie P13-01, API-05 : un format hors `json`, `jsonl`, `markdown`, `tei` est
    refusé avec un code d'erreur."""
    _with_exports(fake_state_store, fake_storage, tuple(EXPORT_FILES))

    response = client.get(f"/books/{SLUG}/exports/pdf", headers=auth_header(OWNER))

    assert response.status_code in (400, 422), response.text
    assert response.json()["error"]["code"]


def test_get_export_of_a_format_not_produced_does_not_return_a_url_to_nothing(
    client: TestClient, fake_state_store: FakeStateStore, fake_storage: FakeSignedStorage
) -> None:
    """Vérifie NFR-20, P13-01 : un format désactivé pour ce document (artefact absent)
    répond 404 au lieu de signer une URL qui ne mène à rien."""
    _with_exports(fake_state_store, fake_storage, ("json",))

    response = client.get(f"/books/{SLUG}/exports/tei", headers=auth_header(OWNER))

    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "ARTIFACT_NOT_FOUND"
