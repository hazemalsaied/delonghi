"""Tests statiques de la fiche du document, de la couverture, de la traduction et des
profils de traduction (UI-13, UI-15, UI-17, UI-18).

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Les tests
Vitest, écrits en TypeScript, sont invisibles pour la traçabilité. Comme pour T-045
(`tests/unit/web/test_front_socle.py`) et T-046 (`tests/unit/web/test_reader.py`, dont
ce fichier reprend la méthode), la traçabilité des exigences du front passe donc par ce
fichier, qui inspecte **statiquement** les fichiers de `web/`.

Les tests de comportement — un champ de métadonnée qui s'édite et produit le corps du
PATCH, une barre par étape dans le graphique, les quatre rectifications de couverture,
un glossaire importé depuis un CSV — sont écrits en Vitest, à côté des écrans :

- `web/src/pages/Book.test.tsx`
- `web/src/pages/Cover.test.tsx`
- `web/src/pages/Translations.test.tsx`
- `web/src/pages/TranslationProfiles.test.tsx`
- `web/src/lib/glossaryCsv.test.ts`

Contraintes : aucun appel réseau (QA-06), aucun appel à `npm` ni à `node` — ces tests
tournent dans la CI Python, où la chaîne d'outils front n'est pas installée. On se
limite à de la lecture de fichiers, du JSON et des expressions régulières, et les
assertions portent sur du contenu, jamais sur un espacement exact.

Les outils de lecture sont partagés avec `test_front_socle.py` et `test_reader.py` par
`tests/unit/web/_front.py`, qui ne porte aucune assertion d'exigence.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from tests.unit.web._front import (
    SRC,
    WEB,
    read,
    strip_comments,
    translation_keys,
    translations,
    tsx_sources,
)

PAGES = SRC / "pages"

BOOK_PAGE = PAGES / "Book.tsx"
COVER_PAGE = PAGES / "Cover.tsx"
TRANSLATIONS_PAGE = PAGES / "Translations.tsx"
PROFILES_PAGE = PAGES / "TranslationProfiles.tsx"
GLOSSARY_CSV = SRC / "lib" / "glossaryCsv.ts"

TICKET_SCREENS = (BOOK_PAGE, COVER_PAGE, TRANSLATIONS_PAGE, PROFILES_PAGE)

DIR_AUTO = re.compile(r"""dir\s*=\s*(["']auto["']|\{\s*["']auto["']\s*\})""")
TEXT_IMPORT = re.compile(r"""from\s+["'](?:@/components/Text|\.{1,2}(?:/\w+)*/Text)["']""")
FETCH_CALL = re.compile(r"\bfetch\s*\(")


def source(path: Path) -> str:
    """Le code d'un fichier du front, commentaires retirés."""
    return strip_comments(read(path))


def data_layer() -> str:
    """Tout le code de la couche de données (`web/src/api/`, `web/src/hooks/`).

    Les écrans ne parlent jamais à l'API : les appels vivent ici, derrière le client
    généré. C'est donc ici qu'on cherche les routes du §12 que ce ticket consomme.
    """
    parts = [
        strip_comments(text)
        for path, text in tsx_sources().items()
        if path.is_relative_to(SRC / "api") or path.is_relative_to(SRC / "hooks")
    ]
    assert parts, "missing data layer: web/src/api/ or web/src/hooks/"
    return " ".join(parts)


def api_routes() -> dict[str, list[str]]:
    """Les routes de `web/openapi.json` et leurs méthodes, pour éviter d'exiger du front
    un appel à une route qui n'existe pas."""
    document = json.loads(read(WEB / "openapi.json"))
    return {path: sorted(item) for path, item in document["paths"].items()}


def assert_route_called(path: str, method: str) -> None:
    """La route existe dans l'OpenAPI committé et la couche de données l'appelle."""
    routes = api_routes()
    assert path in routes, f"route absent from web/openapi.json: {path}"
    assert method.lower() in routes[path], f"{path} has no {method.upper()}: {routes[path]}"

    layer = data_layer()
    assert path in layer, f"the data layer never calls {path} (§12)"
    call = re.compile(rf"{method.upper()}\(\s*[\"']{re.escape(path)}[\"']")
    assert call.search(layer), (
        f"{path} must be called with the generated client as "
        f'apiClient.{method.upper()}("{path}", …) (API-04)'
    )


# --- UI-13 : fiche du document, métadonnées éditables -------------------------------


def test_book_sheet_shows_explicit_and_implicit_metadata() -> None:
    """Vérifie UI-13 : la fiche `Book.tsx` affiche les deux familles de métadonnées du
    document, les explicites (`metadata_explicit`, P3) et les implicites
    (`metadata_implicit`, P10), telles que `GET /books/{slug}` les renvoie."""
    code = source(BOOK_PAGE)
    for field in ("metadata_explicit", "metadata_implicit"):
        assert re.search(rf"\b{field}\b", code), f"Book.tsx must read Book.{field} (UI-13)"


def test_book_sheet_shows_provenance_and_confidence_of_each_field() -> None:
    """Vérifie UI-13 : chaque métadonnée est affichée « avec provenance et confiance »,
    c'est-à-dire avec `Field.source` (`page:n`, `xmp`, `external:…`, `generated`,
    `manual`) et `Field.confidence`. Sans elles, une valeur devinée par un modèle et une
    valeur lue sur la page de titre seraient présentées à l'identique."""
    code = source(BOOK_PAGE)
    for field in ("source", "confidence"):
        assert re.search(rf"\b{field}\b", code), (
            f"Book.tsx must show Field.{field} of each metadata (UI-13, GEN-14)"
        )


def test_book_sheet_edits_metadata_through_the_patch_route() -> None:
    """Vérifie UI-13 : les métadonnées sont **éditables**, et l'édition passe par
    `PATCH /books/{slug}/metadata` (§12), appelé depuis la couche de données avec le
    client généré (API-04)."""
    assert_route_called("/books/{slug}/metadata", "patch")

    code = source(BOOK_PAGE)
    assert re.search(r"<(input|textarea|Input|Textarea)\b", code), (
        "Book.tsx must offer editable metadata controls (UI-13)"
    )


def test_the_metadata_patch_sends_bare_values_without_provenance() -> None:
    """Vérifie UI-13 : le corps du PATCH est un `MetadataPatch` — `{explicit, implicit}`
    de **valeurs nues**. La provenance `manual` est posée par la route (GEN-14, GEN-15),
    jamais envoyée par le client : un client qui l'enverrait pourrait se déclarer
    `extracted` et faire écraser une correction humaine."""
    layer = data_layer()
    assert "explicit" in layer and "implicit" in layer, (
        "the metadata mutation must send {explicit, implicit} (MetadataPatch, §12)"
    )
    for path in (BOOK_PAGE,):
        code = source(path)
        assert '"manual"' not in code and "'manual'" not in code, (
            f"{path.name} must not set the `manual` provenance itself (GEN-14)"
        )


def test_the_usage_ledger_is_shown_as_a_table_per_step_and_per_model() -> None:
    """Vérifie UI-13 : le registre de consommation est affiché en **tableau**, ventilé
    par étape (`UsageSummary.by_step`) et par modèle (`UsageSummary.by_model`) — un vrai
    `<table>` avec ses cellules, et non une liste de paragraphes."""
    code = source(BOOK_PAGE)
    assert "<table" in code, "the usage ledger must be rendered as an HTML <table> (UI-13)"
    assert re.search(r"<t[dh]\b", code), "the usage table must carry cells (<td>/<th>) (UI-13)"
    for field in ("by_step", "by_model"):
        assert re.search(rf"\b{field}\b", code), (
            f"the usage ledger must be broken down by UsageSummary.{field} (UI-13, USE-05)"
        )
    assert re.search(r"\bcost_usd\b", code), "the ledger shows the cost (USE-01, UI-13)"


def test_the_usage_ledger_is_also_shown_as_an_inline_svg_chart() -> None:
    """Vérifie UI-13 : le registre est aussi affiché en **graphique**. Aucune
    bibliothèque de graphiques n'est déclarée dans `web/package.json` et la
    spécification n'en prévoit aucune : le graphique est du SVG en ligne. Le test ne
    vérifie pas sa géométrie — les tests Vitest vérifient qu'une barre porte sa valeur,
    par étape et par modèle."""
    code = source(BOOK_PAGE)
    assert "<svg" in code, "the usage chart is inline SVG (UI-13)"
    assert re.search(r"<(rect|path|line|circle|g)\b", code), (
        "the inline SVG chart must draw something (bars, lines) (UI-13)"
    )

    dependencies = {
        **json.loads(read(WEB / "package.json")).get("dependencies", {}),
        **json.loads(read(WEB / "package.json")).get("devDependencies", {}),
    }
    charting = [name for name in dependencies if re.search(r"chart|recharts|d3|plotly", name)]
    assert not charting, (
        f"no charting library is planned by the spec: {charting} (declare it in an ADR first)"
    )


def test_the_usage_ledger_comes_from_the_usage_route_or_the_document() -> None:
    """Vérifie UI-13 : les totaux affichés sont ceux du registre réel — soit
    `GET /books/{slug}/usage` (§12, agrégation de USE-05), soit le `usage_summary` que
    `GET /books/{slug}` porte déjà. L'écran ne recalcule rien."""
    routes = api_routes()
    assert "get" in routes.get("/books/{slug}/usage", []), (
        "GET /books/{slug}/usage is expected in web/openapi.json (§12)"
    )
    layer = data_layer()
    code = source(BOOK_PAGE)
    assert "/books/{slug}/usage" in layer or "usage_summary" in code + layer, (
        "the sheet must read the aggregated ledger (GET /books/{slug}/usage or "
        "Book.usage_summary), not compute it (UI-13)"
    )


# --- UI-15 : couverture, galerie des vignettes et quatre rectifications -------------


def test_cover_screen_shows_the_thumbnails_of_the_preanalysis() -> None:
    """Vérifie UI-15 : l'écran de couverture affiche la **galerie des vignettes de P1**
    — le champ `thumbnail` de chaque page de `01_preanalysis/pages.json`
    (`AnalyzedPage`), servi par URL signée (NFR-20), et non des pages re-rendues."""
    code = source(COVER_PAGE)
    assert re.search(r"\bthumbnail\b", code), (
        "Cover.tsx must show AnalyzedPage.thumbnail of each analyzed page (UI-15)"
    )
    assert "<img" in code, "the gallery shows images (UI-15)"

    layer = data_layer()
    assert "01_preanalysis" in layer or "pages.json" in layer, (
        "the thumbnails come from 01_preanalysis/pages.json, loaded by signed URL (NFR-20)"
    )


COVER_OPERATIONS = ("select_page", "crop", "upload", "isbn")


@pytest.mark.parametrize("operation", COVER_OPERATIONS)
def test_cover_screen_offers_each_rectification(operation: str) -> None:
    """Vérifie UI-15 : les quatre rectifications de l'exigence sont offertes —
    sélection d'une autre page, recadrage, téléversement, récupération par ISBN. Elles
    sont le même appel `POST /books/{slug}/cover`, distingué par
    `CoverRectification.operation` (valeurs de `CoverOperation`, P2-04)."""
    code = source(COVER_PAGE)
    assert re.search(rf"[\"']{operation}[\"']", code), (
        f"Cover.tsx must offer the {operation!r} rectification (UI-15, P2-04)"
    )

    enum = json.loads(read(WEB / "openapi.json"))["components"]["schemas"]["CoverOperation"]["enum"]
    assert operation in enum, f"{operation} is not a CoverOperation: {enum}"


def test_cover_rectifications_go_through_the_cover_route() -> None:
    """Vérifie UI-15 : la rectification est envoyée à `POST /books/{slug}/cover` (§12)
    depuis la couche de données, avec le client généré (API-04)."""
    assert_route_called("/books/{slug}/cover", "post")


def test_the_crop_is_expressed_as_fractions_of_the_page() -> None:
    """Vérifie UI-15 : le recadrage envoie une `CropBox` — `left`, `top`, `right`,
    `bottom` en **fractions** de la largeur et de la hauteur de la page, entre 0 et 1.
    Une boîte en pixels dépendrait de la résolution de rendu de la vignette, donc du
    client."""
    code = source(COVER_PAGE)
    for side in ("left", "top", "right", "bottom"):
        assert re.search(rf"\b{side}\b", code), f"the crop box needs its {side} edge (UI-15)"

    box = json.loads(read(WEB / "openapi.json"))["components"]["schemas"]["CropBox"]
    for side, schema in box["properties"].items():
        assert (schema["minimum"], schema["maximum"]) == (0.0, 1.0), (
            f"CropBox.{side} must stay a fraction of the page: {schema}"
        )


def test_the_cover_upload_uses_the_signed_upload_route() -> None:
    """Vérifie UI-15 : le téléversement d'une couverture passe par `POST /uploads`, qui
    renvoie une URL signée (`UploadResponse.signed_url`) ; la rectification ne porte
    ensuite que l'`upload_uri` obtenue. L'API ne reçoit jamais les octets de l'image."""
    assert_route_called("/uploads", "post")
    layer = data_layer()
    assert "upload_uri" in layer, (
        "the cover rectification carries UploadResponse.upload_uri (UI-15, NFR-20)"
    )
    code = source(COVER_PAGE)
    assert re.search(r"\bupload_uri\b", code), (
        "Cover.tsx must send the upload_uri, not the file itself (UI-15)"
    )


def test_the_cover_screen_is_reachable_for_any_document_by_its_slug() -> None:
    """Vérifie UI-15 : l'écran est atteignable « pour chaque document, y compris issu
    d'un batch » (P2-07) — par une route adressée par le seul `slug`, sans rien qui
    dépende du mode d'ingestion. Un écran accessible depuis le seul détail d'un job One
    Shot laisserait les documents d'un batch sans rectification."""
    routes = source(SRC / "routes.tsx")
    assert re.search(r"books/:slug/cover", routes), (
        "the cover screen must be routed on /books/:slug/cover (UI-15, P2-07)"
    )
    code = source(COVER_PAGE)
    assert not re.search(r"\bbatch", code, flags=re.IGNORECASE), (
        "nothing in the cover screen may depend on the ingestion mode (P2-07)"
    )


# --- UI-17 : traduction d'un nœud, affichage des traductions et des écarts ----------


def test_translation_screen_selects_a_node_a_language_and_a_profile() -> None:
    """Vérifie UI-17 : l'écran de traduction permet de choisir un **nœud** de la
    structure (`Book.structure`, P7), une **langue cible** et un **profil**, les trois
    champs du corps `TranslationRequest` (`node_id`, `target_lang`, `profile_id`)."""
    code = source(TRANSLATIONS_PAGE)
    assert re.search(r"\bstructure\b", code), (
        "the nodes offered come from Book.structure (UI-17, P7-04)"
    )
    for field in ("node_id", "target_lang", "profile_id"):
        assert re.search(rf"\b{field}\b", code), (
            f"the translation request needs {field} (TranslationRequest, UI-17)"
        )


def test_translation_launch_and_reading_go_through_the_translation_routes() -> None:
    """Vérifie UI-17 : le lancement passe par `POST /books/{slug}/translations` et la
    lecture par `GET /books/{slug}/translations?lang=` (§12), tous deux appelés depuis la
    couche de données."""
    assert_route_called("/books/{slug}/translations", "post")
    assert_route_called("/books/{slug}/translations", "get")

    layer = data_layer()
    assert re.search(r"\blang\b", layer), (
        "the translations are read for a target language (?lang=, §12)"
    )


def test_translation_screen_shows_the_issues_of_each_translation() -> None:
    """Vérifie UI-17 : les **écarts** sont affichés — `Translation.issues`, chaque écart
    avec son `code` et son `detail` (glossaire non respecté, forme originale absente,
    P11-06). Une traduction présentée sans ses écarts serait prise pour relue."""
    code = source(TRANSLATIONS_PAGE)
    assert re.search(r"\bissues\b", code), "Translations.tsx must show Translation.issues (UI-17)"
    for field in ("code", "detail"):
        assert re.search(rf"\b{field}\b", code), (
            f"each issue is shown with its {field} (TranslationIssue.{field}, UI-17)"
        )


def test_translations_are_marked_as_generated_content() -> None:
    """Vérifie UI-17, UI-05 : une traduction est produite par un modèle, donc
    visuellement identifiée comme contenu généré — par le composant `GeneratedBadge`
    déjà en place (T-045)."""
    code = source(TRANSLATIONS_PAGE)
    assert "GeneratedBadge" in code, (
        "a translation is generated content and must carry the badge (UI-05)"
    )


# --- UI-18 : profils de traduction, consignes, glossaire CSV, partage --------------


PROFILE_FIELDS = ("instructions", "glossary", "model", "shared")


@pytest.mark.parametrize("field", PROFILE_FIELDS)
def test_profile_screen_edits_every_field_of_the_requirement(field: str) -> None:
    """Vérifie UI-18 : l'écran des profils permet d'éditer les quatre éléments de
    l'exigence — consignes (`instructions`), glossaire (`glossary`), modèle (`model`) et
    partage (`shared`), champs de `TranslationProfile` (P11-04)."""
    code = source(PROFILES_PAGE)
    assert re.search(rf"\b{field}\b", code), (
        f"TranslationProfiles.tsx must edit TranslationProfile.{field} (UI-18)"
    )


def test_profile_screen_uses_the_whole_crud_of_translation_profiles() -> None:
    """Vérifie UI-18 : la **création** et la **modification** passent par le CRUD de
    `/translation-profiles` (§12) — `POST` pour créer (`ProfileCreate`), `PATCH` pour
    modifier (`ProfileUpdate`) —, appelés depuis la couche de données."""
    assert_route_called("/translation-profiles", "get")
    assert_route_called("/translation-profiles", "post")
    assert_route_called("/translation-profiles/{profile_id}", "patch")


def test_the_glossary_is_imported_and_exported_as_csv() -> None:
    """Vérifie UI-18 : le glossaire s'**importe et s'exporte en CSV**. La conversion vit
    dans un module à part (`web/src/lib/glossaryCsv.ts`), testé pour lui-même en Vitest :
    l'écran n'a pas à analyser du CSV à la main, et le format reste vérifiable dans les
    deux sens (écriture puis relecture)."""
    helper = source(GLOSSARY_CSV)
    for name in ("glossaryToCsv", "glossaryFromCsv"):
        assert re.search(rf"export\s+(function|const)\s+{name}\b", helper), (
            f"web/src/lib/glossaryCsv.ts must export {name} (UI-18)"
        )
    for field in ("source_term", "source_lang", "target_term", "target_lang", "note"):
        assert field in helper, f"the CSV must carry GlossaryEntry.{field} (UI-18)"

    code = source(PROFILES_PAGE)
    assert "glossaryToCsv" in code and "glossaryFromCsv" in code, (
        "TranslationProfiles.tsx must offer both directions, import and export (UI-18)"
    )
    assert re.search(r"""type\s*=\s*["']file["']""", code), (
        "the CSV import reads a file chosen by the user (UI-18)"
    )
    assert re.search(r"text/csv", code), "the export produces a CSV download (UI-18)"


# --- règles communes aux écrans du ticket ------------------------------------------


@pytest.mark.parametrize("path", [p.name for p in TICKET_SCREENS])
def test_the_screens_never_call_the_api_nor_fetch_directly(path: str) -> None:
    """Vérifie UI-13, UI-15, UI-17, UI-18 : aucun des quatre écrans n'appelle `apiClient`
    ni `fetch` — ils reçoivent leurs données en props et remontent leurs écritures par
    rappel. C'est ce qui rend les tests Vitest possibles sans réseau (QA-06), et la
    précondition d'UI-03 : T-051 pourra servir un écran au `viewer` depuis un JSON
    statique en ne changeant que la couche de données."""
    code = source(PAGES / path)
    assert "apiClient" not in code, f"{path} must receive its data from a hook, not call the API"
    assert not FETCH_CALL.search(code), (
        f"{path} must not call fetch: the API client is generated (API-04)"
    )


@pytest.mark.parametrize("path", [p.name for p in TICKET_SCREENS])
def test_the_screens_show_document_text_through_the_text_container(path: str) -> None:
    """Vérifie UI-13, UI-15, UI-17, UI-18 : ces écrans affichent du texte venu du
    document (titre, auteurs, thèmes, titres de nœuds, traductions, termes du glossaire),
    qui peut être arabe ou mêler plusieurs écritures : ils passent donc par le conteneur
    `components/Text.tsx` ou portent `dir="auto"` (NFR-ML-04)."""
    code = source(PAGES / path)
    assert TEXT_IMPORT.search(code) or DIR_AUTO.search(code), (
        f'{path} must display document text through <Text> or carry dir="auto" (NFR-ML-04)'
    )


@pytest.mark.parametrize("path", [p.name for p in TICKET_SCREENS])
def test_every_label_of_the_screens_comes_from_the_translation_file(path: str) -> None:
    """Vérifie UI-13, UI-15, UI-17, UI-18, UI-04 : chaque écran tire ses libellés de
    `fr.json` par `t("…")`, et toutes les clés qu'il utilise y existent — un libellé
    manquant s'afficherait sous forme de clé brute."""
    keys = translation_keys(PAGES / path)
    assert keys, f"{path} must take its labels from the translation file (UI-04)"
    known = set(translations())
    assert keys <= known, f"{path}: keys missing from fr.json: {sorted(keys - known)}"


SCREEN_ROUTES = {
    # La fiche ne peut pas occuper `/books/:slug`, déjà pris par le lecteur (UI-12) :
    # elle vit sous un segment propre, dont le nom exact reste libre.
    "Book": r"books/:slug/(document|fiche|sheet|metadata|info|overview)",
    "Cover": r"books/:slug/cover",
    "Translations": r"books/:slug/translations",
    "TranslationProfiles": r"translation-profiles",
}


@pytest.mark.parametrize(("screen", "pattern"), sorted(SCREEN_ROUTES.items()))
def test_each_screen_of_the_ticket_has_its_own_url(screen: str, pattern: str) -> None:
    """Vérifie UI-13, UI-15, UI-17, UI-18, UI-01 : chacun des quatre écrans du §16.2 est
    atteignable par une URL propre, déclarée dans `web/src/routes.tsx` — la fiche et la
    couverture d'un document par son `slug`, les profils de traduction hors document."""
    routes = source(SRC / "routes.tsx")
    assert f"<{screen}" in routes, f"{screen} is not mounted by any route (UI-01)"
    assert re.search(pattern, routes), f"{screen} must be routed on a path matching {pattern!r}"


@pytest.mark.parametrize(
    "path",
    [
        "pages/Book.tsx",
        "pages/Cover.tsx",
        "pages/Translations.tsx",
        "pages/TranslationProfiles.tsx",
        "lib/glossaryCsv.ts",
    ],
)
def test_the_files_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-13, UI-15, UI-17, UI-18 : les quatre écrans du ticket et le module de
    conversion CSV du glossaire sont en place."""
    code = source(SRC / path)
    assert code.strip(), f"{path} must not be an empty placeholder"


@pytest.mark.parametrize(
    "path",
    [
        "pages/Book.test.tsx",
        "pages/Cover.test.tsx",
        "pages/Translations.test.tsx",
        "pages/TranslationProfiles.test.tsx",
        "lib/glossaryCsv.test.ts",
    ],
)
def test_the_behaviour_tests_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-13, UI-15, UI-17, UI-18 : le comportement de ces écrans est couvert par
    des tests Vitest, que ce fichier ne peut pas remplacer — un champ qui s'édite et
    produit le bon corps de PATCH, une barre de graphique par étape, les quatre
    rectifications de couverture, un glossaire relu depuis un CSV : rien de tout cela ne
    se vérifie par lecture de code. Ces tests citent leurs exigences dans leur en-tête
    de fichier, mais `scripts/trace.py` ne les lit pas : d'où ce test, qui garantit au
    moins leur existence."""
    code = read(SRC / path)
    assert "it(" in code or "test(" in code, f"{path} must contain at least one Vitest case"
