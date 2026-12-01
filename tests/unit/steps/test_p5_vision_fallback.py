"""Tests du repli vision optionnel de l'étape P5 (P5-08, P5-09, P5-11)."""

from __future__ import annotations

from delonghi.core.steps.p5_extract import ExtractStep
from tests.fakes import FakeVisionProvider
from tests.unit.steps.test_p5_extract import _page, _pages_jsonl, _setup

VISION_MODEL = "deepseek-v4.1-flash-maas"


def _vision(ctx) -> FakeVisionProvider:  # type: ignore[no-untyped-def]
    vision = ctx.ports.vision
    assert isinstance(vision, FakeVisionProvider)
    return vision


# --- P5-08 : désactivé par défaut -------------------------------------------------------------


def test_fallback_none_never_calls_the_vision_provider() -> None:
    """Vérifie P5-08 : par défaut (`fallback: none`), aucune page n'est envoyée au `VisionProvider`."""
    pages = [
        _page(1, engine="text_layer", confidence=1.0),
        _page(2, engine="tesseract", confidence=0.5),
    ]
    ctx, _ports, _extractor = _setup(pages)

    ExtractStep().run(ctx)

    assert _vision(ctx).calls == []


def test_fallback_none_marks_low_confidence_pages() -> None:
    """Vérifie P5-08 : une page sous `min_confidence` est marquée `low_confidence: true` quand le repli est désactivé."""
    pages = [
        _page(1, engine="text_layer", confidence=1.0),
        _page(2, engine="tesseract", confidence=0.5),
    ]
    ctx, ports, _extractor = _setup(pages)

    ExtractStep().run(ctx)

    [first, second] = _pages_jsonl(ports)
    assert first.low_confidence is False
    assert second.low_confidence is True


def test_fallback_none_leaves_sufficiently_confident_pages_unmarked() -> None:
    """Vérifie P5-08 : une page à confiance suffisante n'est pas marquée `low_confidence`."""
    ctx, ports, _extractor = _setup([_page(1, engine="tesseract", confidence=0.9)])

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    assert entry.low_confidence is False


# --- P5-08 : activé, seuil de confiance ---------------------------------------------------------


def test_fallback_vision_only_reprocesses_pages_below_min_confidence() -> None:
    """Vérifie P5-08 : avec `fallback: vision`, seules les pages sous `min_confidence` sont retraitées."""
    pages = [
        _page(1, engine="text_layer", confidence=1.0),
        _page(2, engine="tesseract", confidence=0.5),
        _page(3, engine="tesseract", confidence=0.9),
    ]
    ctx, _ports, _extractor = _setup(
        pages, config_layer={"steps": {"extract": {"ocr": {"fallback": "vision"}}}}
    )
    vision = _vision(ctx)
    vision.script(["Texte vision page 2."])

    ExtractStep().run(ctx)

    assert [c.page_index for c in vision.calls] == [2]


def test_fallback_vision_exact_threshold_is_not_reprocessed() -> None:
    """Vérifie P5-08 : une page dont la confiance égale exactement `min_confidence` n'est pas retraitée (seuil strict)."""
    ctx, _ports, _extractor = _setup(
        [_page(1, engine="tesseract", confidence=0.75)],
        config_layer={"steps": {"extract": {"ocr": {"fallback": "vision"}}}},
    )
    vision = _vision(ctx)

    ExtractStep().run(ctx)

    assert vision.calls == []


# --- P5-09 : forçage par page ou document -------------------------------------------------------


def test_force_vision_pages_is_respected_even_with_fallback_none() -> None:
    """Vérifie P5-09 : `force_vision_pages` force le passage par le `VisionProvider` même avec `fallback: none`."""
    pages = [
        _page(1, engine="text_layer", confidence=1.0),
        _page(2, engine="text_layer", confidence=1.0),
    ]
    ctx, _ports, _extractor = _setup(
        pages,
        config_layer={
            "steps": {"extract": {"ocr": {"fallback": "none", "force_vision_pages": [2]}}}
        },
    )
    vision = _vision(ctx)
    vision.script(["Texte vision page 2."])

    ExtractStep().run(ctx)

    assert [c.page_index for c in vision.calls] == [2]


def test_force_vision_pages_ignores_sufficient_confidence() -> None:
    """Vérifie P5-09 : une page listée dans `force_vision_pages` est retraitée même si sa confiance est suffisante."""
    ctx, _ports, _extractor = _setup(
        [_page(1, engine="text_layer", confidence=1.0)],
        config_layer={"steps": {"extract": {"ocr": {"force_vision_pages": [1]}}}},
    )
    vision = _vision(ctx)
    vision.script(["Texte vision page 1."])

    ExtractStep().run(ctx)

    assert [c.page_index for c in vision.calls] == [1]


def test_force_vision_all_reprocesses_every_page() -> None:
    """Vérifie P5-09 : `force_vision_all` force le passage par le `VisionProvider` sur l'ensemble du document."""
    pages = [
        _page(1, engine="text_layer", confidence=1.0),
        _page(2, engine="tesseract", confidence=0.9),
        _page(3, engine="tesseract", confidence=0.4),
    ]
    ctx, _ports, _extractor = _setup(
        pages, config_layer={"steps": {"extract": {"ocr": {"force_vision_all": True}}}}
    )
    vision = _vision(ctx)
    vision.script(["Texte vision page 1.", "Texte vision page 2.", "Texte vision page 3."])

    ExtractStep().run(ctx)

    assert [c.page_index for c in vision.calls] == [1, 2, 3]


# --- P5-11 : marquage des pages retraitées -------------------------------------------------------


def test_reprocessed_page_is_marked_ocr_fallback_with_the_vision_engine() -> None:
    """Vérifie P5-11 : une page retraitée par le `VisionProvider` est marquée `ocr_fallback: true` et son moteur devient `vision:{model}`."""
    pages = [
        _page(1, engine="text_layer", confidence=1.0),
        _page(2, engine="tesseract", confidence=0.5),
    ]
    ctx, ports, _extractor = _setup(
        pages, config_layer={"steps": {"extract": {"ocr": {"fallback": "vision"}}}}
    )
    vision = _vision(ctx)
    vision.script(["Texte vision page 2."])

    ExtractStep().run(ctx)

    [first, second] = _pages_jsonl(ports)
    assert first.ocr_fallback is False
    assert second.ocr_fallback is True
    assert second.engine == f"vision:{VISION_MODEL}"


def test_untouched_page_is_not_marked_ocr_fallback() -> None:
    """Vérifie P5-11 : une page non retraitée (sans repli ou au-dessus du seuil) n'est pas marquée `ocr_fallback`."""
    ctx, ports, _extractor = _setup(
        [_page(1, engine="text_layer", confidence=1.0)],
        config_layer={"steps": {"extract": {"ocr": {"fallback": "vision"}}}},
    )

    ExtractStep().run(ctx)

    [entry] = _pages_jsonl(ports)
    assert entry.ocr_fallback is False


def test_vision_prompt_uses_the_document_main_language() -> None:
    """Vérifie P5-08 : le repli vision transmet la langue principale du document (P0), pas une langue de configuration par défaut."""
    ctx, _ports, _extractor = _setup(
        [_page(1, engine="tesseract", confidence=0.3)],
        config_layer={"steps": {"extract": {"ocr": {"fallback": "vision"}}}},
        main_language="ara",
    )
    vision = _vision(ctx)
    vision.script(["نص الصفحة."])

    ExtractStep().run(ctx)

    [call] = vision.calls
    assert "Main language: ara" in call.prompt
