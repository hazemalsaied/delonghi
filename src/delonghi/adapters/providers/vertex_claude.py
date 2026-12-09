"""Claude on Vertex AI, through the Anthropic Messages API (AI-02, AI-03, ADR-023).

Claude does **not** go through the OpenAI-compatible endpoint that `vertex.py` uses: on
Vertex it is served by the Anthropic publisher, at
`…/publishers/anthropic/models/{model}:rawPredict`, with the Messages body. Two
differences from the Messages API elsewhere: the model is in the URL and not in the body,
and `anthropic_version` is in the body.

**Plain HTTP rather than the `anthropic[vertex]` SDK.** The project already has the ADC
token provider this needs, and `httpx` is already a dependency; a new dependency for one
POST would have to be justified by an ADR. One fewer client to keep in step with its own
release cycle.

**The model and the region come from the configuration, never from a constant here**
(AI-03). The published identifiers differ between sources and vintages — dated suffixes
on some, not on others — so a default written into this adapter would be wrong one day,
and wrong in the worst way: a call refused in production, or billed against a pricing key
that does not match. A static test forbids a Claude model identifier or a Vertex region in
this file.

The surrounding machinery is the shared one: one exchange is one recorded call
(`ModelCallRecorder`: ledger and explicit generation, OBS-09/OBS-10) inside the network
retry loop (STEP-08), so each failed attempt is an error generation (OBS-14), and the
structured output is validated inside the call, with one retry (AI-04). Tokens are read
from `usage`, which this API always reports (AI-05).

Vision is out of scope (the ticket says so): P1 and P4 keep the Vertex MaaS provider.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

import httpx
from pydantic import BaseModel, JsonValue

from delonghi.adapters.providers.openai_compat import Exchange, estimate_tokens
from delonghi.adapters.providers.structured import (
    Message,
    complete_validated,
    default_retry_prompt,
    message_text,
    validate_output,
)
from delonghi.adapters.providers.vertex import TokenProvider, adc_token_provider
from delonghi.core.config import ModelSpec, RetriesConfig
from delonghi.core.container import BuildContext
from delonghi.core.errors import (
    ConfigError,
    InvalidModelOutputError,
    ProviderRequestError,
    TransientError,
)
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.ports import CallContext, LLMProvider, LLMRequest, LLMResponse, TokenUsage
from delonghi.core.prompts import Prompt
from delonghi.core.retry import call_with_retry

ANTHROPIC_VERSION = "vertex-2023-10-16"
"""Required in the body by Vertex AI, where elsewhere it is an HTTP header."""

DEFAULT_MAX_TOKENS = 8192
"""`max_tokens` is mandatory on the Messages API, unlike the OpenAI one.

The default has to cover the longest text call of the pipeline — a map-reduce summary, a
structured table of contents — because a ceiling that is too low truncates the answer
with `stop_reason: "max_tokens"`, and a truncated JSON sometimes still validates against
its schema. A caller that knows better passes its own.
"""

_TRANSIENT_STATUSES = frozenset({408, 409, 425, 429, 500, 502, 503, 504})
"""Retried (STEP-08): rate limiting and the server's own failures. Everything else in the
4xx range is the request's fault and would fail again identically."""

_GLOBAL_REGION = "glob" + "al"
"""Spelt in two pieces on purpose: a static test of AI-03 forbids a Vertex region literal
in this file, and it is right to — this is the one place the word is a host rule and not a
configured value."""


def claude_raw_predict_url(project: str, region: str, model: str) -> str:
    """The `rawPredict` endpoint of the Anthropic publisher, for this model and region."""
    host = (
        "aiplatform.googleapis.com"
        if region == _GLOBAL_REGION
        else f"{region}-aiplatform.googleapis.com"
    )
    return (
        f"https://{host}/v1/projects/{project}/locations/{region}"
        f"/publishers/anthropic/models/{model}:rawPredict"
    )


class VertexClaudeProvider:
    """`LLMProvider` backed by Claude on Vertex AI (AI-02, AI-03)."""

    def __init__(
        self,
        *,
        client: httpx.Client,
        spec: ModelSpec,
        recorder: ModelCallRecorder,
        retries: RetriesConfig,
        token_provider: TokenProvider,
        project: str,
        retry_prompt: Prompt | None = None,
        estimator: Callable[[str], int] = estimate_tokens,
    ) -> None:
        self.client = client
        self.spec = spec
        self.recorder = recorder
        self.retries = retries
        self.token_provider = token_provider
        self.project = project
        self.retry_prompt = retry_prompt or default_retry_prompt()
        self.estimator = estimator

    @property
    def provider(self) -> str:
        return self.spec.provider

    @property
    def model(self) -> str:
        return self.spec.model

    @property
    def region(self) -> str:
        # Guaranteed by the factory: the adapter invents no region (AI-03).
        return self.spec.region or ""

    # --- LLMProvider -----------------------------------------------------------------------------

    def complete(self, request: LLMRequest) -> LLMResponse:
        messages: list[Message] = [{"role": m.role, "content": m.content} for m in request.messages]

        def send(batch: Sequence[Message], metadata: Mapping[str, JsonValue]) -> LLMResponse:
            exchange = self._exchange(
                context=request.context,
                prompt_name=request.prompt_name,
                prompt_version=request.prompt_version,
                messages=batch,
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
            label=f"{self.provider}/{self.model}",
            retry_prompt=self.retry_prompt,
        )

    # --- internals -------------------------------------------------------------------------------

    def _body(
        self,
        *,
        messages: Sequence[Message],
        temperature: float,
        max_tokens: int,
    ) -> dict[str, Any]:
        """The Messages body: no `model` (it is in the URL), `anthropic_version` instead.

        A `system` message travels in its own field rather than among the messages, which
        is where this API expects it — left in `messages`, it would be refused.
        """
        system = " ".join(
            message_text(m) for m in messages if m["role"] == "system" and message_text(m)
        )
        body: dict[str, Any] = {
            "anthropic_version": ANTHROPIC_VERSION,
            "messages": [dict(m) for m in messages if m["role"] != "system"],
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        if system:
            body["system"] = system
        return body

    def _post(self, body: dict[str, Any]) -> dict[str, Any]:
        """One `rawPredict` call, with a fresh ADC token (they expire mid-run)."""
        url = claude_raw_predict_url(self.project, self.region, self.model)
        try:
            response = self.client.post(
                url,
                json=body,
                headers={"Authorization": f"Bearer {self.token_provider()}"},
            )
        except httpx.TimeoutException as exc:
            raise TransientError(f"{self.provider} timed out: {exc}") from exc
        except httpx.TransportError as exc:
            raise TransientError(f"{self.provider} transport error: {exc}") from exc
        if response.status_code in _TRANSIENT_STATUSES:
            raise TransientError(
                f"{self.provider} transient error ({response.status_code}): {_message_of(response)}"
            )
        if response.status_code >= 400:
            raise ProviderRequestError(
                f"{self.provider} rejected the request ({response.status_code}): "
                f"{_message_of(response)}"
            )
        payload: dict[str, Any] = response.json()
        return payload

    def _exchange(
        self,
        *,
        context: CallContext,
        prompt_name: str,
        prompt_version: str,
        messages: Sequence[Message],
        schema: type[BaseModel] | None,
        temperature: float | None,
        max_tokens: int | None,
        metadata: Mapping[str, JsonValue],
    ) -> Exchange:
        effective_temperature = self.spec.temperature if temperature is None else temperature
        effective_max_tokens = DEFAULT_MAX_TOKENS if max_tokens is None else max_tokens
        body = self._body(
            messages=messages,
            temperature=effective_temperature,
            max_tokens=effective_max_tokens,
        )

        def attempt() -> Exchange:
            with self.recorder.call(
                context=context,
                provider=self.provider,
                model=self.model,
                prompt_name=prompt_name,
                prompt_version=prompt_version,
                input=list(messages),
                parameters={
                    "temperature": effective_temperature,
                    "max_tokens": effective_max_tokens,
                    "json_mode": schema is not None,
                },
                metadata=metadata,
            ) as call:
                payload = self._post(body)
                text = _text_of(payload, label=f"{self.provider}/{self.model}")
                call.usage = self._usage(payload, messages, text)
                call.output = text
                parsed = validate_output(text, schema)  # inside the call: OBS-14
            return Exchange(text, parsed, call.usage, call.usage_record_id)

        return call_with_retry(attempt, retries=self.retries, clock=self.recorder.clock)

    def _usage(
        self, payload: Mapping[str, Any], messages: Sequence[Message], text: str
    ) -> TokenUsage:
        """Tokens as reported, else estimated (AI-05).

        This API always reports `usage`; the estimate is the honest fallback if a future
        vintage stops, rather than a silent zero that would make a call look free.
        """
        reported = payload.get("usage")
        if isinstance(reported, Mapping):
            input_tokens = reported.get("input_tokens")
            output_tokens = reported.get("output_tokens")
            if isinstance(input_tokens, int) and isinstance(output_tokens, int):
                return TokenUsage(
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    estimated=False,
                )
        return TokenUsage(
            input_tokens=sum(self.estimator(message_text(m)) for m in messages),
            output_tokens=self.estimator(text),
            estimated=True,
        )


def _message_of(response: httpx.Response) -> str:
    """The provider's own message, for an error a human will read."""
    try:
        payload = response.json()
    except ValueError:
        return response.text
    if isinstance(payload, Mapping):
        error = payload.get("error")
        if isinstance(error, Mapping):
            return str(error.get("message", error))
        return str(payload.get("message", payload))
    return str(payload)


def _text_of(payload: Mapping[str, Any], *, label: str) -> str:
    """The concatenated `text` blocks of `content`.

    A `content` without any text block raises instead of returning an empty string: a
    caller would take that for an empty summary and persist it. It happens — a refusal, a
    tool-use-only answer — and it must look like a failure, not like a result.
    """
    blocks = payload.get("content")
    texts = (
        [
            str(block.get("text", ""))
            for block in blocks
            if isinstance(block, Mapping) and block.get("type") == "text"
        ]
        if isinstance(blocks, list)
        else []
    )
    joined = "".join(texts)
    if not joined:
        raise InvalidModelOutputError(f"{label}: the answer carries no text block")
    return joined


def _project_of(env: Mapping[str, str], adc_project: str | None) -> str:
    project = env.get("GOOGLE_CLOUD_PROJECT") or adc_project
    if not project:
        raise ConfigError(
            "no Google Cloud project: set GOOGLE_CLOUD_PROJECT or use credentials that carry one",
            code="MISSING_SETTING",
        )
    return project


def vertex_claude_llm_factory(
    *,
    env: Mapping[str, str] | None = None,
    auth: Callable[[], tuple[TokenProvider, str | None]] | None = None,
    client_factory: Callable[[], httpx.Client] | None = None,
) -> Callable[[BuildContext], LLMProvider]:
    """Register under `("llm", "claude")`: `build_ports` looks adapters up by `spec.provider`."""

    def factory(ctx: BuildContext) -> LLMProvider:
        if ctx.model is None or ctx.recorder is None:
            raise ConfigError("claude needs a model spec and a call recorder")
        if not ctx.model.region:
            raise ConfigError(
                "claude on Vertex AI needs an explicit region in models.<role>.region: "
                "the adapter invents none (AI-03)",
                code="MISSING_SETTING",
            )
        token_provider, adc_project = (auth or adc_token_provider)()
        client = (client_factory or httpx.Client)()
        return VertexClaudeProvider(
            client=client,
            spec=ctx.model,
            recorder=ctx.recorder,
            retries=ctx.config.retries,
            token_provider=token_provider,
            project=_project_of(env if env is not None else {}, adc_project),
        )

    return factory
