"""An `AdapterRegistry` whose adapters are all fakes, under the production adapter names."""

from __future__ import annotations

from delonghi.core.container import AdapterRegistry, BuildContext
from delonghi.core.model_calls import ModelCallRecorder
from tests.fakes.infrastructure import (
    FakeClock,
    FakeEventPublisher,
    FakeExtractor,
    FakeImageProcessor,
    FakeMetadataSource,
    FakeOcrEngine,
    FakePdfReader,
    FakeStateStore,
    FakeStorage,
    FakeUsageLedger,
)
from tests.fakes.providers import FakeLLMProvider, FakeVisionProvider
from tests.fakes.tracer import FakeTracer

LLM_PROVIDERS = ("deepseek", "gemini", "claude")
VISION_PROVIDERS = ("vertex", "gemini")


def _recorder(ctx: BuildContext) -> ModelCallRecorder:
    assert ctx.recorder is not None
    return ctx.recorder


def _model(ctx: BuildContext) -> str:
    assert ctx.model is not None
    return ctx.model.model


def fake_registry() -> AdapterRegistry:
    registry = AdapterRegistry()
    for name in ("local", "gcs"):
        registry.register("storage", name, lambda ctx: FakeStorage())
    for name in ("sqlite", "firestore"):
        registry.register("state_store", name, lambda ctx: FakeStateStore())
        registry.register("usage_ledger", name, lambda ctx: FakeUsageLedger())
    for name in ("log", "pubsub"):
        registry.register("event_publisher", name, lambda ctx: FakeEventPublisher())
    registry.register("clock", "system", lambda ctx: FakeClock())
    registry.register("ocr_engine", "tesseract", lambda ctx: FakeOcrEngine())
    registry.register("pdf_reader", "pypdfium2", lambda ctx: FakePdfReader())
    registry.register("image_processor", "pillow", lambda ctx: FakeImageProcessor())
    registry.register("extractor", "docling", lambda ctx: FakeExtractor())
    for name in ("langfuse", "noop"):
        registry.register("tracer", name, lambda ctx: FakeTracer())
    for name in ("openlibrary", "googlebooks"):
        registry.register("metadata_source", name, lambda ctx: FakeMetadataSource(name=ctx.name))
    for name in LLM_PROVIDERS:
        registry.register(
            "llm",
            name,
            lambda ctx: FakeLLMProvider(_recorder(ctx), provider=ctx.name, model=_model(ctx)),
        )
    for name in VISION_PROVIDERS:
        registry.register(
            "vision",
            name,
            lambda ctx: FakeVisionProvider(_recorder(ctx), provider=ctx.name, model=_model(ctx)),
        )
    return registry
