"""Critère d'acceptation de P3 sur le corpus : titre, auteurs et ISBN (appels réels)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
import yaml

from delonghi.adapters.local.pdf_reader import Pypdfium2Reader
from delonghi.adapters.local.tesseract_ocr import TesseractOcr
from delonghi.adapters.providers.deepseek import deepseek_provider_factory
from delonghi.adapters.providers.openlibrary import openlibrary_factory
from delonghi.adapters.providers.vertex import vertex_vision_factory
from delonghi.core.artifacts import read_model
from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p0_ingest import ingest_pdf
from delonghi.core.steps.p1_preanalysis.step import PreanalysisStep
from delonghi.core.steps.p3_metadata import MetadataStep
from delonghi.core.text.normalize import normalize
from tests.fakes import fake_registry
from tests.plugins.golden import require_corpus

LABELS = Path(__file__).parent / "labels" / "p3_metadata.yaml"

pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not os.environ.get("DEEPSEEK_API_KEY"), reason="DEEPSEEK_API_KEY not set"),
    pytest.mark.skipif(
        not os.environ.get("GOOGLE_CLOUD_PROJECT"), reason="GOOGLE_CLOUD_PROJECT not set (vision)"
    ),
]


def test_p3_title_authors_isbn_on_corpus() -> None:
    """Vérifie P3-01, P3-03 : titre, auteurs et ISBN corrects sur le corpus (100 % natifs, 80 % scannés)."""
    if not LABELS.is_file():
        pytest.skip(
            f"reference labels missing: create {LABELS} (title, authors, isbn, scanned per PDF)"
        )
    labels = yaml.safe_load(LABELS.read_text(encoding="utf-8")) or {}
    registry = fake_registry()
    registry.register("pdf_reader", "pypdfium2", lambda ctx: Pypdfium2Reader())
    registry.register("ocr_engine", "tesseract", lambda ctx: TesseractOcr())
    registry.register("llm", "deepseek", deepseek_provider_factory())
    registry.register("vision", "vertex", vertex_vision_factory())
    registry.register("metadata_source", "openlibrary", openlibrary_factory())
    config = load_config()
    scores: dict[bool, list[bool]] = {True: [], False: []}
    for name, expected in labels.items():
        ports = build_ports(config, registry)
        book = ingest_pdf(
            require_corpus(name).read_bytes(),
            filename=name,
            owner_id="live",
            ports=ports,
            config=config,
        ).book
        for step in (PreanalysisStep(), MetadataStep()):
            step.run(
                StepContext(
                    slug=book.slug,
                    version=1,
                    step_id=step.id,
                    config=config,
                    ports=ports,
                    prompts=PromptRegistry.from_repository(),
                )
            )
        fields = read_model(
            ports.storage, f"runs/{book.slug}/v1/03_metadata/explicit.json", ExplicitMetadata
        ).fields
        title_ok = (
            normalize(str(fields["title"].value)) == normalize(expected["title"])
            if "title" in fields
            else False
        )
        authors = {
            normalize(str(a)) for a in (fields["authors"].value if "authors" in fields else [])
        }  # type: ignore[union-attr]
        authors_ok = authors == {normalize(a) for a in expected.get("authors", [])}
        isbn_ok = set(expected.get("isbn", [])) <= set(
            fields["isbn"].value if "isbn" in fields else []
        )  # type: ignore[arg-type]
        scores[bool(expected.get("scanned"))].append(title_ok and authors_ok and isbn_ok)
    if scores[False]:
        assert all(scores[False])
    if scores[True]:
        assert sum(scores[True]) / len(scores[True]) >= 0.8
