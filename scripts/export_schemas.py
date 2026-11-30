"""Write the generated JSON Schemas to `schemas/v{major}/` (DATA-02).

Usage: uv run python scripts/export_schemas.py
"""

from __future__ import annotations

from pathlib import Path

from delonghi.core.schema_export import SCHEMA_MAJOR, render_schemas

REPO_ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    out_dir = REPO_ROOT / "schemas" / f"v{SCHEMA_MAJOR}"
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, content in render_schemas().items():
        path = out_dir / name
        path.write_text(content, encoding="utf-8")
        print(f"wrote {path.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
