"""Golden (QA-04, QA-05) : export TEI sur le contenu réellement extrait d'un document
du corpus — ignoré (`skip`) tant que le corpus n'est pas fourni (`tests/corpus/README.md`).

Faire tourner tout le pipeline P0 à P13 avec de vrais appels modèle (P3, P9, P10)
n'est pas raisonnable pour ce test (coût, temps, non-déterminisme) ; seules les
étapes sans appel modèle (P0 ingestion, extraction Docling réelle) tournent
réellement sur le PDF du corpus. Le reste des entrées de `export_tei` (métadonnées,
structure, résumé, mots-clés) est une fixture minimale synthétique — ce qui compte
ici est que le texte RÉELLEMENT extrait (paragraphes, tableaux, notes tels que
Docling les a vraiment découpés dans un document réel, avec ses guillemets,
apostrophes et autres caractères qu'une fixture à la main ne reproduirait pas) passe
la validation RelaxNG (P13-05), pas seulement les fixtures synthétiques de
`tests/unit/steps/test_tei_export.py`.

Marqué `live` (QA-06) : Docling télécharge ses modèles de mise en page depuis
Hugging Face Hub au premier appel s'ils ne sont pas pré-chargés
(`scripts/preload_docling_models.py`) — un appel réseau, comme pour
`tests/unit/adapters/test_docling_extractor.py` qui marque `live` pour la même raison.
"""

from __future__ import annotations

import pytest

from delonghi.adapters.local.docling_extractor import DoclingExtractor
from delonghi.adapters.local.pdf_reader import Pypdfium2Reader
from delonghi.core.config import load_config
from delonghi.core.container import build_ports
from delonghi.core.docling_text import document_text_and_page_starts
from delonghi.core.models import DoclingExtraction, NodeKind, Summary, SummaryLevel
from delonghi.core.models.metadata import ExplicitMetadata
from delonghi.core.models.provenance import GeneratedBy
from delonghi.core.models.structure import Node
from delonghi.core.models.structure import StructureTree as StructureTreeModel
from delonghi.core.steps.p0_ingest import ingest_pdf
from delonghi.core.steps.p13_export.tei_export import export_tei, validate_tei
from tests.fakes import fake_registry
from tests.plugins.golden import require_corpus

CORPUS_FILE = "fr-native-bookmarks.pdf"


@pytest.mark.live
def test_tei_export_of_a_corpus_document_validates_against_the_schema() -> None:
    """Vérifie P13-05 : le TEI construit à partir du texte réellement extrait (Docling,
    sans appel modèle) d'un document du corpus valide contre `schemas/tei/delonghi.rng`."""
    data = require_corpus(CORPUS_FILE).read_bytes()

    registry = fake_registry()
    registry.register("pdf_reader", "pypdfium2", lambda ctx: Pypdfium2Reader())
    config = load_config()
    ports = build_ports(config, registry)

    book = ingest_pdf(
        data, filename=CORPUS_FILE, owner_id="golden", ports=ports, config=config
    ).book

    pages = DoclingExtractor().extract(data, mode="off", languages=["fra"])
    docling = DoclingExtraction(slug=book.slug, version=1, pages=pages)
    full_text, _ = document_text_and_page_starts(pages)

    root = Node(
        id=f"{book.slug}/n01",
        kind=NodeKind.CHAPTER,
        title=CORPUS_FILE,
        level=1,
        page_start=1,
        page_end=max((p.index for p in pages), default=1),
        char_start=0,
        char_end=len(full_text),
        tokens_own=len(full_text.split()),
        tokens_total=len(full_text.split()),
        children=[],
    )
    tree = StructureTreeModel(slug=book.slug, version=1, roots=[root])
    explicit = ExplicitMetadata(slug=book.slug, version=1)
    summary = Summary(
        id="s-golden",
        target_id=root.id,
        level=SummaryLevel.BOOK,
        language=book.main_language or "und",
        text="Résumé golden de test, non généré par un modèle.",
        generated_by=GeneratedBy(provider="golden", model="golden-fixture", prompt_version="v1"),
    )

    xml_bytes = export_tei(book, explicit, tree, docling, [summary], ["mot-clé golden"])

    assert validate_tei(xml_bytes) == []
