"""Pre-fetch the Docling models used by P5 extraction, so the worker image needs no
download at runtime (P5-12). Re-used by the worker Dockerfile (T-044).

Only the layout model is needed: OCR goes through the `tesseract` binary
(`TesseractCliOcrOptions`, ADR-005), and table structuring, picture classification,
code and formula enrichment are disabled (out of scope until T-025).

Usage: uv run python scripts/preload_docling_models.py
"""

from __future__ import annotations

from docling.utils.model_downloader import download_models


def main() -> None:
    download_models(
        with_layout=True,
        with_tableformer=False,
        with_code_formula=False,
        with_picture_classifier=False,
        with_rapidocr=False,
        progress=True,
    )


if __name__ == "__main__":
    main()
