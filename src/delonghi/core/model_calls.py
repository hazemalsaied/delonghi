"""Instrumentation shared by every `LLMProvider` and `VisionProvider` adapter (ARCH-31).

An adapter wraps its provider call in `ModelCallRecorder.call(...)` and fills the yielded
`ModelCall` with the tokens and output. On exit the recorder writes the `UsageRecord`
to the `UsageLedger` (USE-01, USE-07 on error) and closes the tracer generation with the
same cost and the ledger record id (OBS-06, OBS-07, OBS-14).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime

from pydantic import JsonValue

from delonghi.core.models import CallStatus, PricingWindow, UsageRecord
from delonghi.core.models.usage import UnitPrices
from delonghi.core.ports.calls import CallContext, Pricing, TokenUsage
from delonghi.core.ports.clock import Clock
from delonghi.core.ports.tracer import GenerationEnd, GenerationHandle, GenerationStart, Tracer
from delonghi.core.ports.usage_ledger import UsageLedger

PricingFn = Callable[[str, str, TokenUsage, datetime], Pricing]
"""`(provider, model, usage, call start) -> Pricing`. The real grid comes with T-009."""


def zero_pricing(provider: str, model: str, usage: TokenUsage, at: datetime) -> Pricing:
    """Placeholder pricing: flat window, no cost."""
    return Pricing(window=PricingWindow.FLAT, unit_prices=UnitPrices(), cost_usd=0.0)


class ModelCall:
    """Filled by the adapter during the call."""

    def __init__(self) -> None:
        self.usage = TokenUsage()
        self.output: JsonValue = None
        self.usage_record_id: str | None = None


class ModelCallRecorder:
    def __init__(
        self,
        *,
        ledger: UsageLedger,
        tracer: Tracer,
        clock: Clock,
        pricing: PricingFn = zero_pricing,
    ) -> None:
        self.ledger = ledger
        self.tracer = tracer
        self.clock = clock
        self.pricing = pricing

    @contextmanager
    def call(
        self,
        *,
        context: CallContext,
        provider: str,
        model: str,
        prompt_name: str,
        prompt_version: str,
        input: JsonValue,
        parameters: dict[str, JsonValue] | None = None,
        metadata: Mapping[str, JsonValue] | None = None,
    ) -> Iterator[ModelCall]:
        start = GenerationStart(
            name=prompt_name,
            provider=provider,
            model=model,
            parameters=parameters or {},
            input=input,
            metadata={
                "prompt_name": prompt_name,
                "prompt_version": prompt_version,
                **(metadata or {}),
            },
        )
        started_at = self.clock.now()
        call = ModelCall()
        with self.tracer.generation(start) as generation:
            try:
                yield call
            except Exception as exc:
                self._finish(generation, call, context, start, prompt_version, started_at, exc)
                raise
            self._finish(generation, call, context, start, prompt_version, started_at, None)

    def _finish(
        self,
        generation: GenerationHandle,
        call: ModelCall,
        context: CallContext,
        start: GenerationStart,
        prompt_version: str,
        started_at: datetime,
        error: Exception | None,
    ) -> None:
        latency_ms = max(0, round((self.clock.now() - started_at).total_seconds() * 1000))
        pricing_error: Exception | None = None
        try:
            pricing = self.pricing(start.provider, start.model, call.usage, started_at)
        except Exception as exc:  # the call happened: record it anyway (GEN-16, USE-07)
            pricing_error = exc
            pricing = zero_pricing(start.provider, start.model, call.usage, started_at)
        status = CallStatus.OK if error is None and pricing_error is None else CallStatus.ERROR
        record = UsageRecord(
            slug=context.slug,
            version=context.version,
            step=context.step,
            unit_id=context.unit_id,
            provider=start.provider,
            model=start.model,
            input_tokens=call.usage.input_tokens,
            cached_input_tokens=call.usage.cached_input_tokens,
            output_tokens=call.usage.output_tokens,
            estimated=call.usage.estimated,
            pages=call.usage.pages,
            pricing_window=pricing.window,
            unit_prices=pricing.unit_prices,
            cost_usd=pricing.cost_usd,
            latency_ms=latency_ms,
            prompt_version=prompt_version,
            status=status,
            timestamp=started_at,
        )
        call.usage_record_id = self.ledger.record(record)
        generation.end(
            GenerationEnd(
                output=call.output,
                usage=call.usage,
                cost_usd=pricing.cost_usd,
                pricing_window=pricing.window,
                latency_ms=latency_ms,
                status=status,
                error=None
                if error is None and pricing_error is None
                else str(error or pricing_error),
                usage_record_id=call.usage_record_id,
            )
        )
        if pricing_error is not None and error is None:
            raise pricing_error
