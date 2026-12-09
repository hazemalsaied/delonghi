"""Production `AdapterRegistry` for the local and GCP runtimes (ARCH-32).

Locally, `storage`/`state_store`/`usage_ledger` wrap the instances the CLI already
built (one SQLite connection per run, not a second one opened through the registry);
every other port is a fresh adapter. `gcp_registry` wires the same ports onto the
GCP adapters of T-041, under the names `adapter_selection` already expects for the
`gcp` runtime (`gcs`, `firestore`, `pubsub`).
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path

from delonghi.adapters.local.clock import SystemClock
from delonghi.adapters.local.docling_extractor import DoclingExtractor
from delonghi.adapters.local.event_publisher import LogEventPublisher
from delonghi.adapters.local.image_ops import PillowImageProcessor
from delonghi.adapters.local.pdf_reader import Pypdfium2Reader
from delonghi.adapters.local.state_store import SqliteStateStore
from delonghi.adapters.local.storage import LocalStorage
from delonghi.adapters.local.tesseract_ocr import TesseractOcr
from delonghi.adapters.local.usage_ledger import SqliteUsageLedger
from delonghi.adapters.providers.deepseek import deepseek_provider_factory
from delonghi.adapters.providers.langfuse_tracer import (
    langfuse_tracer_factory,
    noop_tracer_factory,
)
from delonghi.adapters.providers.openlibrary import openlibrary_factory
from delonghi.adapters.providers.vertex import vertex_llm_factory, vertex_vision_factory
from delonghi.adapters.providers.vertex_claude import vertex_claude_llm_factory
from delonghi.core.config import PipelineConfig, load_config, load_config_files
from delonghi.core.container import AdapterRegistry, Ports, build_ports
from delonghi.core.errors import ConfigError
from delonghi.core.pricing import load_pricing
from delonghi.core.steps.registry import register_all

_LOGGER = logging.getLogger("delonghi.adapters.registry")


def local_registry(
    storage: LocalStorage, state_store: SqliteStateStore, usage_ledger: SqliteUsageLedger
) -> AdapterRegistry:
    """Every local adapter, keyed exactly as `AdapterSelection`/`adapter_selection` name them."""
    registry = AdapterRegistry()
    registry.register("storage", "local", lambda ctx: storage)
    registry.register("state_store", "sqlite", lambda ctx: state_store)
    registry.register("usage_ledger", "sqlite", lambda ctx: usage_ledger)
    registry.register("clock", "system", lambda ctx: SystemClock())
    registry.register("event_publisher", "log", lambda ctx: LogEventPublisher())
    registry.register("ocr_engine", "tesseract", lambda ctx: TesseractOcr())
    registry.register("tracer", "noop", noop_tracer_factory)
    registry.register("tracer", "langfuse", langfuse_tracer_factory())
    registry.register("metadata_source", "openlibrary", openlibrary_factory())
    registry.register("llm", "deepseek", deepseek_provider_factory())
    registry.register("llm", "vertex", vertex_llm_factory())
    # AI-02 : Claude reste optionnel et passe par l'API Anthropic de Vertex
    # (`rawPredict`), pas par le point d'accès compatible OpenAI — d'où un adaptateur
    # distinct, enregistré sous son propre nom de fournisseur.
    registry.register("llm", "claude", vertex_claude_llm_factory(env=os.environ))
    registry.register("vision", "vertex", vertex_vision_factory())
    registry.register("pdf_reader", "pypdfium2", lambda ctx: Pypdfium2Reader())
    registry.register("image_processor", "pillow", lambda ctx: PillowImageProcessor())
    registry.register("extractor", "docling", lambda ctx: DoclingExtractor())
    return registry


def gcp_registry(
    *,
    runs_bucket: str,
    project_id: str,
    storage_client: object | None = None,
    firestore_client: object | None = None,
    publisher_client: object | None = None,
) -> AdapterRegistry:
    """Every GCP adapter (ARCH-03, ARCH-07), keyed as the `gcp` runtime names them.

    The clients are built here, not in the core (ARCH-01). They can be injected for
    tests against the emulators, which the standard `*_EMULATOR_HOST` variables make
    the real SDKs honour on their own.
    """
    from google.cloud.firestore import Client as FirestoreClient
    from google.cloud.pubsub_v1 import PublisherClient
    from google.cloud.storage import Client as StorageClient

    from delonghi.adapters.gcp.firestore_ledger import FirestoreUsageLedger
    from delonghi.adapters.gcp.firestore_state import FirestoreStateStore
    from delonghi.adapters.gcp.pubsub import PubsubEventPublisher
    from delonghi.adapters.gcp.storage import GcsStorage

    gcs = storage_client if storage_client is not None else StorageClient(project=project_id)
    db = firestore_client if firestore_client is not None else FirestoreClient(project=project_id)
    publisher = publisher_client if publisher_client is not None else PublisherClient()

    registry = AdapterRegistry()
    registry.register("storage", "gcs", lambda ctx: GcsStorage(gcs, runs_bucket))
    registry.register("state_store", "firestore", lambda ctx: FirestoreStateStore(db))
    registry.register("usage_ledger", "firestore", lambda ctx: FirestoreUsageLedger(db))
    registry.register(
        "event_publisher", "pubsub", lambda ctx: PubsubEventPublisher(publisher, project_id)
    )
    registry.register("clock", "system", lambda ctx: SystemClock())
    registry.register("ocr_engine", "tesseract", lambda ctx: TesseractOcr())
    registry.register("tracer", "noop", noop_tracer_factory)
    registry.register("tracer", "langfuse", langfuse_tracer_factory())
    registry.register("metadata_source", "openlibrary", openlibrary_factory())
    registry.register("llm", "deepseek", deepseek_provider_factory())
    registry.register("llm", "vertex", vertex_llm_factory())
    # AI-02 : Claude reste optionnel et passe par l'API Anthropic de Vertex
    # (`rawPredict`), pas par le point d'accès compatible OpenAI — d'où un adaptateur
    # distinct, enregistré sous son propre nom de fournisseur.
    registry.register("llm", "claude", vertex_claude_llm_factory(env=os.environ))
    registry.register("vision", "vertex", vertex_vision_factory())
    registry.register("pdf_reader", "pypdfium2", lambda ctx: Pypdfium2Reader())
    registry.register("image_processor", "pillow", lambda ctx: PillowImageProcessor())
    registry.register("extractor", "docling", lambda ctx: DoclingExtractor())
    return registry


@dataclass(frozen=True)
class GcpRuntime:
    """Everything a cloud entry point needs, assembled once per process (ARCH-07)."""

    config: PipelineConfig
    ports: Ports
    project_id: str
    runs_bucket: str


def gcp_runtime(
    *,
    config_path: Path | None = None,
    pricing_path: Path | None = None,
    steps_registered: bool = True,
) -> GcpRuntime:
    """Build the GCP `Ports` from the environment (ARCH-07, ARCH-32, CFG-06).

    Shared by the `api` image (`delonghi.api.main`) and the worker entry points, so
    both run the identical core with the identical adapters (GEN-11). Only
    identifiers come from the environment; secrets stay in Secret Manager.
    """
    project_id = _env("GOOGLE_CLOUD_PROJECT")
    runs_bucket = _env("DELONGHI_RUNS_BUCKET")

    config_file = config_path or _optional_path("DELONGHI_CONFIG", "default.yaml")
    pricing_file = pricing_path or _optional_path("DELONGHI_PRICING", "pricing.yaml")

    config = load_config_files(config_file) if config_file is not None else load_config()
    grid = load_pricing(pricing_file) if pricing_file is not None else None
    if grid is None:
        # SCH-03 depends on the grid: without it no `off_peak` job is ever deferred
        # and everything runs at peak price. Too costly to fail silently.
        _LOGGER.warning(
            "no pricing grid found (DELONGHI_PRICING unset and no config/pricing.yaml): "
            "off-peak scheduling is disabled and every job runs at peak price (SCH-03)"
        )
    registry = gcp_registry(runs_bucket=runs_bucket, project_id=project_id)
    ports = build_ports(config, registry, runtime="gcp", pricing_grid=grid)
    if steps_registered:
        register_all()
    return GcpRuntime(config=config, ports=ports, project_id=project_id, runs_bucket=runs_bucket)


def _env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise ConfigError(f"missing environment variable {name}")
    return value


def _optional_path(name: str, filename: str) -> Path | None:
    """The configured path, else `config/<filename>` of a source checkout, else nothing.

    In an image the package is installed into `site-packages`, so no path relative to
    this module reaches `config/`: the Dockerfiles set these variables explicitly and
    the checkout fallback only serves local runs.
    """
    configured = os.environ.get(name)
    if configured:
        return Path(configured)
    checkout = Path(__file__).resolve().parents[3] / "config" / filename
    return checkout if checkout.is_file() else None
