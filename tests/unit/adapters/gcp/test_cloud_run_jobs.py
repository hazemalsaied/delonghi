"""Vérifie API-06, ARCH-03, ARCH-41 : `CloudRunJobLauncher` démarre un Cloud Run Job
par `POST .../jobs/{job}:run` avec des `overrides.containerOverrides` (ADR-031).

Aucun appel réseau (QA-06) : la session autorisée est injectée, donc ni
`google.auth.default()` ni `run.googleapis.com` ne sont sollicités. La forme du corps
est celle que la tâche Cloud Scheduler envoie déjà (`infra/modules/scheduler/main.tf`),
l'ADR-031 exigeant un seul motif de déclenchement dans tout le système.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import pytest

from delonghi.adapters.gcp.jobs import CloudRunJobLauncher, JobLaunchError


@dataclass
class FakeResponse:
    status_code: int = 200
    payload: dict[str, Any] = field(default_factory=dict)
    text: str = ""

    def json(self) -> dict[str, Any]:
        return self.payload


@dataclass
class FakeSession:
    """Double d'`AuthorizedSession` : note la requête, ne sort jamais du processus."""

    response: FakeResponse = field(default_factory=FakeResponse)
    posts: list[tuple[str, dict[str, Any]]] = field(default_factory=list)

    def post(self, url: str, *, json: dict[str, Any], timeout: int = 0) -> FakeResponse:
        self.posts.append((url, json))
        return self.response


def _launcher(session: FakeSession) -> CloudRunJobLauncher:
    return CloudRunJobLauncher(project_id="delonghi-prod", region="europe-west1", session=session)


def test_the_launch_targets_the_run_jobs_run_endpoint_of_the_right_project() -> None:
    """Vérifie ARCH-03, API-06 : l'appel visé est `jobs:run` de l'API Cloud Run Admin v2,
    pour le projet et la région du déploiement."""
    session = FakeSession(FakeResponse(payload={"name": "exec-1"}))

    _launcher(session).launch("delonghi-worker-analysis")

    url, _ = session.posts[0]
    assert url == (
        "https://run.googleapis.com/v2/projects/delonghi-prod/locations/europe-west1/"
        "jobs/delonghi-worker-analysis:run"
    )


def test_the_job_ids_travel_as_container_environment_overrides() -> None:
    """Vérifie API-06, ARCH-07 : `DELONGHI_JOB_IDS` et le point d'entrée partent en
    `overrides.containerOverrides[]`, seul canal vers un Cloud Run Job."""
    session = FakeSession(FakeResponse(payload={"name": "exec-1"}))

    _launcher(session).launch(
        "delonghi-worker-generation",
        args=["delonghi.worker.generation"],
        env={"DELONGHI_JOB_IDS": "job-1", "DELONGHI_TRANSLATE_LANG": "eng"},
    )

    _, body = session.posts[0]
    overrides = body["overrides"]["containerOverrides"]
    assert len(overrides) == 1
    assert overrides[0]["args"] == ["delonghi.worker.generation"]
    assert overrides[0]["env"] == [
        {"name": "DELONGHI_JOB_IDS", "value": "job-1"},
        {"name": "DELONGHI_TRANSLATE_LANG", "value": "eng"},
    ]


def test_the_body_has_the_same_shape_as_the_scheduler_task() -> None:
    """Vérifie API-06, ARCH-44 : un seul motif de déclenchement dans le système (ADR-031) —
    le corps envoyé ici a la forme de celui que `infra/modules/scheduler` encode déjà."""
    session = FakeSession(FakeResponse(payload={"name": "exec-1"}))

    _launcher(session).launch("delonghi-worker-generation", args=["delonghi.worker.resume"])

    _, body = session.posts[0]
    expected = {"overrides": {"containerOverrides": [{"args": ["delonghi.worker.resume"]}]}}
    assert json.loads(json.dumps(body)) == expected


def test_a_launch_without_any_override_keeps_the_jobs_own_entry_point() -> None:
    """Vérifie ARCH-41 : sans surcharge, le corps est vide et le Job garde ses propres
    `args` — surcharger avec une liste vide écraserait son point d'entrée."""
    session = FakeSession(FakeResponse(payload={"name": "exec-1"}))

    _launcher(session).launch("delonghi-worker-analysis")

    _, body = session.posts[0]
    assert body == {}


def test_a_refused_launch_raises_a_typed_error() -> None:
    """Vérifie API-06 : un refus de Cloud Run lève une erreur métier typée, pour que la
    route réponde en échec et que Pub/Sub redélivre, au lieu d'acquitter un faux succès."""
    session = FakeSession(FakeResponse(status_code=403, text="forbidden"))

    with pytest.raises(JobLaunchError) as excinfo:
        _launcher(session).launch("delonghi-worker-analysis")

    assert excinfo.value.code == "JOB_LAUNCH_FAILED"


def test_the_execution_name_is_read_from_the_operation_metadata() -> None:
    """Vérifie ARCH-03 : `jobs:run` renvoie une opération de longue durée ; le nom de
    l'exécution créée est celui de ses métadonnées."""
    session = FakeSession(
        FakeResponse(payload={"metadata": {"name": "projects/p/executions/analysis-abcde"}})
    )

    execution = _launcher(session).launch("delonghi-worker-analysis")

    # Le lanceur renvoie le nom directement : un type de retour partagé obligerait
    # l'adaptateur à importer la couche API (`.claude/rules/adapters.md`).
    assert execution == "projects/p/executions/analysis-abcde"
