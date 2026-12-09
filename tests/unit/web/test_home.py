"""Tests statiques de l'accueil public et de la garde du rôle `viewer` (T-051).

Périmètre : le volet « accueil public » de T-051. L'export statique
(`scripts/build_demo.py`) est couvert par `tests/unit/test_build_demo.py` ; ce fichier ne
le retouche pas et ne le retestte pas. Il couvre :

- UI-10 : l'écran d'accueil (`web/src/pages/Home.tsx`), monté sur `/`, et ce qu'il porte —
  présentation, schéma du pipeline, accès aux démonstrations, liens dépôt et CV ;
- UI-03, NFR-03 : **aucun écran accessible au `viewer` ne lit l'API** ; son chemin de
  données passe par les JSON statiques de la démonstration (ADR-014) ;
- GEN-03, GEN-04, GEN-05 : trois interdits que l'interface ne doit jamais franchir.

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Les tests
Vitest sont invisibles pour la traçabilité ; comme pour T-045 à T-050, elle passe donc par
un fichier qui inspecte **statiquement** `web/`. Le rendu effectif de l'accueil — un lien
masqué quand son URL est absente, le message affiché quand le catalogue est vide — est
couvert par `web/src/pages/Home.test.tsx`, qu'aucune lecture de code ne remplace.

**Ce que ce fichier ne prouve pas.** NFR-10 (LCP sous 2 secondes) demande une mesure
Lighthouse : elle exige un navigateur, un serveur et la chaîne d'outils npm, dont aucun
n'existe dans la CI Python, et un test qui la lancerait violerait QA-06. NFR-10 est un
« DEVRAIT » et reste donc non couvert ici. « JSON statiques » n'est par ailleurs
reconnaissable que par le **nom** de la source lue : un test statique peut refuser le
client généré, il ne peut pas prouver qu'un octet vient d'un fichier.

Contraintes : aucun appel réseau (QA-06), aucun appel à `npm` ni à `node`. On se limite à
de la lecture de fichiers, du JSON et des expressions régulières, et les assertions portent
sur du contenu, jamais sur un espacement exact.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from delonghi.core.steps import REGISTRY
from delonghi.core.steps.registry import register_all
from tests.unit.web._front import (
    SRC,
    WEB,
    read,
    strip_comments,
    translation_keys,
    translations,
    tsx_sources,
)

HOME = SRC / "pages" / "Home.tsx"
HOME_TEST = SRC / "pages" / "Home.test.tsx"
ROUTES = SRC / "routes.tsx"
SITE = SRC / "site.ts"
LIBRARY = SRC / "pages" / "Library.tsx"

#: Les fichiers **générés** depuis OpenAPI (API-04). Les interdits GEN-03 à GEN-05 portent
#: sur ce que l'interface propose, pas sur le vocabulaire d'un schéma : `DocType` y nomme
#: un document `scanned` — un PDF sans couche texte (P0-07) —, ce qui n'est pas la
#: numérisation de papier que GEN-05 refuse. Les éditer à la main est de toute façon exclu.
GENERATED_SOURCES = ("api/schema.d.ts", "api/artifacts.d.ts")


def source(path: Path) -> str:
    """Le code d'un fichier, commentaires retirés : un commentaire n'est pas du code."""
    return strip_comments(read(path))


def pipeline_steps() -> list[str]:
    """Les étapes du pipeline, dans l'ordre, lues dans le registre du noyau (§5).

    Lire le registre plutôt que recopier quatorze noms : le schéma affiché par l'accueil
    doit décrire le pipeline réel, et une liste dupliquée mentirait dès la première étape
    ajoutée ou renommée.
    """
    register_all()
    return [step.name for step in REGISTRY.values()]


def camel(name: str) -> str:
    """`toc_draft` → `tocDraft` : la convention de nommage des clés de `fr.json`."""
    head, *rest = name.split("_")
    return head + "".join(part.capitalize() for part in rest)


def home_translation_keys() -> set[str]:
    """Les clés que l'accueil doit porter : ses sections, et une étape par étape réelle."""
    return {
        "home.title",
        "home.intro",
        "home.pipeline.title",
        "home.demos.title",
        "home.demos.empty",
        "home.links.repo",
        "home.links.cv",
    } | {f"home.pipeline.steps.{camel(name)}" for name in pipeline_steps()}


def interface_sources() -> dict[Path, str]:
    """Les sources écrites à la main de `web/src/`, commentaires et fichiers générés exclus.

    Les interdits ci-dessous se lisent sur ce que l'interface **propose** : un commentaire
    qui explique pourquoi une fonctionnalité est refusée ne la propose pas, et le signaler
    rendrait impossible de documenter l'interdit là où il compte.
    """
    return {
        path: strip_comments(text)
        for path, text in tsx_sources().items()
        if not path.as_posix().endswith(GENERATED_SOURCES)
    }


def displayed_labels() -> dict[str, str]:
    """Les libellés réellement affichés : les valeurs de `fr.json` (UI-04)."""
    return translations()


def offenders(pattern: re.Pattern[str]) -> dict[str, list[str]]:
    """Les sources et les libellés français où `pattern` apparaît."""
    found = {
        path.relative_to(WEB).as_posix(): sorted({m.group(0) for m in pattern.finditer(text)})
        for path, text in interface_sources().items()
        if pattern.search(text)
    }
    labels = sorted(
        f"{key} = {value!r}" for key, value in displayed_labels().items() if pattern.search(value)
    )
    if labels:
        found["src/i18n/fr.json"] = labels
    return found


# --- le chemin de données des écrans du `viewer` -------------------------------------

ROUTE = re.compile(r"""<Route\s+path="(?P<path>[^"]+)"(?P<rest>.*?)/>""", re.DOTALL)
ELEMENT_COMPONENT = re.compile(r"<(?P<name>[A-Z][A-Za-z0-9]*)")
API_IMPORT = re.compile(
    r"""import\s+(?P<type>type\s+)?\{(?P<names>[^}]*)\}\s*from\s*["']@/api/[^"']*["']""",
    re.DOTALL,
)

#: Les écrans ouverts à un visiteur anonyme (`viewer`, §3.2) : l'accueil, servi sur `/`, et
#: le lecteur de démonstration, servi sous `/demo` s'il existe déjà. Un préfixe plutôt
#: qu'une liste de fichiers : c'est l'URL qui décide de qui atteint un écran.
VIEWER_ROUTE_PREFIXES = ("/", "/demo")


def api_identifiers() -> set[str]:
    """Les noms importés **en valeur** depuis `@/api/…` par la table des routes.

    Les imports `import type` sont exclus : un écran peut se typer par le schéma généré
    sans rien lire de l'API, et c'est ce que fait déjà `Library` (`components["schemas"]`).
    """
    names: set[str] = set()
    for match in API_IMPORT.finditer(source(ROUTES)):
        if match.group("type"):
            continue
        names |= {
            part.strip()
            for part in match.group("names").split(",")
            if part.strip() and not part.strip().startswith("type ")
        }
    return names


def viewer_routes() -> dict[str, str]:
    """Les routes ouvertes au `viewer` : leur chemin, et le texte de leur `element`."""
    routes = {
        match.group("path"): match.group("rest")
        for match in ROUTE.finditer(source(ROUTES))
        if match.group("path") == "/" or match.group("path").startswith("/demo")
    }
    assert routes, (
        "no route of routes.tsx is open to the viewer: the public home must be mounted "
        f"on one of {VIEWER_ROUTE_PREFIXES} (UI-01, UI-10)"
    )
    return routes


def function_body(name: str, text: str) -> str | None:
    """Le corps d'une fonction de premier niveau de `routes.tsx`, s'il existe."""
    match = re.search(rf"(?ms)^(?:export\s+)?function\s+{re.escape(name)}\(.*?^\}}", text)
    return None if match is None else match.group(0)


def viewer_data_path() -> dict[str, str]:
    """Tout le code qui sert un écran du `viewer` : son composant, et son chargeur.

    L'exigence porte sur le **chemin de données**, pas sur l'écran seul : un `Home.tsx`
    irréprochable alimenté par un `useBooks()` dans `routes.tsx` appellerait l'API à chaque
    visite, ce que NFR-03 refuse.
    """
    routes = source(ROUTES)
    collected: dict[str, str] = {}
    for path, element in viewer_routes().items():
        collected[f"routes.tsx <Route path={path!r}>"] = element
        for name in ELEMENT_COMPONENT.findall(element):
            body = function_body(name, routes)
            if body is not None:
                collected[f"routes.tsx {name}()"] = body
            screen = SRC / "pages" / f"{name}.tsx"
            if screen.is_file():
                collected[screen.relative_to(WEB).as_posix()] = strip_comments(
                    screen.read_text(encoding="utf-8")
                )
    return collected


# --- UI-10 : l'accueil existe et vit sur une URL propre ------------------------------


def test_the_public_home_screen_exists() -> None:
    """Vérifie UI-10 : l'accueil public est un écran à part entière,
    `web/src/pages/Home.tsx`, exportant un composant `Home`.

    La bibliothèque ne peut pas en tenir lieu : l'accueil présente le projet à un visiteur
    qui ne le connaît pas, et c'est la page que porte un lien de CV (ADR-014)."""
    code = source(HOME)
    assert re.search(r"export\s+function\s+Home\b", code), (
        "web/src/pages/Home.tsx must export a Home component (UI-10)"
    )


def test_the_home_screen_is_mounted_on_the_root_url() -> None:
    """Vérifie UI-10, UI-01 : l'accueil est servi par l'URL racine `/`, et non par une
    redirection vers la bibliothèque.

    `/` était redirigé vers `/library` : l'adresse la plus courte du site — celle qu'on
    écrit sur un CV — n'ouvrait donc aucune présentation du projet."""
    routes = source(ROUTES)
    match = re.search(r"""<Route\s+path="/"(?P<rest>.*?)/>""", routes, re.DOTALL)
    assert match is not None, 'routes.tsx must declare a <Route path="/"> (UI-01)'
    element = match.group("rest")
    assert "<Home" in element, f'the "/" route must render <Home …/>, got: {element.strip()}'
    assert "Navigate" not in element, (
        'the "/" route must show the public home, not redirect elsewhere (UI-10)'
    )


# --- UI-03, NFR-03 : aucun écran du `viewer` ne lit l'API ----------------------------


def test_the_home_screen_calls_neither_fetch_nor_the_generated_client() -> None:
    """Vérifie UI-03, NFR-03 : l'accueil n'appelle ni `fetch` ni le client généré
    (`apiClient`), et n'importe aucune valeur de `@/api/…` — seuls les types le sont.

    C'est l'écran du `viewer` par excellence : il s'affiche pour un visiteur anonyme, sans
    compte et sans API en marche (ADR-014). Un seul appel y suffirait à faire dépendre la
    vitrine d'un démarrage à froid et d'un quota."""
    code = source(HOME)
    for forbidden in ("fetch(", "apiClient", "@/api/client"):
        assert forbidden not in code, (
            f"Home.tsx must not reach the API ({forbidden}): the viewer screens read the "
            "static demo JSON (UI-03, NFR-03)"
        )
    value_imports = [
        match.group(0)
        for match in API_IMPORT.finditer(code)
        if not match.group("type") and "type " not in match.group("names")
    ]
    assert not value_imports, (
        f"Home.tsx must import only types from @/api/ (UI-03): {value_imports}"
    )


def test_no_screen_open_to_the_viewer_reads_the_api() -> None:
    """Vérifie UI-03, NFR-03 : aucun écran accessible au `viewer` — l'accueil sur `/`, et le
    lecteur de démonstration sous `/demo` s'il existe — ne lit l'API, ni directement ni par
    son chargeur de `routes.tsx`.

    C'est la garde principale du ticket : la visite d'une démonstration ne doit générer
    aucun appel à l'API ni à un modèle. Comme les données sont chargées dans `routes.tsx`
    et non dans les écrans, l'écart le plus probable n'est pas un `fetch` dans `Home.tsx`
    mais un `useBooks()` dans la route qui le monte."""
    hooks = api_identifiers()
    assert hooks, "sanity check: routes.tsx is expected to import hooks from @/api/…"
    forbidden = [*sorted(hooks), "apiClient", "fetch("]
    found = {
        label: [name for name in forbidden if re.search(rf"\b{re.escape(name)}", text)]
        for label, text in viewer_data_path().items()
    }
    offending = {label: names for label, names in found.items() if names}
    assert not offending, (
        f"a viewer screen reads the API (UI-03, NFR-03): {offending}. These screens must be "
        "served by the static demo JSON of scripts/build_demo.py"
    )


def test_the_viewer_data_path_names_a_static_demo_source() -> None:
    """Vérifie UI-03 : le chemin de données des écrans du `viewer` nomme la démonstration
    statique — un chemin sous `/demo/`, le `catalog.json` écrit par `scripts/build_demo.py`
    ou un module de données dont le nom porte `demo`.

    Refuser le client généré ne suffit pas : un écran alimenté par rien passerait la garde
    précédente. Ce test ne prouve pas pour autant qu'un octet vienne d'un fichier — « JSON
    statique » n'est reconnaissable que par le nom de la source lue."""
    pattern = re.compile(r"""/demo/|catalog\.json|["']@?/?[\w./-]*demo[\w./-]*["']""")
    hits = {label: pattern.search(text) is not None for label, text in viewer_data_path().items()}
    assert any(hits.values()), (
        "no viewer screen names the static demo catalogue (UI-03): the catalogue exported "
        f"by scripts/build_demo.py is served at /demo/catalog.json. Inspected: {sorted(hits)}"
    )


# --- UI-10 : ce que l'accueil porte --------------------------------------------------


def test_the_home_screen_presents_the_project() -> None:
    """Vérifie UI-10 : l'accueil porte une présentation du projet, repérable
    (`data-home-intro`) et traduite."""
    code = source(HOME)
    assert "data-home-intro" in code, (
        "the home screen must carry a presentation of the project, marked data-home-intro (UI-10)"
    )
    assert {"home.title", "home.intro"} <= translation_keys(HOME), (
        'the presentation must be labelled by t("home.title") and t("home.intro") (UI-10)'
    )


def test_the_home_screen_shows_the_pipeline_diagram() -> None:
    """Vérifie UI-10 : l'accueil montre un schéma du pipeline, dans une zone repérable
    (`data-pipeline`). Le rendu n'est pas imposé — un SVG en ligne ou une liste d'étapes
    conviennent tous deux —, seule la présence du schéma l'est."""
    code = source(HOME)
    assert "data-pipeline" in code, (
        "the home screen must show a diagram of the pipeline, in a region marked "
        "data-pipeline (UI-10)"
    )
    assert "home.pipeline.title" in translation_keys(HOME), (
        'the diagram must be titled by t("home.pipeline.title") (UI-10, UI-04)'
    )


@pytest.mark.parametrize("step", pipeline_steps())
def test_the_pipeline_diagram_names_every_step_of_the_pipeline(step: str) -> None:
    """Vérifie UI-10 : le schéma nomme **chacune** des étapes du pipeline (§5), chaque
    étape portant son marqueur `data-pipeline-step="…"` et son libellé traduit.

    La liste attendue est lue dans le registre des étapes du noyau, jamais recopiée : un
    schéma qui oublie une étape, ou qui en garde une qui n'existe plus, décrit un pipeline
    imaginaire — et c'est ce schéma qui explique le projet à un visiteur."""
    code = source(HOME)
    assert re.search(rf"""data-pipeline-step=\{{?["']{step}["']""", code), (
        f'the pipeline diagram must name the {step} step (data-pipeline-step="{step}", UI-10)'
    )
    key = f"home.pipeline.steps.{camel(step)}"
    assert key in translation_keys(HOME), f'the {step} step must be labelled by t("{key}") (UI-04)'


def test_the_pipeline_diagram_names_no_unknown_step() -> None:
    """Vérifie UI-10 : le schéma ne nomme aucune étape absente du registre du noyau — une
    étape inventée, ou survivante d'un renommage, décrirait un pipeline que le système
    n'exécute pas."""
    declared = set(re.findall(r"""data-pipeline-step=\{?["']([^"']+)["']""", source(HOME)))
    unknown = sorted(declared - set(pipeline_steps()))
    assert not unknown, f"the diagram names steps no registry knows (UI-10): {unknown}"


def test_the_home_screen_leads_to_each_demo_document() -> None:
    """Vérifie UI-10 : l'accueil donne accès aux documents de démonstration — un lien par
    document du catalogue, repérable par `data-demo`.

    Le nombre de documents n'est pas présupposé : OPEN-03 n'a pas encore tranché lesquels
    seront publiés, et le catalogue exporté est aujourd'hui vide."""
    code = source(HOME)
    assert "data-demo" in code, (
        "the home screen must offer a link per demo document, marked data-demo (UI-10)"
    )
    assert "home.demos.title" in translation_keys(HOME), (
        'the demo section must be titled by t("home.demos.title") (UI-10, UI-04)'
    )


def test_the_home_screen_announces_an_empty_demo_catalogue() -> None:
    """Vérifie UI-10 : quand aucune démonstration n'est publiée, l'accueil l'annonce dans
    une zone repérable (`data-demo-empty`) avec un message traduit, plutôt que d'afficher
    une section vide.

    Le catalogue **est** vide aujourd'hui (OPEN-03) : la vitrine d'un CV ne peut pas
    ressembler à un écran cassé en attendant que les trois documents soient choisis."""
    code = source(HOME)
    assert "data-demo-empty" in code, (
        "the home screen must announce an empty demo catalogue, in a region marked "
        "data-demo-empty (UI-10)"
    )
    assert "home.demos.empty" in translation_keys(HOME), (
        'the empty catalogue message must come from t("home.demos.empty") (UI-04)'
    )


# --- UI-10 : les deux liens de la vitrine --------------------------------------------


def test_the_front_declares_the_two_showcase_urls_in_one_module() -> None:
    """Vérifie UI-10 : les deux URL de la vitrine — dépôt GitHub et CV — sont déclarées
    dans un unique module de configuration du front, `web/src/site.ts`, qui exporte
    `REPO_URL` et `CV_URL` sous forme de chaînes (vides tant qu'elles sont inconnues).

    Un module plutôt qu'une chaîne dans le JSX : les deux adresses ne sont pas connues au
    moment où l'accueil est écrit, et une URL en dur dans un écran se cherche à la main le
    jour où elle change."""
    code = source(SITE)
    for name in ("REPO_URL", "CV_URL"):
        assert re.search(rf"export\s+const\s+{name}\s*(:[^=]*)?=", code), (
            f"web/src/site.ts must export {name} (UI-10)"
        )
    assert "fetch(" not in code and "apiClient" not in code, (
        "web/src/site.ts is a constants module: it must read nothing (UI-03)"
    )


def test_the_home_screen_receives_the_two_urls_rather_than_hardcoding_them() -> None:
    """Vérifie UI-10 : l'accueil reçoit les deux URL (`repoUrl`, `cvUrl`) et n'en écrit
    aucune en dur ; c'est `routes.tsx` qui les lui passe depuis `@/site`.

    L'écran reste ainsi une fonction de ses props, comme tous les autres (DEC-32) : c'est
    ce qui permet de vérifier par un test de rendu les deux cas — URL fournie, URL
    absente — sans toucher à un module global."""
    code = source(HOME)
    for prop in ("repoUrl", "cvUrl"):
        assert prop in code, f"Home must receive the {prop} prop (UI-10)"
    hardcoded = re.findall(r"https?://[^\s\"'`)]+", code)
    assert not hardcoded, f"Home.tsx must not hardcode a showcase URL (UI-10): {hardcoded}"

    routes = source(ROUTES)
    assert re.search(r"""from\s*["']@/site["']""", routes), (
        "routes.tsx must read REPO_URL and CV_URL from @/site and pass them to Home (UI-10)"
    )
    for name in ("REPO_URL", "CV_URL"):
        assert name in routes, f"routes.tsx must pass {name} to the home screen (UI-10)"


@pytest.mark.parametrize("link", ["repo", "cv"])
def test_the_home_screen_marks_each_showcase_link(link: str) -> None:
    """Vérifie UI-10 : le lien vers le dépôt GitHub et le lien vers le CV sont présents et
    repérables (`data-site-link="repo"`, `data-site-link="cv"`), avec un libellé traduit.

    Ils sont la raison d'être de la vitrine : la page sert à mener du projet au code et du
    projet à son auteur."""
    code = source(HOME)
    assert re.search(rf"""data-site-link=\{{?["']{link}["']""", code), (
        f'the home screen must offer a link marked data-site-link="{link}" (UI-10)'
    )
    key = f"home.links.{link}"
    assert key in translation_keys(HOME), f'the {link} link must be labelled by t("{key}") (UI-04)'


# --- UI-04 : les libellés de l'accueil viennent du fichier de traduction -------------


@pytest.mark.parametrize("key", sorted(home_translation_keys()))
def test_every_label_of_the_home_screen_exists_in_french(key: str) -> None:
    """Vérifie UI-10, UI-04 : chaque libellé de l'accueil est appelé par un `t("…")`
    littéral et sa clé existe dans `fr.json` — une clé absente s'afficherait brute
    (`home.pipeline.steps.tocVerify`) sur la première page du site."""
    assert key in translation_keys(HOME), f'Home.tsx must use t("{key}") (UI-04)'
    assert key in translations(), f"key missing from web/src/i18n/fr.json: {key} (UI-04)"


def test_the_home_screen_uses_no_templated_translation_key() -> None:
    """Vérifie UI-10, UI-04 : aucun appel ``t(`…${valeur}`)`` dans l'accueil. Un gabarit
    échappe à la garde des clés : une clé manquante ne se verrait qu'à l'exécution, sous la
    forme d'une clé brute affichée au visiteur."""
    assert not re.search(r"\bt\(\s*`", source(HOME)), (
        "a templated t(`…`) call escapes the key guard: write the keys in clear (UI-04)"
    )


# --- GEN-04 : aucune recherche dans le contenu ---------------------------------------
#
# Choix des motifs. GEN-04 interdit la recherche dans le **contenu**, pas les filtres sur
# les métadonnées qu'UI-11 exige : les motifs ne portent donc jamais sur le mot « filtre »
# ni sur les `<select data-filter="…">` de la bibliothèque. Ils visent ce qui ne peut être
# qu'une recherche plein texte : le type HTML `search`, le rôle ARIA `search`, une route
# de recherche, et les formulations françaises et anglaises de la recherche dans un texte.
# `test_the_forbidden_feature_detectors_flag_a_future_addition` garantit qu'ils mordent.

CONTENT_SEARCH = re.compile(
    r"""type=\{?["']search["']"""
    r"""|role=\{?["']search["']"""
    r"""|["'][^"'`]*/search\b"""
    # `full[-_]text` et non `full\s*text` : « w-full text-xs » est une classe Tailwind.
    r"""|\bfull[-_]text\b"""
    r"""|\bplein[\s-]texte\b"""
    r"""|\brecherche\s+(?:plein|dans\s+le)\b"""
    r"""|\brechercher\s+(?:dans|un\s+(?:mot|passage|extrait))\b""",
    re.IGNORECASE,
)


def test_the_interface_offers_no_search_in_the_content_of_the_documents() -> None:
    """Vérifie GEN-04 : l'interface ne propose aucune recherche dans le contenu des
    documents — ni champ `type="search"`, ni rôle ARIA `search`, ni appel à une route de
    recherche, ni libellé de recherche plein texte.

    Seuls les filtres sur les métadonnées d'UI-11 sont offerts : ils restreignent une liste
    de documents déjà connue, ils n'interrogent aucun texte."""
    found = offenders(CONTENT_SEARCH)
    assert not found, f"the interface must offer no full-text search (GEN-04): {found}"


def test_the_api_exposes_no_content_search_route() -> None:
    """Vérifie GEN-04 : aucune route de l'API n'offre de recherche dans le contenu. Le
    contrat lu est `web/openapi.json`, celui dont le client du front est généré (API-04) :
    une route de recherche y apparaîtrait avant d'apparaître dans un écran."""
    spec = json.loads(read(WEB / "openapi.json"))
    suspicious = sorted(
        path
        for path in spec["paths"]
        if re.search(r"search|full[_-]?text|/query\b", path, re.IGNORECASE)
    )
    assert not suspicious, f"the API must expose no content search route (GEN-04): {suspicious}"


def test_the_metadata_filters_of_the_library_are_not_mistaken_for_a_search() -> None:
    """Vérifie GEN-04, UI-11 : la garde ci-dessus laisse passer les filtres légitimes. La
    bibliothèque filtre bien par langue, statut, auteur, thème et niveau de droits, et
    aucun de ces filtres n'est signalé comme une recherche de contenu.

    Sans cette vérification, la garde GEN-04 pourrait être satisfaite en supprimant ce
    qu'UI-11 exige — l'inverse du but."""
    code = source(LIBRARY)
    assert "data-filter" in code, "the library must keep its metadata filters (UI-11)"
    # Les cinq critères sont écrits en clair dans la table des filtres (`name: "language"`),
    # le marqueur du `<select>` étant construit depuis cette table.
    for criterion in ("language", "state", "author", "theme", "rights"):
        assert re.search(rf"""name:\s*["']{criterion}["']""", code), (
            f"the library must keep its {criterion} metadata filter (UI-11)"
        )
    assert not CONTENT_SEARCH.search(code), (
        "the GEN-04 guard must not fire on the metadata filters of UI-11"
    )


# --- GEN-03 : aucune citation, aucun contenu pour un réseau social -------------------
#
# Choix des motifs. « partager » et « partagé » sont déjà le vocabulaire des profils de
# traduction partagés (ROLE-05) : les interdire signalerait une fonctionnalité existante et
# légitime. Les motifs visent donc les marqueurs propres d'une fonctionnalité qu'on
# ajouterait — un composant ou une route de citation, une intention de partage vers un
# réseau nommé, `navigator.share` — et, côté libellés, les formulations qui ne peuvent
# désigner que cela. `quoted` du lecteur de CSV n'est pas touché : `\bquote\b` s'arrête
# avant le `d`.

QUOTATION_OR_SOCIAL = re.compile(
    r"""\bcitations?\b"""
    # `(?-i:Quote)` reste sensible à la casse : il attrape un identifiant `QuoteCard` ou
    # `extractQuote` sans toucher au `quoted` du lecteur de CSV.
    r"""|\bquote\b|(?-i:Quote)|\bSocialCard\b|\bShareCard\b"""
    r"""|navigator\.share\b"""
    r"""|twitter\.com|x\.com/intent|facebook\.com/sharer|linkedin\.com/share|instagram\.com"""
    r"""|\br[ée]seaux?\s+sociaux?\b|\br[ée]seau\s+social\b""",
    re.IGNORECASE,
)


def test_the_interface_extracts_no_quotation_and_produces_nothing_for_a_social_network() -> None:
    """Vérifie GEN-03 : l'interface n'extrait aucune citation et ne produit rien qui soit
    destiné à un réseau social — ni composant de citation, ni carte à partager, ni
    intention de partage vers un réseau nommé.

    Le motif ignore volontairement « partager » et « partagé », déjà employés par les
    profils de traduction partagés (ROLE-05) : il ne vise que ce qui ne peut être qu'une
    citation ou une publication sociale."""
    found = offenders(QUOTATION_OR_SOCIAL)
    assert not found, f"the interface must offer no quotation nor social content (GEN-03): {found}"


# --- GEN-05 : aucune numérisation de documents papier -------------------------------
#
# Choix des motifs. Un document `scanned` — un PDF sans couche texte (P0-07) — et l'OCR qui
# le lit sont parfaitement légitimes : le système traite des PDF déjà numérisés. Les motifs
# ne mentionnent donc ni `ocr` ni `scanned`, mais le matériel et l'acte de numériser :
# « scanner », « numériser », « numérisation », le papier à numériser, et le protocole
# TWAIN d'un pilote de scanner. `numérique` et `numérotation` ne sont pas touchés : le motif
# exige la racine `numéris`.

PAPER_DIGITISATION = re.compile(
    r"""\bscanner\b|\bscanners\b|\bscan\b|\bscans\b"""
    r"""|num[ée]ris"""
    r"""|\btwain\b"""
    r"""|\bdocuments?\s+papier\b|\bpapier\s+[àa]\s+num[ée]ris""",
    re.IGNORECASE,
)


def test_the_interface_offers_no_digitisation_of_paper_documents() -> None:
    """Vérifie GEN-05 : l'interface ne gère pas la numérisation de documents papier — aucun
    scanner, aucune numérisation proposée au visiteur ou à l'utilisateur.

    Le motif épargne ce qui est légitime : un PDF `scanned` (P0-07) et l'OCR qui le lit
    sont le cœur du pipeline ; ce que GEN-05 refuse est de produire le PDF à partir du
    papier."""
    found = offenders(PAPER_DIGITISATION)
    assert not found, f"the interface must not handle paper digitisation (GEN-05): {found}"


def test_the_forbidden_feature_detectors_flag_a_future_addition() -> None:
    """Vérifie GEN-03, GEN-04, GEN-05 : les trois gardes ci-dessus mordent réellement. Un
    champ de recherche plein texte, une carte de citation pour un réseau social et un bouton
    de numérisation ajoutés demain sont bien détectés ; le vocabulaire déjà employé par
    l'interface — un profil « partagé », un PDF `scanned`, l'OCR, un champ numérique, la
    numérotation des pages, un CSV entre guillemets (`quoted`) — ne l'est pas.

    Sans cette vérification, trois tests qui n'assertent que des absences pourraient passer
    pour toujours sans rien garantir."""
    assert CONTENT_SEARCH.search('<input type="search" />')
    assert CONTENT_SEARCH.search('<div role="search">')
    assert CONTENT_SEARCH.search('apiClient.GET("/books/{slug}/search")')
    assert CONTENT_SEARCH.search('"Rechercher dans le document"')
    assert CONTENT_SEARCH.search('"Recherche plein texte"')
    assert CONTENT_SEARCH.search('placeholder="Full-text search"')

    assert QUOTATION_OR_SOCIAL.search('t("reader.extractQuote")')
    assert QUOTATION_OR_SOCIAL.search("<QuoteCard chunk={chunk} />")
    assert QUOTATION_OR_SOCIAL.search('"Extraire une citation"')
    assert QUOTATION_OR_SOCIAL.search("void navigator.share({ url })")
    assert QUOTATION_OR_SOCIAL.search('href="https://twitter.com/intent/tweet"')
    assert QUOTATION_OR_SOCIAL.search('"Publier sur les réseaux sociaux"')

    assert PAPER_DIGITISATION.search('<Button>{t("ingestion.scan")}</Button>')
    assert PAPER_DIGITISATION.search('"Numériser un document papier"')
    assert PAPER_DIGITISATION.search('"Lancer le scanner"')
    assert PAPER_DIGITISATION.search("const scan = () => driver.acquire()")

    # Le vocabulaire légitime ne doit déclencher aucune des trois gardes.
    for innocent in (
        '<option value="public_domain">{t("library.rights.publicDomain")}</option>',
        't("profiles.sharedFlag")',
        'DocType: "native" | "scanned" | "mixed"',
        "ocr_confidence: number | null;",
        'numericBranch: useful.type === "integer"',
        "// Le système de numérotation et la valeur numérique en sont dérivés",
        "let quoted = false;",
        'data-filter="author"',
    ):
        for guard, name in (
            (CONTENT_SEARCH, "GEN-04"),
            (QUOTATION_OR_SOCIAL, "GEN-03"),
            (PAPER_DIGITISATION, "GEN-05"),
        ):
            if name == "GEN-05" and "scanned" in innocent:
                # `scanned` est volontairement hors motif : c'est un PDF sans couche texte.
                assert guard.search(innocent) is None, innocent
                continue
            assert guard.search(innocent) is None, f"{name} fires on legitimate code: {innocent}"


# --- les tests de comportement, que ce fichier ne remplace pas -----------------------


def test_the_behaviour_tests_of_the_home_screen_exist() -> None:
    """Vérifie UI-10 : le rendu de l'accueil est couvert par des tests Vitest — un lien
    masqué faute d'URL, un catalogue vide qui annonce l'absence de démonstration, un lien
    par document publié : rien de cela ne se voit par lecture de code.

    Ces tests citent leurs exigences dans leur en-tête, mais `scripts/trace.py` ne les lit
    pas : d'où ce test, qui garantit leur existence."""
    code = read(HOME_TEST)
    assert "it(" in code or "test(" in code, "Home.test.tsx must contain at least one Vitest case"
    for marker in ("data-site-link", "data-demo", "data-pipeline-step"):
        assert marker in code, f"Home.test.tsx must exercise the {marker} marker it covers"
