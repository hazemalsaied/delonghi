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


class PdfEncryptedError(DelonghiError):
    """The PDF is encrypted and no password is available (P0-06)."""

    code = "PDF_ENCRYPTED"


class PdfInvalidError(DelonghiError):
    """The file cannot be read as a PDF, or has no page."""

    code = "PDF_INVALID"


class PdfTooLargeError(DelonghiError):
    """The PDF exceeds `limits.max_upload_mb` (NFR-22)."""

    code = "PDF_TOO_LARGE"


class DuplicateDocumentError(DelonghiError):
    """A document with the same content already exists (NAM-07); the user chooses what to do."""

    code = "DUPLICATE_DOCUMENT"

    def __init__(self, message: str, *, slug: str) -> None:
        super().__init__(message)
        self.slug = slug


class OcrError(DelonghiError):
    """The OCR engine failed or is not installed (ARCH-24)."""

    code = "OCR_FAILED"


class ImageInvalidError(DelonghiError):
    """Unreadable image or invalid crop box (ARCH-34, P2-04)."""

    code = "IMAGE_INVALID"


class CoverNotFoundError(DelonghiError):
    """No cover could be obtained for the requested rectification (P2-04)."""

    code = "COVER_NOT_FOUND"


class InvalidRectificationError(DelonghiError):
    """A rectification lacks its parameter, or targets a page or file it may not use (P2-04)."""

    code = "INVALID_RECTIFICATION"


class DocumentNotFoundError(DelonghiError):
    """No document with this slug."""

    code = "DOCUMENT_NOT_FOUND"


class SummaryNotFoundError(DelonghiError):
    """No summary covers the requested node (P11-07)."""

    code = "SUMMARY_NOT_FOUND"


class TeiInvalidError(DelonghiError):
    """The produced TEI document does not validate against `schemas/tei/delonghi.rng` (P13-05)."""

    code = "TEI_INVALID"


class StateDocumentTooLargeError(DelonghiError):
    """A `StateStore` entity serializes to more than 900 KiB (DATA-12)."""

    code = "STATE_DOCUMENT_TOO_LARGE"


class NothingToGenerateError(DelonghiError):
    """A generation worker was handed a job with no sequence B and no scheduled step.

    The job exists, so this is not `JOB_NOT_FOUND`: either the document never reached
    `generation_scheduled`, or a previously scheduled step has since failed.
    """

    code = "NOTHING_TO_GENERATE"


class InvalidSummaryPlanError(DelonghiError):
    """A hand-revised summary plan violates an invariant of P8-05 (P8-08).

    Refused rather than silently rebuilt: rebuilding is the right answer to a bad plan
    from a model, but a plan revised by hand is somebody's work, and replacing it
    without a word would discard the merges and splits they just made. Accepting it
    would be worse still, since P9 would summarize a document whose units do not
    cover it.
    """

    code = "INVALID_SUMMARY_PLAN"


class InvalidDemoDocumentError(DelonghiError):
    """A document whose rights level would keep it invisible to a `viewer`.

    ROLE-01 and ROLE-13 only expose demonstration documents that are `public_domain`
    or `licensed`, so marking a `copyrighted` one would create a demonstration
    document nobody can see.
    """

    code = "INVALID_DEMO_DOCUMENT"


class NothingToAnalyseError(DelonghiError):
    """An analysis worker was handed a job with no sequence A to run and no scheduled step.

    The job exists, so this is not `JOB_NOT_FOUND`: either the document is already past
    analysis and nothing was marked to run again, or a previously scheduled step has
    since failed. Mirrors `NothingToGenerateError` on the generation side.
    """

    code = "NOTHING_TO_ANALYSE"
