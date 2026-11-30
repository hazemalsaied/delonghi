"""Vertex AI managed models (MaaS) through the OpenAI-compatible endpoint (AI-02, ADR-023).

- Endpoint: `https://{host}/v1/projects/{project}/locations/{region}/endpoints/openapi`
  (host `aiplatform.googleapis.com` for `global`, `{region}-aiplatform.googleapis.com` otherwise).
- Authentication: Application Default Credentials (`google-auth`), Bearer token refreshed
  before each call (tokens expire after about an hour).
- `VertexVisionProvider` (`vision` role, default `deepseek-v4.1-flash-maas`, region `global`):
  the page image is sent as a base64 `data:` URI; the generation carries the prompt and the
  page reference only, never the image (OBS-10, OBS-11). One page is recorded per call.
- `VertexChatProvider`: the same endpoint for text roles (Gemini as an option, AI-03).
Claude on Vertex AI does not use this endpoint (Anthropic `rawPredict`): not supported here.
The project comes from `GOOGLE_CLOUD_PROJECT`, or from the ADC credentials.
"""

from __future__ import annotations

import base64
import os
import threading
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import openai
from pydantic import JsonValue

from delonghi.adapters.providers.openai_compat import OpenAICompatibleProvider
from delonghi.adapters.providers.structured import Message, complete_validated
from delonghi.core.container import BuildContext
from delonghi.core.errors import ConfigError
from delonghi.core.ports import LLMProvider, VisionProvider, VisionRequest, VisionResponse

CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"
TokenProvider = Callable[[], str]


def vertex_base_url(project: str, region: str) -> str:
    host = (
        "aiplatform.googleapis.com" if region == "global" else f"{region}-aiplatform.googleapis.com"
    )
    return f"https://{host}/v1/projects/{project}/locations/{region}/endpoints/openapi"


class VertexChatProvider(OpenAICompatibleProvider):
    """Text completion on a Vertex AI managed model (optional `light`/`strong` roles)."""

    def __init__(self, *, token_provider: TokenProvider, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        self.token_provider = token_provider

    def _client_for_call(self) -> Any:
        return self.client.with_options(api_key=self.token_provider())


class VertexVisionProvider(VertexChatProvider):
    """Page image analysis (OCR fallback, visual TOC, classification) — `vision` role."""

    def analyze(self, request: VisionRequest) -> VisionResponse:
        data = base64.b64encode(request.image).decode("ascii")
        messages: list[Message] = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": request.prompt},
                    {
                        "type": "image_url",
                        "image_url": {"url": f"data:{request.media_type};base64,{data}"},
                    },
                ],
            }
        ]
        context = request.context
        trace_input: JsonValue = {
            "prompt": request.prompt,
            "page": {"slug": context.slug, "version": context.version, "index": request.page_index},
        }

        def send(batch: Sequence[Message], metadata: Mapping[str, JsonValue]) -> VisionResponse:
            exchange = self._exchange(
                context=context,
                prompt_name=request.prompt_name,
                prompt_version=request.prompt_version,
                messages=batch,
                trace_input=trace_input,
                schema=request.output_schema,
                temperature=None,
                max_tokens=None,
                metadata=metadata,
                pages=1,
            )
            return VisionResponse(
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


# --- factories ------------------------------------------------------------------------------------


def adc_token_provider() -> tuple[TokenProvider, str | None]:  # pragma: no cover - needs ADC
    """Token provider from Application Default Credentials, and the ADC project if any."""
    import google.auth
    from google.auth.transport.requests import Request

    credentials, project = google.auth.default(scopes=[CLOUD_PLATFORM_SCOPE])
    lock = threading.Lock()  # concurrent calls must not refresh at the same time

    def token() -> str:
        with lock:
            if not credentials.valid:
                credentials.refresh(Request())
            return str(credentials.token)

    return token, project


def _openai_client(**kwargs: Any) -> Any:  # pragma: no cover - real client, live tests only
    return openai.OpenAI(**kwargs, max_retries=0)  # retries are ours (STEP-08)


def _build(
    cls: type[VertexChatProvider],
    ctx: BuildContext,
    env: Mapping[str, str] | None,
    auth: Callable[[], tuple[TokenProvider, str | None]] | None,
    client_factory: Callable[..., Any] | None,
) -> VertexChatProvider:
    if ctx.model is None or ctx.recorder is None:
        raise ConfigError("vertex provider needs a model spec and a call recorder")
    token_provider, adc_project = (auth or adc_token_provider)()
    project = (os.environ if env is None else env).get("GOOGLE_CLOUD_PROJECT") or adc_project
    if not project:
        raise ConfigError(
            "GOOGLE_CLOUD_PROJECT is not set and ADC has no project", code="MISSING_SETTING"
        )
    region = ctx.model.region or "global"
    client = (client_factory or _openai_client)(
        api_key=token_provider(), base_url=vertex_base_url(project, region)
    )
    return cls(
        client=client,
        spec=ctx.model,
        recorder=ctx.recorder,
        retries=ctx.config.retries,
        token_provider=token_provider,
    )


def vertex_vision_factory(
    *,
    env: Mapping[str, str] | None = None,
    auth: Callable[[], tuple[TokenProvider, str | None]] | None = None,
    client_factory: Callable[..., Any] | None = None,
) -> Callable[[BuildContext], VisionProvider]:
    """Registry factory for `vision` with provider `vertex`."""

    def factory(ctx: BuildContext) -> VisionProvider:
        provider = _build(VertexVisionProvider, ctx, env, auth, client_factory)
        assert isinstance(provider, VertexVisionProvider)
        return provider

    return factory


def vertex_llm_factory(
    *,
    env: Mapping[str, str] | None = None,
    auth: Callable[[], tuple[TokenProvider, str | None]] | None = None,
    client_factory: Callable[..., Any] | None = None,
) -> Callable[[BuildContext], LLMProvider]:
    """Registry factory for `llm` with provider `vertex` (e.g. Gemini, AI-03)."""

    def factory(ctx: BuildContext) -> LLMProvider:
        return _build(VertexChatProvider, ctx, env, auth, client_factory)

    return factory
