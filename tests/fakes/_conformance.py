"""Static check (mypy) that every fake implements its port (ARCH-30).

Never executed at runtime: mypy alone validates these assignments.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from delonghi.core.model_calls import ModelCallRecorder
    from delonghi.core.ports import (
        Clock,
        EventPublisher,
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
    from tests.fakes import (
        FakeClock,
        FakeEventPublisher,
        FakeImageProcessor,
        FakeLLMProvider,
        FakeMetadataSource,
        FakeOcrEngine,
        FakePdfReader,
        FakeStateStore,
        FakeStorage,
        FakeTracer,
        FakeUsageLedger,
        FakeVisionProvider,
    )

    def _check(recorder: ModelCallRecorder) -> None:
        _storage: Storage = FakeStorage()
        _state: StateStore = FakeStateStore()
        _llm: LLMProvider = FakeLLMProvider(recorder)
        _vision: VisionProvider = FakeVisionProvider(recorder)
        _ocr: OcrEngine = FakeOcrEngine()
        _metadata: MetadataSource = FakeMetadataSource()
        _ledger: UsageLedger = FakeUsageLedger()
        _clock: Clock = FakeClock()
        _events: EventPublisher = FakeEventPublisher()
        _tracer: Tracer = FakeTracer()
        _pdf: PdfReader = FakePdfReader()
        _images: ImageProcessor = FakeImageProcessor()
