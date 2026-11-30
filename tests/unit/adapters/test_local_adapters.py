"""Tests propres aux adaptateurs locaux (ARCH-02, GEN-10)."""

from __future__ import annotations

from pathlib import Path

import pytest

from delonghi.adapters.local.state_store import SqliteStateStore
from delonghi.adapters.local.storage import LocalStorage
from delonghi.core import paths
from delonghi.core.errors import ArtifactNotFoundError
from delonghi.core.models import Book
from delonghi.core.ports import StateStore, Storage

SLUG = "le-petit-prince-a71c0e94"


def test_local_adapters_satisfy_ports(tmp_path: Path) -> None:
    """Vérifie ARCH-02 : `LocalStorage` et `SqliteStateStore` implémentent leurs ports."""
    store = SqliteStateStore(":memory:")
    assert isinstance(LocalStorage(tmp_path), Storage)
    assert isinstance(store, StateStore)
    store.close()


def test_local_storage_maps_runs_prefix_to_runs_dir(tmp_path: Path) -> None:
    """Vérifie GEN-10, NAM-10 : `runs/{slug}/…` est écrit sous le dossier `--runs-dir`."""
    runs_dir = tmp_path / "my-runs"
    storage = LocalStorage(runs_dir)

    storage.write(paths.step_file(SLUG, 1, "P0", "diagnosis.json"), b"{}")

    assert (runs_dir / SLUG / "v1" / "00_ingest" / "diagnosis.json").read_bytes() == b"{}"


def test_local_storage_rejects_paths_outside_runs(tmp_path: Path) -> None:
    """Vérifie GEN-10 : un chemin logique hors de `runs/` est refusé."""
    with pytest.raises(ValueError, match="runs/"):
        LocalStorage(tmp_path).write("other/file.txt", b"x")


def test_local_storage_write_leaves_no_temporary_file(tmp_path: Path) -> None:
    """Vérifie ARCH-20 : l'écriture est atomique et ne laisse aucun fichier temporaire."""
    storage = LocalStorage(tmp_path)
    path = paths.book_json(SLUG)
    storage.write(path, b"1")
    storage.write(path, b"2")

    assert sorted(p.name for p in (tmp_path / SLUG).iterdir()) == ["book.json"]
    assert storage.list("runs/") == [path]


def test_local_storage_directory_is_not_an_artifact(tmp_path: Path) -> None:
    """Vérifie ARCH-20 : un dossier n'est pas un artefact lisible."""
    storage = LocalStorage(tmp_path)
    storage.write(paths.step_file(SLUG, 1, "P0", "diagnosis.json"), b"{}")

    assert not storage.exists(f"runs/{SLUG}/v1")
    with pytest.raises(ArtifactNotFoundError):
        storage.read(f"runs/{SLUG}/v1")


def test_local_storage_list_handles_any_prefix(tmp_path: Path) -> None:
    """Vérifie ARCH-20 : la liste accepte un préfixe partiel, la racine, ou un préfixe hors de `runs/`."""
    storage = LocalStorage(tmp_path)
    path = paths.step_file(SLUG, 1, "P0", "diagnosis.json")
    storage.write(path, b"{}")

    assert storage.list("") == [path]
    assert storage.list("ru") == [path]
    assert storage.list(f"runs/{SLUG}/v1/00_in") == [path]
    assert storage.list(f"runs/{SLUG}/v2/") == []
    assert storage.list("other/") == []


def test_local_storage_list_on_missing_root(tmp_path: Path) -> None:
    """Vérifie GEN-10 : un dossier `runs` absent se liste comme vide."""
    assert LocalStorage(tmp_path / "absent").list("runs/") == []


def test_local_storage_cleans_up_on_failed_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Vérifie GEN-13 : un échec d'écriture ne laisse ni artefact partiel ni fichier temporaire."""
    storage = LocalStorage(tmp_path)
    path = paths.book_json(SLUG)

    def boom(src: str, dst: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr("delonghi.adapters.local.storage.os.replace", boom)
    with pytest.raises(OSError, match="disk full"):
        storage.write(path, b"data")

    assert list((tmp_path / SLUG).iterdir()) == []


def test_sqlite_state_persists_across_connections(tmp_path: Path) -> None:
    """Vérifie GEN-10 : l'état SQLite est durable d'une exécution de la CLI à l'autre."""
    database = tmp_path / "state" / "state.db"
    book = Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1")

    first = SqliteStateStore(database)
    first.save_book(book)
    first.close()
    second = SqliteStateStore(database)

    assert second.get_book(SLUG) == book
    second.close()
