"""Test réel vers Langfuse Cloud (région Europe). Lancé uniquement avec `pytest -m live`."""

from __future__ import annotations

import os

import pytest

from delonghi.adapters.providers.langfuse_tracer import LangfuseTracer, langfuse_tracer_factory
from delonghi.core.config import load_config
from delonghi.core.container import BuildContext
from delonghi.core.models import CallStatus, PricingWindow
from delonghi.core.ports import GenerationEnd, GenerationStart, TokenUsage

pytestmark = pytest.mark.live


@pytest.mark.skipif(
    not (os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY")),
    reason="LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY not set",
)
def test_live_trace_is_sent_to_langfuse() -> None:
    """Vérifie OBS-02, OBS-04 : une trace réelle (session, trace, span, génération) est envoyée à Langfuse."""
    config = load_config()
    tracer = langfuse_tracer_factory()(
        BuildContext(config=config, runtime="local", name="langfuse")
    )
    assert isinstance(tracer, LangfuseTracer)

    with (
        tracer.session("live-test-00000000/v1", user_id="live"),
        tracer.trace("P9_summarize", tags=["step:P9", "mode:local"]),
        tracer.span("unit:live"),
        tracer.generation(
            GenerationStart(name="live_check", provider="none", model="none", input="ping")
        ) as generation,
    ):
        generation.end(
            GenerationEnd(
                output="pong",
                usage=TokenUsage(input_tokens=1, output_tokens=1),
                cost_usd=0.0,
                pricing_window=PricingWindow.FLAT,
                latency_ms=1,
                status=CallStatus.OK,
            )
        )
    tracer.flush()
