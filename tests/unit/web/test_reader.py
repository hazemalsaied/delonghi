"""Tests statiques de la bibliothèque, du lecteur et des éléments de page (UI-11, UI-12,
UI-23, NFR-ML-04).

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Les tests
Vitest, écrits en TypeScript, sont invisibles pour la traçabilité. Comme pour T-045
(`tests/unit/web/test_front_socle.py`, dont ce fichier reprend la méthode), la
traçabilité des exigences du front passe donc par ce fichier, qui inspecte
**statiquement** les fichiers de `web/`.

Les tests de comportement (une carte par document, un filtre qui réduit la liste, la
synchronisation des deux panneaux, un tableau rendu en `<table>`, un texte arabe) sont
écrits en Vitest, à côté des composants :

- `web/src/pages/Library.test.tsx`
- `web/src/pages/Reader.test.tsx`
- `web/src/components/reader/PageElements.test.tsx`
- `web/src/components/Text.test.tsx`

Contraintes : aucun appel réseau (QA-06), aucun appel à `npm` ni à `node` — ces tests
tournent dans la CI Python, où la chaîne d'outils front n'est pas installée. On se
limite à de la lecture de fichiers, du JSON et des expressions régulières, et les
assertions portent sur du contenu, jamais sur un espacement exact.

Les outils de lecture sont partagés avec `test_front_socle.py` par
`tests/unit/web/_front.py`, qui ne porte aucune assertion d'exigence.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from tests.unit.web._front import (
    ROOT,
    SRC,
    WEB,
    hosting_config,
    package_json,
    read,
    sources_matching,
    strip_comments,
    translation_keys,
    translations,
    tsx_sources,
)

PAGES = SRC / "pages"
READER_DIR = SRC / "components" / "reader"

LIBRARY_PAGE = PAGES / "Library.tsx"
READER_PAGE = PAGES / "Reader.tsx"
PDF_PANE = READER_DIR / "PdfPane.tsx"
TEXT_PANE = READER_DIR / "TextPane.tsx"
SIDE_PANEL = READER_DIR / "SidePanel.tsx"
PAGE_ELEMENTS = READER_DIR / "PageElements.tsx"
TEXT_CONTAINER = SRC / "components" / "Text.tsx"


def jsx_props(source: str, tag: str) -> str:
    """Les attributs passés au composant `tag` partout où il est monté.

    Concatène les attributs de chaque occurrence `<Tag …>` ou `<Tag … />` : il suffit
    d'y chercher un identifiant pour savoir ce que le composant reçoit.
    """
    found = re.findall(rf"<{tag}\b([^<>]*?)/?>", source, flags=re.DOTALL)
    return " ".join(found)


def distinct_assignment(candidates: dict[str, set[str]]) -> dict[str, str] | None:
    """Une clé *distincte* par concept, s'il en existe une (couplage maximal).

    Sans cette distinction, une clé unique comme `reader.summaryPlan` satisferait à la
    fois « plan de résumés » et « résumés » : l'exigence demande sept entrées, pas une
    clé qui ressemble à sept.
    """
    owner: dict[str, str] = {}  # clé -> concept

    def assign(concept: str, seen: set[str]) -> bool:
        for key in sorted(candidates[concept]):
            if key in seen:
                continue
            seen.add(key)
            if key not in owner or assign(owner[key], seen):
                owner[key] = concept
                return True
        return False

    for concept in candidates:
        if not assign(concept, set()):
            return None
    return {concept: key for key, concept in owner.items()}


def missing_concepts(concepts: dict[str, str], keys: set[str]) -> list[str]:
    """Les concepts auxquels aucune clé de traduction *distincte* ne correspond."""
    candidates = {
        name: {key for key in keys if re.search(pattern, key, flags=re.IGNORECASE)}
        for name, pattern in concepts.items()
    }
    empty = sorted(name for name, matches in candidates.items() if not matches)
    if empty:
        return empty
    return [] if distinct_assignment(candidates) is not None else sorted(concepts)


# --- UI-11 : bibliothèque, grille des couvertures et cinq filtres --------------------

# Les cinq filtres de UI-11, repérés par un motif sur le **nom de la clé i18n** de leur
# libellé : on refuse de reconnaître un filtre à une chaîne française écrite en dur, et
# on n'impose pas pour autant un nom de clé exact.
LIBRARY_FILTERS = {
    "language": r"lang",
    "state": r"state|status|statut",
    "author": r"author|auteur",
    "theme": r"theme|topic|subject",
    "rights": r"rights|droits",
}


def test_library_page_shows_a_grid_of_covers() -> None:
    """Vérifie UI-11 : la page `Library.tsx` existe et sa grille affiche la couverture
    de chaque document — la vignette `cover.thumb_uri` du modèle `Book`, pas l'image
    pleine résolution, qui n'est pas faite pour une grille."""
    source = strip_comments(read(LIBRARY_PAGE))
    assert "thumb_uri" in source, "the library grid must show cover.thumb_uri (UI-11)"
    assert re.search(r"\bgrid\b", source), (
        "UI-11 asks for a grid of covers: a grid layout class is expected in Library.tsx"
    )


def test_library_offers_the_five_required_filters() -> None:
    """Vérifie UI-11, UI-04 : la bibliothèque propose les cinq filtres de l'exigence
    (langue, statut, auteur, thème, niveau de droits). Chaque filtre est reconnu à la
    clé i18n *distincte* de son libellé, et cette clé existe dans `fr.json`."""
    paths = sorted(sources_matching("library"))
    assert LIBRARY_PAGE in paths, f"missing front-end file: {LIBRARY_PAGE.relative_to(ROOT)}"
    keys = translation_keys(*paths)
    missing = missing_concepts(LIBRARY_FILTERS, keys)
    assert not missing, f"library filters with no distinct i18n label key: {missing} (UI-11)"

    known = set(translations())
    assert keys <= known, f"library translation keys missing from fr.json: {sorted(keys - known)}"


# Champ du modèle `Book` (typé par le schéma OpenAPI généré) dont chaque filtre se sert.
# `author` et `theme` ne sont pas des champs propres : ils vivent dans les métadonnées.
LIBRARY_FILTER_FIELDS = {
    "language": (r"\bmain_language\b", r"\blanguages\b"),
    "state": (r"\bstate\b",),
    "rights": (r"\brights_level\b",),
    "author": (r"\bmetadata_explicit\b", r"\bauthors?\b"),
    "theme": (r"\bmetadata_implicit\b", r"\bthemes?\b"),
}


def test_library_filters_read_the_fields_of_the_book_model() -> None:
    """Vérifie UI-11 : chaque filtre s'appuie sur les données réelles de `GET /books`
    — les champs du modèle `Book` (`main_language`, `state`, `rights_level`,
    `metadata_explicit`, `metadata_implicit`) — et non sur une chaîne en dur."""
    source = " ".join(strip_comments(text) for text in sources_matching("library").values())
    missing = [
        name
        for name, patterns in LIBRARY_FILTER_FIELDS.items()
        if not any(re.search(pattern, source) for pattern in patterns)
    ]
    assert not missing, f"library filters not reading any Book field: {missing} (UI-11)"


# --- UI-12 : lecteur côte à côte, synchronisé par page, et panneau latéral -----------


def test_reader_mounts_the_pdf_and_text_panes_side_by_side() -> None:
    """Vérifie UI-12 : la page `Reader.tsx` monte les deux panneaux du lecteur, le PDF
    original (`PdfPane`) et le contenu extrait (`TextPane`)."""
    source = strip_comments(read(READER_PAGE))
    for tag in ("PdfPane", "TextPane"):
        assert f"<{tag}" in source, f"Reader.tsx must mount <{tag} …> (UI-12)"
    read(PDF_PANE)
    read(TEXT_PANE)


PAGE_STATE = re.compile(r"const\s*\[\s*(\w*[Pp]age\w*)\s*,\s*set\w+\s*\]\s*=\s*useState")


def test_reader_shares_one_current_page_state_between_both_panes() -> None:
    """Vérifie UI-12 : les deux panneaux sont synchronisés par page parce qu'ils lisent
    la **même** valeur — un unique état de page courante, détenu par `Reader.tsx` et
    passé aux deux composants. Deux états séparés, un par panneau, laisseraient les
    panneaux dériver l'un de l'autre."""
    source = strip_comments(read(READER_PAGE))
    states = PAGE_STATE.findall(source)
    assert len(states) <= 1, f"the reader must hold a single current-page state, found: {states}"

    pdf_props = jsx_props(source, "PdfPane")
    text_props = jsx_props(source, "TextPane")
    shared = {
        name
        for name in re.findall(r"\b\w*[Pp]age\w*\b", pdf_props)
        if re.search(rf"\b{re.escape(name)}\b", text_props)
    }
    assert shared, (
        "the same current-page value must be passed to <PdfPane> and <TextPane> "
        f"(UI-12); PdfPane got {pdf_props.split()!r}, TextPane got {text_props.split()!r}"
    )
    if states:
        assert states[0] in shared, (
            f"the shared value must be the reader's page state {states[0]!r}, not a copy"
        )

    # Un panneau qui détiendrait son propre état de page ignorerait celui du lecteur.
    for pane in (PDF_PANE, TEXT_PANE):
        own = PAGE_STATE.findall(strip_comments(read(pane)))
        assert not own, f"{pane.name} must receive the current page in props, not own it: {own}"


def test_pdf_pane_renders_the_original_pdf_with_pdfjs() -> None:
    """Vérifie UI-12 : le panneau de gauche affiche le PDF original rendu par `pdf.js`
    (paquet `pdfjs-dist`, déjà déclaré en dépendance par T-045), et non une image
    pré-calculée."""
    source = read(PDF_PANE)
    assert "pdfjs-dist" in source, "PdfPane must render the PDF through pdfjs-dist (UI-12)"
    assert "pdfjs-dist" in package_json().get("dependencies", {})


def test_text_pane_shows_the_extracted_text_of_the_current_page() -> None:
    """Vérifie UI-12 : le panneau de droite affiche le contenu extrait de la page
    courante, c'est-à-dire le `text` de la ligne de `pages.jsonl` (modèle `PageText`)
    correspondant à cette page."""
    source = strip_comments(read(TEXT_PANE))
    assert re.search(r"\btext\b", source), "TextPane must display PageText.text (UI-12)"


# Les sept entrées du panneau latéral de UI-12, reconnues à la clé i18n de leur libellé.
SIDE_PANEL_ENTRIES = {
    "toc": r"toc|table.?of.?contents|tdm|sommaire",
    "structure": r"structure",
    "summary_plan": r"plan",
    "summaries": r"summar|resume|résumé",
    "metadata": r"metadata|metadonnees|métadonnées",
    "translations": r"translation|traduction",
    "chunks": r"chunk",
}


def test_side_panel_exposes_the_seven_required_entries() -> None:
    """Vérifie UI-12, UI-04 : le panneau latéral expose les sept entrées de l'exigence
    (TDM, structure, plan de résumés, résumés, métadonnées, traductions, chunks),
    chacune avec sa propre clé de traduction présente dans `fr.json`."""
    keys = translation_keys(SIDE_PANEL)
    missing = missing_concepts(SIDE_PANEL_ENTRIES, keys)
    assert not missing, f"side-panel entries with no distinct i18n label key: {missing} (UI-12)"

    known = set(translations())
    assert keys <= known, f"side-panel keys missing from fr.json: {sorted(keys - known)}"


SIDE_PANEL_FIELDS = (
    "toc",
    "structure",
    "summary_plan",
    "summaries",
    "metadata_explicit",
    "metadata_implicit",
    "translations",
    "chunk",
)


def test_side_panel_reads_the_book_fields_behind_each_entry() -> None:
    """Vérifie UI-12 : les entrées du panneau latéral sont alimentées par les champs du
    document (`toc`, `structure`, `summary_plan`, `summaries`, `metadata_*`,
    `translations`, chunks), tels que `GET /books/{slug}` les renvoie."""
    source = strip_comments(read(SIDE_PANEL))
    missing = [field for field in SIDE_PANEL_FIELDS if not re.search(rf"\b{field}\b", source)]
    assert not missing, f"side-panel entries not reading their Book field: {missing} (UI-12)"


def test_the_reader_is_reachable_by_slug_through_the_router() -> None:
    """Vérifie UI-11, UI-12 : la bibliothèque et le lecteur sont deux écrans routés —
    `/library` et `/books/:slug` — ce qui rend une URL de lecteur partageable."""
    routes = strip_comments(read(SRC / "routes.tsx"))
    assert "react-router" in routes, "routes.tsx must use react-router"
    assert "/library" in routes, "the library must be routed on /library (UI-11)"
    assert re.search(r"books/:slug", routes), "the reader must be routed on /books/:slug (UI-12)"
    assert "react-router-dom" in package_json().get("dependencies", {}), (
        "react-router-dom is expected in web/package.json dependencies"
    )


# --- UI-23 : notes, images, tableaux et figures, par page ---------------------------

ELEMENT_KINDS = ("footnote", "image", "table", "figure")


@pytest.mark.parametrize("kind", ELEMENT_KINDS)
def test_page_elements_handles_every_element_kind(kind: str) -> None:
    """Vérifie UI-23 : `PageElements.tsx` traite les quatre genres d'éléments de page de
    l'exigence, reconnus par le discriminant `kind` du modèle `Element` (`footnote`,
    `image`, `table`, `figure`)."""
    source = strip_comments(read(PAGE_ELEMENTS))
    assert re.search(rf"[\"']{kind}[\"']", source), (
        f"PageElements.tsx must handle the {kind!r} element kind (UI-23)"
    )


def test_page_elements_shows_the_captions() -> None:
    """Vérifie UI-23 : les éléments sont affichés « avec leurs légendes » — le champ
    `caption` de `ImageElement` et de `TableElement` est rendu."""
    source = strip_comments(read(PAGE_ELEMENTS))
    assert re.search(r"\bcaption\b", source), (
        "PageElements.tsx must render element captions (UI-23)"
    )


def test_a_footnote_shows_its_call_marker_and_its_text() -> None:
    """Vérifie UI-23 : une note de bas de page est affichée avec son appel (`call`) et
    son texte (`text`), les deux champs de `FootnoteElement` qui la rendent lisible."""
    source = strip_comments(read(PAGE_ELEMENTS))
    for field in ("call", "text"):
        assert re.search(rf"\b{field}\b", source), (
            f"a footnote must show its {field} (FootnoteElement.{field}, UI-23)"
        )


def test_a_table_element_is_rendered_as_a_structured_table() -> None:
    """Vérifie UI-23 : un tableau a un « rendu structuré » — un vrai `<table>` avec ses
    cellules (`TableElement.cells`), pas le texte brut des cellules mis à la suite ni
    l'image du tableau."""
    sources = {
        path.name: strip_comments(text)
        for path, text in tsx_sources().items()
        if path.is_relative_to(READER_DIR)
    }
    assert sources, f"missing reader components: {READER_DIR.relative_to(ROOT)}"
    joined = " ".join(sources.values())
    assert "<table" in joined, "a table element must be rendered as an HTML <table> (UI-23)"
    assert re.search(r"<t[dh]\b", joined), "the <table> must carry cells (<td>/<th>) (UI-23)"
    assert re.search(r"\bcells\b", joined), "the cells come from TableElement.cells (UI-23)"
    assert re.search(r"\b(row_span|col_span|rowSpan|colSpan)\b", joined), (
        "merged cells are part of the table structure (TableCell.row_span/col_span, UI-23)"
    )


# --- NFR-ML-04 : `dir="auto"` sur les conteneurs de texte ---------------------------

DIR_AUTO = re.compile(r"""dir\s*=\s*(["']auto["']|\{\s*["']auto["']\s*\})""")

# Accès à un champ qui porte du texte **venu du document** : texte de page, légende,
# résumé, traduction, chunk, titre de TDM ou de nœud de structure. C'est ce texte-là
# qui peut être arabe ou mêler plusieurs écritures, donc celui que NFR-ML-04 vise.
DOCUMENT_TEXT_ACCESS = re.compile(
    r"\.(text|text_with_titles|caption|title|summary|translated_title|label)\b"
)
TEXT_IMPORT = re.compile(r"""from\s+["'](?:@/components/Text|\.{1,2}(?:/\w+)*/Text)["']""")


def test_the_text_container_carries_dir_auto() -> None:
    """Vérifie NFR-ML-04 : le conteneur de texte `components/Text.tsx` porte
    `dir="auto"`, ce qui fait rendre de droite à gauche un contenu arabe et traite
    correctement un contenu mêlant plusieurs écritures (le navigateur décide du sens au
    premier caractère fort de chaque conteneur)."""
    assert DIR_AUTO.search(read(TEXT_CONTAINER)), (
        'web/src/components/Text.tsx must carry dir="auto" (NFR-ML-04)'
    )


def test_every_component_showing_document_text_goes_through_the_text_container() -> None:
    """Vérifie NFR-ML-04 : règle générale, et non vérification d'un fichier — tout
    composant qui affiche du texte venu du document (texte de page, titre de TDM,
    résumé, traduction, légende, chunk) passe par `components/Text.tsx` ou porte
    lui-même `dir="auto"`. Sans cette règle, un seul écran oublié suffit à afficher de
    l'arabe de gauche à droite.

    Portée du test : il repère un composant « qui affiche du texte du document » à
    l'accès à un champ de contenu (`.text`, `.caption`, `.title`, `.summary`…) dans un
    `.tsx` de `web/src/`. Ce qu'il **ne** voit pas : un texte passé par une variable
    intermédiaire sans accès de champ, un texte reçu en prop sous un nom quelconque
    (`children`), un conteneur parent qui porterait `dir="auto"` pour ses descendants
    (le test l'exige sur le composant lui-même, ce qui est plus strict), et surtout le
    rendu réel : que `dir="auto"` produise le bon sens d'écriture n'est vérifiable
    qu'en Vitest (`web/src/components/Text.test.tsx`) ou dans un navigateur."""
    offenders = []
    for path, text in tsx_sources().items():
        if path.suffix != ".tsx" or path == TEXT_CONTAINER:
            continue
        source = strip_comments(text)
        if not DOCUMENT_TEXT_ACCESS.search(source):
            continue
        if TEXT_IMPORT.search(source) or DIR_AUTO.search(source):
            continue
        offenders.append(path.relative_to(WEB).as_posix())
    assert not offenders, (
        "components showing document text without the Text container nor "
        f'dir="auto" (NFR-ML-04): {offenders}'
    )


def test_the_reader_components_use_the_text_container() -> None:
    """Vérifie NFR-ML-04 : les trois endroits du lecteur qui affichent du texte du
    document — le contenu extrait de la page, le panneau latéral (TDM, résumés,
    traductions, chunks) et les éléments de page (légendes, notes) — utilisent bien le
    conteneur `Text`."""
    for path in (TEXT_PANE, SIDE_PANEL, PAGE_ELEMENTS):
        source = strip_comments(read(path))
        assert TEXT_IMPORT.search(source) or DIR_AUTO.search(source), (
            f'{path.name} must display document text through <Text> or carry dir="auto"'
        )


# --- Les écrans ne parlent pas directement à l'API (précondition de UI-03) ---------

API_CLIENT_USE = re.compile(r"\bapiClient\b")
DATA_LAYER = ("src/api/", "src/hooks/")


def test_no_screen_calls_the_api_client_directly() -> None:
    """Vérifie UI-11, UI-12 : aucun écran de `web/src/pages/` ni composant de
    `web/src/components/` n'appelle `apiClient` directement — la bibliothèque et le
    lecteur reçoivent leurs données de hooks (`web/src/api/` ou `web/src/hooks/`).

    Cette séparation est la **précondition** d'UI-03 et de NFR-03, que T-051 devra
    vérifier pour de bon : il pourra alors alimenter les écrans accessibles au `viewer`
    par des JSON statiques, sans appel à l'API, en ne changeant que la couche de
    données. On ne cite pas ici ces deux identifiants : les documents de démonstration
    n'existent pas encore, et les marquer « testée » serait trompeur."""
    offenders = sorted(
        path.relative_to(WEB).as_posix()
        for path, text in tsx_sources().items()
        if path.is_relative_to(PAGES) or path.is_relative_to(SRC / "components")
        if API_CLIENT_USE.search(strip_comments(text))
    )
    assert not offenders, (
        "screens must read their data through a hook of src/api or src/hooks, "
        f"never through apiClient directly (UI-03, NFR-03): {offenders}"
    )


def test_the_data_hooks_live_in_the_data_layer() -> None:
    """Vérifie UI-11, UI-12 : la couche de données existe bel et bien — `apiClient` est
    utilisé dans `web/src/api/` ou `web/src/hooks/`, sinon le test précédent passerait à
    vide (des écrans sans aucune donnée)."""
    users = sorted(
        path.relative_to(WEB).as_posix()
        for path, text in tsx_sources().items()
        if API_CLIENT_USE.search(strip_comments(text))
        and path.relative_to(SRC).as_posix() != "api/client.ts"
    )
    assert users, "no data hook uses apiClient: the screens would have no data at all"
    misplaced = [path for path in users if not any(layer in path for layer in DATA_LAYER)]
    assert not misplaced, f"data access must live in src/api or src/hooks: {misplaced}"


# --- Réécriture `/api` vers Cloud Run (point tranché du ticket) ---------------------


def test_firebase_hosting_rewrites_the_api_to_cloud_run_before_the_single_page_fallback() -> None:
    """Vérifie UI-12, UI-11 : en production, `/api/**` est servi par une réécriture
    Firebase Hosting vers le service Cloud Run `delonghi-api`, et cette règle **précède**
    la réécriture `**` → `/index.html`.

    L'ordre fait tout : Firebase applique la première règle qui correspond, donc une
    règle `/api/**` placée après la monopage ne serait jamais atteinte et un appel à
    l'API recevrait `index.html` avec un code 200 — du HTML là où du JSON est attendu.
    C'est le point tranché par T-046 : base relative conservée, aucune configuration
    CORS. La bibliothèque (UI-11) et le lecteur (UI-12) sont les premiers écrans qui
    appellent l'API, donc les premiers que ce défaut casserait."""
    rewrites = hosting_config().get("rewrites", [])
    sources = [rule.get("source") for rule in rewrites]

    api_rules = [rule for rule in rewrites if rule.get("source") == "/api/**"]
    assert api_rules, f"a `/api/**` rewrite to Cloud Run is required, got sources {sources}"
    api_rule = api_rules[0]

    run = api_rule.get("run")
    assert isinstance(run, dict), f"`/api/**` must be rewritten to Cloud Run (`run`): {api_rule}"
    assert run.get("serviceId") == "delonghi-api", (
        f"the API service is `delonghi-api` (infra/modules/run): {run}"
    )
    assert str(run.get("region", "")).strip(), "the Cloud Run region must be set explicitly"
    assert "destination" not in api_rule, (
        "`/api/**` must not be served by the single-page application"
    )

    assert "**" in sources, "the `**` single-page rewrite must remain (UI-02)"
    assert sources.index("/api/**") < sources.index("**"), (
        "the `/api/**` rewrite must come before the `**` fallback: Firebase applies the "
        f"first matching rule, got {sources}"
    )


# --- Anti-dérive des types d'artefacts (UI-12, UI-23) -------------------------------
#
# Le lecteur ne lit pas que l'API : il charge des artefacts par URL signée
# (`pages.jsonl`, les chunks). Ces objets n'apparaissent dans aucune route, donc pas
# dans `web/openapi.json` : leurs schémas sont exportés à part, depuis les modèles
# Pydantic, comme `scripts/export_openapi.py` le fait pour l'API.

ARTIFACT_SCHEMAS = WEB / "artifacts.openapi.json"
EXPORT_SCRIPT = ROOT / "scripts" / "export_artifact_schemas.py"
REQUIRED_SCHEMAS = ("PageText", "Chunk", "FootnoteElement", "ImageElement", "TableElement")


def export_artifact_schemas_module() -> Any:
    import scripts.export_artifact_schemas as module

    return module


def test_artifact_schema_export_script_builds_the_schemas_offline() -> None:
    """Vérifie UI-12, UI-23 : un script dédié écrit dans `web/artifacts.openapi.json` les
    schémas des artefacts lus par le lecteur — `PageText` (le texte extrait page par
    page), `Chunk`, et les éléments de page (note, image/figure, tableau). Il les
    construit depuis les modèles Pydantic, sans réseau (QA-06)."""
    source = read(EXPORT_SCRIPT)
    for forbidden in ("httpx", "requests", "urllib", "TestClient", "uvicorn"):
        assert forbidden not in source, f"the export must not go through the network ({forbidden})"
    assert "artifacts.openapi.json" in source.replace("\\", "/")

    document = export_artifact_schemas_module().build_artifact_schemas()
    assert document["openapi"].startswith("3."), "a valid OpenAPI document is expected"
    schemas = document["components"]["schemas"]
    missing = [name for name in REQUIRED_SCHEMAS if name not in schemas]
    assert not missing, f"missing artifact schemas: {missing}"
    assert "elements" in schemas["PageText"]["properties"], (
        "PageText must expose its per-page elements (UI-23)"
    )


def test_committed_artifact_schemas_match_the_models() -> None:
    """Vérifie UI-12, UI-23 : le fichier `web/artifacts.openapi.json` committé est
    identique à ce que les modèles Pydantic produisent aujourd'hui. Sinon les types
    TypeScript des artefacts dérivent silencieusement des données réellement écrites par
    le pipeline, et le lecteur lit des champs qui n'existent plus.

    Pour corriger un échec : `uv run python scripts/export_artifact_schemas.py` puis,
    dans `web/`, `npm run gen:api` pour régénérer `web/src/api/artifacts.d.ts`, et
    committer les deux fichiers."""
    committed = json.loads(read(ARTIFACT_SCHEMAS))
    current = export_artifact_schemas_module().build_artifact_schemas()
    assert committed == current, (
        "web/artifacts.openapi.json is stale: run "
        "`uv run python scripts/export_artifact_schemas.py` and `npm run gen:api` in web/, "
        "then commit both files"
    )


def test_npm_script_generates_the_artifact_types() -> None:
    """Vérifie UI-12, UI-23 : le script npm `gen:api` génère aussi les types des
    artefacts, depuis `web/artifacts.openapi.json` vers `web/src/api/artifacts.d.ts`
    (le test ne lance pas npm)."""
    command = package_json().get("scripts", {}).get("gen:api", "")
    assert "artifacts.openapi.json" in command, (
        f"`gen:api` must also generate the artifact types: {command!r}"
    )
    assert "artifacts.d.ts" in command, (
        f"the artifact types go to src/api/artifacts.d.ts: {command}"
    )


def test_generated_artifact_types_are_marked_as_generated() -> None:
    """Vérifie UI-12, UI-23 : `web/src/api/artifacts.d.ts` porte en tête l'en-tête de
    fichier généré écrit par `openapi-typescript` (« auto-generated […] do not make
    direct changes to the file »), qui dit de ne pas l'éditer à la main — toute ligne
    ajoutée serait effacée à la régénération suivante."""
    header = "\n".join(read(SRC / "api" / "artifacts.d.ts").splitlines()[:8]).lower()
    assert "generated" in header or "généré" in header, header
    warnings = ("do not edit", "do not make direct changes", "ne pas", "à la main")
    assert any(warning in header for warning in warnings), header


def test_the_artifact_loader_is_typed_by_the_generated_schemas() -> None:
    """Vérifie UI-12, UI-23 : `web/src/api/artifactFiles.ts` charge les artefacts par leur
    URL signée (`GET /books/{slug}/artifacts`, NFR-20) et les type par les schémas
    générés — le texte extrait est du JSONL, une ligne par page, donc décodé ligne par
    ligne.

    Le chargeur ne peut pas s'appeler `artifacts.ts` : TypeScript résout `./artifacts`
    vers le `.ts` avant le `.d.ts`, donc un module de ce nom rendrait les types générés
    inatteignables."""
    source = strip_comments(read(SRC / "api" / "artifactFiles.ts"))
    assert re.search(r"""from\s+["']\./artifacts(\.d)?["']|artifacts\.d""", source), (
        "web/src/api/artifactFiles.ts must import the generated artifact types"
    )
    assert "signed_url" in source, "artifacts are fetched through their signed URL (NFR-20)"
    assert "JSON.parse" in source, "the JSONL lines of pages.jsonl must be decoded"


# --- présence des fichiers du ticket ------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "routes.tsx",
        "pages/Library.tsx",
        "pages/Reader.tsx",
        "components/Text.tsx",
        "components/reader/PdfPane.tsx",
        "components/reader/TextPane.tsx",
        "components/reader/SidePanel.tsx",
        "components/reader/PageElements.tsx",
        "api/artifactFiles.ts",
    ],
)
def test_the_screens_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-11, UI-12, UI-23 : les écrans et composants de la bibliothèque et du
    lecteur sont en place."""
    read(SRC / path)


@pytest.mark.parametrize(
    "path",
    [
        "pages/Library.test.tsx",
        "pages/Reader.test.tsx",
        "components/reader/PageElements.test.tsx",
        "components/Text.test.tsx",
    ],
)
def test_the_behaviour_tests_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-11, UI-12, UI-23, NFR-ML-04 : le comportement de ces écrans est
    couvert par des tests Vitest, que ce fichier ne peut pas remplacer — une liste
    filtrée, deux panneaux synchronisés, un tableau rendu avec ses cellules et un texte
    arabe ne se vérifient qu'au rendu. Ces tests citent leurs exigences dans leur
    en-tête de fichier, mais `scripts/trace.py` ne les lit pas : d'où ce test, qui
    garantit au moins leur existence."""
    source = read(SRC / path)
    assert "it(" in source or "test(" in source, f"{path} must contain at least one Vitest case"
