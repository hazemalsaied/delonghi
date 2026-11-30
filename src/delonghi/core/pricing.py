"""Pricing grid and pricing windows (USE-02, USE-03, SCH-01, SCH-02).

`config/pricing.yaml` is versioned and dated. Windows are given in UTC per weekday;
a window whose end is not after its start runs past midnight. A provider without
peak window is billed at a single `flat` rate.

Prices are in USD per million tokens, or per page (`per_page`). A `null` price is
unknown (OPEN-06). `check_model_prices` refuses, before any call, a model whose input
or output price is unknown, so that a paid call is never counted as free. An unknown
cached-input price falls back to the input price (no discount assumed); an unknown
`per_page` price means pages are not billed separately.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field as PydanticField
from pydantic import ValidationError, field_validator, model_validator

from delonghi.core.errors import ConfigError, PriceUnknownError
from delonghi.core.model_calls import PricingFn
from delonghi.core.models import PricingWindow
from delonghi.core.models.base import CoreModel
from delonghi.core.models.usage import NonNegativeFloat, UnitPrices
from delonghi.core.ports.calls import Pricing, TokenUsage

Day = Literal["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
WEEKDAYS: tuple[Day, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
PER_MILLION = 1_000_000
_HHMM = re.compile(r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


class WindowRule(CoreModel):
    days: list[Day] = PydanticField(min_length=1)
    start: str
    end: str

    @field_validator("start", "end")
    @classmethod
    def _hhmm(cls, value: str) -> str:
        if not _HHMM.match(value):
            raise ValueError(f"time must be HH:MM, got {value!r}")
        return value

    def intervals_around(self, moment: datetime) -> list[tuple[datetime, datetime]]:
        """Concrete intervals that may contain `moment` (rules starting the day before or that day)."""
        start, end = time.fromisoformat(self.start), time.fromisoformat(self.end)
        found: list[tuple[datetime, datetime]] = []
        for offset in (-1, 0):
            day = moment.date() + timedelta(days=offset)
            if WEEKDAYS[day.weekday()] not in self.days:
                continue
            begin = datetime.combine(day, start, tzinfo=UTC)
            finish = datetime.combine(day, end, tzinfo=UTC)
            if finish <= begin:
                finish += timedelta(days=1)
            found.append((begin, finish))
        return found


class ProviderWindows(CoreModel):
    timezone_note: str | None = None
    peak: list[WindowRule] = PydanticField(default_factory=list)


class Prices(CoreModel):
    input: NonNegativeFloat | None = None
    cached_input: NonNegativeFloat | None = None
    output: NonNegativeFloat | None = None
    per_page: NonNegativeFloat | None = None


class ModelPrices(CoreModel):
    verified: bool = False
    peak: Prices | None = None
    off_peak: Prices | None = None
    flat: Prices | None = None

    @model_validator(mode="after")
    def _has_prices(self) -> ModelPrices:
        if self.flat is None and (self.peak is None or self.off_peak is None):
            raise ValueError("define `flat`, or both `peak` and `off_peak`")
        return self

    def for_window(self, window: PricingWindow) -> Prices:
        if window is PricingWindow.PEAK and self.peak is not None:
            return self.peak
        if window is PricingWindow.OFF_PEAK and self.off_peak is not None:
            return self.off_peak
        assert self.flat is not None  # guaranteed by PricingGrid validation
        return self.flat


class PricingGrid(CoreModel):
    version: int = PydanticField(ge=1)
    effective_from: date
    windows: dict[str, ProviderWindows] = PydanticField(default_factory=dict)
    models: dict[str, ModelPrices] = PydanticField(default_factory=dict)
    """Keyed by `provider/model`."""

    @model_validator(mode="after")
    def _windowed_prices_need_windows(self) -> PricingGrid:
        for key, prices in self.models.items():
            provider = key.split("/", 1)[0]
            windows = self.windows.get(provider)
            if prices.flat is None and (windows is None or not windows.peak):
                raise ValueError(
                    f"{key} has peak/off-peak prices but {provider} has no peak window"
                )
        return self


def load_pricing(path: Path) -> PricingGrid:
    try:
        return PricingGrid.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise ConfigError(f"invalid pricing grid {path}: {exc}") from exc


def _utc(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError("pricing needs a timezone-aware datetime")
    return moment.astimezone(UTC)


def _peak_interval(
    grid: PricingGrid, provider: str, moment: datetime
) -> tuple[datetime, datetime] | None:
    windows = grid.windows.get(provider)
    if windows is None:
        return None
    for rule in windows.peak:
        for begin, finish in rule.intervals_around(moment):
            if begin <= moment < finish:
                return begin, finish
    return None


def is_peak(grid: PricingGrid, provider: str, moment: datetime) -> bool:
    return _peak_interval(grid, provider, _utc(moment)) is not None


def pricing_window(grid: PricingGrid, provider: str, moment: datetime) -> PricingWindow:
    windows = grid.windows.get(provider)
    if windows is None or not windows.peak:
        return PricingWindow.FLAT
    return PricingWindow.PEAK if is_peak(grid, provider, moment) else PricingWindow.OFF_PEAK


def next_off_peak_start(grid: PricingGrid, provider: str, moment: datetime) -> datetime:
    """`moment` itself if off-peak, else the end of the (possibly chained) peak windows (SCH-03)."""
    current = _utc(moment)
    for _ in range(7 * 24):  # a full week of chained windows at most
        interval = _peak_interval(grid, provider, current)
        if interval is None:
            return current
        current = interval[1]
    raise ConfigError(f"provider {provider} has no off-peak time")


def _cost(rate: float | None, quantity: int, divisor: int, what: str, key: str) -> float:
    if quantity == 0:
        return 0.0
    if rate is None:
        raise PriceUnknownError(f"no {what} price for {key} in pricing grid (OPEN-06)")
    return quantity * rate / divisor


def compute_pricing(
    grid: PricingGrid, provider: str, model: str, usage: TokenUsage, at: datetime
) -> Pricing:
    """Cost of one call at its start time (USE-02)."""
    key = f"{provider}/{model}"
    entry = grid.models.get(key)
    if entry is None:
        raise PriceUnknownError(f"model {key} is not in the pricing grid")
    window = pricing_window(grid, provider, at)
    prices = entry.for_window(window)
    cost = (
        _cost(prices.input, usage.input_tokens, PER_MILLION, "input", key)
        + _cost(
            prices.cached_input if prices.cached_input is not None else prices.input,
            usage.cached_input_tokens,
            PER_MILLION,
            "cached input",
            key,
        )
        + _cost(prices.output, usage.output_tokens, PER_MILLION, "output", key)
        + (usage.pages or 0) * (prices.per_page or 0.0)
    )
    return Pricing(
        window=window,
        unit_prices=UnitPrices(
            input=prices.input,
            cached_input=prices.cached_input,
            output=prices.output,
            page=prices.per_page,
        ),
        cost_usd=round(cost, 10),
    )


def check_model_prices(grid: PricingGrid, provider: str, model: str) -> None:
    """Refuse a model whose input or output price is unknown, before any call (USE-02, OPEN-06)."""
    key = f"{provider}/{model}"
    entry = grid.models.get(key)
    if entry is None:
        raise PriceUnknownError(f"model {key} is not in the pricing grid")
    for name, prices in (("peak", entry.peak), ("off_peak", entry.off_peak), ("flat", entry.flat)):
        if prices is not None and (prices.input is None or prices.output is None):
            raise PriceUnknownError(
                f"{key}: {name} input/output price unknown in pricing grid (OPEN-06)"
            )


def pricing_function(grid: PricingGrid) -> PricingFn:
    """Adapter for `ModelCallRecorder(pricing=...)`."""

    def price(provider: str, model: str, usage: TokenUsage, at: datetime) -> Pricing:
        return compute_pricing(grid, provider, model, usage, at)

    return price
