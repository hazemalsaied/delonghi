"""Enumerations shared by the whole data model. Each one is defined only here."""

from __future__ import annotations

from enum import StrEnum


class StepStatus(StrEnum):
    """Status of a pipeline step or job (§5.1)."""

    PENDING = "pending"
    SCHEDULED = "scheduled"
    RUNNING = "running"
    REVIEW = "review"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


class DocumentState(StrEnum):
    """State of a document across sequences A and B (§5.3)."""

    ANALYSIS_PENDING = "analysis_pending"
    ANALYSIS_RUNNING = "analysis_running"
    AWAITING_VALIDATION = "awaiting_validation"
    GENERATION_SCHEDULED = "generation_scheduled"
    GENERATION_RUNNING = "generation_running"
    COMPLETED = "completed"
    FAILED = "failed"


class Sequence(StrEnum):
    """Pipeline sequence (SEQ-01)."""

    A = "A"
    B = "B"


class RightsLevel(StrEnum):
    PUBLIC_DOMAIN = "public_domain"
    LICENSED = "licensed"
    COPYRIGHTED = "copyrighted"


class DocType(StrEnum):
    """Native, scanned or mixed document (P0-07)."""

    NATIVE = "native"
    SCANNED = "scanned"
    MIXED = "mixed"


class DocumentKind(StrEnum):
    """Book or article (P3-08)."""

    BOOK = "book"
    ARTICLE = "article"


class NumberingSystem(StrEnum):
    """Page numbering systems (P4-06, P6-03)."""

    ARABIC = "arabic"
    ROMAN = "roman"
    ARABIC_INDIC = "arabic_indic"
    PERSIAN = "persian"
    NONE = "none"


class TocEntryStatus(StrEnum):
    """Verification status of a table of contents entry (P6-06)."""

    VERIFIED = "verified"
    SHIFTED = "shifted"
    FUZZY = "fuzzy"
    MISSING = "missing"


class NodeKind(StrEnum):
    """Structure node types (P7-03)."""

    FRONT_MATTER = "front_matter"
    PREFACE = "preface"
    INTRODUCTION = "introduction"
    PART = "part"
    CHAPTER = "chapter"
    SECTION = "section"
    SUBSECTION = "subsection"
    CONCLUSION = "conclusion"
    APPENDIX = "appendix"
    NOTES = "notes"
    BIBLIOGRAPHY = "bibliography"
    INDEX = "index"
    OTHER = "other"


class SummaryStrategy(StrEnum):
    """Summary plan strategies (P8-02, and `single` for articles, P8-09)."""

    CHAPTERS = "chapters"
    AGGREGATE_SMALL_CHAPTERS = "aggregate_small_chapters"
    AGGREGATE_SECTIONS = "aggregate_sections"
    SPLIT_LARGE_CHAPTERS = "split_large_chapters"
    MIXED = "mixed"
    SINGLE = "single"


class UnitKind(StrEnum):
    """Summary unit types (P8-03)."""

    NODE = "node"
    AGGREGATE = "aggregate"
    SYNTHETIC_PART = "synthetic_part"
    SPLIT = "split"


class SummaryLevel(StrEnum):
    """Reduction levels (P8-07)."""

    UNIT = "unit"
    PART = "part"
    BOOK = "book"


class TranslationTargetType(StrEnum):
    """Elements that can be translated (P11-01)."""

    TITLE = "title"
    TOC_ENTRY = "toc_entry"
    SUMMARY = "summary"
    THEME = "theme"
    SUBJECT = "subject"


class CoverOperation(StrEnum):
    """Cover rectifications (P2-04)."""

    SELECT_PAGE = "select_page"
    CROP = "crop"
    UPLOAD = "upload"
    ISBN = "isbn"


class JobMode(StrEnum):
    ONESHOT = "oneshot"
    BATCH = "batch"


class LlmSchedule(StrEnum):
    """Resolved scheduling mode of a job (SCH-03, SCH-07)."""

    NOW = "now"
    OFF_PEAK = "off_peak"


class ReviewGate(StrEnum):
    """Validation gate between sequences (SEQ-08)."""

    REQUIRED = "required"
    AUTO = "auto"


class RequestStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class Role(StrEnum):
    """Cumulative roles, in increasing order (ROLE-10)."""

    VIEWER = "viewer"
    TESTER = "tester"
    ONESHOT = "oneshot"
    BATCH = "batch"
    ADMIN = "admin"


class PricingWindow(StrEnum):
    """Pricing window of a model call (USE-01)."""

    PEAK = "peak"
    OFF_PEAK = "off_peak"
    FLAT = "flat"


class CallStatus(StrEnum):
    OK = "ok"
    ERROR = "error"


class Environment(StrEnum):
    """Execution environment tagged on traces (OBS-05)."""

    LOCAL = "local"
    TEST = "test"
    PROD = "prod"
