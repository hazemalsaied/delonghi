"""Typed business errors. Each error carries a stable `code`.

The full hierarchy is completed with the orchestrator (T-007).
"""

from __future__ import annotations


class DelonghiError(Exception):
    """Base class of all business errors."""

    code: str = "DELONGHI_ERROR"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code


class ConfigError(DelonghiError):
    """The pipeline configuration cannot be read (CFG-02)."""

    code = "INVALID_CONFIG"


class ArtifactNotFoundError(DelonghiError):
    """No artifact exists at the requested logical path (ARCH-20)."""

    code = "ARTIFACT_NOT_FOUND"


class UndeterminedLanguageError(DelonghiError):
    """The main language is unknown (`und`), so a value depending on it cannot be derived."""

    code = "UNDETERMINED_LANGUAGE"


class TransientError(DelonghiError):
    """A provider or network failure worth retrying (STEP-08). Adapters map their errors to it."""

    code = "TRANSIENT_ERROR"


class DependencyNotSatisfiedError(DelonghiError):
    """A dependency of the step is neither `done` nor `skipped` (STEP-06)."""

    code = "DEPENDENCY_NOT_SATISFIED"


class UnknownStepError(DelonghiError):
    code = "UNKNOWN_STEP"


class JobNotFoundError(DelonghiError):
    code = "JOB_NOT_FOUND"


class PromptNotFoundError(DelonghiError):
    """No prompt file for this name and version (STEP-04)."""

    code = "PROMPT_NOT_FOUND"


class InvalidPromptError(DelonghiError):
    """A prompt file is malformed or its header contradicts its file name (STEP-04)."""

    code = "INVALID_PROMPT"


class InvalidStateTransitionError(DelonghiError):
    """A document state change outside the §5.3 state table."""

    code = "INVALID_STATE_TRANSITION"


class ValidationRequiredError(DelonghiError):
    """Sequence B cannot start before human validation (SEQ-02)."""

    code = "VALIDATION_REQUIRED"


class PriceUnknownError(DelonghiError):
    """No price in `pricing.yaml` for tokens or pages actually consumed (USE-02, OPEN-06)."""

    code = "PRICE_UNKNOWN"


class QuotaExceededError(DelonghiError):
    """The action would exceed a quota (USE-06, ROLE-15)."""

    code = "QUOTA_EXCEEDED"


class PromptRenderError(DelonghiError):
    """A prompt template cannot be rendered: missing, undeclared or invalid variables (ADR-022)."""

    code = "PROMPT_RENDER_ERROR"


class InvalidModelOutputError(DelonghiError):
    """A structured model output still fails validation after one retry (AI-04)."""

    code = "INVALID_MODEL_OUTPUT"


class ProviderRequestError(DelonghiError):
    """A model provider rejected the request (4xx other than rate limiting): not retried."""

    code = "PROVIDER_REQUEST_ERROR"


class UnsupportedLanguageError(DelonghiError, ValueError):
    """A language outside `fra`, `eng`, `ara` (and `und`) (NFR-ML-01)."""

    code = "UNSUPPORTED_LANGUAGE"
