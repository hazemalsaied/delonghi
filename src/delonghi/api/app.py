"""FastAPI application factory (ARCH-06, API-01): wires the routers onto injected ports.

No route executes a pipeline step within the HTTP request cycle (ARCH-06): routes
only read and write through `StateStore`/`Storage`, never the orchestrator.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from fastapi import FastAPI

from delonghi.api.auth import TokenVerifier
from delonghi.api.errors import install_exception_handlers
from delonghi.api.launcher import JobLauncher, OidcVerifier
from delonghi.api.routes import (
    admin_config,
    admin_dashboard,
    admin_demo,
    admin_users,
    artifacts,
    batches,
    books,
    content,
    cover,
    document_kind,
    internal,
    jobs,
    me,
    metadata,
    public,
    requests,
    review,
    steps,
    summary_plan,
    toc,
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

    # API-06, ADR-031: the Pub/Sub trigger. Defaulted so a deployment that does not
    # expose the trigger (local runs, tests of the other routes) needs none of it;
    # `POST /internal/pubsub/{event}` answers 500 rather than guessing if it is used
    # without a configured Cloud Run job.
    job_launcher: JobLauncher | None = None
    oidc_verifier: OidcVerifier | None = None
    trigger_audience: str = ""
    trigger_service_account: str = ""
    """Only this service account may call the trigger route (API-06).

    Left empty, the route refuses **everyone**: accepting any verified OIDC caller
    would open job triggering to every Google service account in existence, so an
    unconfigured deployment fails closed rather than open."""
    worker_jobs: Mapping[str, str] = field(default_factory=dict)
    """Cloud Run job name per sequence (`analysis`, `generation`)."""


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
    app.include_router(metadata.router)
    app.include_router(content.router)
    app.include_router(admin_demo.router)
    app.include_router(cover.router)
    app.include_router(toc.router)
    app.include_router(summary_plan.router)
    app.include_router(document_kind.router)
    app.include_router(steps.router)
    app.include_router(translations.router)
    app.include_router(artifacts.router)
    app.include_router(usage.router)
    app.include_router(translation_profiles.router)
    app.include_router(admin_config.router)
    app.include_router(admin_dashboard.router)
    # API-06: the Pub/Sub trigger, authenticated by OIDC and not by Firebase.
    app.include_router(internal.router)
    return app
