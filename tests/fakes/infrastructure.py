"""In-memory fakes of the infrastructure ports (ARCH-30)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import BaseModel

from delonghi.core.errors import (
    ArtifactNotFoundError,
    ImageInvalidError,
    OcrError,
    PdfEncryptedError,
)
from delonghi.core.models import (
    AdminDefaults,
    Book,
    DocumentState,
    ExtractedPage,
    IngestionJob,
    IngestionRequest,
    RequestStatus,
    StepStatus,
    TranslationProfile,
    UsageRecord,
    User,
)
from delonghi.core.ports import (
    ArtifactInfo,
    Event,
    ExternalRecord,
    MetadataQuery,
    OcrMode,
    OcrResult,
    PdfOutlineItem,
    PdfPageInfo,
    check_logical_path,
)

DEFAULT_NOW = datetime(2026, 1, 5, 12, 0, tzinfo=UTC)
"""A Monday, 12:00 UTC: off-peak for DeepSeek (SCH-02)."""


def _copy[M: BaseModel](model: M) -> M:
    return model.model_copy(deep=True)


class FakeStorage:
    def __init__(self, clock: FakeClock | None = None) -> None:
        self.files: dict[str, bytes] = {}
        self.written_at: dict[str, datetime] = {}
        self._clock = clock

    def read(self, path: str) -> bytes:
        try:
            return self.files[check_logical_path(path)]
        except KeyError:
            raise ArtifactNotFoundError(f"no artifact at {path}") from None

    def write(self, path: str, data: bytes) -> None:
        key = check_logical_path(path)
        self.files[key] = bytes(data)
        self.written_at[key] = self._clock.now() if self._clock else DEFAULT_NOW

    def exists(self, path: str) -> bool:
        return check_logical_path(path) in self.files

    def list(self, prefix: str) -> list[str]:
        return sorted(p for p in self.files if p.startswith(prefix))

    def info(self, path: str) -> ArtifactInfo:
        data = self.read(path)
        return ArtifactInfo(path=path, size=len(data), updated_at=self.written_at[path])


class FakeStateStore:
    def __init__(self) -> None:
        self.books: dict[str, Book] = {}
        self.jobs: dict[str, IngestionJob] = {}
        self.requests: dict[str, IngestionRequest] = {}
        self.users: dict[str, User] = {}
        self.translation_profiles: dict[str, TranslationProfile] = {}
        self.admin_defaults: AdminDefaults | None = None

    def get_book(self, slug: str) -> Book | None:
        book = self.books.get(slug)
        return None if book is None else _copy(book)

    def save_book(self, book: Book) -> None:
        self.books[book.slug] = _copy(book)

    def list_books(
        self, *, state: DocumentState | None = None, owner_id: str | None = None
    ) -> list[Book]:
        return [
            _copy(b)
            for _, b in sorted(self.books.items())
            if (state is None or b.state == state) and (owner_id is None or b.owner_id == owner_id)
        ]

    def get_job(self, job_id: str) -> IngestionJob | None:
        job = self.jobs.get(job_id)
        return None if job is None else _copy(job)

    def save_job(self, job: IngestionJob) -> None:
        self.jobs[job.id] = _copy(job)

    def list_jobs(
        self, *, slug: str | None = None, status: StepStatus | None = None
    ) -> list[IngestionJob]:
        return [
            _copy(j)
            for _, j in sorted(self.jobs.items())
            if (slug is None or j.slug == slug) and (status is None or j.status == status)
        ]

    def get_request(self, request_id: str) -> IngestionRequest | None:
        request = self.requests.get(request_id)
        return None if request is None else _copy(request)

    def save_request(self, request: IngestionRequest) -> None:
        self.requests[request.id] = _copy(request)

    def list_requests(
        self, *, status: RequestStatus | None = None, user_id: str | None = None
    ) -> list[IngestionRequest]:
        return [
            _copy(r)
            for _, r in sorted(self.requests.items())
            if (status is None or r.status == status) and (user_id is None or r.user_id == user_id)
        ]

    def get_user(self, user_id: str) -> User | None:
        user = self.users.get(user_id)
        return None if user is None else _copy(user)

    def save_user(self, user: User) -> None:
        self.users[user.id] = _copy(user)

    def list_users(self) -> list[User]:
        return [_copy(u) for _, u in sorted(self.users.items())]

    def get_translation_profile(self, profile_id: str) -> TranslationProfile | None:
        profile = self.translation_profiles.get(profile_id)
        return None if profile is None else _copy(profile)

    def save_translation_profile(self, profile: TranslationProfile) -> None:
        self.translation_profiles[profile.id] = _copy(profile)

    def list_translation_profiles(self, *, owner: str | None = None) -> list[TranslationProfile]:
        return [
            _copy(p)
            for _, p in sorted(self.translation_profiles.items())
            if owner is None or p.owner == owner
        ]

    def delete_translation_profile(self, profile_id: str) -> None:
        self.translation_profiles.pop(profile_id, None)

    def get_admin_defaults(self) -> AdminDefaults | None:
        return None if self.admin_defaults is None else _copy(self.admin_defaults)

    def save_admin_defaults(self, defaults: AdminDefaults) -> None:
        self.admin_defaults = _copy(defaults)


class FakeUsageLedger:
    def __init__(self) -> None:
        self.entries: list[tuple[str, UsageRecord]] = []

    def record(self, record: UsageRecord) -> str:
        record_id = f"usage-{len(self.entries) + 1}"
        self.entries.append((record_id, _copy(record)))
        return record_id

    def list_records(
        self,
        *,
        slug: str | None = None,
        version: int | None = None,
        since: datetime | None = None,
    ) -> list[UsageRecord]:
        return [
            _copy(r)
            for _, r in self.entries
            if (slug is None or r.slug == slug)
            and (version is None or r.version == version)
            and (since is None or r.timestamp >= since)
        ]


class FakeClock:
    def __init__(self, start: datetime = DEFAULT_NOW) -> None:
        if start.tzinfo is None:
            raise ValueError("FakeClock needs a timezone-aware datetime")
        self._now = start
        self.sleeps: list[float] = []

    def now(self) -> datetime:
        return self._now

    def sleep(self, seconds: float) -> None:
        """Record the wait and move time forward instantly."""
        self.sleeps.append(seconds)
        self._now += timedelta(seconds=seconds)

    def advance(self, delta: timedelta) -> None:
        self._now += delta

    def set(self, moment: datetime) -> None:
        if moment.tzinfo is None:
            raise ValueError("FakeClock needs a timezone-aware datetime")
        self._now = moment


class FakeEventPublisher:
    def __init__(self) -> None:
        self.events: list[Event] = []

    def publish(self, event: Event) -> None:
        self.events.append(_copy(event))


class FakeOcrEngine:
    """Replays `results` in order, then repeats the last one (or an empty page)."""

    def __init__(self, results: Sequence[OcrResult] = ()) -> None:
        self.results = list(results)
        self.calls: list[list[str]] = []

    def recognize(self, image: bytes, *, languages: Sequence[str]) -> OcrResult:
        self.calls.append(list(languages))
        if not self.results:
            return OcrResult(text="", confidence=0.0)
        return self.results.pop(0) if len(self.results) > 1 else self.results[0]


class FakeExtractor:
    """Replays `pages` regardless of the PDF bytes given; records every call (ARCH-35).

    `page_range` is the optional 1-based inclusive `(first, last)` slice of ARCH-43. The
    pages come back with their **document-wide** numbering, which is what Docling's own
    `page_range` does: page 301 is index 301 in the second slice as in a single pass, so
    merging slices is a concatenation and no numbering has to be restored anywhere. The
    alternative — numbering from 1 inside each slice — would make the adapter renumber
    down and the core renumber up, two transformations that cancel out and whose only
    product is a class of off-by-one bugs at the joints (ADR-033).

    `fail_on_page` makes the call covering that page raise, to exercise the failure of a
    single slice.
    """

    def __init__(
        self, pages: Sequence[ExtractedPage] = (), *, fail_on_page: int | None = None
    ) -> None:
        self.pages = list(pages)
        self.fail_on_page = fail_on_page
        self.calls: list[tuple[bytes, OcrMode, list[str]]] = []
        self.ranges: list[tuple[int, int] | None] = []

    def extract(
        self,
        data: bytes,
        *,
        mode: OcrMode,
        languages: Sequence[str],
        page_range: tuple[int, int] | None = None,
    ) -> list[ExtractedPage]:
        self.calls.append((data, mode, list(languages)))
        self.ranges.append(page_range)
        if page_range is None:
            if self.fail_on_page is not None:
                raise OcrError("extraction failed on the whole document")
            return [_copy(p) for p in self.pages]
        first, last = page_range
        if first < 1 or last < first:
            raise ValueError(f"invalid page range {page_range!r}")
        if self.fail_on_page is not None and first <= self.fail_on_page <= last:
            raise OcrError(f"extraction failed on pages {first}-{last}")
        return [_copy(p) for p in self.pages if first <= p.index <= last]


class FakeMetadataSource:
    def __init__(
        self,
        name: str = "openlibrary",
        records: Sequence[ExternalRecord] = (),
        covers: dict[str, bytes] | None = None,
    ) -> None:
        self._name = name
        self.records = list(records)
        self.covers = dict(covers or {})
        self.queries: list[MetadataQuery] = []

    @property
    def name(self) -> str:
        return self._name

    def lookup(self, query: MetadataQuery) -> list[ExternalRecord]:
        self.queries.append(query)
        return [_copy(r) for r in self.records]

    def cover_image(self, isbn: str) -> bytes | None:
        return self.covers.get(isbn)


@dataclass
class FakePage:
    text: str = ""
    width: float = 595.0
    height: float = 842.0
    image_coverage: float = 0.0


@dataclass
class FakePdf:
    """In-memory PDF opened by `FakePdfReader` (ARCH-30, ARCH-33)."""

    pages: list[FakePage] = field(default_factory=lambda: [FakePage()])
    bookmarks: list[PdfOutlineItem] = field(default_factory=list)
    info_dict: dict[str, str] = field(default_factory=dict)
    xmp_packet: str | None = None
    encrypted: bool = False
    closed: bool = False
    renders: list[tuple[int, int | None, int | None, str]] = field(default_factory=list)

    @property
    def page_count(self) -> int:
        return len(self.pages)

    def page_info(self, index: int) -> PdfPageInfo:
        page = self.pages[index - 1]
        return PdfPageInfo(index=index, width=page.width, height=page.height)

    def page_text(self, index: int) -> str:
        return self.pages[index - 1].text

    def render(
        self,
        index: int,
        *,
        dpi: int | None = None,
        width: int | None = None,
        image_format: Literal["png", "webp"] = "png",
    ) -> bytes:
        self.renders.append((index, dpi, width, image_format))
        header = b"RIFF\x00\x00\x00\x00WEBP" if image_format == "webp" else b"\x89PNG\r\n\x1a\n"
        return header + b"fake page %d" % index

    def image_coverage(self, index: int) -> float:
        return self.pages[index - 1].image_coverage

    def outline(self) -> list[PdfOutlineItem]:
        return list(self.bookmarks)

    def info(self) -> dict[str, str]:
        return dict(self.info_dict)

    def xmp(self) -> str | None:
        return self.xmp_packet

    def close(self) -> None:
        self.closed = True


class FakePdfReader:
    """Returns the scripted `FakePdf` (by default a one-page blank PDF) for any bytes."""

    def __init__(self, pdf: FakePdf | None = None) -> None:
        self.pdf = pdf or FakePdf()
        self.opened: list[bytes] = []

    def open(self, data: bytes) -> FakePdf:
        self.opened.append(data)
        if self.pdf.encrypted:
            raise PdfEncryptedError("encrypted PDF")
        return self.pdf


class FakeImageProcessor:
    """Records operations; images are opaque bytes tagged with their last operation (ARCH-34)."""

    def __init__(self, size: tuple[int, int] = (600, 900)) -> None:
        self._size = size
        self.operations: list[tuple[str, object]] = []

    def size(self, image: bytes) -> tuple[int, int]:
        if not image:
            raise ImageInvalidError("empty image")
        return self._size

    def to_webp(self, image: bytes, *, height: int) -> bytes:
        self.size(image)
        self.operations.append(("to_webp", height))
        return b"RIFF\x00\x00\x00\x00WEBP" + b"h=%d;" % height + image[:24]

    def crop(self, image: bytes, *, left: float, top: float, right: float, bottom: float) -> bytes:
        self.size(image)
        if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
            raise ImageInvalidError("invalid crop box")
        self.operations.append(("crop", (left, top, right, bottom)))
        return b"\x89PNG cropped " + image[:24]
