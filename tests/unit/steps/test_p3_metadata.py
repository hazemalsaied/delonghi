"""Tests de l'étape P3 — métadonnées explicites (P3-01 à P3-07)."""

from __future__ import annotations

import json
from typing import Any

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.config import load_config
from delonghi.core.container import Ports, build_ports
from delonghi.core.models import Book, Diagnosis, DocType, PageDiagnosis, Provenance
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.preanalysis import AnalyzedPage, PageClassification, PreanalysisResult
from delonghi.core.models.provenance import Field
from delonghi.core.ports import ExternalRecord
from delonghi.core.prompts import PromptRegistry
from delonghi.core.steps.base import StepContext
from delonghi.core.steps.p3_metadata import HINT_CONFIDENCE, MetadataStep
from tests.fakes import (
    FakeLLMProvider,
    FakeMetadataSource,
    FakePage,
    FakePdf,
    FakePdfReader,
    fake_registry,
)

SLUG = "le-petit-prince-a71c0e94"
TITLE_PAGE = "Antoine de Saint-Exupéry\nLE PETIT PRINCE\navec des aquarelles de l'auteur\nGallimard"
META_PAGE = "© Éditions Gallimard, 1946, pour la traduction\nISBN 978-2-07-061275-8\nISBN 978-2-07-061275-9 (faux)\nDépôt légal : 1999"


def _llm_output(**overrides: Any) -> str:
    data: dict[str, Any] = {
        "title": {"value": "Le Petit Prince", "page": 1},
        "subtitle": {"value": "avec des aquarelles de l'auteur", "page": 1},
        "authors": [{"value": "Antoine de Saint-Exupéry", "page": 1}],
        "translators": [],
        "editors": [],
        "publisher": {"value": "Gallimard", "page": 2},
        "publication_place": {"value": "Paris", "page": 2},
        "publication_year": {"value": 1999, "page": 2},
        "edition": None,
        "isbn": [{"value": "978-2-07-061275-9", "page": 2}],
        "series": {"value": "Folio junior", "page": 2},
        "language": "fra",
        "original_title": None,
        "original_language": None,
        "original_publication_year": {"value": 1943, "page": 2},
    }
    data.update(overrides)
    return json.dumps(data)


def _page(index: int, label: str, text: str) -> AnalyzedPage:
    return AnalyzedPage(
        index=index,
        position="head",
        source="text_layer",
        text=text[:800],
        word_count=len(text.split()),
        full_page_image=False,
        numbered_line_ratio=0.0,
        classified_by="light",
        classes=[PageClassification(label=label, confidence=0.9, justification="x")],  # type: ignore[arg-type]
        thumbnail="runs/x/thumb.webp",
    )


def _setup(
    *,
    llm: str | None = None,
    records: list[ExternalRecord] | None = None,
    xmp: dict[str, list[str]] | None = None,
    info: dict[str, str] | None = None,
    labels: tuple[str, str] = ("title", "metadata"),
    enrich: list[str] | None = None,
) -> tuple[StepContext, Ports, FakeLLMProvider, FakeMetadataSource]:
    pdf = FakePdf(
        pages=[FakePage(text=TITLE_PAGE), FakePage(text=META_PAGE), FakePage(text="Chapitre I")]
    )
    source = FakeMetadataSource(name="openlibrary", records=records or [])
    registry = fake_registry()
    registry.register("pdf_reader", "pypdfium2", lambda ctx: FakePdfReader(pdf))
    registry.register("metadata_source", "openlibrary", lambda ctx: source)
    config = load_config(
        {"steps": {"metadata": {"enrich": enrich if enrich is not None else ["openlibrary"]}}}
    )
    ports = build_ports(config, registry)
    light = ports.llm["light"]
    assert isinstance(light, FakeLLMProvider)
    if llm is not None:
        light.script([llm])
    ports.storage.write(paths.source_pdf(SLUG), b"%PDF")
    ports.state_store.save_book(
        Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1")
    )
    diagnosis = Diagnosis(
        slug=SLUG,
        sha256="a" * 64,
        original_filename="x.pdf",
        file_size=4,
        page_count=3,
        pages=[
            PageDiagnosis(
                index=i, width=595, height=842, char_count=50, alnum_count=50, has_text_layer=True
            )
            for i in (1, 2, 3)
        ],
        text_page_ratio=1.0,
        doc_type=DocType.NATIVE,
        main_language="fra",
        info=info or {},
        xmp=xmp or {},
        xmp_title=(xmp or {}).get("title", [None])[0],
        xmp_present=bool(xmp),
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P0", "diagnosis.json"), diagnosis)
    result = PreanalysisResult(
        slug=SLUG,
        version=1,
        page_count=3,
        head_pages=3,
        tail_pages=0,
        pages=[
            _page(1, labels[0], TITLE_PAGE),
            _page(2, labels[1], META_PAGE),
            _page(3, "body", "Chapitre I"),
        ],
    )
    write_json(ports.storage, paths.step_file(SLUG, 1, "P1", "pages.json"), result)
    ctx = StepContext(
        slug=SLUG,
        version=1,
        step_id="P3",
        config=config,
        ports=ports,
        prompts=PromptRegistry.from_repository(),
    )
    return ctx, ports, light, source


def _fields(ports: Ports) -> dict[str, Field]:
    return read_model(
        ports.storage, paths.step_file(SLUG, 1, "P3", "explicit.json"), ExplicitMetadata
    ).fields


# --- P3-01, P3-02, P3-07 ---------------------------------------------------------------------


def test_all_fields_extracted_from_title_and_metadata_pages() -> None:
    """Vérifie P3-01, P3-02 : les champs sont extraits des pages `title` et `metadata` par le modèle léger ; `original_publication_year` distinct de `publication_year`."""
    ctx, ports, light, _ = _setup(llm=_llm_output())

    MetadataStep().run(ctx)

    fields = _fields(ports)
    assert fields["title"].value == "Le Petit Prince"
    assert fields["authors"].value == ["Antoine de Saint-Exupéry"]
    assert fields["publisher"].value == "Gallimard"
    assert (fields["publication_year"].value, fields["original_publication_year"].value) == (
        1999,
        1943,
    )
    assert fields["series"].value == "Folio junior"
    assert fields["language"].value == "fra"
    [call] = light.calls
    assert call.prompt_name == "p3_metadata"
    assert (
        "--- page 1 ---" in call.messages[-1].content
        and "--- page 3 ---" not in call.messages[-1].content
    )
    assert call.output_schema is not None and call.output_schema.__name__ == "ExtractedMetadata"


def test_field_structure_and_provenance() -> None:
    """Vérifie P3-07, GEN-14 : chaque champ a `value`, `source` (`page:{n}`), `confidence`, `confirmed_by`, `alternatives`."""
    ctx, ports, *_ = _setup(llm=_llm_output())

    MetadataStep().run(ctx)

    title = _fields(ports)["title"]
    assert title.source == "page:1"
    assert title.provenance is Provenance.EXTRACTED
    assert 0 < (title.confidence or 0) <= 1
    assert title.confirmed_by == [] and title.alternatives == []
    book = ports.state_store.get_book(SLUG)
    assert book is not None and book.metadata_explicit["title"] == title


# --- P3-03 ---------------------------------------------------------------------------------------


def test_isbn_by_regex_with_check_digit() -> None:
    """Vérifie P3-03 : l'ISBN valide de la page est retenu, l'ISBN invalide (même proposé par le modèle) est rejeté."""
    ctx, ports, *_ = _setup(llm=_llm_output())

    MetadataStep().run(ctx)

    isbn = _fields(ports)["isbn"]
    assert isbn.value == ["9782070612758"]
    assert isbn.source == "page:2"


# --- P3-04 ---------------------------------------------------------------------------------------


def test_xmp_and_info_are_low_confidence_hints() -> None:
    """Vérifie P3-04 : XMP et Info comblent un champ absent avec une confiance d'au plus 0,4, ou confirment la page."""
    ctx, ports, *_ = _setup(
        llm=_llm_output(publisher=None),
        xmp={"title": ["Le Petit Prince"], "publisher": ["Gallimard Jeunesse"]},
        info={"Author": "Antoine de Saint-Exupéry"},
        enrich=[],
    )

    MetadataStep().run(ctx)

    fields = _fields(ports)
    assert (fields["publisher"].value, fields["publisher"].source) == ("Gallimard Jeunesse", "xmp")
    assert fields["publisher"].confidence == HINT_CONFIDENCE <= 0.4
    assert fields["title"].confirmed_by == ["xmp"]
    assert fields["authors"].confirmed_by == ["xmp"]


# --- P3-05, P3-06 --------------------------------------------------------------------------------


def test_openlibrary_queried_by_isbn() -> None:
    """Vérifie P3-05 : OpenLibrary est interrogé par ISBN quand il y en a un."""
    ctx, _, _, source = _setup(llm=_llm_output())

    MetadataStep().run(ctx)

    query = source.queries[0]  # then by title if the ISBN search finds nothing
    assert (query.isbn, query.title) == ("9782070612758", None)


def test_openlibrary_queried_by_title_and_author_without_isbn() -> None:
    """Vérifie P3-05 : sans ISBN, OpenLibrary est interrogé par titre et auteur."""
    ctx, _, _, source = _setup(llm=_llm_output(isbn=[]), labels=("title", "body"))

    MetadataStep().run(ctx)

    [query] = source.queries
    assert (query.isbn, query.title, query.authors) == (
        None,
        "Le Petit Prince",
        ["Antoine de Saint-Exupéry"],
    )


def test_disabled_source_is_not_queried() -> None:
    """Vérifie P3-05 : une source absente de `metadata.enrich` n'est pas interrogée (Google Books optionnel)."""
    ctx, ports, _, source = _setup(llm=_llm_output(), enrich=[])

    MetadataStep().run(ctx)

    assert source.queries == []
    assert (
        read_model(
            ports.storage, paths.step_file(SLUG, 1, "P3", "explicit.json"), ExplicitMetadata
        ).queried
        == []
    )


def test_page_value_wins_over_external() -> None:
    """Vérifie P3-06 : en désaccord, la valeur de la page est retenue et l'externe va dans `alternatives` ; un accord confirme."""
    record = ExternalRecord(
        source="openlibrary",
        title="The Little Prince",
        authors=["Antoine de Saint-Exupéry"],
        publisher="Gallimard",
        isbn=["9782070612758"],
    )
    ctx, ports, *_ = _setup(llm=_llm_output(), records=[record])

    MetadataStep().run(ctx)

    fields = _fields(ports)
    assert fields["title"].value == "Le Petit Prince"
    assert [(a.value, a.source) for a in fields["title"].alternatives] == [
        ("The Little Prince", "external:openlibrary")
    ]
    assert fields["authors"].confirmed_by == ["external:openlibrary"]
    assert fields["isbn"].confirmed_by == ["external:openlibrary"]


def test_external_fills_missing_fields() -> None:
    """Vérifie P3-05, P3-07 : un champ absent des pages est rempli par la source externe, avec sa provenance."""
    record = ExternalRecord(source="openlibrary", title="Le Petit Prince", publisher="Gallimard")
    ctx, ports, *_ = _setup(llm=_llm_output(publisher=None), records=[record])

    MetadataStep().run(ctx)

    publisher = _fields(ports)["publisher"]
    assert (publisher.value, publisher.source) == ("Gallimard", "external:openlibrary")
    assert publisher.provenance is Provenance.EXTERNAL


# --- GEN-15 ---------------------------------------------------------------------------------------


def test_manual_values_are_kept() -> None:
    """Vérifie GEN-15 : une valeur saisie à la main n'est pas écrasée par une nouvelle extraction."""
    ctx, ports, *_ = _setup(llm=_llm_output())
    manual = Field(
        value="Le Petit Prince (édition corrigée)", source="manual", updated_at=ctx.clock.now()
    )
    book = ports.state_store.get_book(SLUG)
    assert book is not None
    ports.state_store.save_book(
        book.model_copy(update={"metadata_explicit": {"title": manual, "note": manual}})
    )

    MetadataStep().run(ctx)

    fields = _fields(ports)
    assert fields["title"] == manual
    assert fields["note"] == manual


def test_no_title_or_metadata_page_skips_the_model() -> None:
    """Vérifie P3-02 : sans page `title` ni `metadata`, le modèle n'est pas appelé ; les indices XMP restent."""
    ctx, ports, light, _ = _setup(
        labels=("body", "body"), xmp={"title": ["Le Petit Prince"]}, enrich=[]
    )

    MetadataStep().run(ctx)

    assert light.calls == []
    assert _fields(ports)["title"].source == "xmp"


def test_external_isbns_of_other_editions_only_confirm() -> None:
    """Vérifie P3-06, P3-03 : une notice listant les ISBN de toutes les éditions confirme l'ISBN de la page sans l'alourdir."""
    record = ExternalRecord(
        source="openlibrary",
        title="Le Petit Prince",
        isbn=["9782070612758", "9780156012195", "9782070408504"],
    )
    ctx, ports, *_ = _setup(llm=_llm_output(), records=[record])

    MetadataStep().run(ctx)

    isbn = _fields(ports)["isbn"]
    assert isbn.value == ["9782070612758"]
    assert isbn.confirmed_by == ["external:openlibrary"]
    assert isbn.alternatives == []


def test_external_never_fills_isbn() -> None:
    """Vérifie P3-03, P3-05 : sans ISBN sur les pages, une recherche par titre ne fournit pas l'ISBN d'une autre édition."""
    record = ExternalRecord(source="openlibrary", title="Le Petit Prince", isbn=["9780156012195"])
    ctx, ports, *_ = _setup(llm=_llm_output(isbn=[]), records=[record], labels=("title", "body"))

    MetadataStep().run(ctx)

    assert "isbn" not in _fields(ports)


def test_model_isbn_must_appear_in_the_pages() -> None:
    """Vérifie P3-03 : un ISBN valide mais absent du texte (inventé par le modèle) n'est pas retenu."""
    invented = [{"value": "978-0-15-601219-5", "page": 2}]
    ctx, ports, *_ = _setup(llm=_llm_output(isbn=invented))

    MetadataStep().run(ctx)

    assert _fields(ports)["isbn"].value == ["9782070612758"]


def test_title_search_after_empty_isbn_search() -> None:
    """Vérifie P3-05 : si la recherche par ISBN ne donne rien, OpenLibrary est interrogé par titre et auteur."""

    class TwoStep(FakeMetadataSource):
        def lookup(self, query):  # type: ignore[no-untyped-def]
            self.queries.append(query)
            return (
                []
                if query.isbn
                else [
                    ExternalRecord(
                        source="openlibrary", title="Le Petit Prince", publisher="Gallimard"
                    )
                ]
            )

    source = TwoStep(name="openlibrary")
    ctx, ports, *_ = _setup(llm=_llm_output(publisher=None))
    ctx.ports.metadata_sources[0] = source  # type: ignore[index]

    MetadataStep().run(ctx)

    assert [(q.isbn, q.title) for q in source.queries] == [
        ("9782070612758", None),
        (None, "Le Petit Prince"),
    ]
    assert _fields(ports)["publisher"].source == "external:openlibrary"


def test_failing_source_does_not_block_the_step() -> None:
    """Vérifie P3-05 : une panne de la source externe laisse les valeurs des pages, sans faire échouer P3."""
    from delonghi.core.errors import TransientError

    class Down(FakeMetadataSource):
        def lookup(self, query):  # type: ignore[no-untyped-def]
            raise TransientError("OpenLibrary unreachable")

    ctx, ports, *_ = _setup(llm=_llm_output())
    ctx.ports.metadata_sources[0] = Down(name="openlibrary")  # type: ignore[index]

    MetadataStep().run(ctx)

    assert _fields(ports)["title"].value == "Le Petit Prince"


def test_info_title_is_filtered_and_xmp_language_normalized() -> None:
    """Vérifie P3-04, NAM-02, NFR-ML-01 : un titre Info générique est ignoré ; la langue XMP `fr` confirme `fra`."""
    ctx, ports, *_ = _setup(
        llm=_llm_output(title=None),
        info={"Title": "Microsoft Word - these.docx"},
        xmp={"language": ["fr"]},
        enrich=[],
    )

    MetadataStep().run(ctx)

    fields = _fields(ports)
    assert "title" not in fields
    assert fields["language"].confirmed_by == ["xmp"]


def test_document_kind_is_set_after_extraction() -> None:
    """Vérifie P3-08, P3-09 : à l'issue de P3, le type du document est déterminé (3 pages : article)."""
    from delonghi.core.models import DocumentKind

    ctx, ports, *_ = _setup(llm=_llm_output())

    MetadataStep().run(ctx)

    book = ports.state_store.get_book(SLUG)
    assert book is not None and book.document_kind is DocumentKind.ARTICLE
