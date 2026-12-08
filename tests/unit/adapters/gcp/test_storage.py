"""`GcsStorage` (DATA-10, NFR-20): `Storage` port backed by Cloud Storage (ADR-006).

Isolated with a fake Cloud Storage client (`tests/fakes/gcp.py`): no network call (QA-06).
Real client / emulator coverage: `tests/integration/test_gcp_emulators.py`.

Expected signature (not yet implemented):
    class GcsStorage:
        def __init__(self, client: storage.Client, bucket_name: str) -> None: ...
        def read(self, path: str) -> bytes: ...
        def write(self, path: str, data: bytes) -> None: ...
        def exists(self, path: str) -> bool: ...
        def list(self, prefix: str) -> list[str]: ...
        def info(self, path: str) -> ArtifactInfo: ...
        def signed_url(self, path: str, *, expires_in: timedelta = timedelta(minutes=15)) -> str: ...
"""

from __future__ import annotations

from datetime import timedelta

import pytest

from delonghi.core.errors import ArtifactNotFoundError
from delonghi.core.ports import Storage
from tests.fakes.gcp import make_gcs_client

BUCKET = "delonghi-artifacts-test"


def _storage() -> object:
    from delonghi.adapters.gcp.storage import GcsStorage

    return GcsStorage(make_gcs_client(), BUCKET)


def test_gcs_storage_implements_storage_protocol() -> None:
    """Vérifie DATA-10, ARCH-03 : `GcsStorage` est une implémentation du port `Storage`."""
    assert isinstance(_storage(), Storage)


def test_write_then_read_round_trips() -> None:
    """Vérifie DATA-10 : un fichier écrit via `GcsStorage` se relit à l'identique depuis Cloud Storage."""
    storage = _storage()
    path = "runs/le-petit-prince-a71c0e94/v1/00_ingest/source.pdf"
    data = b"%PDF-1.7 fake content"

    storage.write(path, data)

    assert storage.exists(path)
    assert storage.read(path) == data


def test_read_missing_path_raises_artifact_not_found() -> None:
    """Vérifie DATA-10 : lire un chemin absent lève `ArtifactNotFoundError`, comme le port local."""
    storage = _storage()
    path = "runs/absent-doc-00000000/v1/00_ingest/source.pdf"

    assert not storage.exists(path)
    with pytest.raises(ArtifactNotFoundError) as excinfo:
        storage.read(path)
    assert excinfo.value.code == "ARTIFACT_NOT_FOUND"


def test_info_missing_path_raises_artifact_not_found() -> None:
    """Vérifie DATA-10 : `info` sur un chemin absent lève `ArtifactNotFoundError`."""
    storage = _storage()
    with pytest.raises(ArtifactNotFoundError):
        storage.info("runs/absent-doc-00000000/book.json")


def test_info_reports_size_and_aware_timestamp() -> None:
    """Vérifie DATA-10 : `info` renvoie la taille et une date d'écriture avec fuseau horaire."""
    storage = _storage()
    path = "runs/le-petit-prince-a71c0e94/book.json"
    storage.write(path, b"12345")

    info = storage.info(path)

    assert (info.path, info.size) == (path, 5)
    assert info.updated_at.tzinfo is not None


def test_list_filters_by_prefix_and_is_sorted() -> None:
    """Vérifie DATA-10 : `list` ne renvoie que les chemins sous le préfixe demandé, triés."""
    storage = _storage()
    storage.write("runs/doc-a-00000001/v1/00_ingest/source.pdf", b"x")
    storage.write("runs/doc-a-00000001/v1/01_preanalysis/report.json", b"x")
    storage.write("runs/doc-b-00000002/book.json", b"x")

    assert storage.list("runs/doc-a-00000001/") == [
        "runs/doc-a-00000001/v1/00_ingest/source.pdf",
        "runs/doc-a-00000001/v1/01_preanalysis/report.json",
    ]


@pytest.mark.parametrize("path", ["/abs/path", "runs/../escape", "runs//double", ""])
def test_non_logical_paths_are_rejected(path: str) -> None:
    """Vérifie DATA-10, ARCH-20 : `GcsStorage` rejette les chemins non logiques, comme tout adaptateur `Storage`."""
    storage = _storage()
    with pytest.raises(ValueError):
        storage.write(path, b"x")
    with pytest.raises(ValueError):
        storage.exists(path)


def test_signed_url_defaults_to_fifteen_minutes() -> None:
    """Vérifie NFR-20 : une URL signée est émise avec une expiration par défaut de 15 minutes."""
    storage = _storage()
    path = "runs/le-petit-prince-a71c0e94/book.json"
    storage.write(path, b"{}")

    url = storage.signed_url(path)

    assert isinstance(url, str)
    assert "900" in url  # 15 min == 900 s, surfaced by the fake signed-url generator.


def test_signed_url_accepts_a_shorter_expiration() -> None:
    """Vérifie NFR-20 : une expiration explicite inférieure à 15 minutes est acceptée."""
    storage = _storage()
    path = "runs/le-petit-prince-a71c0e94/book.json"
    storage.write(path, b"{}")

    url = storage.signed_url(path, expires_in=timedelta(minutes=5))

    assert "300" in url


def test_signed_url_rejects_more_than_fifteen_minutes() -> None:
    """Vérifie NFR-20 : une expiration supérieure à 15 minutes est refusée."""
    storage = _storage()
    path = "runs/le-petit-prince-a71c0e94/book.json"
    storage.write(path, b"{}")

    with pytest.raises(ValueError):
        storage.signed_url(path, expires_in=timedelta(minutes=15, seconds=1))


def test_the_trigger_markers_live_under_their_own_prefix() -> None:
    """Vérifie API-06 : les marques de livraisons déjà traitées s'écrivent sous
    `triggers/`, un préfixe distinct de `runs/` (artefacts) et de `uploads/`.

    Sans cette autorisation, `_remember` ne pourrait rien écrire et le déclenchement
    perdrait son idempotence sur l'adaptateur réel — les faux, eux, n'appliquent que
    `check_logical_path` et ne l'auraient pas montré.
    """
    storage = _storage()
    path = "triggers/1234567890"

    storage.write(path, b"")

    assert storage.exists(path)
    with pytest.raises(ValueError):
        storage.write("ailleurs/1234567890", b"")
