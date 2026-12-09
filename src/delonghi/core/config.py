"""Pipeline configuration (SPEC §10, CFG-01 to CFG-06).

`PipelineConfig` is the single model validating both the CLI YAML file and API payloads.
Its defaults are the reference configuration, mirrored by `config/default.yaml`.
Values set to `auto` are kept as such in the effective configuration and resolved
by the `resolve_*` functions once the context (document, job) is known.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Annotated, Any, Literal, Self

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    NonNegativeInt,
    PositiveInt,
    ValidationError,
    model_validator,
)
from pydantic import Field as PydanticField

from delonghi.core.errors import ConfigError, UndeterminedLanguageError
from delonghi.core.models.enums import Environment, JobMode, LlmSchedule, ReviewGate

PRESETS: tuple[str, ...] = ("fast", "quality", "arabic_scanned")

Auto = Literal["auto"]
SupportedLanguage = Literal["fra", "eng", "ara"]
SUPPORTED_LANGUAGES: tuple[SupportedLanguage, ...] = ("fra", "eng", "ara")


def _unique(values: list[SupportedLanguage]) -> list[SupportedLanguage]:
    if len(set(values)) != len(values):
        raise ValueError("languages must not contain duplicates")
    return values


LanguageList = Annotated[list[SupportedLanguage], AfterValidator(_unique)]
ModelRole = Literal["light", "strong"]

HEAD_PAGES_SHORT = 15
HEAD_PAGES_LONG = 23
HEAD_PAGES_THRESHOLD = 300


class _Section(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


# --- models -----------------------------------------------------------------------------------


class ModelSpec(_Section):
    provider: str = PydanticField(min_length=1)
    model: str = PydanticField(min_length=1)
    temperature: float = PydanticField(default=0.0, ge=0.0, le=2.0)
    region: str | None = None


class ModelsConfig(_Section):
    light: ModelSpec = ModelSpec(provider="deepseek", model="deepseek-v4-flash")
    strong: ModelSpec = ModelSpec(provider="deepseek", model="deepseek-v4-pro")
    vision: ModelSpec = ModelSpec(
        provider="vertex", model="deepseek-v4.1-flash-maas", region="global"
    )


# --- steps ------------------------------------------------------------------------------------


class PreanalysisConfig(_Section):
    head_pages: PositiveInt | Auto = "auto"
    tail_pages: NonNegativeInt = 8
    lowres_ocr_min_confidence: float = PydanticField(default=0.6, ge=0.0, le=1.0)


class CoverConfig(_Section):
    page: PositiveInt | Auto = "auto"


class MetadataConfig(_Section):
    enrich: list[Literal["openlibrary", "googlebooks"]] = ["openlibrary"]
    article_max_pages: PositiveInt = 25


class TocDraftConfig(_Section):
    visual_for_languages: LanguageList = ["ara"]
    visual_fallback_min_score: float = PydanticField(default=0.6, ge=0.0, le=1.0)


class TocVerifyConfig(_Section):
    fuzzy_threshold: int = PydanticField(default=85, ge=0, le=100)
    search_window_pages: NonNegativeInt = 3
    min_verified_ratio: float = PydanticField(default=0.8, ge=0.0, le=1.0)


class TocConfig(_Section):
    draft: TocDraftConfig = TocDraftConfig()
    verify: TocVerifyConfig = TocVerifyConfig()


class OcrConfig(_Section):
    mode: Literal["auto", "force", "off"] = "auto"
    engine: Literal["tesseract"] = "tesseract"
    fallback: Literal["none", "vision"] = "none"
    min_confidence: float = PydanticField(default=0.75, ge=0.0, le=1.0)
    force_vision_pages: list[PositiveInt] = []
    force_vision_all: bool = False


class ExtractConfig(_Section):
    ocr: OcrConfig = OcrConfig()
    remove_headers_footers: bool = True
    max_pages_per_slice: PositiveInt = 300
    """ARCH-43: above this many pages, P5 extracts the document slice by slice.

    The threshold is also the size of a slice: ARCH-43 names 300 pages and says
    nothing about how large a slice should be, so one setting is enough and a
    second one would have to be explained. A document at the threshold exactly
    stays a single pass."""
    keep: list[Literal["footnotes", "images", "tables", "figures"]] = [
        "footnotes",
        "images",
        "tables",
        "figures",
    ]


class SummaryPlanConfig(_Section):
    min_tokens: PositiveInt = 1500
    max_tokens: PositiveInt = 12000

    @model_validator(mode="after")
    def _check_bounds(self) -> Self:
        if self.min_tokens > self.max_tokens:
            raise ValueError("min_tokens must not exceed max_tokens")
        return self


class LengthsTokens(_Section):
    unit: PositiveInt = 1500
    part: PositiveInt = 2000
    book: PositiveInt = 2500


class SummarizeConfig(_Section):
    model: ModelRole = "strong"
    language: Literal["source"] = "source"
    concurrency: PositiveInt = 4
    lengths_tokens: LengthsTokens = LengthsTokens()
    length_tolerance: float = PydanticField(default=0.2, ge=0.0, le=1.0)
    max_summary_ratio: float = PydanticField(default=0.3, gt=0.0, le=1.0)


class ThematicConfig(_Section):
    model: ModelRole = "strong"


class TranslateConfig(_Section):
    model: ModelRole = "strong"
    targets: LanguageList | Auto = "auto"
    profile: str = PydanticField(default="default", min_length=1)


class ChunkConfig(_Section):
    max_tokens: PositiveInt = 512
    overlap_tokens: NonNegativeInt = 64
    inject_titles: bool = True

    @model_validator(mode="after")
    def _check_overlap(self) -> Self:
        if self.overlap_tokens >= self.max_tokens:
            raise ValueError("overlap_tokens must be lower than max_tokens")
        return self


class ExportConfig(_Section):
    formats: list[Literal["json", "jsonl", "markdown", "tei"]] = [
        "json",
        "jsonl",
        "markdown",
        "tei",
    ]


class StepsConfig(_Section):
    preanalysis: PreanalysisConfig = PreanalysisConfig()
    cover: CoverConfig = CoverConfig()
    metadata: MetadataConfig = MetadataConfig()
    toc: TocConfig = TocConfig()
    extract: ExtractConfig = ExtractConfig()
    summary_plan: SummaryPlanConfig = SummaryPlanConfig()
    summarize: SummarizeConfig = SummarizeConfig()
    thematic: ThematicConfig = ThematicConfig()
    translate: TranslateConfig = TranslateConfig()
    chunk: ChunkConfig = ChunkConfig()
    export: ExportConfig = ExportConfig()


# --- cross-cutting sections -------------------------------------------------------------------


class SchedulingConfig(_Section):
    llm_schedule: LlmSchedule | Auto = "auto"
    on_window_end: Literal["finish_step", "suspend"] = "finish_step"


class ReviewConfig(_Section):
    review_gate: ReviewGate = ReviewGate.REQUIRED
    stale_after_days: PositiveInt = 30


class ObservabilityConfig(_Section):
    tracer: Literal["langfuse", "noop"] = "langfuse"
    langfuse_host: str = PydanticField(
        default="https://cloud.langfuse.com", pattern=r"^https?://\S+$"
    )
    capture_io: Literal["full", "metadata_only"] = "full"
    sample_rate: float = PydanticField(default=1.0, ge=0.0, le=1.0)
    environment: Environment | Auto = "auto"


class RetriesConfig(_Section):
    max_attempts: PositiveInt = 4
    """Initial call plus 3 retries (STEP-08)."""
    backoff_seconds: list[NonNegativeInt] = [2, 8, 30]


class LimitsConfig(_Section):
    max_upload_mb: PositiveInt = 200
    delete_sources_after_days: PositiveInt | None = None
    """Automatic deletion of source PDFs after this many days; disabled by default (NFR-33)."""


# --- secrets guard (CFG-06) -------------------------------------------------------------------

# Matched on whole `_`-separated segments, so `max_tokens` is not taken for `token`.
_SECRET_KEY = re.compile(
    r"(?:^|_)(api_?key|secret|token|password|passwd|credentials?|private_?key)(?:_|$)", re.I
)
_SECRET_VALUE = re.compile(
    r"^(sk-[A-Za-z0-9_-]{8,}|pk-lf-[A-Za-z0-9-]{8,}|AIza[0-9A-Za-z_-]{30,}|ghp_[A-Za-z0-9]{20,})$"
)


def _find_secret(data: Any, path: str = "") -> str | None:
    if isinstance(data, Mapping):
        for key, value in data.items():
            child = f"{path}.{key}" if path else str(key)
            if _SECRET_KEY.search(str(key)):
                return child
            found = _find_secret(value, child)
            if found is not None:
                return found
    elif isinstance(data, list):
        for index, item in enumerate(data):
            found = _find_secret(item, f"{path}[{index}]")
            if found is not None:
                return found
    elif isinstance(data, str) and _SECRET_VALUE.match(data.strip()):
        return path
    return None


# --- root model -------------------------------------------------------------------------------


class PipelineConfig(_Section):
    """Single pipeline configuration model (CFG-01). Secrets are refused (CFG-06)."""

    model_config = ConfigDict(extra="forbid", frozen=True, title="PipelineConfig")

    version: Literal[1] = 1
    languages: LanguageList = PydanticField(default=["fra", "eng", "ara"], min_length=1)
    models: ModelsConfig = ModelsConfig()
    steps: StepsConfig = StepsConfig()
    scheduling: SchedulingConfig = SchedulingConfig()
    review: ReviewConfig = ReviewConfig()
    observability: ObservabilityConfig = ObservabilityConfig()
    retries: RetriesConfig = RetriesConfig()
    limits: LimitsConfig = LimitsConfig()

    @model_validator(mode="before")
    @classmethod
    def _refuse_secrets(cls, data: Any) -> Any:
        location = _find_secret(data)
        if location is not None:
            raise ValueError(
                f"secrets are not allowed in the pipeline configuration (found at '{location}'); "
                "use environment variables or Secret Manager"
            )
        return data


# --- loading and serialisation ----------------------------------------------------------------


def deep_merge(base: Mapping[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """Merge `override` into a copy of `base`. Mappings merge recursively; other values replace."""
    merged: dict[str, Any] = dict(base)
    for key, value in override.items():
        current = merged.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            merged[key] = deep_merge(current, value)
        else:
            merged[key] = value
    return merged


def load_config(*layers: Mapping[str, Any]) -> PipelineConfig:
    """Apply override layers on top of the defaults, in order, and validate (CFG-02)."""
    merged: dict[str, Any] = {}
    for layer in layers:
        merged = deep_merge(merged, layer)
    return PipelineConfig.model_validate(merged)


def read_yaml_layer(path: Path) -> dict[str, Any]:
    """Read one YAML override layer. An empty file is an empty layer."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"invalid YAML in {path}: {exc}") from exc
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must contain a mapping, got {type(data).__name__}")
    return data


def load_config_files(*paths: Path) -> PipelineConfig:
    """Load YAML layers (e.g. preset then user file) on top of the defaults.

    Validation errors are wrapped in `ConfigError` naming the files, for the CLI.
    """
    layers = [read_yaml_layer(path) for path in paths]
    try:
        return load_config(*layers)
    except ValidationError as exc:
        names = ", ".join(str(path) for path in paths) or "defaults"
        raise ConfigError(f"invalid configuration ({names}): {exc}") from exc


def dump_config_yaml(config: PipelineConfig) -> str:
    """Deterministic YAML of the effective configuration (CFG-04): model field order, UTF-8."""
    return yaml.safe_dump(
        config.model_dump(mode="json"),
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
    )


# --- `auto` resolution ------------------------------------------------------------------------


def resolve_head_pages(value: int | Auto, page_count: int) -> int:
    """P1-01: 15 pages up to 300 pages, 23 beyond, unless set explicitly."""
    if value != "auto":
        return value
    return HEAD_PAGES_SHORT if page_count <= HEAD_PAGES_THRESHOLD else HEAD_PAGES_LONG


def resolve_translation_targets(
    value: list[SupportedLanguage] | Auto, main_language: str
) -> list[SupportedLanguage]:
    """P11-03: languages of {fra, eng, ara} other than the main language.

    `auto` needs a known main language: with `und` (P0-05) the targets cannot be
    derived, so `UndeterminedLanguageError` is raised for the caller to report the
    document instead of translating it. Explicit targets are kept as given.
    """
    if value == "auto":
        if main_language not in SUPPORTED_LANGUAGES:
            raise UndeterminedLanguageError(
                f"cannot derive translation targets: main language is {main_language!r}"
            )
        candidates: Sequence[SupportedLanguage] = SUPPORTED_LANGUAGES
    else:
        candidates = value
    return [lang for lang in candidates if lang != main_language]


def resolve_llm_schedule(value: LlmSchedule | Auto, mode: JobMode) -> LlmSchedule:
    """`auto` means `off_peak` for batch jobs and `now` for one-shot jobs."""
    if value != "auto":
        return LlmSchedule(value)
    return LlmSchedule.OFF_PEAK if mode is JobMode.BATCH else LlmSchedule.NOW


def resolve_environment(
    value: Environment | Auto, *, running_tests: bool, in_cloud: bool
) -> Environment:
    """`auto`: `test` under the test suite, `prod` in the cloud, `local` otherwise (OBS-05)."""
    if value != "auto":
        return Environment(value)
    if running_tests:
        return Environment.TEST
    return Environment.PROD if in_cloud else Environment.LOCAL
