"""Tests de la génération des JSON Schema (DATA-02)."""

from __future__ import annotations

import json
from pathlib import Path

from delonghi.core.models import SCHEMA_VERSION
from delonghi.core.schema_export import render_schemas

REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMAS_DIR = REPO_ROOT / "schemas" / "v1"


def test_rendered_schemas_are_book_chunk_and_config() -> None:
    """Vérifie DATA-02, CFG-03 : les schémas `book`, `chunk` et `config` sont générés."""
    assert set(render_schemas()) == {"book.schema.json", "chunk.schema.json", "config.schema.json"}


def test_schema_rendering_is_deterministic() -> None:
    """Vérifie DATA-02 : deux générations successives produisent des contenus identiques."""
    assert render_schemas() == render_schemas()


def test_rendered_schemas_are_valid_json_with_version() -> None:
    """Vérifie DATA-02, DATA-03 : chaque schéma est un JSON valide qui porte la version de schéma."""
    for name, content in render_schemas().items():
        schema = json.loads(content)
        assert schema["$schema"].startswith("https://json-schema.org/"), name
        assert schema["$id"].endswith(f"/v1/{name}"), name
        assert schema["x-schema-version"] == SCHEMA_VERSION, name
        version_field = "version" if name == "config.schema.json" else "schema_version"
        assert version_field in schema["properties"], name
        assert content.endswith("\n"), name


def test_book_schema_excludes_chunks() -> None:
    """Vérifie DATA-02, P13-02 : le schéma `book` ne contient pas les chunks, seulement leur chemin et leur nombre."""
    properties = json.loads(render_schemas()["book.schema.json"])["properties"]

    assert "chunks" not in properties
    assert {"chunks_uri", "chunk_count"} <= set(properties)


def test_committed_schemas_match_generated_schemas() -> None:
    """Vérifie DATA-02 : les schémas versionnés dans `schemas/v1/` sont à jour avec les modèles."""
    for name, content in render_schemas().items():
        committed = SCHEMAS_DIR / name
        assert committed.is_file(), f"{name} missing: run `uv run python scripts/export_schemas.py`"
        assert committed.read_text(encoding="utf-8") == content, (
            f"{name} is stale: run `uv run python scripts/export_schemas.py`"
        )
