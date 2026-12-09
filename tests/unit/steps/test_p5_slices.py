"""Tests du découpage de l'étape P5 en tranches de pages (ARCH-43).

Le seuil de découpage vit dans la configuration de l'étape `extract`
(`steps.extract.max_pages_per_slice`, 300 par défaut). Au-delà du seuil, le document est
extrait par tranches de la taille du seuil, puis les tranches sont fusionnées : le
résultat persisté doit être identique à celui d'une extraction en une passe.
"""

from __future__ import annotations

from itertools import pairwise
from typing import Any

import pytest

from delonghi.core import paths
from delonghi.core.config import load_config
from delonghi.core.container import Ports
from delonghi.core.errors import OcrError
from delonghi.core.models import ExtractedPage, PageText, StepStatus
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p5_extract import ExtractStep
from tests.fakes import FakeExtractor, FakePage, FakePdf, FakeVisionProvider
from tests.unit.steps.test_p5_extract import SLUG, _docling, _page, _pages_jsonl, _setup

VISION_MODEL = "deepseek-v4.1-flash-maas"

DOCLING_PATH = paths.step_file(SLUG, 1, "P5", "docling.json")
PAGES_PATH = paths.step_file(SLUG, 1, "P5", "pages.jsonl")


def _document(page_count: int, **overrides: dict[int, Any]) -> list[ExtractedPage]:
    """A `page_count`-page document; `overrides` sets a field on a given page index."""
    pages: list[ExtractedPage] = []
    for index in range(1, page_count + 1):
        kwargs = {field: values[index] for field, values in overrides.items() if index in values}
        pages.append(_page(index, **kwargs))
    return pages


def _slices(threshold: int | None) -> dict[str, Any]:
    """Configuration layer setting the P5 slice threshold (`None` keeps the default)."""
    if threshold is None:
        return {}
    return {"steps": {"extract": {"max_pages_per_slice": threshold}}}


def _world(
    pages: list[ExtractedPage], *, threshold: int
) -> tuple[StepContext, Ports, FakeExtractor]:
    """Le monde de test d'un document de `len(pages)` pages, seuil de tranche `threshold`.

    Le faux PDF porte autant de pages que le document : P5 prend le nombre de pages du
    PDF, donc un faux d'une page ferait tenir n'importe quel document en une seule
    tranche — et un test d'échec de tranche passerait sans qu'aucune tranche existe.
    """
    return _setup(
        pages,
        config_layer=_slices(threshold),
        pdf=FakePdf(pages=[FakePage() for _ in pages]),
    )


def _run(
    page_count: int,
    *,
    threshold: int | None = None,
    config_layer: dict[str, Any] | None = None,
    pages: list[ExtractedPage] | None = None,
) -> tuple[StepContext, Ports, FakeExtractor]:
    layer = _slices(threshold)
    if config_layer is not None:
        layer = _merge(layer, config_layer)
    extracted = pages or _document(page_count)
    ctx, ports, extractor = _setup(
        extracted,
        config_layer=layer,
        # Le nombre de pages vient du PDF : le faux en porte donc autant que le document.
        pdf=FakePdf(pages=[FakePage() for _ in range(len(extracted))]),
    )
    ExtractStep().run(ctx)
    return ctx, ports, extractor


def _merge(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in extra.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _vision(ctx: StepContext) -> FakeVisionProvider:
    vision = ctx.ports.vision
    assert isinstance(vision, FakeVisionProvider)
    return vision


# --- découpage : nombre de tranches, contiguïté, recouvrement ------------------------------------


def test_document_above_the_threshold_is_extracted_in_several_contiguous_slices() -> None:
    """Vérifie ARCH-43 : un document de plus de 300 pages est extrait en plusieurs appels au port, sur des plages contiguës et sans recouvrement."""
    _ctx, _ports, extractor = _run(320)

    assert len(extractor.calls) > 1
    ranges = extractor.ranges
    assert all(r is not None for r in ranges)
    bounds = [r for r in ranges if r is not None]
    assert bounds[0][0] == 1
    assert bounds[-1][1] == 320
    for (_, previous_last), (next_first, _) in pairwise(bounds):
        assert next_first == previous_last + 1
    assert bounds == [(1, 300), (301, 320)]


def test_sliced_extraction_produces_the_same_artifacts_as_a_single_pass() -> None:
    """Vérifie ARCH-43 : le résultat fusionné de l'extraction par tranches est identique, octet pour octet, à celui d'une extraction en une passe."""
    pages = _document(320)

    _ctx, sliced, _extractor = _run(320, threshold=300, pages=pages)
    _ctx2, single, single_extractor = _run(320, threshold=400, pages=pages)

    assert len(single_extractor.calls) == 1
    assert sliced.storage.read(DOCLING_PATH) == single.storage.read(DOCLING_PATH)
    assert sliced.storage.read(PAGES_PATH) == single.storage.read(PAGES_PATH)


def test_document_at_the_threshold_stays_a_single_pass_without_a_range() -> None:
    """Vérifie ARCH-43 : un document de 300 pages exactement (borne) reste extrait en un seul appel, sans plage de pages."""
    _ctx, _ports, extractor = _run(300)

    assert len(extractor.calls) == 1
    assert extractor.ranges == [None]


def test_document_just_above_the_threshold_is_sliced() -> None:
    """Vérifie ARCH-43 : un document de 301 pages (première valeur au-dessus de la borne) est découpé en deux tranches."""
    _ctx, _ports, extractor = _run(301)

    assert extractor.ranges == [(1, 300), (301, 301)]


def test_short_document_is_extracted_in_a_single_pass_without_a_range() -> None:
    """Vérifie ARCH-43 : un document court reste extrait en un seul appel sans plage de pages (non-régression du contrat du port)."""
    _ctx, _ports, extractor = _run(3)

    assert len(extractor.calls) == 1
    assert extractor.ranges == [None]


# --- numérotation des pages à la jointure --------------------------------------------------------


def test_page_numbering_is_continuous_across_the_slice_boundary() -> None:
    """Vérifie ARCH-43 : la numérotation des pages reste celle du document après fusion ; la première page de la deuxième tranche porte l'index 301, pas 1."""
    _ctx, ports, extractor = _run(320)

    assert len(extractor.ranges) > 1
    entries = _pages_jsonl(ports)
    assert [e.index for e in entries] == list(range(1, 321))
    boundary = _by_index(entries)[301]
    assert "Corps de la page 301." in boundary.text


def test_merged_blocks_keep_the_document_page_number() -> None:
    """Vérifie ARCH-43 : dans `docling.json`, les blocs d'une page de la deuxième tranche portent le numéro de page du document (301), pas celui de la tranche."""
    _ctx, ports, extractor = _run(320)

    assert len(extractor.ranges) > 1
    stored = {p.index: p for p in _docling(ports).pages}
    assert sorted(stored) == list(range(1, 321))
    assert [b.page for b in stored[301].blocks] == [301]
    assert [b.page for b in stored[320].blocks] == [320]


# --- seuil configurable -------------------------------------------------------------------------


def test_slice_threshold_comes_from_the_configuration() -> None:
    """Vérifie ARCH-43 : avec un seuil abaissé à 2 pages, un document de 5 pages est découpé en tranches de 2 pages (le seuil n'est pas codé en dur)."""
    _ctx, ports, extractor = _run(5, threshold=2)

    assert extractor.ranges == [(1, 2), (3, 4), (5, 5)]
    assert [e.index for e in _pages_jsonl(ports)] == [1, 2, 3, 4, 5]


def test_lowered_threshold_still_produces_the_single_pass_result() -> None:
    """Vérifie ARCH-43 : avec un seuil abaissé, le résultat fusionné reste identique à celui d'une extraction en une passe."""
    pages = _document(5)

    _ctx, sliced, _extractor = _run(5, threshold=2, pages=pages)
    _ctx2, single, _single_extractor = _run(5, threshold=10, pages=pages)

    assert sliced.storage.read(DOCLING_PATH) == single.storage.read(DOCLING_PATH)
    assert sliced.storage.read(PAGES_PATH) == single.storage.read(PAGES_PATH)


def test_default_slice_threshold_is_300_pages() -> None:
    """Vérifie ARCH-43 : la valeur par défaut du seuil de découpage de P5 est 300 pages."""
    config = load_config({})

    assert config.steps.extract.max_pages_per_slice == 300


def test_every_slice_receives_the_same_ocr_mode_and_languages() -> None:
    """Vérifie ARCH-43, P5-01, P5-02 : chaque tranche reçoit le même PDF source, le même mode OCR et les mêmes langues."""
    _ctx, ports, extractor = _run(
        5, threshold=2, config_layer={"steps": {"extract": {"ocr": {"mode": "force"}}}}
    )

    data = ports.storage.read(paths.source_pdf(SLUG))
    assert len(extractor.calls) == 3
    for call_data, mode, languages in extractor.calls:
        assert call_data == data
        assert mode == "force"
        assert set(languages) == {"fra", "eng", "ara"}


# --- échec d'une tranche ------------------------------------------------------------------------


def test_failure_on_one_slice_fails_the_whole_step() -> None:
    """Vérifie ARCH-43, STEP-07 : un échec sur une tranche fait échouer l'étape entière ; l'erreur typée n'est pas avalée et aucune tranche n'est reprise."""
    pages = _document(5)
    ctx, _ports, extractor = _setup(pages, config_layer=_slices(2))
    extractor.fail_on_page = 3

    with pytest.raises(OcrError):
        ExtractStep().run(ctx)


def test_failure_on_one_slice_leaves_no_partial_artifact() -> None:
    """Vérifie ARCH-43, STEP-03 : après l'échec d'une tranche, l'étape ne laisse ni `docling.json` ni `pages.jsonl` tronqués — les artefacts de P5 sont écrits en une seule fois, à la fin, ou pas du tout."""
    pages = _document(5)
    ctx, ports, extractor = _world(pages, threshold=2)
    extractor.fail_on_page = 3

    with pytest.raises(OcrError):
        ExtractStep().run(ctx)

    assert not ports.storage.exists(DOCLING_PATH)
    assert not ports.storage.exists(PAGES_PATH)


def test_a_rerun_after_a_failure_restarts_from_the_first_slice() -> None:
    """Vérifie ARCH-43, STEP-03 : une nouvelle exécution après un échec repart de la première tranche (aucun état partiel n'est conservé entre les tranches) et produit l'artefact complet."""
    pages = _document(5)
    ctx, ports, extractor = _world(pages, threshold=2)
    extractor.fail_on_page = 3
    with pytest.raises(OcrError):
        ExtractStep().run(ctx)
    extractor.fail_on_page = None
    extractor.calls.clear()
    extractor.ranges.clear()

    result = ExtractStep().run(ctx)

    assert result.status is StepStatus.DONE
    assert extractor.ranges == [(1, 2), (3, 4), (5, 5)]
    assert [e.index for e in _pages_jsonl(ports)] == [1, 2, 3, 4, 5]


# --- champs de `PageText` conservés par la fusion -------------------------------------------------


def test_ocr_fallback_flag_survives_the_merge() -> None:
    """Vérifie ARCH-43, P5-11 : une page de la deuxième tranche retraitée par le `VisionProvider` reste marquée `ocr_fallback: true`, avec son moteur `vision:{model}`, après la fusion des tranches."""
    pages = _document(5, engine={4: "tesseract"}, confidence={4: 0.5})
    ctx, ports, _extractor = _setup(
        pages,
        config_layer=_merge(_slices(2), {"steps": {"extract": {"ocr": {"fallback": "vision"}}}}),
    )
    _vision(ctx).script(["Texte vision page 4."])

    ExtractStep().run(ctx)

    entries = _by_index(_pages_jsonl(ports))
    assert entries[4].ocr_fallback is True
    assert entries[4].engine == f"vision:{VISION_MODEL}"
    assert [i for i, e in entries.items() if e.ocr_fallback] == [4]


def test_low_confidence_engine_and_confidence_survive_the_merge() -> None:
    """Vérifie ARCH-43, P5-08, P5-10 : le moteur, la confiance et le marquage `low_confidence` d'une page de la dernière tranche sont conservés par la fusion."""
    pages = _document(5, engine={5: "tesseract"}, confidence={5: 0.4})
    _ctx, ports, _extractor = _run(5, threshold=2, pages=pages)

    entries = _by_index(_pages_jsonl(ports))
    assert (entries[5].engine, entries[5].confidence) == ("tesseract", 0.4)
    assert entries[5].low_confidence is True
    assert entries[1].low_confidence is False


def _by_index(entries: list[PageText]) -> dict[int, PageText]:
    return {e.index: e for e in entries}
