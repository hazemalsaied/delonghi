"""Appels réels à Vertex AI. Lancés uniquement avec `pytest -m live`, un projet et des identifiants ADC."""

from __future__ import annotations

import os
import struct
import zlib

import pytest

from delonghi.adapters.providers.vertex import VertexVisionProvider, vertex_vision_factory
from delonghi.core.config import load_config
from delonghi.core.container import BuildContext
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.ports import CallContext, VisionRequest
from tests.fakes import FakeClock, FakeTracer, FakeUsageLedger

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not os.environ.get("GOOGLE_CLOUD_PROJECT"), reason="GOOGLE_CLOUD_PROJECT not set"
    ),
]


def _white_png(width: int = 64, height: int = 32) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    raw = b"".join(b"\x00" + b"\xff" * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )


@pytest.mark.parametrize("model", ["deepseek-v4.1-flash-maas", "google/gemini-3.8-flash"])
def test_live_vision_call(model: str) -> None:
    """Vérifie AI-02, QA-06 : appel réel au modèle de vision par défaut et à Gemini, avec une image (marqueur `live`)."""
    config = load_config(
        {"models": {"vision": {"provider": "vertex", "model": model, "region": "global"}}}
    )
    ledger = FakeUsageLedger()
    recorder = ModelCallRecorder(ledger=ledger, tracer=FakeTracer(), clock=FakeClock())
    provider = vertex_vision_factory()(
        BuildContext(
            config=config,
            runtime="local",
            name="vertex",
            recorder=recorder,
            model=config.models.vision,
        )
    )
    assert isinstance(provider, VertexVisionProvider)

    response = provider.analyze(
        VisionRequest(
            context=CallContext(slug="live-test-00000000", version=1, step="P5"),
            prompt_name="live_check",
            prompt_version="v1",
            prompt="Is this image blank? Answer with one word.",
            image=_white_png(),
            page_index=1,
        )
    )

    assert response.text.strip()
    assert ledger.entries[-1][1].pages == 1
