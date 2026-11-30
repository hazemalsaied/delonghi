"""Value objects shared by the model-calling ports (`LLMProvider`, `VisionProvider`)."""

from __future__ import annotations

from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, Slug, StepId
from delonghi.core.models.enums import PricingWindow
from delonghi.core.models.usage import NonNegativeFloat, UnitPrices


class CallContext(CoreModel):
    """Where a model call happens: used for the usage record (USE-01) and tracing (OBS-05)."""

    slug: Slug
    version: int = PydanticField(ge=1)
    step: StepId
    unit_id: str | None = None
    job_id: str | None = None
    batch_id: str | None = None
    user_id: str | None = None


class TokenUsage(CoreModel):
    """Tokens (and pages) consumed by one call. `estimated` follows AI-05.

    `input_tokens` are billed at the input price and exclude `cached_input_tokens`,
    billed at the cached-input price (DeepSeek "cache miss" / "cache hit").
    """

    input_tokens: int = PydanticField(default=0, ge=0)
    cached_input_tokens: int = PydanticField(default=0, ge=0)
    output_tokens: int = PydanticField(default=0, ge=0)
    pages: int | None = PydanticField(default=None, ge=0)
    estimated: bool = False


class Pricing(CoreModel):
    """Cost of one call, computed when the call is made (USE-02)."""

    window: PricingWindow
    unit_prices: UnitPrices
    cost_usd: NonNegativeFloat


__all__ = ["CallContext", "Pricing", "TokenUsage", "UnitPrices"]
