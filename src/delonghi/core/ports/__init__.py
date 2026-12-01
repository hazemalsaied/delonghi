"""Ports of the core (SPEC §4.2, ARCH-20 to ARCH-29).

The core talks to the outside world only through these typed protocols.
Adapters live in `delonghi.adapters`, in-memory fakes in `tests/fakes` (ARCH-30).
"""

from delonghi.core.models.usage import UnitPrices
from delonghi.core.ports.calls import CallContext, Pricing, TokenUsage
from delonghi.core.ports.clock import Clock
from delonghi.core.ports.events import Event, EventPublisher
from delonghi.core.ports.extractor import Extractor, OcrMode
from delonghi.core.ports.image import ImageProcessor
from delonghi.core.ports.llm import ChatMessage, LLMProvider, LLMRequest, LLMResponse
from delonghi.core.ports.metadata_source import ExternalRecord, MetadataQuery, MetadataSource
from delonghi.core.ports.ocr import OcrEngine, OcrResult, OcrWord
from delonghi.core.ports.pdf import PdfDocument, PdfOutlineItem, PdfPageInfo, PdfReader
from delonghi.core.ports.state_store import StateStore
from delonghi.core.ports.storage import ArtifactInfo, Storage, check_logical_path
from delonghi.core.ports.tracer import GenerationEnd, GenerationHandle, GenerationStart, Tracer
from delonghi.core.ports.usage_ledger import UsageLedger
from delonghi.core.ports.vision import VisionProvider, VisionRequest, VisionResponse

__all__ = [
    "ArtifactInfo",
    "CallContext",
    "ChatMessage",
    "Clock",
    "Event",
    "EventPublisher",
    "ExternalRecord",
    "Extractor",
    "GenerationEnd",
    "GenerationHandle",
    "GenerationStart",
    "ImageProcessor",
    "LLMProvider",
    "LLMRequest",
    "LLMResponse",
    "MetadataQuery",
    "MetadataSource",
    "OcrEngine",
    "OcrMode",
    "OcrResult",
    "OcrWord",
    "PdfDocument",
    "PdfOutlineItem",
    "PdfPageInfo",
    "PdfReader",
    "Pricing",
    "StateStore",
    "Storage",
    "TokenUsage",
    "Tracer",
    "UnitPrices",
    "UsageLedger",
    "VisionProvider",
    "VisionRequest",
    "VisionResponse",
    "check_logical_path",
]
