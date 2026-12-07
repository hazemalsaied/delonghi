"""Tests statiques des artefacts de déploiement : images Docker, `docker-compose.yml`
et workflow de livraison continue (INF-04, INF-07, INF-08, NFR-ML-01, P5-12, CFG-06,
ARCH-41, ARCH-44).

Comme `tests/unit/test_infra.py` pour Terraform, ces tests inspectent le contenu des
fichiers : ils ne construisent aucune image et ne lancent aucun conteneur. La
vérification du contenu réel des images construites est dans
`tests/integration/test_images.py`, protégée par `skipif` quand Docker ou l'image
manque.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[2]

API_DOCKERFILE = (ROOT / "Dockerfile.api").read_text(encoding="utf-8")
WORKER_DOCKERFILE = (ROOT / "Dockerfile.worker").read_text(encoding="utf-8")
COMPOSE_TEXT = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")
WORKFLOW_TEXT = (ROOT / ".github" / "workflows" / "deploy.yml").read_text(encoding="utf-8")

WORKER_ENTRY_POINTS = (
    "delonghi.worker.analysis",
    "delonghi.worker.generation",
    "delonghi.worker.resume",
)


def _instructions(dockerfile: str, keyword: str) -> list[str]:
    """Les lignes d'instruction `keyword` du Dockerfile, commentaires exclus."""
    lines = [line.strip() for line in dockerfile.splitlines() if not line.strip().startswith("#")]
    return [line for line in lines if line.upper().startswith(f"{keyword.upper()} ")]


def _without_comments(dockerfile: str) -> str:
    return "\n".join(
        line for line in dockerfile.splitlines() if not line.strip().startswith("#")
    ).lower()


# --- Dockerfile.api (INF-04) --------------------------------------------------------------------


def test_api_image_installs_the_project_without_the_worker_extra() -> None:
    """Vérifie INF-04 : l'image `api` installe le projet sans l'extra `worker`, donc
    sans Docling — c'est la seule façon d'empêcher Docling d'y entrer."""
    syncs = _instructions(API_DOCKERFILE, "RUN")
    uv_syncs = [line for line in syncs if "uv sync" in line]
    assert uv_syncs, "the api image must install the project with `uv sync`"
    assert all("--extra" not in line for line in uv_syncs)
    assert "docling" not in _without_comments(API_DOCKERFILE)


def test_api_image_installs_no_tesseract_package() -> None:
    """Vérifie INF-04 : aucune installation de Tesseract (ni binaire ni données de
    langue) dans l'image `api`."""
    assert "tesseract" not in _without_comments(API_DOCKERFILE)
    assert "apt-get install" not in _without_comments(API_DOCKERFILE)


def test_api_image_runs_as_a_dedicated_non_root_user() -> None:
    """Vérifie INF-04 : l'image `api` crée un utilisateur dédié et bascule dessus
    (`USER`), elle ne tourne pas en root. Remarque : le commentaire du Dockerfile cite
    « NFR-24 », identifiant qui n'existe pas dans `SPEC.md`."""
    assert any("useradd" in line for line in _instructions(API_DOCKERFILE, "RUN"))
    users = _instructions(API_DOCKERFILE, "USER")
    assert users, "the api image must declare a USER"
    assert users[-1].split()[1] != "root"


def test_api_image_serves_the_fastapi_application_factory() -> None:
    """Vérifie INF-04, ARCH-07 : l'image `api` sert bien l'API FastAPI du dépôt, par la
    fabrique `delonghi.api.main:create --factory`, sur le `$PORT` fourni par Cloud Run."""
    command = "\n".join(_instructions(API_DOCKERFILE, "CMD"))
    assert "delonghi.api.main:create" in command
    assert "--factory" in command
    assert "${PORT}" in command


# --- Dockerfile.worker (INF-04, NFR-ML-01, P5-12, ARCH-41) --------------------------------------


def test_worker_image_installs_the_worker_extra() -> None:
    """Vérifie INF-04 : l'image `worker` est la seule à installer l'extra `worker`
    (Docling), à l'étape de dépendances comme à l'installation du projet."""
    uv_syncs = [line for line in _instructions(WORKER_DOCKERFILE, "RUN") if "uv sync" in line]
    assert len(uv_syncs) >= 2
    assert all("--extra worker" in line for line in uv_syncs)


def test_worker_image_installs_tesseract_for_the_three_languages() -> None:
    """Vérifie NFR-ML-01 : l'image `worker` installe Tesseract et les données de langue
    des trois langues supportées, `fra`, `eng` et `ara`."""
    content = _without_comments(WORKER_DOCKERFILE)
    for package in ("tesseract-ocr-fra", "tesseract-ocr-eng", "tesseract-ocr-ara"):
        assert package in content
    # `apt-get install` est écrit sur plusieurs lignes (continuations `\`).
    joined = content.replace("\\\n", " ")
    assert re.search(r"apt-get install[^\n]*tesseract-ocr", joined)


def test_worker_image_preloads_the_docling_models_at_build_time() -> None:
    """Vérifie P5-12 : les modèles Docling sont téléchargés pendant le build, par
    `scripts/preload_docling_models.py`, dans le répertoire que le runtime relira
    (`DOCLING_ARTIFACTS_PATH`) — aucun téléchargement à l'exécution."""
    runs = _instructions(WORKER_DOCKERFILE, "RUN")
    assert any("scripts/preload_docling_models.py" in line for line in runs)
    content = _without_comments(WORKER_DOCKERFILE)
    assert "docling_artifacts_path=/opt/docling-models" in content.replace(" ", "")
    assert "copy --from=build" in content and "/opt/docling-models" in content


def test_worker_image_exposes_the_three_entry_points() -> None:
    """Vérifie ARCH-41, ARCH-44 : une seule image `worker` sert les trois points
    d'entrée (analyse, génération, reprise Scheduler) : `ENTRYPOINT python -m` plus un
    argument surchargeable, l'analyse par défaut."""
    assert _instructions(WORKER_DOCKERFILE, "ENTRYPOINT") == ['ENTRYPOINT ["python", "-m"]']
    assert _instructions(WORKER_DOCKERFILE, "CMD") == ['CMD ["delonghi.worker.analysis"]']
    for module in WORKER_ENTRY_POINTS:
        assert (ROOT / "src" / Path(*module.split("."))).with_suffix(".py").is_file()


def test_worker_image_runs_as_a_dedicated_non_root_user() -> None:
    """Vérifie INF-04 : comme l'image `api`, l'image `worker` bascule sur un utilisateur
    dédié avant d'exécuter le pipeline."""
    users = _instructions(WORKER_DOCKERFILE, "USER")
    assert users and users[-1].split()[1] != "root"


# --- pyproject : la garantie structurelle de INF-04 --------------------------------------------


def test_docling_is_only_an_optional_worker_dependency() -> None:
    """Vérifie INF-04 : `docling` n'est pas une dépendance de `[project]` mais de l'extra
    `worker`. C'est cette structure qui garantit l'absence de Docling dans l'image
    `api` ; la discipline du Dockerfile ne fait que l'exploiter."""
    data: dict[str, Any] = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    runtime_deps = data["project"]["dependencies"]
    assert not [dep for dep in runtime_deps if "docling" in dep]
    worker_extra = data["project"]["optional-dependencies"]["worker"]
    assert [dep for dep in worker_extra if dep.startswith("docling")]


# --- docker-compose.yml (INF-07) ----------------------------------------------------------------


def _compose() -> dict[str, Any]:
    return yaml.safe_load(COMPOSE_TEXT)


def test_compose_runs_the_api_the_three_workers_and_the_emulators() -> None:
    """Vérifie INF-07 : `docker-compose.yml` décrit l'API, les trois points d'entrée du
    worker et les émulateurs (Firestore, Pub/Sub, Cloud Storage) pour tout exécuter
    localement."""
    services = _compose()["services"]
    assert {
        "api",
        "worker-analysis",
        "worker-generation",
        "worker-resume",
        "firestore",
        "pubsub",
        "gcs",
    } <= set(services)


def test_compose_builds_the_api_and_the_workers_from_their_own_dockerfile() -> None:
    """Vérifie INF-07, INF-04 : le service `api` est construit depuis `Dockerfile.api`,
    les trois workers depuis `Dockerfile.worker` — les deux images restent distinctes
    en local comme dans le cloud."""
    services = _compose()["services"]
    assert services["api"]["build"]["dockerfile"] == "Dockerfile.api"
    for name in ("worker-analysis", "worker-generation", "worker-resume"):
        assert services[name]["build"]["dockerfile"] == "Dockerfile.worker"


def test_compose_gives_each_worker_its_own_entry_point() -> None:
    """Vérifie INF-07, ARCH-41, ARCH-44 : chaque service worker local lance le module
    correspondant (analyse, génération, reprise), via le `ENTRYPOINT` de l'image."""
    services = _compose()["services"]
    commands = {
        name: services[name]["command"]
        for name in ("worker-analysis", "worker-generation", "worker-resume")
    }
    assert commands == {
        "worker-analysis": ["delonghi.worker.analysis"],
        "worker-generation": ["delonghi.worker.generation"],
        "worker-resume": ["delonghi.worker.resume"],
    }


def test_compose_points_every_service_at_the_emulators() -> None:
    """Vérifie INF-07 : l'API et les workers lisent les émulateurs par les variables
    standard des SDK Google, donc sans adaptateur spécifique à l'environnement local."""
    services = _compose()["services"]
    for name in ("api", "worker-analysis", "worker-generation", "worker-resume"):
        env = services[name]["environment"]
        assert "firestore" in env["FIRESTORE_EMULATOR_HOST"]
        assert "pubsub" in env["PUBSUB_EMULATOR_HOST"]
        assert "gcs" in env["STORAGE_EMULATOR_HOST"]
        assert env["GOOGLE_CLOUD_PROJECT"]


def test_compose_carries_no_secret() -> None:
    """Vérifie CFG-06 : aucune clé d'API ni secret dans `docker-compose.yml` ; les
    variables de l'environnement local ne contiennent que des identifiants et des
    adresses d'émulateur."""
    suspicious = ("KEY", "SECRET", "TOKEN", "PASSWORD", "CREDENTIAL")
    for service in _compose()["services"].values():
        for name, value in (service.get("environment") or {}).items():
            assert not any(word in name.upper() for word in suspicious), name
            assert isinstance(value, str)


# --- .github/workflows/deploy.yml (INF-08) ------------------------------------------------------


def _workflow() -> dict[str, Any]:
    return yaml.safe_load(WORKFLOW_TEXT)


def _triggers(workflow: dict[str, Any]) -> dict[str, Any]:
    """La clé `on:` du workflow. En YAML 1.1, `on` est chargé comme le booléen `True`
    par `yaml.safe_load` : les deux formes sont acceptées ici."""
    return workflow.get("on", workflow.get(True))  # type: ignore[call-overload]


def test_deploy_workflow_runs_on_every_merge_to_main() -> None:
    """Vérifie INF-08 : le déploiement est déclenché à chaque fusion sur `main` (push
    sur cette branche)."""
    triggers = _triggers(_workflow())
    assert triggers is not None
    assert triggers["push"]["branches"] == ["main"]


def test_deploy_workflow_builds_then_deploys_staging_then_production() -> None:
    """Vérifie INF-08 : le workflow enchaîne build, déploiement en environnement de test
    puis en production, la production dépendant explicitement du staging (`needs`)."""
    jobs = _workflow()["jobs"]
    assert {"build", "staging", "production"} <= set(jobs)
    assert jobs["staging"]["needs"] == "build"
    production_needs = jobs["production"]["needs"]
    assert "staging" in production_needs
    assert "build" in production_needs


def test_deploy_workflow_builds_and_pushes_both_images() -> None:
    """Vérifie INF-08, INF-04 : le job `build` construit et pousse les deux images
    distinctes, chacune depuis son propre Dockerfile."""
    build = yaml.safe_dump(_workflow()["jobs"]["build"])
    assert "docker build -f Dockerfile.api" in build
    assert "docker build -f Dockerfile.worker" in build
    assert "docker push" in build


def test_deploy_workflow_deploys_both_worker_jobs_in_production() -> None:
    """Vérifie INF-08, ARCH-41 : le déploiement met à jour le service `api` et les deux
    Cloud Run Jobs du worker, en test comme en production."""
    jobs = _workflow()["jobs"]
    for name in ("staging", "production"):
        rendered = yaml.safe_dump(jobs[name])
        assert "gcloud run deploy" in rendered
        assert "gcloud run jobs update" in rendered
        assert "analysis generation" in rendered


def test_deploy_workflow_never_applies_terraform() -> None:
    """Vérifie INF-08 : le workflow ne lance jamais `terraform apply` — l'application du
    plan reste manuelle. Seuls les commentaires du fichier peuvent citer la commande,
    donc la recherche porte sur les étapes effectivement exécutées."""
    executed = yaml.safe_dump(_workflow()["jobs"])
    assert "terraform apply" not in executed
    assert "terraform validate" in executed or "terraform plan" in executed


def test_deploy_workflow_stores_no_service_account_key() -> None:
    """Vérifie CFG-06 : l'authentification passe par Workload Identity Federation et des
    variables de dépôt ; aucune clé de compte de service n'est écrite dans le workflow."""
    assert "workload_identity_provider" in WORKFLOW_TEXT
    assert "credentials_json" not in WORKFLOW_TEXT
    assert "PRIVATE KEY" not in WORKFLOW_TEXT
