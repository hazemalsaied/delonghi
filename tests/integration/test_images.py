"""Contenu réel des images Docker construites (INF-04, NFR-ML-01, P5-12, ARCH-41).

Ces tests inspectent et exécutent les images `api` et `worker`. Ils ne font aucun appel
réseau (QA-06) : tout se passe sur le démon Docker local. Ils sont ignorés proprement,
comme les tests d'émulateur de `tests/integration/test_gcp_emulators.py`, quand Docker
est absent ou quand l'image n'est pas construite :

    docker build -f Dockerfile.api -t delonghi-api:t044 .
    docker build -f Dockerfile.worker -t delonghi-worker:t044 .
    uv run pytest tests/integration/test_images.py

Les noms d'images sont surchargeables par `DELONGHI_API_IMAGE` / `DELONGHI_WORKER_IMAGE`.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from functools import lru_cache
from typing import Any

import pytest

pytestmark = pytest.mark.docker

API_IMAGE = os.environ.get("DELONGHI_API_IMAGE", "delonghi-api:t044")
WORKER_IMAGE = os.environ.get("DELONGHI_WORKER_IMAGE", "delonghi-worker:t044")
TIMEOUT = 120


@lru_cache(maxsize=1)
def _docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=30).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


@lru_cache(maxsize=4)
def _image_exists(image: str) -> bool:
    if not _docker_available():
        return False
    try:
        completed = subprocess.run(
            ["docker", "image", "inspect", image], capture_output=True, timeout=30
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return completed.returncode == 0


def _inspect(image: str) -> dict[str, Any]:
    completed = subprocess.run(
        ["docker", "image", "inspect", image],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    payload: list[dict[str, Any]] = json.loads(completed.stdout)
    return payload[0]


def _shell(image: str, script: str) -> subprocess.CompletedProcess[str]:
    """Exécute `script` dans l'image, en court-circuitant son `ENTRYPOINT`."""
    return subprocess.run(
        ["docker", "run", "--rm", "--entrypoint", "sh", image, "-c", script],
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
    )


requires_api_image = pytest.mark.skipif(
    not _image_exists(API_IMAGE), reason=f"image {API_IMAGE} not built (or Docker unavailable)"
)
requires_worker_image = pytest.mark.skipif(
    not _image_exists(WORKER_IMAGE),
    reason=f"image {WORKER_IMAGE} not built (or Docker unavailable)",
)


# --- image api (INF-04) -------------------------------------------------------------------------


@requires_api_image
def test_api_image_has_no_docling_module() -> None:
    """Vérifie INF-04 : l'image `api` construite n'embarque pas Docling — `import docling`
    y échoue."""
    completed = _shell(API_IMAGE, 'python -c "import docling"')
    assert completed.returncode != 0
    assert "ModuleNotFoundError" in completed.stderr


@requires_api_image
def test_api_image_has_no_tesseract_binary() -> None:
    """Vérifie INF-04 : l'image `api` construite n'embarque pas Tesseract — le binaire
    est introuvable."""
    assert _shell(API_IMAGE, "command -v tesseract").returncode != 0


@requires_api_image
def test_api_image_runs_the_pipeline_core_as_a_non_root_user() -> None:
    """Vérifie INF-04, ARCH-07 : l'image `api` exécute bien le noyau Delonghi (le paquet
    est importable) sous un utilisateur non root."""
    completed = _shell(API_IMAGE, 'id -un && python -c "import delonghi.api.main"')
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip().splitlines()[0] != "root"
    assert _inspect(API_IMAGE)["Config"]["User"] not in ("", "root", "0")


# --- image worker (INF-04, NFR-ML-01, P5-12) ----------------------------------------------------


@requires_worker_image
def test_worker_image_has_the_docling_module() -> None:
    """Vérifie INF-04 : l'image `worker`, elle, embarque Docling (extra `worker`)."""
    completed = _shell(WORKER_IMAGE, 'python -c "import docling"')
    assert completed.returncode == 0, completed.stderr


@requires_worker_image
def test_worker_image_has_the_tesseract_binary() -> None:
    """Vérifie INF-04 : l'image `worker` embarque le binaire Tesseract, que Docling
    pilote en ligne de commande (ADR-005)."""
    assert _shell(WORKER_IMAGE, "command -v tesseract").returncode == 0


@requires_worker_image
def test_worker_image_lists_the_three_supported_languages() -> None:
    """Vérifie NFR-ML-01 : `tesseract --list-langs` de l'image `worker` annonce `fra`,
    `eng` et `ara`."""
    completed = _shell(WORKER_IMAGE, "tesseract --list-langs")
    assert completed.returncode == 0, completed.stderr
    langs = {line.strip() for line in (completed.stdout + completed.stderr).splitlines()}
    assert {"fra", "eng", "ara"} <= langs


@requires_worker_image
def test_worker_image_carries_the_docling_models() -> None:
    """Vérifie P5-12 : les modèles Docling sont déjà dans l'image, à l'emplacement que
    le runtime lit (`DOCLING_ARTIFACTS_PATH`), donc aucun téléchargement à l'exécution."""
    completed = _shell(
        WORKER_IMAGE,
        'test -d "$DOCLING_ARTIFACTS_PATH" && find "$DOCLING_ARTIFACTS_PATH" -type f | head -5',
    )
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip(), "DOCLING_ARTIFACTS_PATH is empty in the worker image"


@requires_worker_image
def test_worker_image_entry_point_defaults_to_the_analysis_job() -> None:
    """Vérifie ARCH-41, ARCH-44 : l'image `worker` est partagée par les trois points
    d'entrée (`python -m <module>`), l'analyse étant l'argument par défaut, et chacun des
    trois modules est importable dans l'image."""
    config = _inspect(WORKER_IMAGE)["Config"]
    assert config["Entrypoint"] == ["python", "-m"]
    assert config["Cmd"] == ["delonghi.worker.analysis"]
    assert config["User"] not in ("", "root", "0")
    completed = _shell(
        WORKER_IMAGE,
        'python -c "import delonghi.worker.analysis, delonghi.worker.generation,'
        ' delonghi.worker.resume"',
    )
    assert completed.returncode == 0, completed.stderr


@requires_worker_image
def test_worker_image_finds_the_pricing_grid_so_off_peak_scheduling_works() -> None:
    """Vérifie SCH-03, USE-02 : la grille tarifaire est trouvable dans l'image.

    Le paquet est installé dans `site-packages`, donc aucune heuristique de chemin
    relative au module n'atteint `config/` : sans les variables posées par le
    Dockerfile, `gcp_runtime` repartait sur `pricing_grid = None` et **aucun job
    `off_peak` n'était jamais reporté** — chaque job tournait au tarif plein, sans
    aucun signal. C'est le défaut que ce test empêche de revenir.
    """
    completed = _shell(
        WORKER_IMAGE,
        'python -c "'
        "import os; from pathlib import Path;"
        "from delonghi.core.pricing import load_pricing;"
        "p = Path(os.environ['DELONGHI_PRICING']);"
        "assert p.is_file(), p;"
        "assert Path(os.environ['DELONGHI_CONFIG']).is_file();"
        "load_pricing(p);"
        "print('pricing grid loaded')"
        '"',
    )
    assert completed.returncode == 0, completed.stderr
    assert "pricing grid loaded" in completed.stdout


@requires_api_image
def test_api_image_finds_its_configuration_and_its_presets() -> None:
    """Vérifie CFG-01, CFG-05 : l'image `api` trouve sa configuration et ses presets.

    Sans cela `GET /admin/config` annoncerait zéro preset (CFG-05 exige `fast`,
    `quality` et `arabic_scanned`) tout en répondant 200.
    """
    completed = _shell(
        API_IMAGE,
        'python -c "'
        "import os; from pathlib import Path;"
        "assert Path(os.environ['DELONGHI_CONFIG']).is_file();"
        "names = sorted(p.stem for p in Path(os.environ['DELONGHI_PRESETS_DIR']).glob('*.yaml'));"
        "assert names == ['arabic_scanned', 'fast', 'quality'], names;"
        "print('presets:', names)"
        '"',
    )
    assert completed.returncode == 0, completed.stderr
    assert "arabic_scanned" in completed.stdout
