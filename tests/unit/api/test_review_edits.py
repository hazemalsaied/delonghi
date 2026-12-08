"""Vérifie que les corrections faites en revue sont persistées là où elles comptent.

Ces tests portent sur les deux défauts que la revue de T-057 a trouvés et qu'un test de
statut ne voyait pas :

1. **Une correction écrite seulement sur le `Book` est perdue.** Chaque étape lit son
   entrée dans l'artefact que la précédente a écrit : P7 reconstruit la structure depuis
   `06_toc/verified.json` et P9 relit `08_summary_plan/plan.json`. Une route qui n'écrit
   que le document laisse la relance travailler sur la TDM **non corrigée** — SEQ-06
   satisfaite en statut, pas en effet. On vérifie donc l'artefact, pas seulement la
   réponse HTTP.
2. **Les trois routes de révision n'avaient aucun garde d'état.** SEQ-06 et P3-10 disent
   « pendant la revue », SEQ-03 dit qu'un article n'a pas de TDM à réviser. Le noyau
   applique les trois ; les routes doivent en hériter, et non les réimplémenter.

Aucun appel réseau (QA-06).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from delonghi.core import paths
from delonghi.core.artifacts import read_model, write_json
from delonghi.core.models import (
    BlockType,
    BoundingBox,
    DoclingExtraction,
    DocumentKind,
    DocumentState,
    ExtractedBlock,
    ExtractedPage,
    GeneratedBy,
    IngestionJob,
    JobStep,
    Node,
    Provenance,
    StructureTree,
    SummaryPlan,
    SummaryPlanResult,
    SummaryUnit,
    TocEntry,
    VerifiedToc,
)
from delonghi.core.models.enums import (
    JobMode,
    LlmSchedule,
    NodeKind,
    NumberingSystem,
    ReviewGate,
    Sequence,
    StepStatus,
    SummaryStrategy,
    TocEntryStatus,
    UnitKind,
)
from delonghi.core.steps import SEQUENCE_A
from tests.fakes import FakeClock, FakeStateStore, FakeStorage
from tests.unit.api.conftest import auth_header, register_book, register_user

SLUG = "livre-58000001"
OWNER = "owner-1"
VERSION = 1


def _job(state_store: FakeStateStore, clock: FakeClock) -> IngestionJob:
    job = IngestionJob(
        id="job-1",
        slug=SLUG,
        version=VERSION,
        user_id=OWNER,
        mode=JobMode.ONESHOT,
        llm_schedule=LlmSchedule.NOW,
        review_gate=ReviewGate.REQUIRED,
        status=StepStatus.DONE,
        sequence=Sequence.A,
        steps=[JobStep(step=step, status=StepStatus.DONE) for step in SEQUENCE_A],
        created_at=clock.now(),
    )
    state_store.save_job(job)
    return job


def _structure() -> Node:
    children = [
        Node(
            id=f"{SLUG}/n{i:02d}",
            kind=NodeKind.CHAPTER,
            title=f"Chapitre {i}",
            level=1,
            page_start=i,
            page_end=i,
            char_start=(i - 1) * 1000,
            char_end=i * 1000,
            tokens_own=2000,
            tokens_total=2000,
        )
        for i in (1, 2)
    ]
    return Node(
        id=SLUG,
        kind=NodeKind.PART,
        title="Racine",
        level=0,
        page_start=1,
        page_end=2,
        char_start=0,
        char_end=2000,
        tokens_own=0,
        tokens_total=4000,
        children=children,
    )


def _docling(slug: str, version: int, pages: int) -> DoclingExtraction:
    """L'extraction de P5, dont `apply_plan_revision` tire le texte propre.

    Elle est nécessaire parce que P8-06 peut avoir à scinder un nœud trop long et que le
    `tokens` d'une unité `split` se recompte sur le texte : la validation d'un plan revu
    à la main part des mêmes données que P8.
    """
    return DoclingExtraction(
        slug=slug,
        version=version,
        pages=[
            ExtractedPage(
                index=index,
                blocks=[
                    ExtractedBlock(
                        type=BlockType.PARAGRAPH,
                        text="Texte de la page. " * 20,
                        page=index,
                        bbox=BoundingBox(left=0.0, top=0.0, right=1.0, bottom=1.0),
                    )
                ],
                engine="text_layer",
                confidence=0.99,
            )
            for index in range(1, pages + 1)
        ],
    )


P6_ENTRY = TocEntry(
    id="e1",
    title="Chapitre I",
    level=1,
    declared_page_raw="1",
    # Le système de numérotation est **dérivé** du numéro imprimé par `parse_page_number`,
    # que P4 applique déjà (P4-06) : une entrée réelle portant « 1 » ne peut pas avoir le
    # système `none`. L'omettre ici rendait la fixture infidèle sur ce champ, du même
    # défaut que celui dont sa propre note met en garde ci-dessous.
    declared_page_system=NumberingSystem.ARABIC,
    declared_page_value=1,
    pdf_page=7,
    status=TocEntryStatus.VERIFIED,
    match_score=97.5,
    matched_text="CHAPITRE I",
    source=Provenance.EXTRACTED,
)
"""Une entrée telle que **P6 l'écrit vraiment** (`p6_toc_verify.py`) : avec son statut,
son score de correspondance et le texte retrouvé.

Une fixture sans ces champs rendrait le test de GEN-15 ci-dessous incapable d'échouer :
c'est précisément parce qu'aucun client ne les renvoie que la comparaison doit les
ignorer et que la route doit les conserver.
"""

EDITED_ENTRIES = [
    {"id": "e1", "title": "Chapitre premier", "level": 1, "pdf_page": 7},
    {"id": "e2", "title": "الباب الثاني", "level": 1, "pdf_page": 21},
]


def _under_review(
    state_store: FakeStateStore,
    clock: FakeClock,
    storage: FakeStorage,
    *,
    state: DocumentState = DocumentState.AWAITING_VALIDATION,
    kind: DocumentKind = DocumentKind.BOOK,
) -> None:
    register_user(state_store, OWNER)
    write_json(
        storage,
        paths.step_file(SLUG, VERSION, "P7", "tree.json"),
        StructureTree(slug=SLUG, version=VERSION, roots=[_structure()]),
    )
    write_json(
        storage,
        paths.step_file(SLUG, VERSION, "P5", "docling.json"),
        _docling(SLUG, VERSION, 2),
    )
    register_book(
        state_store,
        SLUG,
        OWNER,
        state=state,
        document_kind=kind,
        page_count=10,
        toc=[P6_ENTRY],
        summary_plan=SummaryPlan(
            strategy=SummaryStrategy.CHAPTERS,
            rationale="plan du modèle",
            units=[
                SummaryUnit(
                    id="u01",
                    kind=UnitKind.AGGREGATE,
                    title="Tout",
                    nodes=[f"{SLUG}/n01", f"{SLUG}/n02"],
                    tokens=4000,
                    rationale="un seul bloc",
                )
            ],
            source=Provenance.GENERATED,
            generated_by=GeneratedBy(provider="deepseek", model="deepseek-v4", prompt_version="1"),
        ),
    )
    _job(state_store, clock)


# --------------------------------------------------------------------------- #
# La correction atteint l'artefact que l'étape suivante relit                 #
# --------------------------------------------------------------------------- #


def test_put_toc_writes_the_artifact_that_p7_reads(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie SEQ-06 : la TDM corrigée est écrite dans `06_toc/verified.json`, d'où P7
    reconstruit la structure.

    C'est **le** test qui distingue une correction appliquée d'une correction perdue : si
    la route n'écrivait que `Book.toc`, la relance de P7 repartirait de l'ancienne TDM
    et la correction humaine n'aurait servi à rien.
    """
    _under_review(fake_state_store, fake_clock, fake_storage)

    response = client.put(
        f"/books/{SLUG}/toc", json={"entries": EDITED_ENTRIES}, headers=auth_header(OWNER)
    )

    assert response.status_code == 200, response.text
    verified = read_model(
        fake_storage, paths.step_file(SLUG, VERSION, "P6", "verified.json"), VerifiedToc
    )
    assert [entry.title for entry in verified.entries] == ["Chapitre premier", "الباب الثاني"]
    assert all(entry.source is Provenance.MANUAL for entry in verified.entries)


@pytest.mark.parametrize(
    ("printed", "value", "system"),
    [
        ("xii", 12, "roman"),
        ("٣٥", 35, "arabic_indic"),
        ("60", 60, "arabic"),
        ("sans numéro", None, "none"),
    ],
    ids=["roman", "arabic-indic", "arabic", "not-a-number"],
)
def test_put_toc_rederives_the_declared_page_from_the_printed_number(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
    printed: str,
    value: int | None,
    system: str,
) -> None:
    """Vérifie P4-06, P6-04 : le numéro déclaré est relu par le noyau, jamais pris du client.

    Le numéro **imprimé** est ce qu'un humain corrige (« xii », « ٣٥ »). Sa valeur
    numérique et son système de numérotation en sont *dérivés* par `parse_page_number`,
    la fonction que P4 applique déjà : les accepter du client laisserait une entrée
    contradictoire — « xii » avec le système `arabic` et aucune valeur — que P6 écarte
    ensuite des points de décalage (P6-04, P6-07) et que tous les exports traînent.

    Un client ne peut pas les dériver sans dupliquer l'analyseur de numérotation du
    noyau ; c'est donc le noyau qui le fait, en un seul endroit partagé par la route et
    la CLI.
    """
    _under_review(fake_state_store, fake_clock, fake_storage)

    response = client.put(
        f"/books/{SLUG}/toc",
        json={
            "entries": [
                {
                    "id": "e1",
                    "title": "Chapitre I",
                    "level": 1,
                    "declared_page_raw": printed,
                    # Ce que le client prétend : délibérément faux, pour que le test
                    # échoue si la route lui faisait confiance.
                    "declared_page_system": "none",
                    "declared_page_value": 999,
                    "pdf_page": 7,
                }
            ]
        },
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.toc[0].declared_page_value == value
    assert book.toc[0].declared_page_system.value == system


def test_put_toc_only_marks_the_entries_that_changed_as_manual(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie GEN-15, P6-09 : une entrée renvoyée telle quelle garde sa provenance.

    Le client renvoie ce qu'il a reçu de `GET /toc`, **sans** la provenance ni les
    mesures de P6, qu'il n'a aucun moyen de recalculer. Si la comparaison tenait compte
    de ces champs, aucune entrée d'un document réel ne pourrait jamais être reconnue
    comme inchangée : tout deviendrait `manual`, donc immune à toute amélioration
    automatique ultérieure — l'inverse exact de ce que GEN-15 protège.
    """
    _under_review(fake_state_store, fake_clock, fake_storage)
    # Ce qu'un client renvoie : les seuls champs éditables.
    body = {
        "entries": [
            {
                "id": "e1",
                "title": "Chapitre I",
                "level": 1,
                "declared_page_raw": "1",
                "declared_page_value": 1,
                "pdf_page": 7,
            }
        ]
    }

    response = client.put(f"/books/{SLUG}/toc", json=body, headers=auth_header(OWNER))

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.toc[0].source is Provenance.EXTRACTED
    # Et les mesures de P6 sont toujours là.
    assert book.toc[0].match_score == P6_ENTRY.match_score
    assert book.toc[0].matched_text == P6_ENTRY.matched_text
    assert book.toc[0].status is P6_ENTRY.status


def test_put_toc_keeps_the_p6_measurements_of_an_edited_entry(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie P6-09, SEQ-09 : une entrée **corrigée** devient `manual` mais garde les
    mesures de P6.

    Un client ne peut pas recalculer `match_score` ni `matched_text` : les perdre
    effacerait ce qu'UI-14 affiche et ce qui documente le travail de P6. Et un `status`
    absent ferait recompter un ratio de vérification plus bas par `findings_from_book`,
    déclenchant une alerte de qualité contre la correction de la personne elle-même.
    """
    _under_review(fake_state_store, fake_clock, fake_storage)
    body = {"entries": [{"id": "e1", "title": "Chapitre premier", "level": 1, "pdf_page": 7}]}

    response = client.put(f"/books/{SLUG}/toc", json=body, headers=auth_header(OWNER))

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    entry = book.toc[0]
    assert entry.title == "Chapitre premier"
    assert entry.source is Provenance.MANUAL
    assert entry.match_score == P6_ENTRY.match_score
    assert entry.matched_text == P6_ENTRY.matched_text
    assert entry.status is P6_ENTRY.status


def test_put_summary_plan_writes_the_artifact_that_p9_reads(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie P8-08 : le plan révisé est écrit dans `08_summary_plan/plan.json`, d'où
    P9 le relit — sans quoi P9 résumerait le document selon l'ancien plan."""
    _under_review(fake_state_store, fake_clock, fake_storage)
    units = [
        {
            "id": "u01",
            "kind": UnitKind.NODE.value,
            "title": "Chapitre 1",
            "nodes": [f"{SLUG}/n01"],
            "tokens": 2000,
            "rationale": "scindé à la main",
        },
        {
            "id": "u02",
            "kind": UnitKind.NODE.value,
            "title": "Chapitre 2",
            "nodes": [f"{SLUG}/n02"],
            "tokens": 2000,
            "rationale": "scindé à la main",
        },
    ]

    response = client.put(
        f"/books/{SLUG}/summary-plan",
        json={
            "plan": {
                "strategy": SummaryStrategy.CHAPTERS.value,
                "rationale": "plan revu",
                "units": units,
                "levels": ["unit", "book"],
            }
        },
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    stored = read_model(
        fake_storage, paths.step_file(SLUG, VERSION, "P8", "plan.json"), SummaryPlanResult
    )
    assert [unit.id for unit in stored.plan.units] == ["u01", "u02"]
    assert stored.plan.source is Provenance.MANUAL


def test_put_summary_plan_reads_the_structure_from_p7(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie P8-08 : la structure vient de l'artefact de P7, et non de `Book.structure`
    — qu'aucune étape ne renseigne jamais.

    Sans l'artefact, la route ne peut pas valider le plan : elle le dit (404) au lieu de
    l'accepter sans vérification.
    """
    _under_review(fake_state_store, fake_clock, fake_storage)
    del fake_storage.files[paths.step_file(SLUG, VERSION, "P7", "tree.json")]

    response = client.put(
        f"/books/{SLUG}/summary-plan",
        json={"plan": {"strategy": "chapters", "rationale": "r", "units": [], "levels": []}},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"]


# --------------------------------------------------------------------------- #
# Gardes d'état : « pendant la revue » (SEQ-06, P3-10) et SEQ-03              #
# --------------------------------------------------------------------------- #

OUTSIDE_REVIEW = [
    pytest.param("PUT", f"/books/{SLUG}/toc", {"entries": EDITED_ENTRIES}, id="toc"),
    pytest.param(
        "PUT",
        f"/books/{SLUG}/summary-plan",
        {"plan": {"strategy": "chapters", "rationale": "r", "units": [], "levels": []}},
        id="summary-plan",
    ),
    pytest.param(
        "PATCH", f"/books/{SLUG}/document-kind", {"document_kind": "article"}, id="document-kind"
    ),
]


@pytest.mark.parametrize("method,path,body", OUTSIDE_REVIEW)
@pytest.mark.parametrize(
    "state", [DocumentState.COMPLETED, DocumentState.ANALYSIS_RUNNING, DocumentState.FAILED]
)
def test_a_review_edit_is_refused_outside_the_review(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
    method: str,
    path: str,
    body: dict[str, object],
    state: DocumentState,
) -> None:
    """Vérifie SEQ-06, P3-10 : les trois corrections ne s'appliquent que « pendant la
    revue ». Hors de cet état, elles sont refusées avec un code d'erreur.

    Les accepter écrirait une correction que plus rien ne relirait, et laisserait le
    document dans un état incohérent avec ce que la personne voit."""
    _under_review(fake_state_store, fake_clock, fake_storage, state=state)

    response = client.request(method, path, json=body, headers=auth_header(OWNER))

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "INVALID_STATE_TRANSITION"


def test_an_article_has_no_table_of_contents_to_revise(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie SEQ-03 : un article n'a pas de TDM à réviser, et la route le refuse au
    lieu d'enregistrer une TDM que la revue d'un article n'affiche même pas."""
    _under_review(fake_state_store, fake_clock, fake_storage, kind=DocumentKind.ARTICLE)

    response = client.put(
        f"/books/{SLUG}/toc", json={"entries": EDITED_ENTRIES}, headers=auth_header(OWNER)
    )

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "INVALID_STATE_TRANSITION"


def test_document_kind_change_is_recorded_for_the_validation(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie SEQ-05, P3-10 : le changement de type est retenu parmi les éléments
    modifiés, que la validation reprendra — comme le fait le noyau."""
    _under_review(fake_state_store, fake_clock, fake_storage, kind=DocumentKind.ARTICLE)

    response = client.patch(
        f"/books/{SLUG}/document-kind",
        json={"document_kind": "book"},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert "document_kind" in book.validation.changed
