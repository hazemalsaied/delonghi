"""Production `AdapterRegistry` for the local runtime (ARCH-32).

`storage`/`state_store`/`usage_ledger` wrap the instances the CLI already built (one
SQLite connection per run, not a second one opened through the registry); every other
port is a fresh adapter. Only the local runtime is wired here — GCP adapters come with
the Cloud Run tickets.
"""

from __future__ import annotations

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
from delonghi.core.container import AdapterRegistry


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
    registry.register("vision", "vertex", vertex_vision_factory())
    registry.register("pdf_reader", "pypdfium2", lambda ctx: Pypdfium2Reader())
    registry.register("image_processor", "pillow", lambda ctx: PillowImageProcessor())
    registry.register("extractor", "docling", lambda ctx: DoclingExtractor())
    return registry
