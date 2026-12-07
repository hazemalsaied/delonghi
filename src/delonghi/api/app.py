"""FastAPI application factory (ARCH-06, API-01): wires the routers onto injected ports.

No route executes a pipeline step within the HTTP request cycle (ARCH-06): routes
only read and write through `StateStore`/`Storage`, never the orchestrator.
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import FastAPI

from delonghi.api.auth import TokenVerifier
from delonghi.api.errors import install_exception_handlers
from delonghi.api.routes import admin_users, books, me, public, uploads
from delonghi.core.ports import Clock, StateStore, Storage


@dataclass
class ApiDeps:
    """Ports injected into the API: no adapter is imported here (ARCH-06)."""

    state_store: StateStore
    storage: Storage
    clock: Clock
    verifier: TokenVerifier


def create_app(deps: ApiDeps) -> FastAPI:
    app = FastAPI(title="Delonghi API")
    app.state.deps = deps
    install_exception_handlers(app)
    app.include_router(public.router)
    app.include_router(me.router)
    app.include_router(books.router)
    app.include_router(uploads.router)
    app.include_router(admin_users.router)
    return app
