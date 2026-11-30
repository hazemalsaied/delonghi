"""Contrat du port `Storage`, vérifié sur chaque implémentation (ARCH-20, ARCH-30)."""

from __future__ import annotations

import json

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import read_json, read_model, write_json
from delonghi.core.errors import ArtifactNotFoundError
from delonghi.core.ports import ExternalRecord, Storage

SLUG = "le-petit-prince-a71c0e94"


def test_binary_round_trip(storage: Storage) -> None:
    """Vérifie GEN-10, GEN-13 : un artefact binaire écrit par chemin logique se relit à l'identique."""
    path = paths.step_file(SLUG, 1, "P2", "cover.webp")
    data = bytes(range(256)) * 4

    storage.write(path, data)

    assert storage.exists(path)
    assert storage.read(path) == data


def test_overwrite_replaces_content(storage: Storage) -> None:
    """Vérifie ARCH-20 : réécrire un chemin remplace son contenu."""
    path = paths.book_json(SLUG)
    storage.write(path, b"old")
    storage.write(path, b"new")

    assert storage.read(path) == b"new"


def test_json_round_trip_is_deterministic(storage: Storage) -> None:
    """Vérifie GEN-10 : un artefact JSON (modèle ou valeur) s'écrit de façon déterministe et se relit."""
    path = paths.step_file(SLUG, 1, "P3", "explicit.json")
    record = ExternalRecord(
        source="openlibrary", title="Le Petit Prince", authors=["Saint-Exupéry"]
    )

    write_json(storage, path, record)
    first = storage.read(path)
    write_json(storage, path, record)

    assert storage.read(path) == first
    assert first.endswith(b"\n")
    assert "Saint-Exupéry" in first.decode("utf-8")
    assert read_model(storage, path, ExternalRecord) == record

    write_json(storage, path, {"b": [1, 2], "a": "é"})
    assert read_json(storage, path) == {"b": [1, 2], "a": "é"}
    assert json.loads(storage.read(path)) == {"b": [1, 2], "a": "é"}


def test_missing_artifact_raises_typed_error(storage: Storage) -> None:
    """Vérifie ARCH-20 : lire un chemin absent lève `ArtifactNotFoundError`."""
    path = paths.book_json(SLUG)

    assert not storage.exists(path)
    with pytest.raises(ArtifactNotFoundError) as excinfo:
        storage.read(path)
    assert excinfo.value.code == "ARTIFACT_NOT_FOUND"


def test_list_by_prefix_is_sorted_and_recursive(storage: Storage) -> None:
    """Vérifie ARCH-20 : la liste par préfixe est récursive, triée, et ne déborde pas sur un autre document."""
    files = [
        paths.step_file(SLUG, 1, "P1", f"thumbs/{paths.page_name(2, 'webp')}"),
        paths.step_file(SLUG, 1, "P1", f"thumbs/{paths.page_name(1, 'webp')}"),
        paths.step_file(SLUG, 1, "P0", "diagnosis.json"),
        paths.book_json("autre-doc-00000000"),
    ]
    for path in files:
        storage.write(path, b"x")

    assert storage.list(paths.version_dir(SLUG, 1)) == sorted(files[:3])
    assert storage.list(paths.document_dir("absent-doc-00000000")) == []


@pytest.mark.parametrize("path", ["/abs/path", "runs/../escape", "runs//double", ""])
def test_non_logical_paths_are_rejected(storage: Storage, path: str) -> None:
    """Vérifie ARCH-20 : seuls des chemins logiques relatifs sont acceptés, en lecture comme en écriture."""
    with pytest.raises(ValueError):
        storage.write(path, b"x")
    with pytest.raises(ValueError):
        storage.exists(path)


def test_previous_version_stays_readable(storage: Storage) -> None:
    """Vérifie GEN-13, NAM-12 : les artefacts d'une version précédente restent lisibles après une nouvelle version."""
    v1 = paths.step_file(SLUG, 1, "P5", "pages.jsonl")
    storage.write(v1, b'{"page": 1}\n')

    version = paths.next_version(storage, SLUG)
    storage.write(paths.step_file(SLUG, version, "P5", "pages.jsonl"), b'{"page": 1, "v": 2}\n')

    assert version == 2
    assert storage.read(v1) == b'{"page": 1}\n'
    assert paths.next_version(storage, SLUG) == 3


def test_info_gives_size_and_aware_date(storage: Storage) -> None:
    """Vérifie ARCH-20, CLI-05 : la taille et la date d'écriture d'un artefact sont disponibles."""
    path = paths.step_file(SLUG, 1, "P0", "diagnosis.json")
    storage.write(path, b"12345")

    info = storage.info(path)

    assert (info.path, info.size) == (path, 5)
    assert info.updated_at.tzinfo is not None
    with pytest.raises(ArtifactNotFoundError):
        storage.info(paths.book_json(SLUG))
