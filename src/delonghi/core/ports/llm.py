"""`LLMProvider` port: text completion with optional structured output (ARCH-22)."""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel
from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, NonEmptyStr
from delonghi.core.ports.calls import CallContext, TokenUsage


class ChatMessage(CoreModel):
    role: Literal["system", "user", "assistant"]
    content: str


class LLMRequest(CoreModel):
    """One completion. The prompt comes from `prompts/` (STEP-04): its name and version travel along."""

    context: CallContext
    prompt_name: NonEmptyStr
    prompt_version: NonEmptyStr
    messages: list[ChatMessage] = PydanticField(min_length=1)
    temperature: float | None = PydanticField(
        default=None,
        ge=0.0,
        le=2.0,
        description="None: the model's configured temperature (STEP-03).",
    )
    max_tokens: int | None = PydanticField(default=None, ge=1)
    output_schema: type[BaseModel] | None = None


class LLMResponse(CoreModel):
    text: str
    parsed: BaseModel | None = None
    usage: TokenUsage
    provider: str
    model: str
    usage_record_id: str | None = None


@runtime_checkable
class LLMProvider(Protocol):
    """Adapters declare provider, model and tokens of every call to the ledger and the tracer (ARCH-31)."""

    @property
    def provider(self) -> str: ...

    @property
    def model(self) -> str: ...

    def complete(self, request: LLMRequest) -> LLMResponse: ...
