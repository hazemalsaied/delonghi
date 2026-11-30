"""`DeepSeekProvider`: the `LLMProvider` port on the direct DeepSeek API (AI-01, ADR-003).

- AI-01 / OBS-09: standard OpenAI client with the DeepSeek `base_url`; the Langfuse
  generation is created explicitly by `ModelCallRecorder` (no `langfuse.openai`).
- AI-04, AI-05, STEP-08, OBS-14: see `openai_compat.py`.
- GEN-11: the same adapter serves the CLI and the cloud worker.
The API key is read from `DEEPSEEK_API_KEY` (CFG-06): set locally, and injected from
Secret Manager as an environment variable by Cloud Run in the cloud.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from typing import Any

import openai

from delonghi.adapters.providers.openai_compat import OpenAICompatibleProvider, estimate_tokens
from delonghi.core.container import BuildContext
from delonghi.core.errors import ConfigError
from delonghi.core.ports import LLMProvider

__all__ = ["DEEPSEEK_BASE_URL", "DeepSeekProvider", "deepseek_provider_factory", "estimate_tokens"]

DEEPSEEK_BASE_URL = "https://api.deepseek.com"


class DeepSeekProvider(OpenAICompatibleProvider):
    """DeepSeek chat completions (roles `light` and `strong` by default, GEN-19)."""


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
