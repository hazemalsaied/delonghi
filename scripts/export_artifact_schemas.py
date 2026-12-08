"""Write the schemas of the artifacts the reader loads to `web/artifacts.openapi.json`.

Usage: uv run python scripts/export_artifact_schemas.py

The reader does not read only the API: it loads artifacts by signed URL (NFR-20) —
`05_extract/pages.jsonl` for the extracted text and its per-page elements (UI-12,
UI-23), and the chunks. Those objects are returned by no route, so they appear in no
OpenAPI document and `web/openapi.json` cannot type them.

They are exported here instead, straight from the Pydantic models, wrapped in a
minimal OpenAPI document so that the front-end can keep a single generator
(`openapi-typescript`) and a single command: `npm run gen:api` in `web/`.

Offline by design: a JSON Schema comes from the model classes, nothing is served and
nothing is fetched.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from delonghi.core.models.chunk import Chunk
from delonghi.core.models.extraction import PageText
from delonghi.core.models.preanalysis import PreanalysisResult

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = REPO_ROOT / "web" / "artifacts.openapi.json"

REF_TEMPLATE = "#/components/schemas/{model}"
"""Pydantic points its `$ref`s at `$defs` by default; an OpenAPI document keeps its
schemas in `components.schemas`, so the sub-models are hoisted there (see below)."""

MODELS: tuple[type[BaseModel], ...] = (PageText, Chunk, PreanalysisResult)
"""The artifacts the front-end loads by signed URL.

`PageText` drags in the page elements of UI-23 (`FootnoteElement`, `ImageElement`,
`TableElement`) and their own dependencies through `$defs`, so naming it is enough.

`PreanalysisResult` is `01_preanalysis/pages.json`: the cover screen (UI-15) needs the
thumbnails P1 wrote (`AnalyzedPage.thumbnail`) to offer the gallery of pages, and the
page classes to say which page P1 took for the cover.
"""


def build_artifact_schemas() -> dict[str, Any]:
    """A minimal OpenAPI document holding the artifact schemas in `components.schemas`."""
    schemas: dict[str, Any] = {}
    for model in MODELS:
        schema = model.model_json_schema(ref_template=REF_TEMPLATE)
        # `$defs` holds the sub-models, which the `$ref`s above already expect to find
        # under `components.schemas`: hoist them instead of nesting them.
        schemas.update(schema.pop("$defs", {}))
        schemas[model.__name__] = schema
    return {
        "openapi": "3.1.0",
        "info": {"title": "Delonghi artifacts", "version": "1"},
        "paths": {},
        "components": {"schemas": dict(sorted(schemas.items()))},
    }


def main() -> None:
    # Same serialisation as `scripts/export_openapi.py`: stable from one export to the
    # next, so a diff only ever shows a real change of the written data.
    text = json.dumps(build_artifact_schemas(), indent=2, ensure_ascii=False, sort_keys=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(f"{text}\n", encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
