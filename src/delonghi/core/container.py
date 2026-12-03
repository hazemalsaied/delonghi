"""Assembly of the ports from the configuration (ARCH-32).

The core never imports an adapter. Entry points (CLI, API, worker, tests) fill an
`AdapterRegistry` with factories, keyed by port and adapter name; `build_ports` picks
the names from the configuration and the runtime, so changing adapter means changing
configuration, not the core.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, cast

from delonghi.core.config import ModelRole, ModelSpec, PipelineConfig
from delonghi.core.errors import ConfigError
from delonghi.core.model_calls import ModelCallRecorder, PricingFn, zero_pricing
from delonghi.core.models.base import CoreModel
from delonghi.core.ports import (
    Clock,
    EventPublisher,
    Extractor,
    ImageProcessor,
    LLMProvider,
    MetadataSource,
    OcrEngine,
    PdfReader,
    StateStore,
    Storage,
    Tracer,
    UsageLedger,
    VisionProvider,
)
from delonghi.core.pricing import PricingGrid, check_model_prices, pricing_function
from delonghi.core.usage import JsonlMirrorLedger

Runtime = Literal["local", "gcp"]
PortName = Literal[
    "storage",
    "state_store",
    "usage_ledger",
    "clock",
    "event_publisher",
    "ocr_engine",
    "tracer",
    "metadata_source",
    "llm",
    "vision",
    "pdf_reader",
    "image_processor",
    "extractor",
]

PORT_PROTOCOLS: dict[PortName, type] = {
    "storage": Storage,
    "state_store": StateStore,
    "usage_ledger": UsageLedger,
    "clock": Clock,
    "event_publisher": EventPublisher,
    "ocr_engine": OcrEngine,
    "tracer": Tracer,
    "metadata_source": MetadataSource,
    "llm": LLMProvider,
    "vision": VisionProvider,
    "pdf_reader": PdfReader,
    "image_processor": ImageProcessor,
    "extractor": Extractor,
}

# Infrastructure adapters per runtime (§4.2: local column / cloud column).
_INFRASTRUCTURE: dict[Runtime, dict[str, str]] = {
    "local": {
        "storage": "local",
        "state_store": "sqlite",
        "usage_ledger": "sqlite",
        "event_publisher": "log",
    },
    "gcp": {
        "storage": "gcs",
        "state_store": "firestore",
        "usage_ledger": "firestore",
        "event_publisher": "pubsub",
    },
}


class AdapterSelection(CoreModel):
    """Adapter name chosen for each port."""

    storage: str
    state_store: str
    usage_ledger: str
    event_publisher: str
    clock: str = "system"
    ocr_engine: str
    tracer: str
    metadata_sources: list[str]
    llm: dict[ModelRole, ModelSpec]
    vision: ModelSpec
    pdf_reader: str = "pypdfium2"
    image_processor: str = "pillow"
    extractor: str = "docling"


def adapter_selection(config: PipelineConfig, runtime: Runtime = "local") -> AdapterSelection:
    """Names derived from the runtime (infrastructure) and the pipeline configuration."""
    return AdapterSelection(
        **_INFRASTRUCTURE[runtime],
        ocr_engine=config.steps.extract.ocr.engine,
        tracer=config.observability.tracer,
        metadata_sources=list(config.steps.metadata.enrich),
        llm={"light": config.models.light, "strong": config.models.strong},
        vision=config.models.vision,
    )


@dataclass(frozen=True)
class BuildContext:
    """Given to each factory. `recorder` and `model` are set for `llm` and `vision`."""

    config: PipelineConfig
    runtime: Runtime
    name: str
    recorder: ModelCallRecorder | None = None
    model: ModelSpec | None = None


Factory = Callable[[BuildContext], object]


class AdapterRegistry:
    def __init__(self) -> None:
        self._factories: dict[tuple[PortName, str], Factory] = {}

    def register(self, port: PortName, name: str, factory: Factory) -> None:
        self._factories[(port, name)] = factory

    def available(self, port: PortName) -> list[str]:
        return sorted(name for (p, name) in self._factories if p == port)

    def create(self, port: PortName, context: BuildContext) -> object:
        factory = self._factories.get((port, context.name))
        if factory is None:
            raise ConfigError(
                f"no '{context.name}' adapter registered for port '{port}' "
                f"(available: {', '.join(self.available(port)) or 'none'})",
                code="UNKNOWN_ADAPTER",
            )
        adapter = factory(context)
        protocol = PORT_PROTOCOLS[port]
        if not isinstance(adapter, protocol):
            raise ConfigError(
                f"adapter '{context.name}' for port '{port}' does not implement {protocol.__name__}",
                code="INVALID_ADAPTER",
            )
        return adapter


@dataclass(frozen=True)
class Ports:
    storage: Storage
    state_store: StateStore
    usage_ledger: UsageLedger
    clock: Clock
    event_publisher: EventPublisher
    ocr_engine: OcrEngine
    tracer: Tracer
    metadata_sources: list[MetadataSource]
    llm: dict[ModelRole, LLMProvider]
    vision: VisionProvider
    recorder: ModelCallRecorder
    pdf_reader: PdfReader
    image_processor: ImageProcessor
    extractor: Extractor
    pricing_grid: PricingGrid | None = None


def build_ports(
    config: PipelineConfig,
    registry: AdapterRegistry,
    *,
    runtime: Runtime = "local",
    selection: AdapterSelection | None = None,
    pricing: PricingFn | None = None,
    pricing_grid: PricingGrid | None = None,
) -> Ports:
    """Assemble the ports. With `pricing_grid`, every configured model must have known
    input/output prices (checked before any call) and costs come from the grid (USE-02).
    The usage ledger is always mirrored to `usage.jsonl` (USE-04).
    """
    chosen = selection or adapter_selection(config, runtime)
    if pricing_grid is not None:
        for spec in [*chosen.llm.values(), chosen.vision]:
            check_model_prices(pricing_grid, spec.provider, spec.model)
        pricing = pricing or pricing_function(pricing_grid)

    def make(
        port: PortName,
        name: str,
        recorder: ModelCallRecorder | None = None,
        model: ModelSpec | None = None,
    ) -> object:
        context = BuildContext(config, runtime, name, recorder, model)
        return registry.create(port, context)

    clock = cast(Clock, make("clock", chosen.clock))
    tracer = cast(Tracer, make("tracer", chosen.tracer))
    storage = cast(Storage, make("storage", chosen.storage))
    ledger = JsonlMirrorLedger(
        cast(UsageLedger, make("usage_ledger", chosen.usage_ledger)), storage
    )
    recorder = ModelCallRecorder(
        ledger=ledger, tracer=tracer, clock=clock, pricing=pricing or zero_pricing
    )

    llm = {
        role: cast(LLMProvider, make("llm", spec.provider, recorder=recorder, model=spec))
        for role, spec in chosen.llm.items()
    }
    vision = cast(
        VisionProvider,
        make("vision", chosen.vision.provider, recorder=recorder, model=chosen.vision),
    )
    return Ports(
        storage=storage,
        state_store=cast(StateStore, make("state_store", chosen.state_store)),
        usage_ledger=ledger,
        clock=clock,
        event_publisher=cast(EventPublisher, make("event_publisher", chosen.event_publisher)),
        ocr_engine=cast(OcrEngine, make("ocr_engine", chosen.ocr_engine)),
        tracer=tracer,
        metadata_sources=[
            cast(MetadataSource, make("metadata_source", name)) for name in chosen.metadata_sources
        ],
        llm=llm,
        vision=vision,
        recorder=recorder,
        pdf_reader=cast(PdfReader, make("pdf_reader", chosen.pdf_reader)),
        image_processor=cast(ImageProcessor, make("image_processor", chosen.image_processor)),
        extractor=cast(Extractor, make("extractor", chosen.extractor)),
        pricing_grid=pricing_grid,
    )
