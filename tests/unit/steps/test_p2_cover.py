"""Tests de l'étape P2 — couverture et rectifications (P2-01 à P2-05, P2-07)."""

from __future__ import annotations

from typing import Any

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.cover_ops import rectify
from delonghi.core.errors import (
    CoverNotFoundError,
    DocumentNotFoundError,
    InvalidRectificationError,
)
from delonghi.core.models import (
    Book,
    CoverOperation,
    CoverRectification,
    CropBox,
    IngestionJob,
    JobMode,
    JobStep,
    LlmSchedule,
    Provenance,
    ReviewGate,
    Sequence,
    StepStatus,
)
from delonghi.core.models.preanalysis import AnalyzedPage, PageClassification, PreanalysisResult
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p2_cover import CoverStep, select_cover_page
from tests.fakes import (
    FakeClock,
    FakeImageProcessor,
    FakeMetadataSource,
    FakePage,
    FakePdf,
    FakePdfReader,
    fake_registry,
)

SLUG = "le-petit-prince-a71c0e94"


def _page(index: int, label: str) -> AnalyzedPage:
    return AnalyzedPage(
        index=index,
        position="head",
        source="text_layer",
        text="",
        word_count=0,
        full_page_image=False,
        numbered_line_ratio=0.0,
        classified_by="light",
        classes=[PageClassification(label=label, confidence=0.9, justification="x")],  # type: ignore[arg-type]
        thumbnail=paths.step_file(SLUG, 1, "P1", f"thumbs/{paths.page_name(index, 'webp')}"),
    )


def _setup(
    labels: list[str],
    *,
    pages: list[FakePage] | None = None,
    covers: dict[str, bytes] | None = None,
) -> tuple[StepContext, Ports, FakeImageProcessor, FakePdf]:
    pdf = FakePdf(pages=pages or [FakePage() for _ in labels])
    images = FakeImageProcessor()
    registry = fake_registry()
    registry.register("pdf_reader", "pypdfium2", lambda ctx: FakePdfReader(pdf))
    registry.register("image_processor", "pillow", lambda ctx: images)
    registry.register(
        "metadata_source", "openlibrary", lambda ctx: FakeMetadataSource(covers=covers or {})
    )
    config = load_config()
    ports = build_ports(config, registry)
    ports.storage.write(paths.source_pdf(SLUG), b"%PDF")
    ports.state_store.save_book(
        Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1")
    )
    result = PreanalysisResult(
        slug=SLUG,
        version=1,
        page_count=len(labels),
        head_pages=len(labels),
        tail_pages=0,
        pages=[_page(i, label) for i, label in enumerate(labels, start=1)],
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P1", "pages.json"), result)
    ctx = StepContext(slug=SLUG, version=1, step_id="P2", config=config, ports=ports, prompts=None)
    return ctx, ports, images, pdf


def _book(ports: Ports) -> Book:
    book = ports.state_store.get_book(SLUG)
    assert book is not None
    return book


# --- P2-01 ---------------------------------------------------------------------------------------


def test_first_cover_page_is_selected() -> None:
    """Vérifie P2-01 : la première page classée `cover` par P1 est retenue."""
    ctx, ports, _, pdf = _setup(["blank", "title", "cover", "cover", "body"])

    CoverStep().run(ctx)

    cover = _book(ports).cover
    assert cover is not None and cover.source_page == 3
    assert pdf.renders[0][0] == 3


def test_page_one_when_no_cover_is_found() -> None:
    """Vérifie P2-01 : à défaut de page `cover`, la page 1 est retenue."""
    ctx, ports, *_ = _setup(["title", "metadata", "toc"])

    CoverStep().run(ctx)

    cover = _book(ports).cover
    assert cover is not None and cover.source_page == 1
    assert (
        select_cover_page(
            PreanalysisResult(
                slug=SLUG, version=1, page_count=1, head_pages=0, tail_pages=0, pages=[]
            )
        )
        == 1
    )


# --- P2-02, P2-03 ----------------------------------------------------------------------------------


def test_two_webp_renderings_1200_and_300() -> None:
    """Vérifie P2-02, NAM-10 : `02_cover/cover.webp` (hauteur 1200 px) et `02_cover/cover_thumb.webp` (300 px)."""
    ctx, ports, images, _ = _setup(["cover"])

    result = CoverStep().run(ctx)

    large = paths.step_file(SLUG, 1, "P2", "cover.webp")
    thumb = paths.step_file(SLUG, 1, "P2", "cover_thumb.webp")
    assert result.artifacts == [large, thumb]
    assert images.operations == [("to_webp", 1200), ("to_webp", 300)]
    assert b"h=1200;" in ports.storage.read(large) and b"h=300;" in ports.storage.read(thumb)
    cover = _book(ports).cover
    assert cover is not None
    assert (cover.uri, cover.thumb_uri, cover.source) == (large, thumb, Provenance.EXTRACTED)


def test_double_page_is_not_detected() -> None:
    """Vérifie P2-03 : une page paysage (page double possible) est rendue telle quelle, sans découpe automatique."""
    ctx, _, images, pdf = _setup(["cover"], pages=[FakePage(width=1190, height=842)])

    CoverStep().run(ctx)

    assert [op for op, _ in images.operations] == ["to_webp", "to_webp"]
    assert len(pdf.renders) == 1


def test_render_resolution_reaches_the_large_height() -> None:
    """Vérifie P2-02 : la page est rendue assez finement pour la hauteur de 1200 px."""
    ctx, _, _, pdf = _setup(["cover"], pages=[FakePage(width=420, height=595)])

    CoverStep().run(ctx)

    _, dpi, _, image_format = pdf.renders[0]
    assert image_format == "png"
    assert dpi is not None and dpi * 595 / 72 >= 1200


# --- P2-04, P2-05 : rectifications --------------------------------------------------------------


def _rectified(ports: Ports, rectification: CoverRectification) -> None:
    cover = rectify(SLUG, rectification, ports=ports)
    stored = _book(ports).cover
    assert stored == cover
    assert cover.source is Provenance.MANUAL
    assert cover.rectification == rectification
    assert ports.storage.exists(cover.uri) and ports.storage.exists(cover.thumb_uri)


def test_select_another_page() -> None:
    """Vérifie P2-04, P2-05 : sélection d'une autre page, enregistrée en provenance `manual` avec l'opération."""
    ctx, ports, _, pdf = _setup(["cover", "title", "body"])
    CoverStep().run(ctx)

    _rectified(ports, CoverRectification(operation=CoverOperation.SELECT_PAGE, page=2))

    assert _book(ports).cover.source_page == 2  # type: ignore[union-attr]
    assert pdf.renders[-1][0] == 2


def test_crop() -> None:
    """Vérifie P2-04, P2-05 : recadrage de la page de couverture."""
    ctx, ports, images, _ = _setup(["cover", "body"])
    CoverStep().run(ctx)
    box = CropBox(left=0.5, top=0.0, right=1.0, bottom=1.0)

    _rectified(ports, CoverRectification(operation=CoverOperation.CROP, crop=box))

    assert ("crop", (0.5, 0.0, 1.0, 1.0)) in images.operations
    assert _book(ports).cover.source_page == 1  # type: ignore[union-attr]


def test_crop_of_an_explicit_page_is_rendered_finer() -> None:
    """Vérifie P2-04 : le recadrage vise la page donnée, rendue plus finement à proportion de la zone gardée."""
    _, ports, _, pdf = _setup(["cover", "body", "body"])
    box = CropBox(left=0.0, top=0.0, right=0.5, bottom=1.0)

    _rectified(ports, CoverRectification(operation=CoverOperation.CROP, page=3, crop=box))

    page, dpi, _, _ = pdf.renders[-1]
    assert page == 3
    assert dpi == 2 * 103


def test_upload() -> None:
    """Vérifie P2-04, P2-05 : téléversement d'une image de couverture."""
    _, ports, *_ = _setup(["cover"])
    upload = f"runs/{SLUG}/uploads/cover.jpg"
    ports.storage.write(upload, b"\xff\xd8 jpeg bytes")

    _rectified(ports, CoverRectification(operation=CoverOperation.UPLOAD, upload_uri=upload))

    assert _book(ports).cover.source_page is None  # type: ignore[union-attr]


def test_isbn_via_cover_service() -> None:
    """Vérifie P2-04, P2-05 : récupération de la couverture par ISBN (OpenLibrary Covers, simulé)."""
    _, ports, *_ = _setup(["cover"], covers={"9782070612758": b"\xff\xd8 openlibrary cover"})

    _rectified(ports, CoverRectification(operation=CoverOperation.ISBN, isbn="978-2-07-061275-8"))


def test_unknown_isbn_is_reported() -> None:
    """Vérifie P2-04 : un ISBN sans couverture disponible lève `COVER_NOT_FOUND`."""
    _, ports, *_ = _setup(["cover"])

    with pytest.raises(CoverNotFoundError) as excinfo:
        rectify(
            SLUG, CoverRectification(operation=CoverOperation.ISBN, isbn="0000000000"), ports=ports
        )
    assert excinfo.value.code == "COVER_NOT_FOUND"


@pytest.mark.parametrize(
    "rectification",
    [
        {"operation": "select_page"},
        {"operation": "crop"},
        {"operation": "upload"},
        {"operation": "isbn"},
        {"operation": "select_page", "page": 99},
        {"operation": "isbn", "isbn": "---"},
        {"operation": "isbn", "isbn": "12X4567890123"},
        {"operation": "crop", "crop": {"left": 0.6, "top": 0.0, "right": 0.4, "bottom": 1.0}},
        {"operation": "upload", "upload_uri": "runs/autre-doc-0000beef/uploads/x.jpg"},
    ],
)
def test_incomplete_rectification_is_refused(rectification: dict[str, Any]) -> None:
    """Vérifie P2-04 : une rectification sans son paramètre (page, cadre, image, ISBN) est refusée."""
    _, ports, *_ = _setup(["cover"])

    with pytest.raises(InvalidRectificationError):
        rectify(SLUG, CoverRectification.model_validate(rectification), ports=ports)


def test_unknown_document_is_reported() -> None:
    """Vérifie P2-04 : une rectification d'un document inconnu lève `DOCUMENT_NOT_FOUND`."""
    _, ports, *_ = _setup(["cover"])

    with pytest.raises(DocumentNotFoundError):
        rectify(
            "absent-doc-00000000",
            CoverRectification(operation=CoverOperation.SELECT_PAGE, page=1),
            ports=ports,
        )


def test_manual_cover_is_not_overwritten_by_a_rerun() -> None:
    """Vérifie GEN-15, P2-05 : relancer P2 ne remplace pas une couverture rectifiée à la main."""
    ctx, ports, *_ = _setup(["cover", "title"])
    rectify(SLUG, CoverRectification(operation=CoverOperation.SELECT_PAGE, page=2), ports=ports)

    result = CoverStep().run(ctx)

    assert _book(ports).cover.source is Provenance.MANUAL  # type: ignore[union-attr]
    assert result.artifacts == []
    assert result.status.value == "skipped"


def test_manual_cover_is_copied_into_a_new_version() -> None:
    """Vérifie GEN-15, NAM-12 : dans une nouvelle version, la couverture manuelle est conservée et recopiée."""
    ctx, ports, *_ = _setup(["cover", "title"])
    rectify(SLUG, CoverRectification(operation=CoverOperation.SELECT_PAGE, page=2), ports=ports)
    write_json(ports.storage, paths.step_file(SLUG, 2, "P1", "pages.json"), {"unused": True})
    ctx_v2 = StepContext(
        slug=SLUG, version=2, step_id="P2", config=ctx.config, ports=ports, prompts=None
    )

    result = CoverStep().run(ctx_v2)

    cover = _book(ports).cover
    assert cover is not None and cover.source is Provenance.MANUAL
    assert cover.uri == paths.step_file(SLUG, 2, "P2", "cover.webp")
    assert result.artifacts == [cover.uri, cover.thumb_uri]
    assert ports.storage.read(cover.uri) == ports.storage.read(
        paths.step_file(SLUG, 1, "P2", "cover.webp")
    )


# --- P2-07 ---------------------------------------------------------------------------------------


def test_batch_document_can_be_rectified_individually() -> None:
    """Vérifie P2-07 : un document issu d'un batch se rectifie individuellement, comme un One Shot."""
    ctx, ports, *_ = _setup(["cover", "title"])
    ports.state_store.save_job(
        IngestionJob(
            id="job-b1",
            slug=SLUG,
            version=1,
            user_id="u1",
            mode=JobMode.BATCH,
            batch_id="batch-7",
            llm_schedule=LlmSchedule.OFF_PEAK,
            review_gate=ReviewGate.REQUIRED,
            status=StepStatus.DONE,
            sequence=Sequence.A,
            steps=[JobStep(step="P2", status=StepStatus.DONE)],
            created_at=FakeClock().now(),
        )
    )
    CoverStep().run(ctx)
    other = Book(
        slug="autre-doc-0000beef", sha256="b" * 64, original_filename="y.pdf", owner_id="u1"
    )
    ports.state_store.save_book(other)

    _rectified(ports, CoverRectification(operation=CoverOperation.SELECT_PAGE, page=2))

    assert ports.state_store.get_book("autre-doc-0000beef") == other
