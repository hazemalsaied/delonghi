"""FastAPI application factory (ARCH-06, API-01): wires the routers onto injected ports.

No route executes a pipeline step within the HTTP request cycle (ARCH-06): routes
only read and write through `StateStore`/`Storage`, never the orchestrator.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI

from delonghi.api.auth import TokenVerifier
from delonghi.api.errors import install_exception_handlers
from delonghi.api.routes import (
    admin_config,
    admin_dashboard,
    admin_users,
    artifacts,
    batches,
    books,
    jobs,
    me,
    public,
    requests,
    review,
    translation_profiles,
    translations,
    uploads,
    usage,
)
from delonghi.core.ports import (
    Clock,
    EventPublisher,
    PdfReader,
    StateStore,
    Storage,
    UsageLedger,
)


@dataclass
class ApiDeps:
    """Ports injected into the API: no adapter is imported here (ARCH-06)."""

    state_store: StateStore
    storage: Storage
    clock: Clock
    verifier: TokenVerifier
    event_publisher: EventPublisher
    usage_ledger: UsageLedger
    pdf_reader: PdfReader
    """ARCH-33, NAM-02: reads the XMP title so the slug matches the one P0 computes.

    This is the only use of a PDF reader in the API, and it reads a single metadata
    field — no diagnosis, no model call, so no pipeline step runs here (ARCH-06).
    INF-04 keeps Docling and Tesseract out of the `api` image; pypdfium2 is neither.
    """
    presets_dir: Path | None = None
    """Where `config/presets/` was copied; `None` falls back to the repository layout."""


def create_app(deps: ApiDeps) -> FastAPI:
    app = FastAPI(title="Delonghi API")
    app.state.deps = deps
    install_exception_handlers(app)
    app.include_router(public.router)
    app.include_router(me.router)
    app.include_router(books.router)
    app.include_router(uploads.router)
    app.include_router(admin_users.router)
    # T-043: jobs, batches, requests, review, translations, artifacts and usage.
    app.include_router(jobs.router)
    app.include_router(batches.router)
    app.include_router(requests.router)
    app.include_router(review.router)
    app.include_router(translations.router)
    app.include_router(artifacts.router)
    app.include_router(usage.router)
    app.include_router(translation_profiles.router)
    app.include_router(admin_config.router)
    app.include_router(admin_dashboard.router)
    return app
