"""Run the OCR benchmark (QA-08) over `benchmarks/ocr/pages/` and write `report.md`.

Each page is a pair `pNN.<ext>` (image, any format Tesseract/Vertex accept) +
`pNN.txt` (UTF-8 reference transcription) — see `README.md`. Three engines are
compared: `tesseract` (local, `OcrEngine` port), and two vision models on Vertex AI
(`deepseek-v4.1-flash-maas`, `gemini`, ADR-005) — real network calls, priced from
`config/pricing.yaml` (USE-02), hence this script (and its test) only ever run under
`@pytest.mark.live` (QA-06).

Ports are built the same way the CLI does (`local_registry`/`build_ports`, T-030), so
usage and cost are recorded exactly as they would be in a real pipeline run — one
`build_ports` call per vision model (each needs its own `config.models.vision`), both
sharing the same storage/state/usage-ledger instances so every call lands in one
ledger. The prompt is a plain string, not one of `prompts/` (STEP-04 versions a
pipeline's own prompts; this is a side benchmarking tool, not a pipeline step).
"""

from __future__ import annotations

import tempfile
import time
from pathlib import Path

from benchmarks.ocr.metrics import cer, wer
from benchmarks.ocr.report import PageResult, render_report
from delonghi.adapters.local.state_store import SqliteStateStore
from delonghi.adapters.local.storage import LocalStorage
from delonghi.adapters.local.usage_ledger import SqliteUsageLedger
from delonghi.adapters.registry import local_registry
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.ports import CallContext, VisionRequest
from delonghi.core.pricing import load_pricing

PAGES_DIR = Path(__file__).parent / "pages"
REPORT_PATH = Path(__file__).parent / "report.md"
PRICING_PATH = Path(__file__).resolve().parents[2] / "config" / "pricing.yaml"
LANGUAGES = ["fra", "eng", "ara"]
SLUG = "ocr-benchmark-00000000"

VISION_MODELS: dict[str, dict[str, str]] = {
    "deepseek-v4.1-flash-maas": {
        "provider": "vertex",
        "model": "deepseek-v4.1-flash-maas",
        "region": "global",
    },
    "gemini": {"provider": "vertex", "model": "google/gemini-3.8-flash", "region": "global"},
}

PROMPT = (
    "Transcribe the full visible text of this page image, in reading order, as plain "
    "text. Do not describe the image; reproduce only the text, exactly as printed."
)


def discover_pages(pages_dir: Path) -> list[tuple[str, bytes, str]]:
    """`(page_id, image_bytes, reference_text)`, sorted by page id."""
    pairs: list[tuple[str, bytes, str]] = []
    for ref in sorted(pages_dir.glob("*.txt")):
        image_path = next((p for p in pages_dir.glob(f"{ref.stem}.*") if p.suffix != ".txt"), None)
        if image_path is not None:
            pairs.append((ref.stem, image_path.read_bytes(), ref.read_text(encoding="utf-8")))
    return pairs


def _ports(run_dir: Path, vision_spec: dict[str, str]) -> Ports:
    """Full `Ports` for one vision model (`build_ports` needs a `config.models.vision`
    to validate even when only `ports.ocr_engine` ends up used, e.g. for Tesseract)."""
    config = load_config({"models": {"vision": vision_spec}})
    storage = LocalStorage(run_dir)
    store = SqliteStateStore(run_dir / "state.db")
    ledger = SqliteUsageLedger(run_dir / "usage.db")
    registry = local_registry(storage, store, ledger)
    grid = load_pricing(PRICING_PATH)
    return build_ports(config, registry, pricing_grid=grid)


def run_tesseract(ports: Ports, image: bytes) -> tuple[str, float]:
    start = time.monotonic()
    result = ports.ocr_engine.recognize(image, languages=LANGUAGES)
    return result.text, time.monotonic() - start


def run_vision(ports: Ports, image: bytes, page_index: int) -> tuple[str, float, float]:
    start = time.monotonic()
    response = ports.vision.analyze(
        VisionRequest(
            context=CallContext(slug=SLUG, version=1, step="P5"),
            prompt_name="ocr_benchmark",
            prompt_version="v1",
            prompt=PROMPT,
            image=image,
            media_type="image/png",
            page_index=page_index,
        )
    )
    duration = time.monotonic() - start
    # Reliable only because calls are strictly sequential (one page at a time, never
    # parallel): the ledger has no record id to match against `response.usage_record_id`,
    # so the newest record is taken on trust that nothing else wrote to it meanwhile.
    records = ports.usage_ledger.list_records(slug=SLUG)
    cost = records[-1].cost_usd if records else 0.0
    return response.text, duration, cost


def main() -> None:
    pages = discover_pages(PAGES_DIR)
    if not pages:
        REPORT_PATH.write_text(render_report([]), encoding="utf-8")
        print(f"No page found in {PAGES_DIR}; see README.md. Wrote an empty {REPORT_PATH}.")
        return

    results: list[PageResult] = []
    with tempfile.TemporaryDirectory() as tmp:
        run_dir = Path(tmp)
        # Any vision spec works here: only ports.ocr_engine (free, not billed) is used.
        ocr_ports = _ports(run_dir, VISION_MODELS["deepseek-v4.1-flash-maas"])
        for page_id, image, reference in pages:
            text, duration = run_tesseract(ocr_ports, image)
            results.append(
                PageResult(
                    page_id, "tesseract", cer(reference, text), wer(reference, text), duration, 0.0
                )
            )

        for model_name, spec in VISION_MODELS.items():
            ports = _ports(run_dir, spec)
            for index, (page_id, image, reference) in enumerate(pages, start=1):
                text, duration, cost = run_vision(ports, image, index)
                results.append(
                    PageResult(
                        page_id,
                        model_name,
                        cer(reference, text),
                        wer(reference, text),
                        duration,
                        cost,
                    )
                )

    REPORT_PATH.write_text(render_report(results), encoding="utf-8")
    print(f"Wrote {REPORT_PATH} ({len(pages)} pages, {len(results)} results).")


if __name__ == "__main__":
    main()
