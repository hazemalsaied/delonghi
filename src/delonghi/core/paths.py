"""Logical artifact paths (SPEC §6.2, NAM-10 to NAM-12).

Paths are identical locally (`./runs/`) and in Cloud Storage (`gs://{bucket}/runs/`):
adapters only prepend their root. Steps never build these strings by hand.
Directories end with `/`; files do not.
"""

from __future__ import annotations

import re

from delonghi.core.ports import Storage, check_logical_path

RUNS_ROOT = "runs"

UPLOAD_ROOT = "uploads"
"""Uploads live apart from `runs/` (NAM-10): a file not yet attached to a document.

A document's slug only exists from P0 onward, so an upload cannot be filed under
`runs/{slug}/`. It is filed under its owner instead (see `upload_dir`).
"""

# Folder of each step, as in the NAM-10 tree. The prefix is the step number (NAM-11).
STEP_DIRS: dict[str, str] = {
    "P0": "00_ingest",
    "P1": "01_preanalysis",
    "P2": "02_cover",
    "P3": "03_metadata",
    "P4": "04_toc",
    "P5": "05_extract",
    "P6": "06_toc",
    "P7": "07_structure",
    "P8": "08_summary_plan",
    "P9": "09_summaries",
    "P10": "10_thematic",
    "P11": "11_translations",
    "P12": "12_chunks",
    "P13": "13_export",
}

_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*-[0-9a-f]{8}$")
_EXTENSION = re.compile(r"^[a-z0-9]+$")
_USER_ID = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


def _check_slug(slug: str) -> str:
    if not _SLUG.match(slug):
        raise ValueError(f"not a slug: {slug!r}")
    return slug


def _check_version(version: int) -> int:
    if version < 1:
        raise ValueError(f"version must be >= 1, got {version}")
    return version


def document_dir(slug: str) -> str:
    return f"{RUNS_ROOT}/{_check_slug(slug)}/"


def upload_dir(user_id: str) -> str:
    """The upload folder of one user: `uploads/{user_id}/` (NAM-10).

    The owner is part of the path so that whoever accepts an `upload_uri` can tell the
    caller's own upload from anybody else's by looking at the path, with no lookup. That
    is what lets a cover rectification accept an uploaded image (P2-04) without opening
    the whole upload area to every caller.

    `user_id` must be one logical segment: a `/` or a `..` in it would file the upload
    somewhere else entirely, and that somewhere could be another user's folder.
    """
    if not _USER_ID.match(user_id):
        raise ValueError(f"not a usable user id for a path: {user_id!r}")
    return f"{UPLOAD_ROOT}/{user_id}/"


def source_pdf(slug: str) -> str:
    return f"{document_dir(slug)}source.pdf"


def book_json(slug: str) -> str:
    return f"{document_dir(slug)}book.json"


def version_dir(slug: str, version: int) -> str:
    return f"{document_dir(slug)}v{_check_version(version)}/"


def config_yaml(slug: str, version: int) -> str:
    """Effective configuration of the job (CFG-04)."""
    return f"{version_dir(slug, version)}config.yaml"


def usage_jsonl(slug: str, version: int) -> str:
    """Usage records of the version (USE-04)."""
    return f"{version_dir(slug, version)}usage.jsonl"


def step_dir(slug: str, version: int, step: str) -> str:
    try:
        folder = STEP_DIRS[step]
    except KeyError:
        raise ValueError(f"unknown step: {step!r}") from None
    return f"{version_dir(slug, version)}{folder}/"


def step_file(slug: str, version: int, step: str, name: str) -> str:
    """A file of a step. `name` may contain sub-folders (`thumbs/p0001.webp`)."""
    return f"{step_dir(slug, version, step)}{check_logical_path(name)}"


def page_name(index: int, extension: str, *, k: int | None = None) -> str:
    """`p{NNNN}.{ext}`, or `p{NNNN}_{k}.{ext}`; `index` is the 1-based PDF page index."""
    if index < 1:
        raise ValueError(f"page index starts at 1, got {index}")
    if not _EXTENSION.match(extension):
        raise ValueError(f"invalid extension: {extension!r}")
    suffix = "" if k is None else f"_{k}"
    return f"p{index:04d}{suffix}.{extension}"


def next_version(storage: Storage, slug: str) -> int:
    """Number of the next ingestion version. Reads only: earlier versions stay untouched (NAM-12)."""
    prefix = document_dir(slug)
    pattern = re.compile(rf"^{re.escape(prefix)}v([1-9][0-9]*)/")
    versions = [int(m.group(1)) for path in storage.list(prefix) if (m := pattern.match(path))]
    return max(versions, default=0) + 1
