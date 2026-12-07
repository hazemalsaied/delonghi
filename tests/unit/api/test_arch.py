"""ARCH-06 : `delonghi.api` ne doit pas exécuter d'étape du pipeline dans le
cycle d'une requête HTTP. Ses modules ne doivent importer de `delonghi.core`
que les ports, les erreurs et les modèles — jamais `delonghi.core.steps`,
`container`, `orchestrator`, `sequences` ou `state_machine` (même principe
qu'ARCH-03 pour les adaptateurs GCP, voir `tests/unit/adapters/gcp/test_arch.py`).
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

API_MODULES = [
    "delonghi.api.app",
    "delonghi.api.auth",
    "delonghi.api.permissions",
    "delonghi.api.errors",
    "delonghi.api.routes.public",
    "delonghi.api.routes.me",
    "delonghi.api.routes.books",
    "delonghi.api.routes.uploads",
    "delonghi.api.routes.admin_users",
]

# Only these `delonghi.core` sub-packages may be imported from the API (ARCH-06).
ALLOWED_CORE_PREFIXES = ("delonghi.core.ports", "delonghi.core.errors", "delonghi.core.models")


def _module_path(dotted: str) -> Path:
    package_root = Path(__file__).parents[3] / "src"
    return package_root.joinpath(*dotted.split(".")).with_suffix(".py")


def _imported_core_modules(dotted: str) -> set[str]:
    source = _module_path(dotted).read_text(encoding="utf-8")
    tree = ast.parse(source)
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.startswith("delonghi.core"):
                    found.add(alias.name)
        elif (
            isinstance(node, ast.ImportFrom)
            and node.module
            and node.module.startswith("delonghi.core")
        ):
            found.add(node.module)
    return found


@pytest.mark.parametrize("module", API_MODULES)
def test_api_module_only_imports_ports_errors_and_models(module: str) -> None:
    """Vérifie ARCH-06 : un module de `delonghi.api` n'importe du noyau que les ports, erreurs et modèles."""
    path = _module_path(module)
    if not path.is_file():
        pytest.fail(f"expected API module not found yet: {module} ({path})")

    imported = _imported_core_modules(module)
    offending = {name for name in imported if not name.startswith(ALLOWED_CORE_PREFIXES)}
    assert not offending, f"{module} imports core modules outside ports/errors/models: {offending}"


@pytest.mark.parametrize("module", API_MODULES)
def test_api_module_is_importable(module: str) -> None:
    """Vérifie ARCH-06 : le module de l'API s'importe sans dépendance manquante vers la logique métier du noyau."""
    importlib.import_module(module)
