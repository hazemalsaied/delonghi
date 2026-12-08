"""ARCH-03 : les adaptateurs GCP ne parlent au noyau qu'à travers les ports, les
erreurs typées et les modèles — jamais la logique métier (`delonghi.core.steps`,
`delonghi.core.container`, orchestrateur, etc.).
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

import pytest

GCP_ADAPTER_MODULES = [
    "delonghi.adapters.gcp.storage",
    "delonghi.adapters.gcp.firestore_state",
    "delonghi.adapters.gcp.firestore_ledger",
    "delonghi.adapters.gcp.pubsub",
    "delonghi.adapters.gcp.jobs",
]

# Only these `delonghi.core` sub-packages may be imported from a GCP adapter (ARCH-03).
ALLOWED_CORE_PREFIXES = ("delonghi.core.ports", "delonghi.core.errors", "delonghi.core.models")


def _module_path(dotted: str) -> Path:
    package_root = Path(__file__).parents[4] / "src"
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


@pytest.mark.parametrize("module", GCP_ADAPTER_MODULES)
def test_gcp_adapter_only_imports_ports_errors_and_models(module: str) -> None:
    """Vérifie ARCH-03 : un adaptateur GCP n'importe du noyau que les ports, erreurs et modèles."""
    path = _module_path(module)
    if not path.is_file():
        pytest.fail(f"expected adapter module not found yet: {module} ({path})")

    imported = _imported_core_modules(module)
    offending = {name for name in imported if not name.startswith(ALLOWED_CORE_PREFIXES)}
    assert not offending, f"{module} imports core modules outside ports/errors/models: {offending}"


@pytest.mark.parametrize("module", GCP_ADAPTER_MODULES)
def test_gcp_adapter_module_is_importable(module: str) -> None:
    """Vérifie ARCH-03 : le module d'adaptateur GCP s'importe sans dépendance manquante du noyau."""
    importlib.import_module(module)
