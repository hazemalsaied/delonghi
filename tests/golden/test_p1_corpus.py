"""Critère d'acceptation de P1 sur le corpus : précision ≥ 90 % sur `cover`, `toc`, `metadata` (appels réels)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

from delonghi.adapters.local.pdf_reader import Pypdfium2Reader
from delonghi.adapters.local.tesseract_ocr import TesseractOcr
from delonghi.adapters.providers.deepseek import deepseek_provider_factory
from delonghi.adapters.providers.vertex import vertex_vision_factory
from delonghi.core.artifacts import read_model
from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.models.preanalysis import PageClass, PreanalysisResult
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p0_ingest import ingest_pdf
from delonghi.core.steps.p1_preanalysis.step import PreanalysisStep
from tests.fakes import fake_registry
from tests.plugins.golden import require_corpus

LABELS = Path(__file__).parent / "labels" / "p1_pages.yaml"
CLASSES = (PageClass.COVER, PageClass.TOC, PageClass.METADATA)
MIN_PRECISION = 0.9

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.environ.get("DEEPSEEK_API_KEY"), reason="DEEPSEEK_API_KEY not set"),
    pytest.mark.skipif(
        not os.environ.get("GOOGLE_CLOUD_PROJECT"), reason="GOOGLE_CLOUD_PROJECT not set (vision)"
    ),
]


def _labels() -> dict[str, dict[str, list[int]]]:
    if not LABELS.is_file():
        pytest.skip(
            f"reference labels missing: create {LABELS} (pages per class and per corpus PDF)"
        )
    data = yaml.safe_load(LABELS.read_text(encoding="utf-8")) or {}
    return {name: entry for name, entry in data.items() if entry}


def test_p1_precision_on_corpus() -> None:
    """Vérifie P1-03, P1-06 : précision d'au moins 90 % sur les classes `cover`, `toc` et `metadata` du corpus."""
    labels = _labels()
    registry = fake_registry()
    registry.register("pdf_reader", "pypdfium2", lambda ctx: Pypdfium2Reader())
    registry.register("ocr_engine", "tesseract", lambda ctx: TesseractOcr())
    registry.register("llm", "deepseek", deepseek_provider_factory())
    registry.register("vision", "vertex", vertex_vision_factory())
    config = load_config()
    true_positives = predicted = 0
    for name, expected in labels.items():
        ports = build_ports(config, registry)
        book = ingest_pdf(
            require_corpus(name).read_bytes(),
            filename=name,
            owner_id="live",
            ports=ports,
            config=config,
        ).book
        ctx = StepContext(
            slug=book.slug,
            version=1,
            step_id="P1",
            config=config,
            ports=ports,
            prompts=PromptRegistry.from_repository(),
        )
        PreanalysisStep().run(ctx)
        result = read_model(ports.storage, ctx.artifact("pages.json"), PreanalysisResult)
        for label in CLASSES:
            found = set(result.pages_with(label))
            truth = set(expected.get(label.value, []))
            predicted += len(found)
            true_positives += len(found & truth)
    assert predicted > 0
    assert true_positives / predicted >= MIN_PRECISION
