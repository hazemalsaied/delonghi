"""`OcrEngine` port: classical OCR (ARCH-24)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel


class OcrWord(CoreModel):
    text: str
    confidence: float = PydanticField(ge=0.0, le=1.0)
    bbox: tuple[float, float, float, float]


class OcrResult(CoreModel):
    text: str
    confidence: float = PydanticField(ge=0.0, le=1.0, description="Page-level confidence (P5-07).")
    words: list[OcrWord] = PydanticField(default_factory=list)


@runtime_checkable
class OcrEngine(Protocol):
    def recognize(self, image: bytes, *, languages: Sequence[str]) -> OcrResult: ...
