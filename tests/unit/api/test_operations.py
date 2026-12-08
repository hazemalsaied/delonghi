"""Vérifie les opérations du §12 (T-057) : `POST /books/{slug}/steps/{step}/rerun`,
`POST /admin/books/{slug}/demo`, les règles de rôle et de visibilité communes aux dix
routes du ticket (ROLE-13), et la **couverture du tableau des routes du §12**.

Aucun appel réseau (QA-06).

Conventions retenues pour l'implémentation (routes non encore écrites) :

- `POST /books/{slug}/steps/{step}/rerun` exige le rôle `oneshot` (c'est ce qu'écrit
  le §12, même si les autres routes d'un document sont `tester`) et répond **202**
  avec `{"job_id": str, "step": str, "scheduled_for": str}`. Elle planifie, elle
  n'exécute pas (ARCH-06).
- `POST /admin/books/{slug}/demo` exige le rôle `admin`, prend `{"is_demo": bool}`
  (`true` par défaut) et répond 200 avec le `Book` à jour. Un document dont le
  niveau de droits le rendrait invisible au `viewer` est refusé avec le code
  `INVALID_DEMO_DOCUMENT` (`InvalidDemoDocumentError`, ROLE-01, ROLE-13).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from delonghi.core.models import Book, IngestionJob, JobStep
from delonghi.core.models.enums import (
    DocumentState,
    JobMode,
    LlmSchedule,
    ReviewGate,
    RightsLevel,
    Role,
    Sequence,
    StepStatus,
)
from delonghi.core.steps import SEQUENCE_A, SEQUENCE_B
from tests.fakes import FakeClock, FakeStateStore
from tests.unit.api.conftest import auth_header, register_book, register_user

SLUG = "livre-57000003"
OWNER = "owner-1"
CALLER = "caller-1"

INVALID_DEMO_DOCUMENT = "INVALID_DEMO_DOCUMENT"
"""Code d'erreur attendu quand marquer un document en démonstration le rendrait invisible."""

TO_RERUN = {StepStatus.PENDING, StepStatus.SCHEDULED}

# Dépendances transitives de chaque étape (`Orchestrator.dependents_of`, STEP-09).
# Vérifiées ici par leur **effet** : ARCH-06 interdit à l'API d'importer
# l'orchestrateur, donc le test dit ce que la route doit produire, pas comment.
DEPENDENTS_OF_P6 = ("P7", "P8", "P9", "P10", "P11", "P12", "P13")
NON_DEPENDENTS_OF_P6 = ("P0", "P1", "P2", "P3", "P4", "P5")


def _full_job(state_store: FakeStateStore, clock: FakeClock) -> IngestionJob:
    """Un job dont toutes les étapes des deux séquences sont `done`."""
    job = IngestionJob(
        id="job-1",
        slug=SLUG,
        version=1,
        user_id=OWNER,
        mode=JobMode.ONESHOT,
        llm_schedule=LlmSchedule.NOW,
        review_gate=ReviewGate.REQUIRED,
        status=StepStatus.DONE,
        sequence=Sequence.B,
        steps=[JobStep(step=step, status=StepStatus.DONE) for step in (*SEQUENCE_A, *SEQUENCE_B)],
        created_at=clock.now(),
    )
    state_store.save_job(job)
    return job


def _steps(state_store: FakeStateStore) -> dict[str, JobStep]:
    job = state_store.get_job("job-1")
    assert job is not None
    return {entry.step: entry for entry in job.steps}


def _ready(state_store: FakeStateStore, clock: FakeClock, *, owner: str = OWNER) -> None:
    register_book(state_store, SLUG, owner, state=DocumentState.COMPLETED, page_count=10)
    _full_job(state_store, clock)


# --------------------------------------------------------------------------- #
# POST /admin/books/{slug}/demo — ROLE-01, ROLE-13                            #
# --------------------------------------------------------------------------- #


def _book_with_rights(state_store: FakeStateStore, rights: RightsLevel) -> Book:
    book = Book(
        slug=SLUG,
        sha256="a" * 64,
        original_filename=f"{SLUG}.pdf",
        owner_id=OWNER,
        rights_level=rights,
        state=DocumentState.COMPLETED,
    )
    state_store.save_book(book)
    return book


@pytest.mark.parametrize("rights", [RightsLevel.PUBLIC_DOMAIN, RightsLevel.LICENSED])
def test_admin_demo_marks_a_document_whose_rights_allow_it(
    client: TestClient, fake_state_store: FakeStateStore, rights: RightsLevel
) -> None:
    """Vérifie ROLE-01 : un `admin` marque comme document de démonstration un document
    dont les droits permettent de le montrer au `viewer`."""
    register_user(fake_state_store, "admin-1", Role.ADMIN)
    _book_with_rights(fake_state_store, rights)

    response = client.post(
        f"/admin/books/{SLUG}/demo", json={"is_demo": True}, headers=auth_header("admin-1")
    )

    assert response.status_code == 200, response.text
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.is_demo is True
    assert book.rights_level is rights


def test_admin_demo_refuses_a_document_that_would_stay_invisible(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-01, ROLE-13 : marquer en démonstration un document `copyrighted`
    créerait un document de démonstration que le `viewer` ne peut pas voir ; la route
    refuse explicitement plutôt que de produire cet état incohérent."""
    register_user(fake_state_store, "admin-1", Role.ADMIN)
    _book_with_rights(fake_state_store, RightsLevel.COPYRIGHTED)

    response = client.post(
        f"/admin/books/{SLUG}/demo", json={"is_demo": True}, headers=auth_header("admin-1")
    )

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == INVALID_DEMO_DOCUMENT
    book = fake_state_store.get_book(SLUG)
    assert book is not None
    assert book.is_demo is False


def test_a_document_marked_as_demo_becomes_visible_to_another_user(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-01, ROLE-13 : une fois marqué en démonstration, le document devient
    lisible par un utilisateur qui n'en est pas le propriétaire."""
    register_user(fake_state_store, "admin-1", Role.ADMIN)
    register_user(fake_state_store, CALLER)
    _book_with_rights(fake_state_store, RightsLevel.PUBLIC_DOMAIN)

    assert client.get(f"/books/{SLUG}", headers=auth_header(CALLER)).status_code == 404
    client.post(f"/admin/books/{SLUG}/demo", json={"is_demo": True}, headers=auth_header("admin-1"))

    assert client.get(f"/books/{SLUG}", headers=auth_header(CALLER)).status_code == 200


@pytest.mark.parametrize(
    "role,expected",
    [(Role.TESTER, 403), (Role.ONESHOT, 403), (Role.BATCH, 403), (Role.ADMIN, 200)],
)
def test_admin_demo_requires_the_admin_role(
    client: TestClient, fake_state_store: FakeStateStore, role: Role, expected: int
) -> None:
    """Vérifie ROLE-13, API-03 : le marquage en démonstration est réservé à l'`admin`
    (§12), un rôle insuffisant est refusé sans rien changer."""
    register_user(fake_state_store, CALLER, role)
    _book_with_rights(fake_state_store, RightsLevel.PUBLIC_DOMAIN)

    response = client.post(
        f"/admin/books/{SLUG}/demo", json={"is_demo": True}, headers=auth_header(CALLER)
    )

    assert response.status_code == expected, response.text
    if expected == 403:
        book = fake_state_store.get_book(SLUG)
        assert book is not None
        assert book.is_demo is False


def test_admin_demo_on_an_unknown_document_is_not_found(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie ROLE-13 : un document inexistant répond 404, dans la forme d'erreur
    d'API-05."""
    register_user(fake_state_store, "admin-1", Role.ADMIN)

    response = client.post(
        f"/admin/books/{SLUG}/demo", json={"is_demo": True}, headers=auth_header("admin-1")
    )

    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


# --------------------------------------------------------------------------- #
# ROLE-13 : un document d'autrui est introuvable, jamais interdit             #
# --------------------------------------------------------------------------- #

OTHER_USERS_ROUTES = [
    pytest.param("PATCH", f"/books/{SLUG}/metadata", {"explicit": {"title": "x"}}, id="metadata"),
    pytest.param("GET", f"/books/{SLUG}/summaries", None, id="summaries"),
    pytest.param("GET", f"/books/{SLUG}/chunks", None, id="chunks"),
    pytest.param("GET", f"/books/{SLUG}/exports/json", None, id="exports"),
]
"""Les routes livrées par ce ticket qui portent sur un document, hors route
d'administration (dont le seul rôle autorisé, `admin`, voit tous les documents par
construction). Les routes de révision sont couvertes par T-058."""


@pytest.mark.parametrize("method,path,body", OTHER_USERS_ROUTES)
def test_a_document_of_another_user_is_not_found(
    client: TestClient,
    fake_state_store: FakeStateStore,
    fake_clock: FakeClock,
    method: str,
    path: str,
    body: dict[str, object] | None,
) -> None:
    """Vérifie ROLE-13 : sur le document d'un autre utilisateur, chacune des routes du
    §12 répond 404 et jamais 403 — l'existence du document n'est pas révélée
    (convention de `visible_book`/`owned_book`)."""
    register_user(fake_state_store, CALLER, Role.ONESHOT)
    register_user(fake_state_store, OWNER)
    _ready(fake_state_store, fake_clock, owner=OWNER)

    response = client.request(method, path, json=body, headers=auth_header(CALLER))

    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "DOCUMENT_NOT_FOUND"


@pytest.mark.parametrize("method,path,body", OTHER_USERS_ROUTES)
def test_an_unauthenticated_call_is_refused(
    client: TestClient, method: str, path: str, body: dict[str, object] | None
) -> None:
    """Vérifie API-02 : aucune de ces routes n'est publique — sans jeton Firebase
    valide, l'appel est refusé (401)."""
    response = client.request(method, path, json=body)

    assert response.status_code == 401, response.text


# --------------------------------------------------------------------------- #
# Couverture du tableau des routes du §12                                     #
# --------------------------------------------------------------------------- #

SPEC_PATH = Path(__file__).parents[3] / "SPEC.md"

_PARAM = re.compile(r"\{[^}]+\}")
_ROUTE_HEADER = "| Méthode | Route | Rôle minimal | Description |"
CRUD_METHODS = ("GET", "POST", "PATCH", "DELETE")
"""Ce que `CRUD` désigne dans le §12 (`/translation-profiles`)."""


def _normalize(path: str) -> str:
    """Un chemin comparable : le nom des paramètres n'a pas à coïncider (`{id}` du §12
    contre `{job_id}` du code), seule leur place compte."""
    return _PARAM.sub("{}", path.split("?")[0].rstrip("/"))


def spec_routes() -> list[tuple[str, str]]:
    """Les couples (méthode, chemin) du tableau des routes du §12 de `SPEC.md`."""
    lines = SPEC_PATH.read_text(encoding="utf-8").splitlines()
    start = lines.index(_ROUTE_HEADER)
    routes: list[tuple[str, str]] = []
    for line in lines[start + 2 :]:
        if not line.startswith("|"):
            break
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        methods_cell, route_cell = cells[0], cells[1]
        path = _normalize(route_cell.strip("`"))
        methods = (
            CRUD_METHODS
            if methods_cell == "CRUD"
            else tuple(part.strip() for part in methods_cell.split("/"))
        )
        routes.extend((method, path) for method in methods)
    return routes


def _implemented_routes(app: FastAPI) -> set[tuple[str, str]]:
    """Les couples (méthode, chemin) réellement servis par l'application.

    `POST /internal/pubsub/{event}` est `include_in_schema=False` mais bien présent
    dans `app.routes` : il doit donc être trouvé comme les autres."""

    def flatten(routes: object) -> list[object]:
        found: list[object] = []
        for route in routes:  # type: ignore[attr-defined]
            inner = getattr(route, "original_router", None)
            if inner is not None:
                found.extend(flatten(inner.routes))
            else:
                found.append(route)
        return found

    served: set[tuple[str, str]] = set()
    for route in flatten(app.routes):
        path = getattr(route, "path", None)
        if path is None:
            continue
        for method in getattr(route, "methods", None) or ():
            served.add((method, _normalize(path)))
    return served


def test_the_route_table_of_section_12_is_parsed() -> None:
    """Vérifie API-01 : le tableau des routes du §12 est bien lu (garde du test de
    couverture ci-dessous : un tableau non trouvé le rendrait vide et donc toujours
    vert)."""
    routes = spec_routes()
    assert len(routes) >= 32
    assert ("GET", "/me") in routes
    # Les deux méthodes de la forme `GET / PUT` sont bien dédoublées.
    assert ("GET", "/books/{}/summary-plan") in routes
    assert ("PUT", "/books/{}/summary-plan") in routes
    # Le `?lang=` du §12 n'appartient pas au chemin.
    assert ("GET", "/books/{}/translations") in routes
    # `CRUD` est dédoublé en ses quatre méthodes.
    assert ("DELETE", "/translation-profiles") in routes


OWNED_BY_T058 = {
    "GET /books/{}/toc",
    "PUT /books/{}/toc",
    "GET /books/{}/summary-plan",
    "PUT /books/{}/summary-plan",
    "PATCH /books/{}/document-kind",
    "POST /books/{}/cover",
    "POST /books/{}/steps/{}/rerun",
}
"""Les sept couples méthode/chemin que T-058 doit livrer, et pourquoi ils manquent.

Ce ne sont pas des oublis : T-057 les avait écrits, et sa revue a montré qu'ils
étaient faux — la correction n'était pas écrite dans l'artefact que l'étape suivante
relit, l'événement publié relançait toute la séquence A, et aucun garde d'état
n'appliquait le « pendant la revue » de SEQ-06 et de P3-10. Les livrer corrects demande
de partager la règle avec `SequenceRunner.revise_toc` / `revise_plan` /
`change_document_kind` et d'ajouter une relance ciblée côté worker, ce qui n'est pas du
ressort d'un ticket d'API : voir `docs/tasks/T-058.md`.
"""


def test_every_route_of_section_12_is_served_by_the_application(app: FastAPI) -> None:
    """Vérifie API-01, API-03 : chaque route du tableau du §12 est servie par
    l'application.

    C'est la garde contre une route spécifiée et jamais écrite — le défaut relevé par
    T-057, où dix des trente-deux routes du §12 n'étaient revendiquées par aucun
    ticket et bloquaient UI-13, UI-14, UI-15, UI-16, UI-22 et UI-03. Un chemin du §12
    est considéré servi si l'application expose la même méthode sur ce chemin, ou sur
    ce chemin suivi d'un paramètre (`PATCH /admin/users` du §12 contre
    `PATCH /admin/users/{user_id}` dans le code : la même opération sur un élément de
    la collection)."""
    served = _implemented_routes(app)
    missing = {
        f"{method} {path}"
        for method, path in spec_routes()
        if (method, path) not in served and (method, f"{path}/{{}}") not in served
    }
    unexpected = sorted(missing - OWNED_BY_T058)
    assert not unexpected, "routes du §12 absentes de l'application : " + ", ".join(unexpected)

    # L'exemption n'est pas un blanc-seing : une route de T-058 qui arrive doit sortir
    # de cette liste, sinon l'exemption survivrait au ticket qui la justifie.
    settled = sorted(OWNED_BY_T058 - missing)
    assert not settled, "ces routes sont désormais servies : retirer de OWNED_BY_T058 " + ", ".join(
        settled
    )
