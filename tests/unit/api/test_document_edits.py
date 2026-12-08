"""Vérifie les écritures sur un document (T-057) : `PATCH /books/{slug}/metadata`,
`POST /books/{slug}/cover`, `PUT /books/{slug}/toc`, `PUT /books/{slug}/summary-plan`
et `PATCH /books/{slug}/document-kind`.

Ce sont les règles d'écriture qui portent le risque : provenance `manual` (P3-07,
P10-05, GEN-15), paramètres d'une rectification planifiée (P2-04, P2-05, P2-07,
SCH-10), relances de SEQ-06 et de P3-10, invariants de P8-05 (P8-08). Aucun appel
réseau (QA-06) : tout passe par les faux de `tests/fakes/` et le `TestClient`.

Conventions retenues pour l'implémentation (routes non encore écrites) :

- `PATCH /books/{slug}/metadata` prend
  `{"explicit": {<champ>: <valeur ou null>}, "implicit": {<catégorie>: [<nom>, …]}}`
  et répond 200 avec le `Book` à jour. Le client envoie des **valeurs nues** : la
  route fabrique elle-même le `Field` avec `source="manual"` et `updated_at` pris
  sur l'horloge injectée, de sorte qu'aucun appelant ne puisse se faire passer pour
  une source automatique. Un champ explicite à `null` est supprimé ; une catégorie
  implicite absente du corps est laissée intacte, une liste vide la vide (P10-05).
- `POST /books/{slug}/cover` prend un `CoverRectification` et répond **202** avec
  `{"job_id": str, "step": "P2", "scheduled_for": str}` : la route valide et
  planifie, le worker applique (ARCH-06, point tranché du ticket). Le `request` de
  l'étape P2 est le `CoverRectification` lui-même, afin qu'il suffise à exécuter la
  demande (SCH-10).
- `PUT /books/{slug}/toc` prend `{"entries": [...]}` sans champ `source` : la
  provenance `manual` est posée par la route (P6-09), jamais reprise du client.
- `PUT /books/{slug}/summary-plan` prend `{"plan": {...}}` (un `SummaryPlan` sans
  `source`) et refuse un plan qui viole P8-05 avec le code `INVALID_SUMMARY_PLAN`.
- `PATCH /books/{slug}/document-kind` prend `{"document_kind": "book" | "article"}`.

Les tests vérifient ce que la route **produit** (état du document, étapes
planifiées et leurs paramètres, événements publiés), jamais le helper qu'elle
appelle.
"""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient

from delonghi.api.routes.internal import EVENT_SEQUENCE
from delonghi.core import paths
from delonghi.core.artifacts import write_json
from delonghi.core.models import (
    BlockType,
    BoundingBox,
    DoclingExtraction,
    ExtractedBlock,
    ExtractedPage,
    Field,
    GeneratedBy,
    IngestionJob,
    JobStep,
    Node,
    Provenance,
    StructureTree,
    SummaryPlan,
    SummaryUnit,
    TocEntry,
)
from delonghi.core.models.book import CoverRectification
from delonghi.core.models.enums import (
    DocumentKind,
    DocumentState,
    JobMode,
    LlmSchedule,
    NodeKind,
    ReviewGate,
    Sequence,
    StepStatus,
    SummaryStrategy,
    UnitKind,
)
from delonghi.core.models.provenance import merge_field
from delonghi.core.models.thematic import ImplicitEntity, ImplicitMetadata
from delonghi.core.steps import SEQUENCE_A
from tests.fakes import FakeClock, FakeEventPublisher, FakeStateStore, FakeStorage
from tests.unit.api.conftest import auth_header, register_book, register_user

SLUG = "livre-57000001"
OWNER = "owner-1"
PAGE_COUNT = 10

TO_RERUN = {StepStatus.PENDING, StepStatus.SCHEDULED}
"""Une étape « à relancer » : la route planifie, elle n'exécute pas (ARCH-06)."""


def _job(
    state_store: FakeStateStore,
    clock: FakeClock,
    *,
    mode: JobMode = JobMode.ONESHOT,
    batch_id: str | None = None,
) -> IngestionJob:
    job = IngestionJob(
        id="job-1",
        slug=SLUG,
        version=1,
        user_id=OWNER,
        mode=mode,
        batch_id=batch_id,
        llm_schedule=LlmSchedule.NOW,
        review_gate=ReviewGate.REQUIRED,
        status=StepStatus.DONE,
        sequence=Sequence.A,
        steps=[JobStep(step=step, status=StepStatus.DONE) for step in SEQUENCE_A],
        created_at=clock.now(),
    )
    state_store.save_job(job)
    return job


def _step(state_store: FakeStateStore, step_id: str) -> JobStep:
    job = state_store.get_job("job-1")
    assert job is not None
    return next(entry for entry in job.steps if entry.step == step_id)


def _field(value: object, source: str) -> Field:
    return Field(
        value=value,  # type: ignore[arg-type]
        source=source,
        updated_at=datetime(2026, 1, 1, tzinfo=UTC),
    )


# --------------------------------------------------------------------------- #
# PATCH /books/{slug}/metadata — P3-07, P10-05, GEN-15                        #
# --------------------------------------------------------------------------- #


def test_patch_metadata_records_the_manual_provenance(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie P3-07, P10-05 : une métadonnée modifiée à la main est stockée avec
    `source` = `manual` et son instant de mise à jour, sans que le client n'ait à le
    déclarer."""
    register_user(fake_state_store, OWNER)
    register_book(
        fake_state_store,
        SLUG,
        OWNER,
        state=DocumentState.AWAITING_VALIDATION,
        page_count=PAGE_COUNT,
        metadata_explicit={"title": _field("Titre extrait", "page:3")},
    )

    response = client.patch(
        f"/books/{SLUG}/metadata",
        json={"explicit": {"title": "Titre corrigé"}},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    title = book.metadata_explicit["title"]
    assert title.value == "Titre corrigé"
    assert title.source == "manual"
    assert title.provenance is Provenance.MANUAL
    assert title.updated_at == fake_clock.now()


def test_patch_metadata_leaves_the_untouched_fields_alone(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie P3-07 : la modification est partielle — un champ absent du corps garde
    sa valeur et sa provenance automatique."""
    register_user(fake_state_store, OWNER)
    register_book(
        fake_state_store,
        SLUG,
        OWNER,
        state=DocumentState.AWAITING_VALIDATION,
        metadata_explicit={
            "title": _field("Titre extrait", "page:3"),
            "publisher": _field("Éditeur", "page:4"),
        },
    )

    response = client.patch(
        f"/books/{SLUG}/metadata",
        json={"explicit": {"title": "Titre corrigé"}},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.metadata_explicit["title"].value == "Titre corrigé"
    assert book.metadata_explicit["publisher"].value == "Éditeur"
    assert book.metadata_explicit["publisher"].source == "page:4"


def test_manual_metadata_written_by_the_route_resists_an_automatic_write(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie GEN-15 : la route établit un état du stockage dans lequel une exécution
    automatique ultérieure n'écrase pas la valeur saisie à la main — la garantie est
    une propriété de ce qui est persisté, pas une intention de la route."""
    register_user(fake_state_store, OWNER)
    register_book(
        fake_state_store,
        SLUG,
        OWNER,
        state=DocumentState.AWAITING_VALIDATION,
        metadata_explicit={"title": _field("Titre extrait", "page:3")},
    )

    response = client.patch(
        f"/books/{SLUG}/metadata",
        json={"explicit": {"title": "Titre corrigé"}},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    stored = book.metadata_explicit["title"]
    assert stored.source == "manual"
    automatic = _field("Titre du modèle", "external:openlibrary")
    assert merge_field(stored, automatic) is stored
    assert merge_field(stored, automatic).value == "Titre corrigé"


def test_patch_metadata_creates_modifies_and_deletes_implicit_metadata(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie P10-05 : les métadonnées implicites sont éditables en création, en
    modification et en suppression, avec la provenance `manual`."""
    register_user(fake_state_store, OWNER)
    register_book(
        fake_state_store,
        SLUG,
        OWNER,
        state=DocumentState.AWAITING_VALIDATION,
        metadata_implicit=ImplicitMetadata(
            themes=[
                ImplicitEntity(
                    name="histoire",
                    source=Provenance.GENERATED,
                    generated_by=GeneratedBy(
                        provider="deepseek", model="deepseek-v4", prompt_version="1"
                    ),
                )
            ],
        ),
    )

    # Création d'une catégorie vide, modification d'une catégorie existante.
    created = client.patch(
        f"/books/{SLUG}/metadata",
        json={"implicit": {"keywords": ["mémoire", "archives"], "themes": ["philosophie"]}},
        headers=auth_header(OWNER),
    )
    assert created.status_code == 200, created.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.metadata_implicit is not None
    assert [item.name for item in book.metadata_implicit.keywords] == ["mémoire", "archives"]
    assert [item.name for item in book.metadata_implicit.themes] == ["philosophie"]
    assert all(
        item.source is Provenance.MANUAL
        for item in [*book.metadata_implicit.keywords, *book.metadata_implicit.themes]
    )

    # Suppression : une liste vide vide la catégorie, les autres restent.
    deleted = client.patch(
        f"/books/{SLUG}/metadata",
        json={"implicit": {"keywords": []}},
        headers=auth_header(OWNER),
    )
    assert deleted.status_code == 200, deleted.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.metadata_implicit is not None
    assert book.metadata_implicit.keywords == []
    assert [item.name for item in book.metadata_implicit.themes] == ["philosophie"]


def test_patch_metadata_does_not_run_any_step(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie ARCH-06 : corriger une métadonnée n'exécute aucune étape dans la requête
    et ne change pas l'état du document."""
    register_user(fake_state_store, OWNER)
    register_book(fake_state_store, SLUG, OWNER, state=DocumentState.AWAITING_VALIDATION)
    _job(fake_state_store, fake_clock)

    response = client.patch(
        f"/books/{SLUG}/metadata",
        json={"explicit": {"title": "Titre corrigé"}},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.state is DocumentState.AWAITING_VALIDATION
    job = fake_state_store.get_job("job-1")
    assert job is not None
    assert all(entry.started_at is None for entry in job.steps)
    assert all(event.event in EVENT_SEQUENCE for event in fake_event_publisher.events)


# --------------------------------------------------------------------------- #
# POST /books/{slug}/cover — P2-04, P2-05, P2-07, SCH-10                      #
# --------------------------------------------------------------------------- #


def _ready_for_cover(
    state_store: FakeStateStore,
    clock: FakeClock,
    storage: FakeStorage,
    *,
    mode: JobMode = JobMode.ONESHOT,
    batch_id: str | None = None,
) -> None:
    register_user(state_store, OWNER)
    register_book(
        state_store,
        SLUG,
        OWNER,
        state=DocumentState.AWAITING_VALIDATION,
        page_count=PAGE_COUNT,
    )
    _job(state_store, clock, mode=mode, batch_id=batch_id)
    storage.write(f"{paths.document_dir(SLUG)}cover-upload.png", b"\x89PNG fake")


OWN_UPLOAD = f"{paths.document_dir(SLUG)}cover-upload.png"

RECTIFICATIONS = [
    {"operation": "select_page", "page": PAGE_COUNT},
    {
        "operation": "crop",
        "page": 1,
        "crop": {"left": 0.1, "top": 0.1, "right": 0.9, "bottom": 0.8},
    },
    {"operation": "upload", "upload_uri": OWN_UPLOAD},
    {"operation": "isbn", "isbn": "9782070413119"},
]


@pytest.mark.parametrize("body", RECTIFICATIONS, ids=lambda b: str(b["operation"]))
def test_post_cover_accepts_the_four_rectifications_and_plans_them_with_their_parameters(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
    fake_event_publisher: FakeEventPublisher,
    body: dict[str, object],
) -> None:
    """Vérifie P2-04, P2-05, SCH-10 : chacune des quatre rectifications est acceptée et
    laisse derrière elle de quoi l'exécuter — l'étape P2 planifiée porte dans son
    `request` la rectification complète, et l'événement publié est bien l'un de ceux
    qui réveillent un worker."""
    _ready_for_cover(fake_state_store, fake_clock, fake_storage)

    response = client.post(f"/books/{SLUG}/cover", json=body, headers=auth_header(OWNER))

    assert response.status_code == 202, response.text
    assert response.json()["step"] == "P2"
    assert response.json()["job_id"] == "job-1"
    p2 = _step(fake_state_store, "P2")
    assert p2.status is StepStatus.SCHEDULED
    assert p2.scheduled_for == fake_clock.now()
    assert p2.request is not None, (
        "une rectification acceptée sans paramètres ne serait pas exécutable (SCH-10)"
    )
    assert CoverRectification.model_validate(p2.request) == CoverRectification.model_validate(body)
    assert [event.event for event in fake_event_publisher.events] != []
    assert all(event.event in EVENT_SEQUENCE for event in fake_event_publisher.events)
    assert fake_event_publisher.events[-1].payload["job_id"] == "job-1"


def test_post_cover_accepts_the_upload_uri_that_the_upload_route_hands_out(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie P2-04, UI-15 : la rectification « téléversement » est réalisable depuis un
    client réel, c'est-à-dire avec l'`upload_uri` que `POST /uploads` renvoie.

    Ce test enchaîne les deux routes au lieu de fabriquer l'URI à la main. C'est la seule
    forme qui prouve quoi que ce soit : `/uploads` est la **seule** route qui remette une
    URL signée en écriture, et elle écrit sous `uploads/{user_id}/`, alors que la route
    couverture n'acceptait que `runs/{slug}/`. Tout téléversement fait depuis l'interface
    était donc refusé, et aucun test ne le voyait — chacun partait d'une URI écrite à la
    main sous `runs/`, que nul client ne peut obtenir.
    """
    _ready_for_cover(fake_state_store, fake_clock, fake_storage)

    created = client.post(
        "/uploads", json={"filename": "couverture.png"}, headers=auth_header(OWNER)
    )
    assert created.status_code == 200, created.text
    upload_uri = created.json()["upload_uri"]

    response = client.post(
        f"/books/{SLUG}/cover",
        json={"operation": "upload", "upload_uri": upload_uri},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 202, response.text
    request = _step(fake_state_store, "P2").request
    assert request is not None
    assert request["upload_uri"] == upload_uri


def test_post_cover_refuses_the_upload_of_another_user(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie P2-04, ROLE-11 : accepter `uploads/` ne veut pas dire accepter le dépôt de
    n'importe qui.

    Le propriétaire est un segment du chemin et il est lu dans le jeton, jamais dans le
    corps : désigner le téléversement d'un autre utilisateur comme couverture de son
    propre document est refusé, et rien n'est planifié.
    """
    _ready_for_cover(fake_state_store, fake_clock, fake_storage)

    response = client.post(
        f"/books/{SLUG}/cover",
        json={"operation": "upload", "upload_uri": f"{paths.upload_dir('someone-else')}x/c.png"},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "INVALID_RECTIFICATION"
    assert _step(fake_state_store, "P2").status is not StepStatus.SCHEDULED


@pytest.mark.parametrize(
    "printed",
    ["978-2-0812-3456-7", "978 2 0812 3456 7", "2-0704-1311-9", "2-07-041311-X"],
    ids=["isbn13-hyphens", "isbn13-spaces", "isbn10-hyphens", "isbn10-check-letter"],
)
def test_post_cover_accepts_an_isbn_as_it_is_printed_on_the_book(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
    printed: str,
) -> None:
    """Vérifie P2-04 : un ISBN est accepté sous la forme imprimée au dos du livre,
    séparateurs compris.

    La route et `cover_ops` appliquaient la même expression régulière, mais la route la
    confrontait à la chaîne **brute** : elle refusait donc tout ISBN tiretté — c'est-à-dire
    presque tous — alors que le worker l'aurait accepté. Les deux passent maintenant par
    `delonghi.core.isbn.as_isbn`, qui est la règle, en un seul endroit.
    """
    _ready_for_cover(fake_state_store, fake_clock, fake_storage)

    response = client.post(
        f"/books/{SLUG}/cover",
        json={"operation": "isbn", "isbn": printed},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 202, response.text
    # L'ISBN est transmis tel qu'il a été saisi : c'est `cover_ops` qui le normalise au
    # moment d'interroger la source, et conserver la saisie garde la trace de ce qui a
    # été demandé (P2-05).
    request = _step(fake_state_store, "P2").request
    assert request is not None
    assert request["isbn"] == printed


def test_post_cover_does_not_apply_the_rectification_in_the_request(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie ARCH-06, P2-05 : la route ne pose pas la couverture elle-même (c'est le
    worker qui l'applique) ; elle ne touche donc pas `Book.cover`."""
    _ready_for_cover(fake_state_store, fake_clock, fake_storage)

    response = client.post(
        f"/books/{SLUG}/cover",
        json={"operation": "select_page", "page": 4},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 202, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.cover is None


def test_post_cover_works_for_a_document_coming_from_a_batch(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie P2-07 : un document issu d'un batch accepte les mêmes rectifications
    qu'un document One Shot."""
    _ready_for_cover(
        fake_state_store, fake_clock, fake_storage, mode=JobMode.BATCH, batch_id="batch-1"
    )

    response = client.post(
        f"/books/{SLUG}/cover",
        json={"operation": "select_page", "page": 2},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 202, response.text
    p2 = _step(fake_state_store, "P2")
    assert p2.status is StepStatus.SCHEDULED
    assert p2.request is not None
    assert p2.request["page"] == 2


MALFORMED_RECTIFICATIONS = [
    pytest.param(
        {"operation": "select_page", "page": PAGE_COUNT + 1}, id="page-beyond-the-document"
    ),
    pytest.param({"operation": "select_page"}, id="select_page-without-page"),
    pytest.param(
        {"operation": "crop", "crop": {"left": 0.9, "top": 0.1, "right": 0.2, "bottom": 0.8}},
        id="inverted-crop",
    ),
    pytest.param(
        {"operation": "crop", "crop": {"left": 0.3, "top": 0.3, "right": 0.3, "bottom": 0.8}},
        id="empty-crop",
    ),
    pytest.param({"operation": "crop"}, id="crop-without-box"),
    pytest.param(
        {"operation": "upload", "upload_uri": "runs/autre-deadbeef/cover.png"},
        id="upload-of-another-document",
    ),
    pytest.param({"operation": "upload"}, id="upload-without-uri"),
    pytest.param({"operation": "isbn", "isbn": "123"}, id="not-an-isbn"),
    pytest.param({"operation": "isbn"}, id="isbn-without-isbn"),
]


@pytest.mark.parametrize("body", MALFORMED_RECTIFICATIONS)
def test_post_cover_refuses_a_malformed_rectification_and_plans_nothing(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
    fake_event_publisher: FakeEventPublisher,
    body: dict[str, object],
) -> None:
    """Vérifie P2-04, API-05 : une rectification mal formée est refusée avec un code
    d'erreur et ne planifie rien — ni étape sans paramètres, ni 202 que rien ne
    reprendrait."""
    _ready_for_cover(fake_state_store, fake_clock, fake_storage)

    response = client.post(f"/books/{SLUG}/cover", json=body, headers=auth_header(OWNER))

    assert response.status_code in (400, 422), response.text
    assert response.json()["error"]["code"]
    p2 = _step(fake_state_store, "P2")
    assert p2.status is StepStatus.DONE
    assert p2.request is None
    assert fake_event_publisher.events == []


def test_post_cover_accepts_the_last_page_of_the_document(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie P2-04 : la borne haute des pages acceptées est le nombre de pages du
    document (la page `page_count` est valide, `page_count + 1` ne l'est pas)."""
    _ready_for_cover(fake_state_store, fake_clock, fake_storage)

    response = client.post(
        f"/books/{SLUG}/cover",
        json={"operation": "select_page", "page": PAGE_COUNT},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 202, response.text


# --------------------------------------------------------------------------- #
# PUT /books/{slug}/toc — SEQ-06, P6-09                                       #
# --------------------------------------------------------------------------- #

EDITED_ENTRIES = [
    {"id": "e1", "title": "Chapitre premier", "level": 1, "pdf_page": 7},
    {"id": "e2", "title": "Chapitre second", "level": 1, "pdf_page": 21},
]


def _ready_for_toc(state_store: FakeStateStore, clock: FakeClock) -> None:
    register_user(state_store, OWNER)
    register_book(
        state_store,
        SLUG,
        OWNER,
        state=DocumentState.AWAITING_VALIDATION,
        page_count=PAGE_COUNT,
        toc=[
            TocEntry(id="e1", title="Chapitre I", level=1, pdf_page=7, source=Provenance.EXTRACTED)
        ],
    )
    _job(state_store, clock)


def test_put_toc_stores_the_corrected_entries_with_the_manual_provenance(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie P6-09 : la TDM corrigée pendant la revue remplace l'ancienne et chaque
    entrée est enregistrée avec la provenance `manual`, posée par la route et non
    reprise du client."""
    _ready_for_toc(fake_state_store, fake_clock)

    response = client.put(
        f"/books/{SLUG}/toc", json={"entries": EDITED_ENTRIES}, headers=auth_header(OWNER)
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert [entry.title for entry in book.toc] == ["Chapitre premier", "Chapitre second"]
    assert all(entry.source is Provenance.MANUAL for entry in book.toc)


def test_put_toc_reruns_p7_and_p8_and_sends_the_document_back_to_awaiting_validation(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie SEQ-06, ARCH-06 : une modification de la TDM pendant la revue relance P7
    et P8, laisse le document à `awaiting_validation`, et publie un événement qui
    réveille réellement un worker — la route ne peut pas exécuter les étapes."""
    _ready_for_toc(fake_state_store, fake_clock)

    response = client.put(
        f"/books/{SLUG}/toc", json={"entries": EDITED_ENTRIES}, headers=auth_header(OWNER)
    )

    assert response.status_code == 200, response.text
    assert _step(fake_state_store, "P7").status in TO_RERUN
    assert _step(fake_state_store, "P8").status in TO_RERUN
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.state is DocumentState.AWAITING_VALIDATION
    assert [event.event for event in fake_event_publisher.events] != []
    assert all(event.event in EVENT_SEQUENCE for event in fake_event_publisher.events)
    job = fake_state_store.get_job("job-1")
    assert job is not None
    assert all(entry.started_at is None for entry in job.steps)


def test_put_toc_records_the_change_for_the_validation(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie SEQ-05, SEQ-06 : la correction de la TDM est retenue parmi les éléments
    modifiés, que la validation reprendra ensuite."""
    _ready_for_toc(fake_state_store, fake_clock)

    client.put(f"/books/{SLUG}/toc", json={"entries": EDITED_ENTRIES}, headers=auth_header(OWNER))

    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert "toc" in book.validation.changed


# --------------------------------------------------------------------------- #
# PUT /books/{slug}/summary-plan — P8-08 (invariants de P8-05)                 #
# --------------------------------------------------------------------------- #

INVALID_SUMMARY_PLAN = "INVALID_SUMMARY_PLAN"
"""Code d'erreur attendu pour un plan refusé par les invariants de P8-05."""


def _structure() -> Node:
    """Une racine purement organisatrice et trois nœuds résumables consécutifs."""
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
        for i in (1, 2, 3)
    ]
    return Node(
        id=SLUG,
        kind=NodeKind.PART,
        title="Racine",
        level=0,
        page_start=1,
        page_end=3,
        char_start=0,
        char_end=3000,
        tokens_own=0,
        tokens_total=6000,
        children=children,
    )


def _unit(identifier: str, nodes: list[str]) -> dict[str, object]:
    return {
        "id": identifier,
        "kind": UnitKind.NODE.value if len(nodes) == 1 else UnitKind.AGGREGATE.value,
        "title": f"Unité {identifier}",
        "nodes": nodes,
        "tokens": 2000 * len(nodes),
        "rationale": "édité à la main",
    }


def _plan(units: list[dict[str, object]]) -> dict[str, object]:
    return {
        "strategy": SummaryStrategy.CHAPTERS.value,
        "rationale": "plan revu par l'utilisateur",
        "units": units,
        "levels": ["unit", "book"],
    }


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


def _ready_for_plan(
    state_store: FakeStateStore, clock: FakeClock, storage: FakeStorage | None = None
) -> None:
    """La structure vit dans l'artefact de P7, pas sur le document.

    `Book.structure` n'est renseigné par **aucune** étape : P7 n'écrit que
    `07_structure/tree.json`. Une fixture qui posait `structure=` fabriquait un état que
    le pipeline ne produit jamais, et le test passait au vert sur une route qui aurait
    répondu 404 en production (faux vert relevé en revue de T-057).
    """
    register_user(state_store, OWNER)
    if storage is not None:
        write_json(
            storage,
            paths.step_file(SLUG, 1, "P7", "tree.json"),
            StructureTree(slug=SLUG, version=1, roots=[_structure()]),
        )
        write_json(storage, paths.step_file(SLUG, 1, "P5", "docling.json"), _docling(SLUG, 1, 3))
    register_book(
        state_store,
        SLUG,
        OWNER,
        state=DocumentState.AWAITING_VALIDATION,
        page_count=PAGE_COUNT,
        summary_plan=SummaryPlan(
            strategy=SummaryStrategy.CHAPTERS,
            rationale="plan du modèle",
            units=[
                SummaryUnit(
                    id="u01",
                    kind=UnitKind.NODE,
                    title="Chapitre 1",
                    nodes=[f"{SLUG}/n01"],
                    tokens=2000,
                    rationale="un chapitre",
                )
            ],
            source=Provenance.GENERATED,
            generated_by=GeneratedBy(provider="deepseek", model="deepseek-v4", prompt_version="1"),
        ),
    )
    _job(state_store, clock)


def test_put_summary_plan_records_a_valid_plan_with_the_manual_provenance(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
) -> None:
    """Vérifie P8-08 : un plan modifié à la main qui respecte P8-05 est enregistré avec
    la provenance `manual`."""
    _ready_for_plan(fake_state_store, fake_clock, fake_storage)
    units = [
        _unit("u01", [f"{SLUG}/n01", f"{SLUG}/n02"]),
        _unit("u02", [f"{SLUG}/n03"]),
    ]

    response = client.put(
        f"/books/{SLUG}/summary-plan", json={"plan": _plan(units)}, headers=auth_header(OWNER)
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.summary_plan is not None
    assert book.summary_plan.source is Provenance.MANUAL
    assert [unit.id for unit in book.summary_plan.units] == ["u01", "u02"]
    assert [unit.nodes for unit in book.summary_plan.units] == [
        [f"{SLUG}/n01", f"{SLUG}/n02"],
        [f"{SLUG}/n03"],
    ]


INVALID_PLANS = [
    pytest.param(
        [_unit("u01", [f"{SLUG}/n01"]), _unit("u02", [f"{SLUG}/n02"])],
        id="a-node-is-not-covered",
    ),
    pytest.param(
        [
            _unit("u01", [f"{SLUG}/n01"]),
            _unit("u02", [f"{SLUG}/n01", f"{SLUG}/n02"]),
            _unit("u03", [f"{SLUG}/n03"]),
        ],
        id="a-node-is-covered-twice",
    ),
    pytest.param(
        [
            _unit("u01", [f"{SLUG}/n01", f"{SLUG}/n03"]),
            _unit("u02", [f"{SLUG}/n02"]),
        ],
        id="a-unit-groups-non-consecutive-nodes",
    ),
    pytest.param(
        [_unit("u01", [f"{SLUG}/n01", f"{SLUG}/n02", f"{SLUG}/n03", f"{SLUG}/n04"])],
        id="a-unit-covers-an-unknown-node",
    ),
]


@pytest.mark.parametrize("units", INVALID_PLANS)
def test_put_summary_plan_rejects_a_plan_that_violates_the_invariants(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_storage: FakeStorage,
    units: list[dict[str, object]],
) -> None:
    """Vérifie P8-08, P8-05 : un plan qui viole un invariant (couverture non exacte,
    nœuds non consécutifs, nœud inconnu) est refusé et le plan enregistré reste
    inchangé — accepter casserait P9 en aval."""
    _ready_for_plan(fake_state_store, fake_clock, fake_storage)

    response = client.put(
        f"/books/{SLUG}/summary-plan", json={"plan": _plan(units)}, headers=auth_header(OWNER)
    )

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == INVALID_SUMMARY_PLAN
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.summary_plan is not None
    assert book.summary_plan.source is Provenance.GENERATED
    assert [unit.id for unit in book.summary_plan.units] == ["u01"]


# --------------------------------------------------------------------------- #
# PATCH /books/{slug}/document-kind — P3-10                                   #
# --------------------------------------------------------------------------- #


def _ready_for_kind(state_store: FakeStateStore, clock: FakeClock, kind: DocumentKind) -> None:
    register_user(state_store, OWNER)
    register_book(
        state_store,
        SLUG,
        OWNER,
        state=DocumentState.AWAITING_VALIDATION,
        page_count=PAGE_COUNT,
        document_kind=kind,
    )
    _job(state_store, clock)


def test_patch_document_kind_from_article_to_book_reruns_p4_to_p8(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    fake_event_publisher: FakeEventPublisher,
) -> None:
    """Vérifie P3-10 : un changement d'`article` vers `book` relance P4 à P8."""
    _ready_for_kind(fake_state_store, fake_clock, DocumentKind.ARTICLE)

    response = client.patch(
        f"/books/{SLUG}/document-kind",
        json={"document_kind": "book"},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.document_kind is DocumentKind.BOOK
    for step_id in ("P4", "P5", "P6", "P7", "P8"):
        assert _step(fake_state_store, step_id).status in TO_RERUN, step_id
    assert all(event.event in EVENT_SEQUENCE for event in fake_event_publisher.events)


def test_patch_document_kind_from_book_to_article_skips_p4_and_p6_and_reruns_p7_and_p8(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie P3-10 : un changement de `book` vers `article` passe P4 et P6 à `skipped`
    et relance P7 et P8 — l'autre sens a sa propre règle."""
    _ready_for_kind(fake_state_store, fake_clock, DocumentKind.BOOK)

    response = client.patch(
        f"/books/{SLUG}/document-kind",
        json={"document_kind": "article"},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.document_kind is DocumentKind.ARTICLE
    assert _step(fake_state_store, "P4").status is StepStatus.SKIPPED
    assert _step(fake_state_store, "P6").status is StepStatus.SKIPPED
    assert _step(fake_state_store, "P7").status in TO_RERUN
    assert _step(fake_state_store, "P8").status in TO_RERUN


def test_patch_document_kind_runs_no_step_in_the_request(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie ARCH-06 : le changement de type planifie les relances de P3-10, il
    n'exécute aucune étape dans le cycle de la requête."""
    _ready_for_kind(fake_state_store, fake_clock, DocumentKind.ARTICLE)

    response = client.patch(
        f"/books/{SLUG}/document-kind",
        json={"document_kind": "book"},
        headers=auth_header(OWNER),
    )

    assert response.status_code == 200, response.text
    job = fake_state_store.get_job("job-1")
    assert job is not None
    assert all(entry.started_at is None for entry in job.steps)
    assert all(entry.status is not StepStatus.RUNNING for entry in job.steps)


def test_patch_document_kind_refuses_an_unknown_kind(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie P3-10, API-05 : seuls `book` et `article` sont acceptés, et l'erreur suit
    la forme `{"error": {...}}`."""
    _ready_for_kind(fake_state_store, fake_clock, DocumentKind.ARTICLE)

    response = client.patch(
        f"/books/{SLUG}/document-kind",
        json={"document_kind": "thesis"},
        headers=auth_header(OWNER),
    )

    assert response.status_code in (400, 422), response.text
    assert response.json()["error"]["code"]
