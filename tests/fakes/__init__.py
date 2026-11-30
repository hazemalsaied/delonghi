"""In-memory fakes of every port (ARCH-30)."""

from tests.fakes.infrastructure import (
    DEFAULT_NOW,
    FakeClock,
    FakeEventPublisher,
    FakeMetadataSource,
    FakeOcrEngine,
    FakePage,
    FakePdf,
    FakePdfReader,
    FakeStateStore,
    FakeStorage,
    FakeUsageLedger,
)
from tests.fakes.providers import FakeLLMProvider, FakeVisionProvider, ScriptedReply
from tests.fakes.registry import fake_registry
from tests.fakes.tracer import FakeGeneration, FakeTracer

__all__ = [
    "DEFAULT_NOW",
    "FakeClock",
    "FakeEventPublisher",
    "FakeGeneration",
    "FakeLLMProvider",
    "FakeMetadataSource",
    "FakeOcrEngine",
    "FakePage",
    "FakePdf",
    "FakePdfReader",
    "FakeStateStore",
    "FakeStorage",
    "FakeTracer",
    "FakeUsageLedger",
    "FakeVisionProvider",
    "ScriptedReply",
    "fake_registry",
]
