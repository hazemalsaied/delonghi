"""Tests statiques de la navigation du front (UI-01), volet « entrées manquantes ».

Pourquoi un fichier dédié plutôt qu'un ajout à `test_front_socle.py` : ce dernier couvre
le **socle** (briques d'UI-01, hébergement, i18n, client généré) et vérifie qu'un écran a
une URL. Ce fichier-ci vérifie l'autre moitié : qu'un écran livré est *atteignable* — une
entrée dans la coquille ou un lien depuis la bibliothèque —, et que les entrées privées ne
sont proposées qu'au rôle que l'API exige. Il lit pour cela les `require_role` des routes
de `src/delonghi/api/routes/`, ce que les tests du socle ne font jamais ; mélanger les deux
sujets dans un seul fichier rendrait ses imports et son périmètre illisibles.

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Les tests Vitest
sont invisibles pour la traçabilité ; comme pour T-045 à T-050, elle passe donc par un
fichier qui inspecte **statiquement** `web/`.

**Ce que ce fichier ne prouve pas.** UI-01 exige une URL propre, pas un lien : un écran
sans entrée n'est pas en écart à l'exigence, il est inutilisable. Les tests ci-dessous
lisent donc UI-01 au sens de « atteignable », ce que la §16.2 présuppose en listant des
écrans destinés à être utilisés. Le rendu effectif de la barre de navigation selon le rôle
est couvert par `web/src/App.test.tsx`, et les liens d'une carte de la bibliothèque par
`web/src/pages/Library.test.tsx` : aucun test statique ne peut le voir.

Contraintes : aucun appel réseau (QA-06), aucun appel à `npm` ni à `node` — ces tests
tournent dans la CI Python, où la chaîne d'outils front n'est pas installée. On se limite à
de la lecture de fichiers, du JSON et des expressions régulières, et les assertions portent
sur du contenu, jamais sur un espacement exact.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from delonghi.core.models.enums import Role
from tests.unit.web._front import (
    ROOT,
    SRC,
    WEB,
    read,
    strip_comments,
    translation_keys,
    translations,
    tsx_sources,
)

APP = SRC / "App.tsx"
LIBRARY = SRC / "pages" / "Library.tsx"
ROUTES = SRC / "routes.tsx"
API_ROUTES = ROOT / "src" / "delonghi" / "api" / "routes"

TEMPLATED_T = re.compile(r"\bt\(\s*`")

#: Les routes de l'API qui décident du rôle minimal d'une entrée de navigation.
#:
#: On lit le minimum dans les `require_role` plutôt que de recopier un rôle ici : c'est le
#: serveur qui tranche (ROLE-05), et une valeur dupliquée dériverait au premier changement
#: de la matrice du §3.2. Le dépôt (UI-19) est la plus basse des deux écritures qu'il
#: propose : `POST /requests` pour un `tester`, `POST /jobs` pour un `oneshot`.
GATING_ROUTES: dict[str, tuple[tuple[str, str, str], ...]] = {
    "ingestion": (("requests.py", "post", "/requests"), ("jobs.py", "post", "/jobs")),
    "batches": (("batches.py", "get", "/batches"),),
    "translationProfiles": (("translation_profiles.py", "get", ""),),
    "admin": (("requests.py", "post", "/requests/{request_id}/approve"),),
}

#: Une entrée de navigation par écran livré sans entrée : son marqueur, son URL et la clé
#: de traduction de son libellé. `library` est publique et n'a aucun rôle minimal.
NAV_ENTRIES: dict[str, tuple[str, str]] = {
    "library": ("/library", "app.nav.library"),
    "ingestion": ("/ingestion", "app.nav.ingestion"),
    "batches": ("/batches", "app.nav.batches"),
    "translationProfiles": ("/translation-profiles", "app.nav.translationProfiles"),
    "admin": ("/admin", "app.nav.admin"),
}

PRIVATE_ENTRIES = sorted(GATING_ROUTES)

#: Les cinq volets d'UI-21 : chacun doit être atteignable par un lien, pas seulement par
#: son URL. Où vit ce lien — cinq entrées dans la coquille ou une barre d'onglets dans
#: l'administration — n'est pas imposé ici.
ADMIN_SEGMENTS = ("dashboard", "requests", "users", "config", "profiles")

#: Les écrans d'un document qui n'ont de lien que depuis la fiche, elle-même sans lien.
DOCUMENT_SCREENS = ("document", "cover", "translations")

ROUTE_DECORATOR = re.compile(r"""@router\.(get|post|patch|put|delete)\(\s*["']([^"']*)["']""")
REQUIRE_ROLE = re.compile(r"""require_role\(\s*Role\.([A-Z_]+)\s*\)""")


def source(path: Path) -> str:
    """Le code d'un fichier, commentaires retirés : un commentaire n'est pas du code."""
    return strip_comments(read(path))


def minimum_role(module: str, method: str, route: str) -> str:
    """Le rôle minimal exigé par une route de l'API, lu dans son `require_role`.

    `route` est le chemin **tel qu'écrit** dans le décorateur (le préfixe du routeur n'y
    figure pas : `GET /translation-profiles` s'écrit `@router.get("")`).
    """
    text = read(API_ROUTES / module)
    matches = list(ROUTE_DECORATOR.finditer(text))
    assert matches, f"no route decorator found in api/routes/{module}"
    for index, match in enumerate(matches):
        if (match.group(1), match.group(2)) != (method, route):
            continue
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        found = REQUIRE_ROLE.search(text[match.start() : end])
        assert found is not None, f"{method.upper()} {route!r} declares no require_role"
        return Role[found.group(1)].value
    raise AssertionError(f"route not found in api/routes/{module}: {method.upper()} {route!r}")


def required_role(entry: str) -> str:
    """Le rôle minimal d'une entrée privée : le plus bas de ses routes (ROLE-10)."""
    order = [role.value for role in Role]
    roles = [minimum_role(*route) for route in GATING_ROUTES[entry]]
    return min(roles, key=order.index)


def linking_sources() -> dict[Path, str]:
    """Les sources susceptibles de porter un lien : tout sauf la table des routes.

    `routes.tsx` déclare les URL (UI-01) ; un chemin qui n'y apparaît que là est
    précisément le cas que ce fichier refuse — une adresse qu'il faut taper.
    """
    return {
        path: strip_comments(text)
        for path, text in tsx_sources().items()
        if path != ROUTES and path.name != "routes.tsx"
    }


def links_to(path: str) -> list[str]:
    """Les fichiers qui portent un lien de navigation vers `path`."""
    link = re.compile(rf"""to=\{{?\s*["'`]{re.escape(path)}["'`/]""")
    return [
        file.relative_to(WEB).as_posix()
        for file, text in linking_sources().items()
        if link.search(text)
    ]


# --- UI-01 : la coquille offre une entrée par écran livré ----------------------------


@pytest.mark.parametrize("entry", sorted(NAV_ENTRIES))
def test_the_navigation_bar_offers_an_entry_for_each_shipped_screen(entry: str) -> None:
    """Vérifie UI-01 : la barre de navigation de la coquille (`web/src/App.tsx`) offre une
    entrée par écran livré — bibliothèque, dépôt, lots, profils de traduction,
    administration —, chacune repérable par `data-nav="…"` et menant à son URL.

    UI-01 n'exige qu'une URL propre ; mais un écran du §16.2 qui ne s'atteint qu'en tapant
    son adresse n'est utilisable par personne, et c'était la justification même de l'écran
    des lots (SEQ-13, T-060)."""
    code = source(APP)
    assert re.search(rf"""data-nav=\{{?["']{entry}["']""", code), (
        f'App.tsx must offer a navigation entry data-nav="{entry}" (UI-01)'
    )
    url = NAV_ENTRIES[entry][0]
    assert re.search(rf"""to=\{{?\s*["'`]{re.escape(url)}["'`/]""", code), (
        f"the {entry} entry must link to {url} (UI-01)"
    )


@pytest.mark.parametrize("segment", ADMIN_SEGMENTS)
def test_each_administration_panel_is_reachable_by_a_link(segment: str) -> None:
    """Vérifie UI-01, UI-21 : chacun des cinq volets de l'administration est atteignable
    par un lien — dans la coquille ou par une navigation interne à l'administration —, et
    pas seulement par son URL déclarée dans `routes.tsx`.

    Le test ne dit pas où vit ce lien : cinq entrées dans la barre ou une barre d'onglets
    sous `/admin` conviennent toutes deux. Il refuse seulement un volet dont l'adresse
    n'apparaît que dans la table des routes."""
    url = f"/admin/{segment}"
    assert links_to(url), f"no link leads to {url}: the panel can only be reached by typing it"


@pytest.mark.parametrize("screen", DOCUMENT_SCREENS)
def test_each_document_screen_is_reachable_from_a_link(screen: str) -> None:
    """Vérifie UI-01 : la fiche, la couverture et les traductions d'un document sont
    atteignables par un lien. Ces écrans n'avaient de lien que depuis la fiche, elle-même
    sans lien depuis la bibliothèque : la chaîne entière était donc inatteignable."""
    pattern = re.compile(rf"""to=\{{?\s*[`"'][^`"']*/{screen}[`"']""")
    found = [
        path.relative_to(WEB).as_posix()
        for path, text in linking_sources().items()
        if pattern.search(text)
    ]
    assert found, f"no link leads to a document's /{screen} screen (UI-01)"


def test_the_library_leads_to_the_document_sheet_and_to_its_reader() -> None:
    """Vérifie UI-01 : depuis la bibliothèque, chaque carte mène à la **fiche** du document
    (`/books/:slug/document`) *et* à son lecteur (`/books/:slug`), par deux liens distincts
    et repérables (`data-book-sheet`, `data-book-reader`).

    La grille ne menait qu'au lecteur : la fiche — donc la couverture et les traductions,
    qui n'ont de lien que depuis elle — n'était atteignable par aucun clic."""
    code = source(LIBRARY)
    for marker in ("data-book-reader", "data-book-sheet"):
        assert re.search(rf"\b{marker}\b", code), (
            f"each card of the library must carry {marker} (UI-01)"
        )
    assert re.search(r"""to=\{\s*`/books/\$\{[^}]+\}/document`""", code), (
        "each card must link to the document sheet /books/${slug}/document (UI-01)"
    )
    assert re.search(r"""to=\{\s*`/books/\$\{[^}]+\}`""", code), (
        "each card must keep its link to the reader /books/${slug} (UI-12)"
    )


# --- ROLE-10, ROLE-11 : une entrée privée n'est offerte qu'à son rôle ---------------


@pytest.mark.parametrize("entry", PRIVATE_ENTRIES)
def test_a_private_entry_is_offered_only_to_the_role_the_api_requires(entry: str) -> None:
    """Vérifie UI-01, ROLE-05, ROLE-10 : une entrée dont les routes exigent un rôle n'est
    proposée qu'à partir de ce rôle, et la comparaison passe par `atLeast(role, "…")` — les
    rôles sont cumulatifs (ROLE-10), et une égalité écrite en dur casserait au premier rôle
    ajouté entre deux autres.

    Le rôle attendu est lu dans les `require_role` des routes concernées, jamais recopié :
    proposer une entrée dont chaque lecture répondrait 403 est un piège à clics, et en
    cacher une que l'utilisateur a le droit d'ouvrir rend l'écran inatteignable."""
    role = required_role(entry)
    code = source(APP)
    guard = re.compile(rf"""atLeast\(\s*[^,()]*(?:\([^()]*\))?[^,()]*,\s*["']{role}["']\s*\)""")
    assert guard.search(code), (
        f'the {entry} entry must be guarded by atLeast(role, "{role}"), the minimum its '
        f"API routes require (ROLE-10)"
    )


def test_the_minimum_role_of_each_private_entry_is_read_from_the_api() -> None:
    """Vérifie UI-01, ROLE-05 : les rôles minimaux utilisés par le test précédent sont bien
    ceux que l'API exige, et la lecture des `require_role` fonctionne.

    Sans cette garantie, une erreur d'analyse rendrait les gardes de navigation vérifiées
    contre un rôle arbitraire — ou contre aucun."""
    minima = {entry: required_role(entry) for entry in PRIVATE_ENTRIES}
    assert minima["admin"] == Role.ADMIN.value, (
        f"sanity check: approving a request requires the admin role, got {minima['admin']!r}"
    )
    assert minima["batches"] == Role.BATCH.value, (
        f"sanity check: GET /batches requires the batch role (SEQ-13), got {minima['batches']!r}"
    )
    assert minima["translationProfiles"] == Role.ONESHOT.value, (
        f"sanity check: translation profiles require oneshot, got {minima['translationProfiles']!r}"
    )
    # Le dépôt est offert dès le `tester`, qui dépose une demande (`POST /requests`,
    # NFR-32) ; `POST /jobs` demande davantage, mais l'écran ne lui est pas réservé.
    assert minima["ingestion"] == Role.TESTER.value, (
        f"sanity check: UI-19 is open from the tester role, got {minima['ingestion']!r}"
    )


def test_the_role_of_the_navigation_comes_from_the_me_route() -> None:
    """Vérifie UI-01, ROLE-11, API-02 : le rôle qui décide des entrées affichées vient de
    `GET /me` — la seule route qui serve « profil, rôle, quotas et consommation » (§12) —,
    par le hook `useMe` de la couche de données ou passé en prop par un appelant qui le lit
    ainsi. La coquille reste une fonction de ses entrées, ce qui rend son rendu testable
    sans réseau (QA-06).

    L'authentification passe par Google Sign-In (ROLE-11) : le jeton qu'elle rend prouve
    une identité, il ne porte pas le rôle du §3.2, et un rôle décodé côté client serait de
    toute façon une affirmation du client (API-02)."""
    code = source(APP)
    assert "useMe" in code or re.search(r"\brole\b", code), (
        "App.tsx must receive the role from GET /me (useMe) or as a prop (ROLE-11)"
    )
    if "useMe" not in code:
        callers = [
            path.relative_to(WEB).as_posix()
            for path, text in tsx_sources().items()
            if "useMe" in strip_comments(text) and re.search(r"<App\b", strip_comments(text))
        ]
        assert callers, "whoever renders App must read the role from useMe (ROLE-11)"


def test_the_navigation_never_decodes_a_token_client_side() -> None:
    """Vérifie UI-01, ROLE-11, API-02 : le rôle n'est jamais déduit d'un jeton décodé dans
    le front. Les claims d'un jeton Firebase ne portent pas le rôle du §3.2 — il vit dans
    `User.role`, que seul `GET /me` sert — et un rôle lu côté client serait de toute façon
    une affirmation du client."""
    code = source(APP)
    for forbidden in ("getIdTokenResult", "jwtDecode", "jwt_decode", "atob(", "claims"):
        assert forbidden not in code, (
            f"App.tsx must not derive the role from a decoded token ({forbidden}): "
            "the role comes from GET /me (ROLE-11)"
        )


# --- UI-04 : les libellés de navigation viennent du fichier de traduction ------------


@pytest.mark.parametrize("entry", sorted(NAV_ENTRIES))
def test_every_navigation_label_comes_from_the_translation_file(entry: str) -> None:
    """Vérifie UI-01, UI-04 : le libellé de chaque entrée de navigation passe par un appel
    littéral `t("…")` dans `App.tsx`, et sa clé existe dans `fr.json` — une clé absente
    s'afficherait brute (`app.nav.batches`) dans la barre de navigation."""
    key = NAV_ENTRIES[entry][1]
    used = translation_keys(APP)
    assert key in used, f'App.tsx must label the {entry} entry with t("{key}") (UI-04)'
    assert key in translations(), f"key missing from web/src/i18n/fr.json: {key} (UI-04)"


def test_the_navigation_uses_no_templated_translation_key() -> None:
    """Vérifie UI-01, UI-04 : aucun appel ``t(`…${valeur}`)`` dans la coquille. Un gabarit
    échappe à la garde des clés : une clé manquante ne se verrait qu'à l'exécution, sous la
    forme d'une clé brute affichée à l'utilisateur."""
    assert not TEMPLATED_T.search(source(APP)), (
        "a templated t(`…`) call escapes the key guard: write the keys in clear (UI-04)"
    )


# --- les tests de comportement, que ce fichier ne remplace pas ----------------------


@pytest.mark.parametrize("path", ["App.test.tsx", "pages/Library.test.tsx"])
def test_the_behaviour_tests_of_the_navigation_exist(path: str) -> None:
    """Vérifie UI-01 : le rendu de la barre de navigation selon le rôle et les deux liens
    d'une carte de la bibliothèque sont couverts par des tests Vitest — une entrée affichée
    au mauvais rôle, ou un lien de fiche qui pointe en réalité sur le lecteur, ne se voient
    pas par lecture de code.

    Ces tests citent leurs exigences dans leur en-tête, mais `scripts/trace.py` ne les lit
    pas : d'où ce test, qui garantit leur existence."""
    code = read(SRC / path)
    assert "it(" in code or "test(" in code, f"{path} must contain at least one Vitest case"
    assert "data-nav" in code or "data-book-" in code, (
        f"{path} must exercise the navigation markers it covers"
    )
