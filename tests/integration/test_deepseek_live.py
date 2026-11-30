"""Appel réel à DeepSeek. Lancé uniquement avec `pytest -m live` et `DEEPSEEK_API_KEY`."""

from __future__ import annotations

import os

import pytest
from pydantic import BaseModel

from delonghi.adapters.providers.deepseek import DeepSeekProvider, deepseek_provider_factory
from delonghi.core.config import load_config
from delonghi.core.container import BuildContext
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest
from tests.fakes import FakeClock, FakeTracer, FakeUsageLedger

pytestmark = pytest.mark.live


class Answer(BaseModel):
    capital: str


@pytest.mark.skipif(not os.environ.get("DEEPSEEK_API_KEY"), reason="DEEPSEEK_API_KEY not set")
def test_live_structured_call() -> None:
    """Vérifie AI-01, AI-04, AI-05, QA-06 : un appel réel minimal à DeepSeek avec sortie structurée (marqueur `live`)."""
    config = load_config()
    ledger = FakeUsageLedger()
    recorder = ModelCallRecorder(ledger=ledger, tracer=FakeTracer(), clock=FakeClock())
    provider = deepseek_provider_factory()(
        BuildContext(
            config=config,
            runtime="local",
            name="deepseek",
            recorder=recorder,
            model=config.models.light,
        )
    )
    assert isinstance(provider, DeepSeekProvider)

    response = provider.complete(
        LLMRequest(
            context=CallContext(slug="live-test-00000000", version=1, step="P3"),
            prompt_name="live_check",
            prompt_version="v1",
            messages=[
                ChatMessage(role="system", content='Answer in JSON: {"capital": "<city>"}'),
                ChatMessage(role="user", content="What is the capital of France?"),
            ],
            output_schema=Answer,
            max_tokens=50,
        )
    )

    assert isinstance(response.parsed, Answer)
    assert response.parsed.capital.lower().startswith("paris")
    assert ledger.entries
    assert ledger.entries[-1][1].output_tokens > 0
