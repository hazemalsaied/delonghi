"""`Tracer` port: session / trace / span / generation hierarchy (ARCH-29, OBS-04)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager
from typing import Protocol, runtime_checkable

from pydantic import Field as PydanticField
from pydantic import JsonValue

from delonghi.core.models.base import CoreModel
from delonghi.core.models.enums import CallStatus, PricingWindow
from delonghi.core.models.usage import NonNegativeFloat
from delonghi.core.ports.calls import TokenUsage


class GenerationStart(CoreModel):
    """Opening of a generation (OBS-06). `input` never holds an image (OBS-11)."""

    name: str
    provider: str
    model: str
    parameters: dict[str, JsonValue] = PydanticField(default_factory=dict)
    input: JsonValue = None
    metadata: dict[str, JsonValue] = PydanticField(default_factory=dict)


class GenerationEnd(CoreModel):
    """Closing of a generation. `cost_usd` is the ledger's (OBS-07)."""

    output: JsonValue = None
    usage: TokenUsage
    cost_usd: NonNegativeFloat
    pricing_window: PricingWindow
    latency_ms: int = PydanticField(ge=0)
    status: CallStatus
    error: str | None = None
    usage_record_id: str | None = None


@runtime_checkable
class GenerationHandle(Protocol):
    def end(self, end: GenerationEnd) -> None: ...


@runtime_checkable
class Tracer(Protocol):
    """Obligations of every adapter (T-010):

    - never propagate its own errors: log a `warning` and carry on (OBS-13);
    - apply `capture_io` itself: with `metadata_only`, drop `input` and `output` (OBS-11);
    - apply `sample_rate` (OBS-17).
    """

    def session(
        self, session_id: str, *, user_id: str | None = None
    ) -> AbstractContextManager[None]: ...

    def trace(
        self,
        name: str,
        *,
        tags: Sequence[str] = (),
        metadata: Mapping[str, JsonValue] | None = None,
    ) -> AbstractContextManager[None]: ...

    def span(
        self, name: str, *, metadata: Mapping[str, JsonValue] | None = None
    ) -> AbstractContextManager[None]: ...

    def generation(self, start: GenerationStart) -> AbstractContextManager[GenerationHandle]: ...

    def flush(self) -> None: ...
