"""Usage ledger records (USE-01) and per-document totals."""

from __future__ import annotations

from typing import Annotated

from pydantic import AwareDatetime
from pydantic import Field as PydanticField

from delonghi.core.models.base import CoreModel, PersistedModel, Slug, StepId
from delonghi.core.models.enums import CallStatus, PricingWindow

NonNegativeFloat = Annotated[float, PydanticField(ge=0.0)]


class UnitPrices(CoreModel):
    """Prices applied to a call, in USD per million tokens, or per page."""

    input: NonNegativeFloat | None = None
    cached_input: NonNegativeFloat | None = None
    output: NonNegativeFloat | None = None
    page: NonNegativeFloat | None = None


class UsageRecord(PersistedModel):
    """One model call (USE-01)."""

    slug: Slug
    version: int = PydanticField(ge=1)
    step: StepId
    unit_id: str | None = None
    provider: str
    model: str
    input_tokens: int = PydanticField(ge=0)
    cached_input_tokens: int = PydanticField(ge=0)
    output_tokens: int = PydanticField(ge=0)
    estimated: bool = PydanticField(default=False, description="Token counts were estimated.")
    pages: int | None = PydanticField(default=None, ge=0)
    pricing_window: PricingWindow
    unit_prices: UnitPrices
    cost_usd: NonNegativeFloat
    latency_ms: int = PydanticField(ge=0)
    prompt_version: str | None = None
    status: CallStatus
    timestamp: AwareDatetime


class UsageTotals(CoreModel):
    calls: int = PydanticField(default=0, ge=0)
    input_tokens: int = PydanticField(default=0, ge=0)
    cached_input_tokens: int = PydanticField(default=0, ge=0)
    output_tokens: int = PydanticField(default=0, ge=0)
    pages: int = PydanticField(default=0, ge=0)
    cost_usd: NonNegativeFloat = 0.0


class UsageSummary(CoreModel):
    """Totals of a document, per step and per model."""

    total: UsageTotals = PydanticField(default_factory=UsageTotals)
    by_step: dict[str, UsageTotals] = PydanticField(default_factory=dict)
    by_model: dict[str, UsageTotals] = PydanticField(default_factory=dict)
