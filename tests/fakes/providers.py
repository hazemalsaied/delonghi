"""Scriptable fakes of `LLMProvider` and `VisionProvider`.

They go through `ModelCallRecorder` like the real adapters, so every call reaches
the `UsageLedger` and the `Tracer` (ARCH-31).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import timedelta

from pydantic import BaseModel

from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.ports import (
    LLMRequest,
    LLMResponse,
    TokenUsage,
    VisionRequest,
    VisionResponse,
)
from tests.fakes.infrastructure import FakeClock


@dataclass(frozen=True)
class ScriptedReply:
    """One scripted answer: a text, a parsed model, or an error to raise."""

    text: str | None = None
    parsed: BaseModel | None = None
    error: Exception | None = None
    usage: TokenUsage = field(
        default_factory=lambda: TokenUsage(input_tokens=100, output_tokens=20)
    )
    latency: timedelta = timedelta(0)


Script = Iterable[ScriptedReply | BaseModel | str | Exception]


def _as_reply(item: ScriptedReply | BaseModel | str | Exception) -> ScriptedReply:
    if isinstance(item, ScriptedReply):
        return item
    if isinstance(item, BaseModel):
        return ScriptedReply(parsed=item)
    if isinstance(item, Exception):
        return ScriptedReply(error=item)
    return ScriptedReply(text=item)


class _ScriptedProvider:
    default_pages: int | None = None

    def __init__(
        self,
        recorder: ModelCallRecorder,
        script: Script = (),
        *,
        provider: str = "fake",
        model: str = "fake-model",
    ) -> None:
        self.recorder = recorder
        self._provider = provider
        self._model = model
        self._replies: list[ScriptedReply] = []
        self.script(script)

    @property
    def provider(self) -> str:
        return self._provider

    @property
    def model(self) -> str:
        return self._model

    def script(self, replies: Script) -> None:
        """Append replies to the script."""
        self._replies.extend(_as_reply(item) for item in replies)

    def _next(self) -> ScriptedReply:
        if not self._replies:
            raise AssertionError(f"{type(self).__name__}: no scripted reply left")
        return self._replies.pop(0)

    def _usage(self, reply: ScriptedReply) -> TokenUsage:
        """Tokens billed for the reply, set before a scripted error is raised (USE-07)."""
        usage = reply.usage
        if self.default_pages is not None and usage.pages is None:
            usage = usage.model_copy(update={"pages": self.default_pages})
        return usage

    def _play(
        self, reply: ScriptedReply, output_schema: type[BaseModel] | None
    ) -> tuple[str, BaseModel | None]:
        """Advance the clock, raise the scripted error, or return text and parsed output."""
        clock = self.recorder.clock
        if isinstance(clock, FakeClock):
            clock.advance(reply.latency)
        if reply.error is not None:
            raise reply.error
        parsed = reply.parsed
        text = (
            reply.text if reply.text is not None else (parsed.model_dump_json() if parsed else "")
        )
        if parsed is None and output_schema is not None:
            parsed = output_schema.model_validate_json(text)
        return text, parsed


class FakeLLMProvider(_ScriptedProvider):
    def __init__(
        self,
        recorder: ModelCallRecorder,
        script: Script = (),
        *,
        provider: str = "fake",
        model: str = "fake-model",
    ) -> None:
        super().__init__(recorder, script, provider=provider, model=model)
        self.calls: list[LLMRequest] = []

    def complete(self, request: LLMRequest) -> LLMResponse:
        self.calls.append(request)
        reply = self._next()
        with self.recorder.call(
            context=request.context,
            provider=self.provider,
            model=self.model,
            prompt_name=request.prompt_name,
            prompt_version=request.prompt_version,
            input=[m.model_dump(mode="json") for m in request.messages],
            parameters={"temperature": request.temperature, "max_tokens": request.max_tokens},
        ) as call:
            usage = call.usage = self._usage(reply)
            text, parsed = self._play(reply, request.output_schema)
            call.output = text
        return LLMResponse(
            text=text,
            parsed=parsed,
            usage=usage,
            provider=self.provider,
            model=self.model,
            usage_record_id=call.usage_record_id,
        )


class FakeVisionProvider(_ScriptedProvider):
    """Billed per page by default (`pages=1`), like DeepSeek-OCR."""

    default_pages = 1

    def __init__(
        self,
        recorder: ModelCallRecorder,
        script: Script = (),
        *,
        provider: str = "fake",
        model: str = "fake-vision",
    ) -> None:
        super().__init__(recorder, script, provider=provider, model=model)
        self.calls: list[VisionRequest] = []

    def analyze(self, request: VisionRequest) -> VisionResponse:
        self.calls.append(request)
        reply = self._next()
        context = request.context
        with self.recorder.call(
            context=context,
            provider=self.provider,
            model=self.model,
            prompt_name=request.prompt_name,
            prompt_version=request.prompt_version,
            input={
                "prompt": request.prompt,
                "page": {
                    "slug": context.slug,
                    "version": context.version,
                    "index": request.page_index,
                },
            },
        ) as call:
            usage = call.usage = self._usage(reply)
            text, parsed = self._play(reply, request.output_schema)
            call.output = text
        return VisionResponse(
            text=text,
            parsed=parsed,
            usage=usage,
            provider=self.provider,
            model=self.model,
            usage_record_id=call.usage_record_id,
        )
