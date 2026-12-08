"""Write the API's OpenAPI specification to `web/openapi.json` (API-01, API-04).

Usage: uv run python scripts/export_openapi.py

The front-end's TypeScript client is generated from this file (API-04): after running
this script, run `npm run gen:api` in `web/` to refresh `web/src/api/schema.d.ts`.
Both files are committed, and `tests/unit/web/test_front_socle.py` fails when the
committed specification no longer matches the application.

Offline by design: the application is built in memory and asked for its schema, so
nothing is served and nothing is fetched. A schema export never executes a route, so
the ports injected into `ApiDeps` are inert stubs — building the real GCP adapters
would demand credentials for an operation that needs none.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, cast

from delonghi.api.app import ApiDeps, create_app

REPO_ROOT = Path(__file__).resolve().parents[1]
OUTPUT = REPO_ROOT / "web" / "openapi.json"


class _InertPort:
    """Stands in for every port: the schema comes from the route signatures alone.

    Any attribute access means a route was actually run, which an export must never
    do — hence the explicit failure rather than a silent `Mock`.
    """

    def __getattr__(self, name: str) -> Any:
        raise AssertionError(f"exporting the schema must not use a port ({name})")


def build_openapi() -> dict[str, Any]:
    """The OpenAPI document of the application, as FastAPI generates it (API-01)."""
    port = cast("Any", _InertPort())
    deps = ApiDeps(
        state_store=port,
        storage=port,
        clock=port,
        verifier=port,
        event_publisher=port,
        usage_ledger=port,
        pdf_reader=port,
    )
    return cast("dict[str, Any]", create_app(deps).openapi())


def main() -> None:
    # `sort_keys` and a trailing newline keep the committed file stable from one
    # export to the next, so a diff only ever shows a real contract change.
    text = json.dumps(build_openapi(), indent=2, ensure_ascii=False, sort_keys=True)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(f"{text}\n", encoding="utf-8")
    print(f"wrote {OUTPUT.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
