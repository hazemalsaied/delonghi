"""Copy the configuration schema and the preset names into `web/` (CFG-03, CFG-05).

Usage: uv run python scripts/export_front_config.py

Writes `web/config.schema.json` and `web/presets.json`.

**Why a copy and not a fetch.** CFG-03 requires the front-end to build its
configuration panel *from the JSON Schema*, and the schema lives in `schemas/v1/`, which
Firebase Hosting does not serve. No route of §12 serves it either, and inlining the
fields in TypeScript is exactly what CFG-03 forbids: adding a field to `PipelineConfig`
must add it to the form, with no code change.

**Why the presets too.** The preset names are needed by the ingestion screen (UI-19),
which is not an admin screen; the only route carrying them is `GET /admin/config`,
reserved to an `admin`. Presets are files shipped with the image and never editable state
(CFG-05), so copying their names at build time is faithful to what they are — the same
reasoning `routes/admin_config.py` applies when it reads the directory rather than the
store.

Known limitation: both files are snapshots. A preset added to `config/presets/` appears
on the ingestion screen only after this script is run again, exactly as a new route
appears in the generated client only after `export_openapi.py`. A guard in
`tests/unit/web/test_ingestion.py` fails when either copy drifts from its source.

Offline by design: two files are read from the repository, nothing is served and nothing
is fetched.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SCHEMA_SOURCE = REPO_ROOT / "schemas" / "v1" / "config.schema.json"
PRESETS_SOURCE = REPO_ROOT / "config" / "presets"
SCHEMA_OUTPUT = REPO_ROOT / "web" / "config.schema.json"
PRESETS_OUTPUT = REPO_ROOT / "web" / "presets.json"


def config_schema() -> dict[str, Any]:
    """The published configuration schema (CFG-03)."""
    schema: dict[str, Any] = json.loads(SCHEMA_SOURCE.read_text(encoding="utf-8"))
    return schema


def preset_names() -> list[str]:
    """The presets shipped with the image, by name, sorted (CFG-05).

    Same derivation as `routes/admin_config.py`: the file names of `config/presets/`
    without their extension. A missing directory raises rather than quietly reporting
    that no preset exists — an ingestion screen offering no preset would look like a
    deliberate choice.
    """
    if not PRESETS_SOURCE.is_dir():
        raise SystemExit(f"no preset directory at {PRESETS_SOURCE} (CFG-05)")
    return sorted(path.stem for path in PRESETS_SOURCE.glob("*.yaml"))


def _write(path: Path, payload: object) -> None:
    # Same serialisation as the other exports: stable from one run to the next, so a
    # diff only ever shows a real change of the written data.
    text = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"{text}\n", encoding="utf-8")
    print(f"wrote {path.relative_to(REPO_ROOT)}")


def main() -> None:
    _write(SCHEMA_OUTPUT, config_schema())
    _write(PRESETS_OUTPUT, preset_names())


if __name__ == "__main__":
    main()
