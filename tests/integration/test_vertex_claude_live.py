"""Appel réel à Claude sur Vertex AI (API Messages, `rawPredict`). Marqueur `live` uniquement."""

from __future__ import annotations

import os

import pytest

from delonghi.adapters.providers.vertex_claude import (
    VertexClaudeProvider,
    vertex_claude_llm_factory,
)
from delonghi.core.config import load_config
from delonghi.core.container import BuildContext
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest
from tests.fakes import FakeClock, FakeTracer, FakeUsageLedger

MODEL = os.environ.get("DELONGHI_CLAUDE_MODEL")
REGION = os.environ.get("DELONGHI_CLAUDE_REGION")

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not (os.environ.get("GOOGLE_CLOUD_PROJECT") and MODEL and REGION),
        reason="GOOGLE_CLOUD_PROJECT, DELONGHI_CLAUDE_MODEL or DELONGHI_CLAUDE_REGION not set",
    ),
]


def test_live_claude_text_call() -> None:
    """Vérifie AI-02, AI-03, AI-05, QA-06 : appel réel à Claude sur Vertex AI (texte, champ `system`, `max_tokens`) avec les tokens relevés.

    Pour le faire tourner : des identifiants ADC (`gcloud auth application-default login`) sur un
    projet où l'API Vertex AI est activée et où le modèle Claude est accepté (Model Garden,
    « Enable » côté Anthropic), `GOOGLE_CLOUD_PROJECT`, puis l'identifiant exact du modèle dans
    `DELONGHI_CLAUDE_MODEL` et sa région dans `DELONGHI_CLAUDE_REGION` (les identifiants publiés
    varient selon le millésime : aucun n'est écrit en dur, ici comme dans l'adaptateur).
    """
    config = load_config(
        {"models": {"strong": {"provider": "claude", "model": MODEL, "region": REGION}}}
    )
    ledger = FakeUsageLedger()
    recorder = ModelCallRecorder(ledger=ledger, tracer=FakeTracer(), clock=FakeClock())
    provider = vertex_claude_llm_factory()(
        BuildContext(
            config=config,
            runtime="local",
            name="claude",
            recorder=recorder,
            model=config.models.strong,
        )
    )
    assert isinstance(provider, VertexClaudeProvider)

    response = provider.complete(
        LLMRequest(
            context=CallContext(slug="live-test-00000000", version=1, step="P9"),
            prompt_name="live_check",
            prompt_version="v1",
            messages=[
                ChatMessage(role="system", content="Answer with one word."),
                ChatMessage(role="user", content="Is the sky blue?"),
            ],
            max_tokens=16,
        )
    )

    assert response.text.strip()
    record = ledger.entries[-1][1]
    assert record.input_tokens > 0 and record.output_tokens > 0
    assert record.estimated is False
