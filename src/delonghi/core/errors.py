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
