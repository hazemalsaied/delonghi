"""`DeepSeekProvider`: the `LLMProvider` port on the direct DeepSeek API (AI-01, ADR-003).

- AI-01 / OBS-09: standard OpenAI client with the DeepSeek `base_url`; the Langfuse
  generation is created explicitly by `ModelCallRecorder` (no `langfuse.openai`).
- AI-04: structured output in JSON mode, validated with one retry (`structured.py`).
- AI-05: tokens read from the response (cache hit / miss), else estimated.
- STEP-08 / OBS-14: transient errors (connection, timeout, 429, 5xx) are retried;
  each failed attempt is recorded and traced as an error generation.
- GEN-11: the same adapter serves the CLI and the cloud worker.
The API key is read from `DEEPSEEK_API_KEY` (CFG-06): set locally, and injected from
Secret Manager as an environment variable by Cloud Run in the cloud.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import openai
from pydantic import JsonValue

from delonghi.adapters.providers.structured import (
    complete_validated,
    default_retry_prompt,
    validate_output,
)
from delonghi.core.config import ModelSpec, RetriesConfig
from delonghi.core.container import BuildContext
from delonghi.core.errors import ConfigError, ProviderRequestError, TransientError
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.ports import ChatMessage, LLMProvider, LLMRequest, LLMResponse, TokenUsage
from delonghi.core.prompts import Prompt
from delonghi.core.retry import call_with_retry

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
CHARS_PER_TOKEN = 3
_TRANSIENT = (
    openai.APIConnectionError,  # includes APITimeoutError
    openai.RateLimitError,
    openai.InternalServerError,
)


def estimate_tokens(text: str) -> int:
    """Approximate token count, rounded up (AI-05, spec 1.3.0)."""
    return math.ceil(len(text) / CHARS_PER_TOKEN)


class DeepSeekProvider:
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

    def complete(self, request: LLMRequest) -> LLMResponse:
        return complete_validated(
            lambda messages, metadata: self._send(request, messages, metadata),
            request,
            self.retry_prompt,
        )

    # --- one logical call, with network retries --------------------------------------------------

    def _send(
        self,
        request: LLMRequest,
        messages: Sequence[ChatMessage],
        metadata: Mapping[str, JsonValue],
    ) -> LLMResponse:
        temperature = self.spec.temperature if request.temperature is None else request.temperature
        json_mode = request.output_schema is not None
        arguments: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": temperature,
        }
        if request.max_tokens is not None:
            arguments["max_tokens"] = request.max_tokens
        if json_mode:
            arguments["response_format"] = {"type": "json_object"}

        def attempt() -> LLMResponse:
            with self.recorder.call(
                context=request.context,
                provider=self.provider,
                model=self.model,
                prompt_name=request.prompt_name,
                prompt_version=request.prompt_version,
                input=arguments["messages"],
                parameters={
                    "temperature": temperature,
                    "max_tokens": request.max_tokens,
                    "json_mode": json_mode,
                },
                metadata=metadata,
            ) as call:
                try:
                    completion = self.client.chat.completions.create(**arguments)
                except _TRANSIENT as exc:
                    raise TransientError(f"DeepSeek transient error: {exc}") from exc
                except openai.APIStatusError as exc:
                    raise ProviderRequestError(
                        f"DeepSeek rejected the request ({exc.status_code}): {exc}"
                    ) from exc
                text = completion.choices[0].message.content or ""
                call.usage = self._usage(completion.usage, messages, text)
                call.output = text
                parsed = validate_output(text, request.output_schema)  # inside: OBS-14
            return LLMResponse(
                text=text,
                parsed=parsed,
                usage=call.usage,
                provider=self.provider,
                model=self.model,
                usage_record_id=call.usage_record_id,
            )

        return call_with_retry(attempt, retries=self.retries, clock=self.recorder.clock)

    def _usage(self, usage: Any, messages: Sequence[ChatMessage], text: str) -> TokenUsage:
        if usage is None:
            return TokenUsage(
                input_tokens=sum(self.estimator(m.content) for m in messages),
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


def _openai_client(**kwargs: Any) -> Any:  # pragma: no cover - real client, live tests only
    return openai.OpenAI(**kwargs, max_retries=0)  # retries are ours (STEP-08)


def deepseek_provider_factory(
    *,
    env: Mapping[str, str] | None = None,
    client_factory: Callable[..., Any] | None = None,
) -> Callable[[BuildContext], LLMProvider]:
    """Registry factory for the `deepseek` provider (AI-03: any role, any DeepSeek model)."""

    def factory(ctx: BuildContext) -> LLMProvider:
        api_key = (os.environ if env is None else env).get("DEEPSEEK_API_KEY")
        if not api_key:
            raise ConfigError("DEEPSEEK_API_KEY is not set", code="MISSING_SECRET")
        if ctx.model is None or ctx.recorder is None:
            raise ConfigError("deepseek provider needs a model spec and a call recorder")
        client = (client_factory or _openai_client)(api_key=api_key, base_url=DEEPSEEK_BASE_URL)
        return DeepSeekProvider(
            client=client, spec=ctx.model, recorder=ctx.recorder, retries=ctx.config.retries
        )

    return factory
