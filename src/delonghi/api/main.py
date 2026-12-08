"""ASGI entry point of the `api` image (ARCH-06, ADR-007).

Wiring only, no business logic: it reads the deployment's environment, assembles
the GCP adapters through `gcp_runtime` — the same path the worker uses, so both
run the identical core (GEN-11) — and hands the ports to `create_app`.

This is the one module of `delonghi.api` allowed to import adapters; the routes
never do (ARCH-06), which `tests/unit/api/test_arch.py` enforces for them and
deliberately not for this file. `uvicorn` calls `create()` (`--factory`), so
importing this module needs no environment and stays testable.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI

from delonghi.api.app import ApiDeps, create_app
from delonghi.api.auth import FirebaseTokenVerifier
from delonghi.core.logging import configure_logging

CHECKOUT_PRESETS = Path(__file__).resolve().parents[3] / "config" / "presets"
"""CFG-05: fallback for a source checkout only.

In an image the package lives in `site-packages`, so this path resolves to
something like `/app/.venv/lib/python3.12/config/presets`, which does not exist:
`Dockerfile.api` and the Terraform both set `DELONGHI_PRESETS_DIR` instead, and a
missing directory answers 500 rather than reporting an empty preset list.
"""


def _worker_jobs() -> dict[str, str]:
    """ARCH-41: the Cloud Run job of each sequence, as the deployment named them."""
    return {
        sequence: name
        for sequence, name in (
            ("analysis", os.environ.get("DELONGHI_WORKER_JOB_ANALYSIS", "")),
            ("generation", os.environ.get("DELONGHI_WORKER_JOB_GENERATION", "")),
        )
        if name
    }


def build_deps() -> ApiDeps:
    from delonghi.adapters.gcp.jobs import CloudRunJobLauncher
    from delonghi.adapters.registry import gcp_runtime
    from delonghi.api.launcher import GoogleOidcVerifier

    # ARCH-06: the API never runs a step, so it does not load the step registry
    # either — that would pull the whole pipeline into the API process for nothing.
    runtime = gcp_runtime(steps_registered=False)
    ports = runtime.ports
    presets = os.environ.get("DELONGHI_PRESETS_DIR")
    return ApiDeps(
        state_store=ports.state_store,
        storage=ports.storage,
        clock=ports.clock,
        verifier=FirebaseTokenVerifier(),
        event_publisher=ports.event_publisher,
        usage_ledger=ports.usage_ledger,
        pdf_reader=ports.pdf_reader,
        presets_dir=Path(presets) if presets else CHECKOUT_PRESETS,
        # API-06, ADR-031: the Pub/Sub trigger.
        job_launcher=CloudRunJobLauncher(
            project_id=runtime.project_id,
            region=os.environ.get("DELONGHI_REGION", "europe-west1"),
        ),
        oidc_verifier=GoogleOidcVerifier(),
        trigger_audience=os.environ.get("DELONGHI_TRIGGER_AUDIENCE", ""),
        trigger_service_account=os.environ.get("DELONGHI_TRIGGER_SERVICE_ACCOUNT", ""),
        worker_jobs=_worker_jobs(),
    )


def create() -> FastAPI:
    """Application factory: `uvicorn delonghi.api.main:create --factory`.

    NFR-40: the JSON handler is installed here, before the ports are assembled, so
    that a failure to assemble them is itself reported as a structured line. Doing
    it in the factory rather than at import keeps the module importable without
    touching the process's logging — which is what makes it testable.
    """
    configure_logging()
    return create_app(build_deps())
