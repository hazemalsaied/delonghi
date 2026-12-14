"""Tests statiques du lecteur de démonstration (T-064).

Périmètre : la route `/demo/books/:slug` et son chargeur
(`web/src/demo/reader.ts`), qui rendent atteignable le lien de l'accueil vers un
document de démonstration (UI-10, livré par T-051).

**Ce que ce fichier ne reteste pas.** `tests/unit/web/test_home.py` porte la garde
principale d'UI-03 et NFR-03 : aucun écran accessible au `viewer` ne lit l'API, ni
directement ni par son chargeur de `routes.tsx`. Son `VIEWER_ROUTE_PREFIXES` inclut déjà
`/demo` : cette garde balaie donc `DemoReaderRoute` et `web/src/pages/Reader.tsx` dès que
la route existe, **sans aucune modification** — c'est elle qui prouve qu'aucun appel à
`apiClient` ni à `fetch` n'est écrit dans ce chemin de données. Le rendu effectif (un
artefact absent, une illustration non publiée) est couvert par les tests Vitest de
`web/src/demo/reader.test.ts` et `web/src/routes.demo.test.tsx`, qu'aucune lecture de
code ne remplace (`scripts/trace.py` ne lit que les docstrings Python).

Pourquoi des tests Python pour du TypeScript : voir `tests/unit/web/_front.py`.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.unit.web._front import FETCH_ALLOWED, SRC, read, strip_comments

ROUTES = SRC / "routes.tsx"
READER_LOADER = SRC / "demo" / "reader.ts"


def source(path: Path) -> str:
    return strip_comments(read(path))


def demo_reader_route_body() -> str:
    """Le corps de `DemoReaderRoute`, qui monte le lecteur sous `/demo/books/:slug`."""
    routes = source(ROUTES)
    match = re.search(r"(?ms)^function DemoReaderRoute\(.*?^\}", routes)
    assert match is not None, (
        "routes.tsx must declare a DemoReaderRoute() function mounting the demo reader (T-064)"
    )
    return match.group(0)


def test_the_demo_books_route_is_mounted() -> None:
    """Vérifie UI-01 : `/demo/books/:slug` est une route réellement montée dans
    `routes.tsx`, et non seulement un lien écrit par l'accueil (`Home.tsx`) sans écran
    derrière — ce qui était le défaut bloquant signalé par T-051 et par ce ticket."""
    routes = source(ROUTES)
    match = re.search(r"""<Route\s+path="/demo/books/:slug"(?P<rest>.*?)/>""", routes, re.DOTALL)
    assert match is not None, (
        'routes.tsx must declare <Route path="/demo/books/:slug" …/> (UI-01, T-064): '
        "the home screen links to this address for each demo document"
    )
    assert "DemoReaderRoute" in match.group("rest") or "DemoReaderRoute" in routes, (
        "the /demo/books/:slug route must render a dedicated element (UI-01)"
    )


def test_the_demo_reader_route_reads_the_static_demo_path_by_name() -> None:
    """Vérifie UI-03 : le chargeur de `DemoReaderRoute` nomme la démonstration statique
    (`@/demo/reader`), et non le client généré — un écran alimenté par rien passerait
    la garde de `test_home.py`, qui ne vérifie que l'absence du client, pas la présence
    d'une source réelle (même limite que documentée pour l'accueil)."""
    body = demo_reader_route_body()
    assert "@/demo/reader" in source(ROUTES), (
        "routes.tsx must import its demo-reader loader from @/demo/reader (UI-03)"
    )
    assert "loadDemoBook" in body and "loadDemoReaderArtifacts" in body, (
        "DemoReaderRoute must call the @/demo/reader loader, not an API hook (UI-03, NFR-03)"
    )


def test_the_demo_reader_route_offers_no_write_action() -> None:
    """Vérifie ROLE-12 : le lecteur de démonstration, ouvert à un visiteur anonyme, ne
    reçoit aucun rappel d'écriture (`onSaveMetadata`, `onRerunStep`, `onRunNow`, une
    validation, une traduction…) — aucune prop dont le nom commence par `on` n'est
    passée au `<Reader …/>` que la route monte, contrairement au lecteur authentifié
    (`BookRoute`, `JobRoute`) qui en reçoit."""
    body = demo_reader_route_body()
    match = re.search(r"<Reader\b(?P<props>.*?)/>", body, re.DOTALL)
    assert match is not None, "DemoReaderRoute must render <Reader …/> (UI-12)"
    callbacks = re.findall(r"\bon[A-Z]\w*\s*=", match.group("props"))
    assert not callbacks, (
        f"the demo reader must offer no write action to an anonymous viewer (ROLE-12): {callbacks}"
    )


def test_the_demo_reader_loader_module_exists_and_is_fetch_allowed() -> None:
    """Vérifie UI-03, NFR-03 : `web/src/demo/reader.ts` existe et est déclaré dans
    `FETCH_ALLOWED` (`tests/unit/web/_front.py`) — c'est, avec `api/client.ts`,
    `api/artifactFiles.ts` et `demo/catalog.ts`, le seul module autorisé à nommer
    `fetch`, parce qu'il adresse des fichiers statiques et non l'API (ADR-014)."""
    assert READER_LOADER.is_file(), (
        "missing web/src/demo/reader.ts: the demo reader needs its own loader (T-064)"
    )
    assert any(path.endswith("demo/reader.ts") for path in FETCH_ALLOWED), (
        "web/src/demo/reader.ts must be listed in _front.py's FETCH_ALLOWED (UI-03, NFR-03)"
    )


def test_the_demo_reader_loader_names_the_static_files_path() -> None:
    """Vérifie UI-03 : le chargeur adresse les artefacts sous `/demo/files/`, le chemin
    que `scripts/build_demo.py` publie — et non une URL signée ni une route de l'API."""
    code = source(READER_LOADER)
    assert "/demo/files/" in code, (
        "web/src/demo/reader.ts must address artefacts under /demo/files/ (UI-03)"
    )
    for forbidden in ("apiClient", "@/api/client"):
        assert forbidden not in code, (
            f"web/src/demo/reader.ts must not reach the API ({forbidden}): it serves the "
            "viewer's static demo path (UI-03, NFR-03)"
        )
