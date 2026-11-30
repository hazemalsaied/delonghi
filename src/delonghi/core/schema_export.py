"""Deterministic JSON Schema rendering for the persisted contracts (DATA-02, CFG-03)."""

from __future__ import annotations

import json
from typing import Any

from pydantic import BaseModel

from delonghi.core.config import PipelineConfig
from delonghi.core.models import SCHEMA_VERSION, Book, Chunk

JSON_SCHEMA_DIALECT = "https://json-schema.org/draft/2020-12/schema"
SCHEMA_MAJOR = SCHEMA_VERSION.split(".", 1)[0]

EXPORTED_MODELS: dict[str, type[BaseModel]] = {
    "book.schema.json": Book,
    "chunk.schema.json": Chunk,
    "config.schema.json": PipelineConfig,
}


def _schema(name: str, model: type[BaseModel]) -> dict[str, Any]:
    schema = model.model_json_schema(mode="serialization")
    return {
        "$schema": JSON_SCHEMA_DIALECT,
        "$id": f"urn:delonghi:schemas/v{SCHEMA_MAJOR}/{name}",
        "x-schema-version": SCHEMA_VERSION,
        **schema,
    }


def render_schemas() -> dict[str, str]:
    """Return `{file name: JSON text}`. Same models always give byte-identical output."""
    return {
        name: json.dumps(_schema(name, model), indent=2, sort_keys=True, ensure_ascii=False) + "\n"
        for name, model in EXPORTED_MODELS.items()
    }
