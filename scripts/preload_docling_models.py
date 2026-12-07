"""Pre-fetch the Docling models used by P5 extraction, so the worker image needs no
download at runtime (P5-12). Re-used by the worker Dockerfile (T-044).

Only the layout model is needed: OCR goes through the `tesseract` binary
(`TesseractCliOcrOptions`, ADR-005), and table structuring, picture classification,
code and formula enrichment are disabled (out of scope until T-025).

`DOCLING_ARTIFACTS_PATH`, s'il est défini, fixe le répertoire de destination : c'est
la même variable que le convertisseur Docling lit à l'exécution, donc le build et le
runtime désignent le même cache (`Dockerfile.worker`). `download_models` ne lit pas
cette variable de lui-même, d'où le passage explicite de `output_dir`.

Usage: uv run python scripts/preload_docling_models.py
"""

from __future__ import annotations

import os
from pathlib import Path

from docling.utils.model_downloader import download_models


def artifacts_path() -> Path | None:
    """Le répertoire de destination demandé par l'environnement, s'il y en a un."""
    configured = os.environ.get("DOCLING_ARTIFACTS_PATH", "").strip()
    return Path(configured) if configured else None


def main() -> None:
    download_models(
        output_dir=artifacts_path(),
        with_layout=True,
        with_tableformer=False,
        with_code_formula=False,
        with_picture_classifier=False,
        with_rapidocr=False,
        progress=True,
    )


if __name__ == "__main__":
    main()
