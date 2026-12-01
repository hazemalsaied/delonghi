"""Vérifie P5-12 : le script de préchargement ne télécharge que le modèle de mise en
page Docling (les autres étapes optionnelles sont hors périmètre, cf. ADR-005)."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest

import scripts.preload_docling_models as preload


def test_preload_only_fetches_the_layout_model(monkeypatch: pytest.MonkeyPatch) -> None:
    """Vérifie P5-12 : seul `with_layout` est activé, les autres modèles optionnels sont exclus."""
    mock_download: MagicMock = MagicMock()
    monkeypatch.setattr(preload, "download_models", mock_download)

    preload.main()

    mock_download.assert_called_once()
    kwargs: dict[str, Any] = mock_download.call_args.kwargs
    assert kwargs["with_layout"] is True
    assert kwargs["with_tableformer"] is False
    assert kwargs["with_code_formula"] is False
    assert kwargs["with_picture_classifier"] is False
    assert kwargs["with_rapidocr"] is False
