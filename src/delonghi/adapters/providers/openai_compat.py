"""Calls to OpenAI-compatible chat completion APIs (DeepSeek, Vertex AI MaaS).

One exchange = one recorded call (`ModelCallRecorder`: ledger + explicit generation,
OBS-09/OBS-10) inside the network retry loop (STEP-08), so each failed attempt is an
error generation (OBS-14). The structured output is validated inside the call (AI-04).
Tokens are read from `usage` (cache hit/miss), else estimated (AI-05).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import openai
from pydantic import BaseModel, JsonValue

from delonghi.adapters.providers.structured import (
    Message,
    complete_validated,
    default_retry_prompt,
    message_text,
    validate_output,
)
from delonghi.core.config import ModelSpec, RetriesConfig
from delonghi.core.errors import ProviderRequestError, TransientError
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.ports import CallContext, LLMRequest, LLMResponse, TokenUsage
from delonghi.core.prompts import Prompt
from delonghi.core.retry import call_with_retry

CHARS_PER_TOKEN = 3
TRANSIENT_ERRORS = (
    openai.APIConnectionError,  # includes APITimeoutError
    openai.RateLimitError,
    openai.InternalServerError,
)


def estimate_tokens(text: str) -> int:
    """Approximate token count, rounded up (AI-05, spec 1.3.0)."""
    return math.ceil(len(text) / CHARS_PER_TOKEN)


class Exchange:
    """Result of one successful exchange."""

    def __init__(
        self, text: str, parsed: BaseModel | None, usage: TokenUsage, record_id: str | None
    ) -> None:
        self.text = text
        self.parsed = parsed
        self.usage = usage
        self.record_id = record_id


class OpenAICompatibleProvider:
    """Base adapter. Subclasses may override `_client_for_call` (e.g. to refresh a token)."""

    def __init__(
        self,
        *,
        client: Any,
        spec: ModelSpec,
        recorder: ModelCallRecorder,
        retries: RetriesConfig,
        retry_prompt: Prompt | None = None,
        estimator: Callable[[str], int] = estimate_tokens,
    ) -> None:
        self.client = client
        self.spec = spec
        self.recorder = recorder
        self.retries = retries
        self.retry_prompt = retry_prompt or default_retry_prompt()
        self.estimator = estimator

    @property
    def provider(self) -> str:
        return self.spec.provider

    @property
    def model(self) -> str:
        return self.spec.model

    # --- LLMProvider -------------------------------------------------------------------------------

    def complete(self, request: LLMRequest) -> LLMResponse:
        messages: list[Message] = [{"role": m.role, "content": m.content} for m in request.messages]

        def send(batch: Sequence[Message], metadata: Mapping[str, JsonValue]) -> LLMResponse:
            exchange = self._exchange(
                context=request.context,
                prompt_name=request.prompt_name,
                prompt_version=request.prompt_version,
                messages=batch,
                trace_input=list(batch),
                schema=request.output_schema,
                temperature=request.temperature,
                max_tokens=request.max_tokens,
                metadata=metadata,
            )
            return LLMResponse(
                text=exchange.text,
                parsed=exchange.parsed,
                usage=exchange.usage,
                provider=self.provider,
                model=self.model,
                usage_record_id=exchange.record_id,
            )

        return complete_validated(
            send,
            messages,
            label=f"{request.prompt_name}.{request.prompt_version}",
            retry_prompt=self.retry_prompt,
        )

    # --- one logical call, with network retries --------------------------------------------------

    def _client_for_call(self) -> Any:
        return self.client

    def _exchange(
        self,
        *,
        context: CallContext,
        prompt_name: str,
        prompt_version: str,
        messages: Sequence[Message],
        trace_input: JsonValue,
        schema: type[BaseModel] | None,
        temperature: float | None,
        max_tokens: int | None,
        metadata: Mapping[str, JsonValue],
        pages: int | None = None,
    ) -> Exchange:
        effective_temperature = self.spec.temperature if temperature is None else temperature
        json_mode = schema is not None
        arguments: dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
            "temperature": effective_temperature,
        }
        if max_tokens is not None:
            arguments["max_tokens"] = max_tokens
        if json_mode:
            arguments["response_format"] = {"type": "json_object"}

        def attempt() -> Exchange:
            with self.recorder.call(
                context=context,
                provider=self.provider,
                model=self.model,
                prompt_name=prompt_name,
                prompt_version=prompt_version,
                input=trace_input,
                parameters={
                    "temperature": effective_temperature,
                    "max_tokens": max_tokens,
                    "json_mode": json_mode,
                },
                metadata=metadata,
            ) as call:
                try:
                    completion = self._client_for_call().chat.completions.create(**arguments)
                except TRANSIENT_ERRORS as exc:
                    raise TransientError(f"{self.provider} transient error: {exc}") from exc
                except openai.APIStatusError as exc:
                    raise ProviderRequestError(
                        f"{self.provider} rejected the request ({exc.status_code}): {exc}"
                    ) from exc
                text = completion.choices[0].message.content or ""
                usage = self._usage(completion.usage, messages, text)
                if pages is not None:
                    usage = usage.model_copy(update={"pages": pages})
                call.usage = usage
                call.output = text
                parsed = validate_output(text, schema)  # inside the call: OBS-14
            return Exchange(text, parsed, call.usage, call.usage_record_id)

        return call_with_retry(attempt, retries=self.retries, clock=self.recorder.clock)

    def _usage(self, usage: Any, messages: Sequence[Message], text: str) -> TokenUsage:
        if usage is None:
            return TokenUsage(
                input_tokens=sum(self.estimator(message_text(m)) for m in messages),
                output_tokens=self.estimator(text),
                estimated=True,
            )
        cached = getattr(usage, "prompt_cache_hit_tokens", None)
        if cached is None:
            details = getattr(usage, "prompt_tokens_details", None)
            cached = getattr(details, "cached_tokens", None) or 0
        return TokenUsage(
            input_tokens=max(0, usage.prompt_tokens - cached),
            cached_input_tokens=cached,
            output_tokens=usage.completion_tokens,
        )
