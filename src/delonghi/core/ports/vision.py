"""`VisionProvider` port: page image analysis (OCR, TOC reproduction, classification) (ARCH-23)."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel
from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, NonEmptyStr
from delonghi.core.ports.calls import CallContext, TokenUsage


class VisionRequest(CoreModel):
    context: CallContext
    prompt_name: NonEmptyStr
    prompt_version: NonEmptyStr
    prompt: str
    image: bytes = PydanticField(repr=False)
    media_type: str = "image/png"
    page_index: int = PydanticField(ge=0)
    output_schema: type[BaseModel] | None = None


class VisionResponse(CoreModel):
    text: str
    parsed: BaseModel | None = None
    usage: TokenUsage
    provider: str
    model: str
    usage_record_id: str | None = None


@runtime_checkable
class VisionProvider(Protocol):
    """Same declaration duty as `LLMProvider` (ARCH-31). The image never reaches the tracer (OBS-11)."""

    @property
    def provider(self) -> str: ...

    @property
    def model(self) -> str: ...

    def analyze(self, request: VisionRequest) -> VisionResponse: ...
