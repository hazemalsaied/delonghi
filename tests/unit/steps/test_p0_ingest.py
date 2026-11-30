"""Tests de l'étape P0 — ingestion et diagnostic (§7 P0, NFR-22), avec un lecteur PDF factice."""

from __future__ import annotations

import hashlib

import pytest

from delonghi.core import paths
from delonghi.core.artifacts import read_model
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.errors import DuplicateDocumentError, PdfEncryptedError, PdfTooLargeError
from delonghi.core.models import Diagnosis, DocType
from delonghi.core.ports import PdfOutlineItem
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p0_ingest import IngestStep, classify, diagnose, ingest_pdf, sample_pages
from delonghi.core.text.language import detect_language
from tests.fakes import FakePage, FakePdf, FakePdfReader, fake_registry

FRENCH = (
    "Le petit prince était assis sur une pierre et il regardait le désert. "
    "Il pensait que les hommes ne voient pas ce qui est important pour le coeur. "
) * 4
ENGLISH = (
    "The little prince was sitting on a stone and he was looking at the desert. "
    "He thought that the grown-ups have never seen what is important for the heart. "
) * 4
ARABIC = "كان الأمير الصغير جالسا على حجر وكان ينظر إلى الصحراء ويفكر في الناس " * 8
XMP = (
    '<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
    '<rdf:Description xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title><rdf:Alt>'
    '<rdf:li xml:lang="fr">Le Petit Prince</rdf:li><rdf:li xml:lang="x-default">Le Petit Prince</rdf:li>'
    "</rdf:Alt></dc:title></rdf:Description></rdf:RDF></x:xmpmeta>"
)
DATA = b"%PDF-1.7 fake content"


def _ports(pdf: FakePdf, **config: object) -> Ports:
    registry = fake_registry()
    registry.register("pdf_reader", "pypdfium2", lambda ctx: FakePdfReader(pdf))
    return build_ports(load_config(config), registry)  # type: ignore[arg-type]


def _pdf(texts: list[str], **kwargs: object) -> FakePdf:
    return FakePdf(pages=[FakePage(text=t) for t in texts], **kwargs)  # type: ignore[arg-type]


def _diagnose(pdf: FakePdf) -> Diagnosis:
    return diagnose(
        pdf, slug="doc-0000abcd", sha256="a" * 64, original_filename="x.pdf", file_size=10
    )


# --- P0-01, P0-02 ----------------------------------------------------------------------------


def test_ingest_hashes_slugs_and_copies_source() -> None:
    """Vérifie P0-01, P0-02, NAM-02 : SHA-256, slug (titre XMP exploitable) et copie vers `runs/{slug}/source.pdf`."""
    ports = _ports(_pdf([FRENCH] * 3, xmp_packet=XMP))

    outcome = ingest_pdf(
        DATA, filename="scan_0042.pdf", owner_id="u1", ports=ports, config=load_config()
    )

    sha = hashlib.sha256(DATA).hexdigest()
    assert outcome.book.slug == f"le-petit-prince-{sha[:8]}"
    assert outcome.book.sha256 == sha
    assert ports.storage.read(paths.source_pdf(outcome.book.slug)) == DATA
    assert ports.state_store.get_book(outcome.book.slug) == outcome.book


def test_ingest_falls_back_to_filename_without_xmp() -> None:
    """Vérifie P0-01, NAM-02 : sans XMP, le slug vient du nom de fichier."""
    ports = _ports(_pdf([FRENCH]))

    outcome = ingest_pdf(
        DATA, filename="Vol de nuit.pdf", owner_id="u1", ports=ports, config=load_config()
    )

    assert outcome.book.slug.startswith("vol-de-nuit-")
    assert outcome.book.original_filename == "Vol de nuit.pdf"


def test_duplicate_is_reported() -> None:
    """Vérifie NAM-07 : un même fichier ingéré deux fois par le même utilisateur est signalé."""
    ports = _ports(_pdf([FRENCH]))
    ingest_pdf(DATA, filename="a.pdf", owner_id="u1", ports=ports, config=load_config())

    with pytest.raises(DuplicateDocumentError) as excinfo:
        ingest_pdf(DATA, filename="b.pdf", owner_id="u1", ports=ports, config=load_config())
    assert excinfo.value.code == "DUPLICATE_DOCUMENT"
    assert excinfo.value.slug.startswith("a-")


# --- P0-03, P0-04 : diagnostic ------------------------------------------------------------------


def test_diagnosis_written_and_valid() -> None:
    """Vérifie P0-03, P0-04, DATA-03 : `00_ingest/diagnosis.json` est écrit, conforme au schéma et versionné."""
    pdf = _pdf(
        [FRENCH, "", FRENCH],
        bookmarks=[
            PdfOutlineItem(title="Chapitre I", level=1, page=1),
            PdfOutlineItem(title="§1", level=2, page=3),
        ],
        info_dict={"Title": "Le Petit Prince", "Author": "Saint-Exupéry"},
        xmp_packet=XMP,
    )
    ports = _ports(pdf)

    outcome = ingest_pdf(DATA, filename="x.pdf", owner_id="u1", ports=ports, config=load_config())

    stored = read_model(
        ports.storage, paths.step_file(outcome.book.slug, 1, "P0", "diagnosis.json"), Diagnosis
    )
    assert stored == outcome.diagnosis
    assert stored.schema_version
    assert [(p.index, p.has_text_layer) for p in stored.pages] == [(1, True), (2, False), (3, True)]
    assert stored.pages[0].width == 595.0 and stored.pages[0].height == 842.0
    assert [(b.title, b.level, b.page) for b in stored.bookmarks] == [
        ("Chapitre I", 1, 1),
        ("§1", 2, 3),
    ]
    assert stored.info == {"Title": "Le Petit Prince", "Author": "Saint-Exupéry"}
    assert (stored.xmp_present, stored.xmp_title) == (True, "Le Petit Prince")
    assert stored.xmp == {"title": ["Le Petit Prince", "Le Petit Prince"]}
    assert pdf.closed


def test_text_layer_needs_twenty_alphanumeric_characters() -> None:
    """Vérifie P0-03 : une page avec moins de 20 caractères alphanumériques n'a pas de couche texte exploitable."""
    nineteen = "a" * 19 + " — … !!"
    twenty = "a" * 10 + " " + "1" * 10

    diagnosis = _diagnose(_pdf([nineteen, twenty]))

    assert [(p.alnum_count, p.has_text_layer) for p in diagnosis.pages] == [(19, False), (20, True)]
    assert diagnosis.pages[0].char_count == 19 + 4  # "—", "…", "!", "!"


# --- P0-05 : langue -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "language"),
    [
        (FRENCH, "fra"),
        (ENGLISH, "eng"),
        (ARABIC, "ara"),
        ("trop court", "und"),
        (FRENCH + ENGLISH, "und"),
    ],
)
def test_language_detection(text: str, language: str) -> None:
    """Vérifie P0-05 : langue principale `fra`, `eng`, `ara`, ou `und` si l'échantillon est court ou ambigu."""
    assert detect_language([text]) == language


def test_language_sampled_on_text_pages() -> None:
    """Vérifie P0-05 : la langue est détectée sur un échantillon de pages à couche texte, réparties dans le document."""
    pages = [""] * 5 + [ENGLISH] * 30
    diagnosis = _diagnose(_pdf(pages))

    assert diagnosis.main_language == "eng"
    assert len(diagnosis.language_sample_pages) == 10
    assert all(p > 5 for p in diagnosis.language_sample_pages)
    assert sample_pages([1, 2, 3]) == [1, 2, 3]


# --- P0-06, NFR-22 --------------------------------------------------------------------------------


def test_encrypted_pdf_is_refused() -> None:
    """Vérifie P0-06 : un PDF chiffré sans mot de passe est refusé avec `PDF_ENCRYPTED`."""
    ports = _ports(FakePdf(encrypted=True))

    with pytest.raises(PdfEncryptedError) as excinfo:
        ingest_pdf(DATA, filename="x.pdf", owner_id="u1", ports=ports, config=load_config())

    assert excinfo.value.code == "PDF_ENCRYPTED"
    assert ports.storage.list("runs/") == []


def test_file_above_max_upload_is_refused() -> None:
    """Vérifie NFR-22 : un fichier plus gros que `max_upload_mb` est refusé, avant toute lecture."""
    config = load_config({"limits": {"max_upload_mb": 1}})
    reader = FakePdfReader(_pdf([FRENCH]))
    registry = fake_registry()
    registry.register("pdf_reader", "pypdfium2", lambda ctx: reader)
    ports = build_ports(config, registry)

    with pytest.raises(PdfTooLargeError) as excinfo:
        ingest_pdf(
            b"x" * (1024 * 1024 + 1), filename="big.pdf", owner_id="u1", ports=ports, config=config
        )

    assert excinfo.value.code == "PDF_TOO_LARGE"
    assert reader.opened == []
    ingest_pdf(b"x" * (1024 * 1024), filename="ok.pdf", owner_id="u1", ports=ports, config=config)


# --- P0-07 ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("with_text", "total", "expected"),
    [
        (10, 10, DocType.NATIVE),
        (91, 100, DocType.NATIVE),
        (90, 100, DocType.MIXED),
        (50, 100, DocType.MIXED),
        (10, 100, DocType.MIXED),
        (9, 100, DocType.SCANNED),
        (0, 10, DocType.SCANNED),
    ],
)
def test_native_scanned_mixed_thresholds(with_text: int, total: int, expected: DocType) -> None:
    """Vérifie P0-07 : `native` au-delà de 90 % de pages avec couche texte, `scanned` en deçà de 10 %, `mixed` sinon."""
    pages = [FRENCH] * with_text + [""] * (total - with_text)
    diagnosis = _diagnose(_pdf(pages))

    assert diagnosis.doc_type is expected
    assert classify(with_text / total) is expected


# --- GEN-12 ---------------------------------------------------------------------------------------


def test_ingest_step_rediagnoses_stored_source() -> None:
    """Vérifie GEN-12, STEP-02 : P0 s'exécute seule à partir de `source.pdf` et réécrit le diagnostic."""
    ports = _ports(_pdf([FRENCH] * 2))
    outcome = ingest_pdf(DATA, filename="x.pdf", owner_id="u1", ports=ports, config=load_config())
    slug = outcome.book.slug

    result = IngestStep().run(
        StepContext(
            slug=slug, version=1, step_id="P0", config=load_config(), ports=ports, prompts=None
        )
    )

    assert result.artifacts == [paths.step_file(slug, 1, "P0", "diagnosis.json")]
    rediagnosed = read_model(ports.storage, result.artifacts[0], Diagnosis)
    assert rediagnosed.model_dump() == outcome.diagnosis.model_dump()
    book = ports.state_store.get_book(slug)
    assert book is not None and book.main_language == "fra" and book.page_count == 2
