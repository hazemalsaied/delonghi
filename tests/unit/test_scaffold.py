"""Tests de l'échafaudage du dépôt (T-001)."""

from __future__ import annotations

import ast
import importlib
import tomllib
from pathlib import Path
from typing import Any

import pytest
import yaml
from typer.testing import CliRunner

REPO_ROOT = Path(__file__).resolve().parents[2]
CORE_DIR = REPO_ROOT / "src" / "delonghi" / "core"

FORBIDDEN_CORE_IMPORTS = (
    "google",
    "firebase_admin",
    "langfuse",
    "openai",
    "docling",
    "tesserocr",
    "pypdfium2",
)


def _pyproject() -> dict[str, Any]:
    with (REPO_ROOT / "pyproject.toml").open("rb") as f:
        return tomllib.load(f)


def _imported_top_level_modules(source: str) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            modules.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            modules.add(node.module.split(".")[0])
    return modules


# --- CLI ---------------------------------------------------------------------


def test_cli_help_exits_zero_and_names_the_application() -> None:
    """Vérifie ARCH-05 : `delonghi --help` retourne 0 et présente l'application Typer."""
    from delonghi.cli.main import app

    result = CliRunner().invoke(app, ["--help"])

    assert result.exit_code == 0, result.output
    assert "delonghi" in result.output.lower()
    assert "Usage" in result.output


def test_cli_entry_point_is_declared() -> None:
    """Vérifie ARCH-05, GEN-06 : la commande `delonghi` est exposée par le dépôt exécutable."""
    scripts = _pyproject()["project"]["scripts"]

    assert scripts["delonghi"] == "delonghi.cli.main:app"


# --- Architecture ------------------------------------------------------------


@pytest.mark.parametrize(
    "module",
    [
        "delonghi.core",
        "delonghi.adapters.local",
        "delonghi.adapters.gcp",
        "delonghi.adapters.providers",
        "delonghi.cli",
        "delonghi.api",
        "delonghi.worker",
    ],
)
def test_package_layout_exists(module: str) -> None:
    """Vérifie ARCH-01, ARCH-02, ARCH-03, ARCH-04, ARCH-05, ARCH-06, ARCH-07 : chaque paquet est importable."""
    importlib.import_module(module)


@pytest.mark.parametrize("directory", ["web", "infra"])
def test_web_and_infra_directories_exist(directory: str) -> None:
    """Vérifie ARCH-08, ARCH-09 : les dossiers `web/` et `infra/` existent à la racine."""
    assert (REPO_ROOT / directory).is_dir()


def test_core_does_not_import_forbidden_libraries() -> None:
    """Vérifie ARCH-01, OBS-01 : aucun module de `delonghi.core` n'importe GCP, Langfuse, OpenAI, Docling, Tesseract ou pdfium (`rapidfuzz` est autorisé, ADR-028)."""
    core_files = sorted(CORE_DIR.rglob("*.py"))
    assert core_files, "delonghi.core must contain at least one module"

    offenders = {
        str(path.relative_to(REPO_ROOT)): sorted(
            _imported_top_level_modules(path.read_text(encoding="utf-8")).intersection(
                FORBIDDEN_CORE_IMPORTS
            )
        )
        for path in core_files
    }
    offenders = {path: mods for path, mods in offenders.items() if mods}

    assert offenders == {}


@pytest.mark.parametrize(
    "source",
    [
        "import google.cloud.storage",
        "from google.cloud import firestore",
        "import firebase_admin",
        "from langfuse import Langfuse",
        "import openai as oa",
        "from docling.document_converter import DocumentConverter",
    ],
)
def test_forbidden_import_detector_catches_violations(source: str) -> None:
    """Vérifie ARCH-01 : l'analyse statique détecte chaque forme d'import interdit."""
    assert _imported_top_level_modules(source) & set(FORBIDDEN_CORE_IMPORTS)


def test_forbidden_import_detector_ignores_relative_imports() -> None:
    """Vérifie ARCH-01 : un import relatif homonyme (`from .openai import x`) n'est pas signalé."""
    assert not _imported_top_level_modules("from .openai import x")


# --- Distribution ------------------------------------------------------------


def test_project_cannot_be_uploaded_to_pypi() -> None:
    """Vérifie GEN-06 : le projet est marqué comme non publiable sur PyPI."""
    classifiers = _pyproject()["project"].get("classifiers", [])

    assert "Private :: Do Not Upload" in classifiers


# --- Qualité -----------------------------------------------------------------


def test_live_marker_is_declared_and_excluded_by_default() -> None:
    """Vérifie QA-06 : le marqueur `live` est déclaré et exclu par défaut."""
    pytest_cfg = _pyproject()["tool"]["pytest"]["ini_options"]

    assert any(marker.startswith("live") for marker in pytest_cfg["markers"])
    assert "--strict-markers" in pytest_cfg["addopts"]
    addopts = " ".join(pytest_cfg["addopts"])
    assert "-m 'not live'" in addopts or '-m "not live"' in addopts or "-m not live" in addopts


def test_live_marked_test_is_deselected_by_default(pytester: pytest.Pytester) -> None:
    """Vérifie QA-06 : un test `@pytest.mark.live` n'est pas exécuté sans `-m live`."""
    pytester.makeini(
        "[pytest]\nmarkers =\n    live: real network calls\naddopts = -m 'not live' --strict-markers\n"
    )
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.live
        def test_calls_network():
            raise AssertionError("must not run")

        def test_offline():
            pass
        """
    )

    result = pytester.runpytest()

    result.assert_outcomes(passed=1, deselected=1)


def test_mypy_is_strict_on_core() -> None:
    """Vérifie QA-07 : mypy est configuré en mode strict, au moins sur `delonghi.core`."""
    mypy_cfg = _pyproject()["tool"]["mypy"]

    assert mypy_cfg.get("strict") is True
    relaxed = [
        module
        for override in mypy_cfg.get("overrides", [])
        for module in (
            override["module"] if isinstance(override["module"], list) else [override["module"]]
        )
    ]
    assert not any(m == "delonghi.core" or m.startswith("delonghi.core.") for m in relaxed)


def test_ruff_lint_and_format_are_configured() -> None:
    """Vérifie QA-07 : ruff est configuré pour Python 3.12 (lint et format)."""
    ruff_cfg = _pyproject()["tool"]["ruff"]

    assert ruff_cfg["target-version"] == "py312"
    assert ruff_cfg["lint"]["select"]
    assert "format" in ruff_cfg


def test_core_coverage_threshold_is_85_percent() -> None:
    """Vérifie QA-03 : la couverture mesurée porte sur `delonghi.core` avec un seuil de 85 %."""
    coverage_cfg = _pyproject()["tool"]["coverage"]

    assert coverage_cfg["run"]["source_pkgs"] == ["delonghi.core"]
    assert coverage_cfg["report"]["fail_under"] >= 85


# --- CI ----------------------------------------------------------------------


def _ci_workflow() -> dict[Any, Any]:
    with (REPO_ROOT / ".github" / "workflows" / "ci.yml").open(encoding="utf-8") as f:
        workflow: dict[Any, Any] = yaml.safe_load(f)
    return workflow


def test_ci_runs_on_every_push() -> None:
    """Vérifie INF-08 : la CI GitHub Actions se déclenche à chaque push."""
    # PyYAML lit la clé `on` comme le booléen True.
    triggers = _ci_workflow().get(True) or _ci_workflow().get("on")

    assert "push" in triggers


@pytest.mark.parametrize(
    ("job", "expected_commands"),
    [
        ("lint", ["ruff format --check", "ruff check"]),
        ("type", ["mypy"]),
        ("test", ["pytest", "--cov"]),
    ],
)
def test_ci_has_lint_type_and_test_jobs(job: str, expected_commands: list[str]) -> None:
    """Vérifie INF-08, QA-03, QA-07 : la CI comporte les jobs lint, typage et tests avec couverture."""
    jobs = _ci_workflow()["jobs"]
    assert job in jobs

    commands = " ".join(step.get("run", "") for step in jobs[job]["steps"])
    for expected in expected_commands:
        assert expected in commands
