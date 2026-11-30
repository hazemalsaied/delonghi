"""`TesseractOcr`: the `OcrEngine` port on the `tesseract` binary (ARCH-24, ADR-025).

The image is sent on stdin; the TSV output gives each word with its box and confidence.
The page confidence is the mean word confidence (0 to 1); a page without words has 0.
Used locally (Homebrew) and in the cloud image (system package).
"""

from __future__ import annotations

import csv
import subprocess
from collections.abc import Callable, Sequence
from io import StringIO

from delonghi.core.errors import OcrError
from delonghi.core.ports import OcrResult, OcrWord

Runner = Callable[[list[str], bytes], tuple[int, str, str]]
"""`(arguments, image) -> (return code, stdout, stderr)`."""

WORD_LEVEL = "5"
TIMEOUT_SECONDS = 120


def _run(args: list[str], image: bytes) -> tuple[int, str, str]:
    try:
        done = subprocess.run(
            args, input=image, capture_output=True, timeout=TIMEOUT_SECONDS, check=False
        )
    except FileNotFoundError as exc:
        raise OcrError(f"tesseract binary not found: {args[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise OcrError(f"tesseract timed out after {TIMEOUT_SECONDS} s") from exc
    return (
        done.returncode,
        done.stdout.decode("utf-8", errors="replace"),
        done.stderr.decode("utf-8", errors="replace"),
    )


class TesseractOcr:
    def __init__(self, *, binary: str = "tesseract", runner: Runner | None = None) -> None:
        self.binary = binary
        self.runner = runner or _run

    def recognize(self, image: bytes, *, languages: Sequence[str]) -> OcrResult:
        args = [self.binary, "stdin", "stdout", "-l", "+".join(languages), "--psm", "3", "tsv"]
        code, stdout, stderr = self.runner(args, image)
        if code != 0:
            raise OcrError(f"tesseract failed ({code}): {stderr.strip()[:300]}")
        return parse_tsv(stdout)


def parse_tsv(output: str) -> OcrResult:
    words: list[OcrWord] = []
    lines: dict[tuple[str, str, str], list[str]] = {}
    for row in csv.DictReader(StringIO(output), delimiter="\t", quoting=csv.QUOTE_NONE):
        text = (row.get("text") or "").strip()
        if row.get("level") != WORD_LEVEL or not text:
            continue
        confidence = float(row["conf"])
        if confidence < 0:
            continue
        left, top = int(row["left"]), int(row["top"])
        width, height = int(row["width"]), int(row["height"])
        words.append(
            OcrWord(
                text=text,
                confidence=round(confidence / 100, 4),
                bbox=(left, top, left + width, top + height),
            )
        )
        key = (row["block_num"], row["par_num"], row["line_num"])
        lines.setdefault(key, []).append(text)
    text_lines: list[str] = []
    previous_block: str | None = None
    for (block, _, _), tokens in lines.items():
        if previous_block is not None and block != previous_block:
            text_lines.append("")  # blank line between blocks
        text_lines.append(" ".join(tokens))
        previous_block = block
    confidence = sum(w.confidence for w in words) / len(words) if words else 0.0
    return OcrResult(text="\n".join(text_lines), confidence=round(confidence, 4), words=words)
