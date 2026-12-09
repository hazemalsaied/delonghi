"""ARCH-06 : `delonghi.api` ne doit pas exécuter d'étape du pipeline dans le
cycle d'une requête HTTP. Ses modules ne doivent importer de `delonghi.core` que
les ports, les erreurs, les modèles et les modules utilitaires purs listés par
`ALLOWED_CORE_PREFIXES` — jamais `delonghi.core.orchestrator`, `sequences` ou
`container`, qui exécutent réellement les étapes (même principe qu'ARCH-03 pour
les adaptateurs GCP, voir `tests/unit/adapters/gcp/test_arch.py`).

Portée : contrôle statique des imports **directs** de chaque fichier. Il garantit
qu'aucune route ne tient de référence à un exécuteur d'étapes ; il ne prétend pas
qu'aucun n'est chargé en mémoire (voir
`test_api_module_never_imports_the_step_runners`).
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
    "delonghi.api.launcher",
    "delonghi.api.routes.internal",
    "delonghi.api.routes.public",
    "delonghi.api.routes.me",
    "delonghi.api.routes.books",
    "delonghi.api.routes.uploads",
    "delonghi.api.routes.admin_users",
    "delonghi.api.routes.jobs",
    "delonghi.api.routes.batches",
    "delonghi.api.routes.requests",
    "delonghi.api.routes.review",
    "delonghi.api.routes.metadata",
    "delonghi.api.routes.content",
    "delonghi.api.routes.admin_demo",
    "delonghi.api.routes.cover",
    "delonghi.api.routes.toc",
    "delonghi.api.routes.summary_plan",
    "delonghi.api.routes.document_kind",
    "delonghi.api.routes.steps",
    "delonghi.api.routes.translations",
    "delonghi.api.routes.artifacts",
    "delonghi.api.routes.usage",
    "delonghi.api.routes.translation_profiles",
    "delonghi.api.routes.admin_config",
    "delonghi.api.routes.admin_dashboard",
]

# Only these `delonghi.core` sub-packages may be imported from the API (ARCH-06).
# Beyond the ports, errors and models of T-042, T-043 allows the pure helper modules
# the routes need to prepare work for the worker: slug (NAM-01), scheduling of a
# `JobStep` (SCH-03/SCH-08), document state transitions (SEQ-12), event names (§15),
# usage aggregation (USE-05), configuration (CFG-01) and the step lists of the two
# sequences. None of them executes a step or calls a model.
ALLOWED_CORE_PREFIXES = (
    "delonghi.core.ports",
    "delonghi.core.errors",
    "delonghi.core.models",
    "delonghi.core.naming",
    "delonghi.core.paths",
    "delonghi.core.scheduling",
    "delonghi.core.state_machine",
    "delonghi.core.events",
    "delonghi.core.usage",
    "delonghi.core.config",
    # NAM-02: reading the XMP title to name the document, not diagnosing it.
    "delonghi.core.pdf_metadata",
    # T-048: the review digest (§12, UI-22). `review` reads P5's artifact through the
    # `Storage` port to list the low-confidence pages, and derives the quality alerts
    # from the `Book`. It runs no step and calls no provider; it is the same function
    # `delonghi review` uses, which is the point of sharing it.
    "delonghi.core.review",
    # T-047: recognising an ISBN typed by a person before refusing a cover
    # rectification (P2-04). Pure regular expressions, shared with `cover_ops` so that
    # the route cannot refuse what the worker would accept.
    "delonghi.core.isbn",
    # T-058: the review edits. `review_edits` records a correction — guards, the
    # artifact the next step reads, the document, and the steps to run again — without
    # running anything, so the API, the CLI and the worker share one rule. It pulls in
    # `artifacts` (JSON through the `Storage` port) and `plan.invariants` (arithmetic
    # over the structure, hence `tokens`/`tiktoken`). None of them runs a step or calls
    # a provider.
    "delonghi.core.review_edits",
    "delonghi.core.artifacts",
    "delonghi.core.plan",
    # T-051 : la règle de visibilité d'un document (NFR-30, NFR-31). Elle était écrite
    # deux fois dans l'API, et l'export statique de la démonstration en aurait fait une
    # troisième : trois copies d'une règle sur ce qu'un visiteur anonyme peut lire sont
    # trois occasions de divergence, et celle qui dérive est celle qui fuite. Un prédicat
    # pur sur un `Book`, sans port ni étape.
    "delonghi.core.visibility",
    # T-056 : le statut d'un job, dérivé de ses étapes (§12). `job_status` ne lit que les
    # `steps[]` du job et ne touche à aucun port : la route rend la synthèse plutôt qu'un
    # champ stocké qui annonçait `pending` à vie. Dupliquer la dérivation dans l'API
    # aurait recréé la divergence que ce ticket supprime.
    "delonghi.core.job_status",
    # T-050 : les journaux structurés (NFR-40). `log_context` lie le document et le job
    # sur les lignes qu'une route émet ; `configure_logging` installe le formateur au
    # point d'entrée. Du `logging` de la bibliothèque standard et un `ContextVar` :
    # aucune étape, aucun appel de modèle, aucun port.
    "delonghi.core.logging",
)

# `delonghi.core.steps` is allowed only as the package itself, never by prefix: its
# `__init__` holds just the sequence lists and an empty `REGISTRY`, while its
# sub-modules (`p0_ingest`, …, `registry`) ARE the steps. A prefix match here would
# let a route import `delonghi.core.steps.p0_ingest` and run P0 in the request cycle
# without this test noticing.
ALLOWED_CORE_EXACT = ("delonghi.core.steps",)

# What actually runs the steps: the API must never import these itself (ARCH-06).
FORBIDDEN_CORE_MODULES = (
    "delonghi.core.orchestrator",
    "delonghi.core.sequences",
    "delonghi.core.container",
    "delonghi.core.steps.registry",
)


WIRING_MODULES = ("delonghi.api.main",)
"""Le seul module de `delonghi.api` autorisé à importer des adaptateurs.

C'est le point d'entrée ASGI de l'image : il lit l'environnement, assemble les
adaptateurs GCP et les passe à `create_app`. Il n'est donc volontairement pas dans
`API_MODULES` — l'exception est nommée ici pour qu'elle soit visible et vérifiée
(`test_only_the_wiring_module_is_exempt`), et non obtenue par simple omission.
"""


def test_only_the_wiring_module_is_exempt() -> None:
    """Vérifie ARCH-06 : l'exemption ne couvre que le module de câblage, et celui-ci
    existe bien — pour qu'un module ajouté à `delonghi/api/` ne passe pas sous le
    radar par simple oubli dans `API_MODULES`."""
    package = Path(__file__).parents[3] / "src" / "delonghi" / "api"
    modules = {
        f"delonghi.api.{path.stem}" for path in package.glob("*.py") if path.stem != "__init__"
    } | {
        f"delonghi.api.routes.{path.stem}"
        for path in (package / "routes").glob("*.py")
        if path.stem != "__init__"
    }
    unchecked = modules - set(API_MODULES)
    assert unchecked == set(WIRING_MODULES), unchecked
    assert (package / "main.py").is_file()


def _is_allowed(name: str) -> bool:
    if name in ALLOWED_CORE_EXACT:
        return True
    return any(name == p or name.startswith(f"{p}.") for p in ALLOWED_CORE_PREFIXES)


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
    offending = {name for name in imported if not _is_allowed(name)}
    assert not offending, f"{module} imports core modules outside ports/errors/models: {offending}"


def test_a_step_submodule_import_would_be_rejected() -> None:
    """Vérifie ARCH-06 : l'allowlist ne laisse pas passer un sous-module d'étape
    (`delonghi.core.steps.p0_ingest`), qui exécuterait P0 dans la requête."""
    assert _is_allowed("delonghi.core.steps")
    assert not _is_allowed("delonghi.core.steps.p0_ingest")
    assert not _is_allowed("delonghi.core.steps.registry")


@pytest.mark.parametrize("module", API_MODULES)
def test_api_module_never_imports_the_step_runners(module: str) -> None:
    """Vérifie ARCH-06 : aucun module de l'API n'importe **directement** l'orchestrateur,
    les séquences ou le conteneur, seuls capables d'exécuter une étape.

    La vérification est statique et ne voit que les imports directs du fichier :
    `delonghi.core.scheduling`, lui, importe `Orchestrator` (pour l'annoter dans
    `resume_scheduled`), donc importer l'API charge bien `delonghi.core.orchestrator`
    en mémoire. Rien ne l'exécute, mais ce test ne prétend pas le garantir : il
    garantit qu'aucune route ne tient de référence à ces modules.
    """
    path = _module_path(module)
    if not path.is_file():
        pytest.fail(f"expected API module not found yet: {module} ({path})")

    imported = _imported_core_modules(module)
    offending = {name for name in imported if name.startswith(FORBIDDEN_CORE_MODULES)}
    assert not offending, f"{module} imports a step runner (ARCH-06): {offending}"


@pytest.mark.parametrize("module", API_MODULES)
def test_api_module_is_importable(module: str) -> None:
    """Vérifie ARCH-06 : le module de l'API s'importe sans dépendance manquante vers la logique métier du noyau."""
    importlib.import_module(module)
