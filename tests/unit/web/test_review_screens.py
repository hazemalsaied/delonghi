"""Tests statiques de la correction de la TDM, de l'éditeur de plan et de l'écran de
revue et validation (UI-14, UI-16, UI-22).

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Les tests
Vitest, écrits en TypeScript, sont invisibles pour la traçabilité. Comme pour T-045
(`test_front_socle.py`), T-046 (`test_reader.py`) et T-047 (`test_document_screens.py`,
dont ce fichier reprend la méthode), la traçabilité des exigences du front passe donc
par ce fichier, qui inspecte **statiquement** les fichiers de `web/`.

Les tests de comportement — une entrée de TDM mise en évidence, un zoom sur l'image
d'une page, deux unités fusionnées en une, une unité scindée au bon nœud, le corps
envoyé à `POST /books/{slug}/validate` — sont écrits en Vitest, à côté des composants :

- `web/src/components/toc/TocEditor.test.tsx`
- `web/src/components/plan/PlanEditor.test.tsx`
- `web/src/pages/Review.test.tsx`

**Périmètre.** UI-22 est couverte ici pour un **document seul**. Sa seconde moitié — la
liste des documents en attente d'un batch, la sélection multiple et la validation
groupée (SEQ-10) — est reportée à T-060 : aucune route du §12 ne permet de lister les
documents d'un batch (`batch_id` n'existe que sur `IngestionJob`). Aucun test de ce
fichier ne porte donc sur un `BatchReview`, et UI-22 apparaît comme « testée » dans la
traçabilité alors qu'une partie ne l'est pas : c'est dit dans `docs/tasks/T-048.md`.

Contraintes : aucun appel réseau (QA-06), aucun appel à `npm` ni à `node` — ces tests
tournent dans la CI Python, où la chaîne d'outils front n'est pas installée. On se
limite à de la lecture de fichiers, du JSON et des expressions régulières, et les
assertions portent sur du contenu, jamais sur un espacement exact.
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

REVIEW_PAGE = PAGES / "Review.tsx"
TOC_EDITOR = SRC / "components" / "toc" / "TocEditor.tsx"
PLAN_EDITOR = SRC / "components" / "plan" / "PlanEditor.tsx"
PDF_PANE = SRC / "components" / "reader" / "PdfPane.tsx"

TICKET_FILES = (TOC_EDITOR, PLAN_EDITOR, REVIEW_PAGE)

DIR_AUTO = re.compile(r"""dir\s*=\s*(["']auto["']|\{\s*["']auto["']\s*\})""")
TEXT_IMPORT = re.compile(r"""from\s+["'](?:@/components/Text|\.{1,2}(?:/\w+)*/Text)["']""")
FETCH_CALL = re.compile(r"\bfetch\s*\(")


def source(path: Path) -> str:
    """Le code d'un fichier du front, commentaires retirés."""
    return strip_comments(read(path))


def data_layer_files() -> dict[Path, str]:
    """Le code de la couche de données (`web/src/api/`, `web/src/hooks/`), par fichier.

    Les écrans et les composants ne parlent jamais à l'API : les appels vivent ici,
    derrière le client généré. C'est donc ici qu'on cherche les routes du §12 que ce
    ticket consomme.
    """
    files = {
        path: strip_comments(text)
        for path, text in tsx_sources().items()
        if path.is_relative_to(SRC / "api") or path.is_relative_to(SRC / "hooks")
    }
    assert files, "missing data layer: web/src/api/ or web/src/hooks/"
    return files


def data_layer() -> str:
    return " ".join(data_layer_files().values())


def api_routes() -> dict[str, list[str]]:
    """Les routes de `web/openapi.json` et leurs méthodes, pour éviter d'exiger du front
    un appel à une route qui n'existe pas."""
    document = json.loads(read(WEB / "openapi.json"))
    return {path: sorted(item) for path, item in document["paths"].items()}


def schema(name: str) -> dict[str, object]:
    """Un schéma de `web/openapi.json` — le contrat que le client généré impose."""
    schemas = json.loads(read(WEB / "openapi.json"))["components"]["schemas"]
    assert name in schemas, f"schema absent from web/openapi.json: {name}"
    return dict(schemas[name])


def assert_route_called(path: str, method: str) -> str:
    """La route existe dans l'OpenAPI committé et la couche de données l'appelle.

    Renvoie le code du module qui l'appelle, pour les tests qui veulent vérifier ce qui
    entoure l'appel (l'invalidation du cache, par exemple).
    """
    routes = api_routes()
    assert path in routes, f"route absent from web/openapi.json: {path}"
    assert method.lower() in routes[path], f"{path} has no {method.upper()}: {routes[path]}"

    call = re.compile(rf"{method.upper()}\(\s*[\"']{re.escape(path)}[\"']")
    callers = [text for text in data_layer_files().values() if call.search(text)]
    assert path in data_layer(), f"the data layer never calls {path} (§12)"
    assert callers, (
        f"{path} must be called with the generated client as "
        f'apiClient.{method.upper()}("{path}", …) (API-04)'
    )
    return callers[0]


# --- UI-14 : correction de la TDM ---------------------------------------------------


def test_toc_editor_shows_the_page_images_of_the_table_of_contents() -> None:
    """Vérifie UI-14 : les images des pages classées `toc` sont affichées à côté de la
    TDM éditable. Elles viennent du champ `page_images` de `GET /books/{slug}/toc`
    (`TocPageImage.signed_url`, NFR-20) : ce sont les pages rendues par P4, pas les
    vignettes de P1, qui sont dimensionnées pour reconnaître une page et non pour lire
    une ligne de table des matières."""
    code = source(TOC_EDITOR)
    assert re.search(r"\bpage_images\b|\bpageImages\b", code), (
        "TocEditor must receive the page_images of GET /books/{slug}/toc (UI-14)"
    )
    assert re.search(r"\bsigned_url\b", code), (
        "the page images are addressed by their signed URL (TocPageImage.signed_url, NFR-20)"
    )
    assert "<img" in code, "the table-of-contents pages are shown as images (UI-14)"


def test_toc_editor_offers_a_zoom_on_the_page_images() -> None:
    """Vérifie UI-14 : les images des pages de TDM sont affichées **avec zoom** — sans
    lui, une page de table des matières rendue à la largeur d'une colonne est illisible,
    ce qui est exactement ce que l'exigence demande d'éviter. Le facteur appliqué est
    porté par `data-zoom`, que les tests Vitest font varier."""
    code = source(TOC_EDITOR)
    assert re.search(r"\bdata-zoom\b", code), (
        "TocEditor must expose the applied zoom factor as data-zoom (UI-14)"
    )
    assert re.search(r"data-toc-zoom-(in|out)", code), (
        "TocEditor must offer zoom controls (data-toc-zoom-in / data-toc-zoom-out) (UI-14)"
    )


TOC_EDITABLE_FIELDS = ("title", "level", "declared_page_raw", "pdf_page")


@pytest.mark.parametrize("field", TOC_EDITABLE_FIELDS)
def test_toc_editor_edits_the_four_fields_of_an_entry(field: str) -> None:
    """Vérifie UI-14 : la TDM est éditable sur les quatre champs que l'exigence nomme —
    titre, niveau, numéro déclaré (`declared_page_raw`, la page telle qu'imprimée) et
    page PDF (`pdf_page`).

    Portée : contrat statique — le champ est présent et éditable. Que la saisie
    produise le bon corps de `PUT /toc` est vérifié par `TocEditor.test.tsx`."""
    code = source(TOC_EDITOR)
    assert re.search(rf"\b{field}\b", code), f"TocEditor must edit TocEntry.{field} (UI-14)"
    assert re.search(r"<(input|select|Input)\b", code), (
        "the table of contents must be editable, not only displayed (UI-14)"
    )


ATTENTION_STATUSES = ("shifted", "fuzzy", "missing")


@pytest.mark.parametrize("status", ATTENTION_STATUSES)
def test_toc_editor_highlights_the_three_uncertain_statuses(status: str) -> None:
    """Vérifie UI-14, P6-06 : les entrées `shifted`, `fuzzy` et `missing` sont mises en
    évidence. Les quatre valeurs de `TocEntryStatus` sont `verified`, `shifted`, `fuzzy`
    et `missing` : seule la première ne demande rien à l'humain, et une interface qui
    présenterait les quatre à l'identique ferait valider une TDM fausse d'un clic."""
    code = source(TOC_EDITOR)
    assert re.search(rf"[\"']{status}[\"']", code), (
        f"TocEditor must single out the {status!r} entries (UI-14, P6-06)"
    )
    enum = schema("TocEntryStatus")["enum"]
    assert status in enum, f"{status} is not a TocEntryStatus: {enum}"


def test_toc_statuses_are_labelled_by_literal_translation_keys() -> None:
    """Vérifie UI-14, UI-04 : le libellé de chaque statut vient de `fr.json` par un appel
    littéral `t("…")`, et non d'un gabarit `t(`toc.status.${s}`)`. Un gabarit échappe à
    la garde des clés : la clé manquante ne serait vue qu'à l'exécution, sous forme de
    clé brute affichée. `Library.tsx` procède de même pour les états d'un document."""
    keys = translation_keys(TOC_EDITOR)
    known = set(translations())
    assert keys <= known, f"TocEditor: keys missing from fr.json: {sorted(keys - known)}"
    labels = [key for key in keys if re.search(r"verified|shifted|fuzzy|missing", key)]
    assert len(labels) == 4, (
        'the four TocEntryStatus values must each have a literal t("…") label, '
        f"written in clear rather than templated: {sorted(labels)} (UI-04, P6-06)"
    )


def test_toc_editor_opens_the_pdf_page_of_an_entry_with_the_pdf_pane() -> None:
    """Vérifie UI-14 : « accès à la page PDF de chaque entrée » passe par `PdfPane`, qui
    rend une page arbitraire du PDF source par son numéro. Aucune image n'est
    pré-calculée pour une page quelconque : les rendus de P4 ne couvrent que les pages de
    la table des matières, et les vignettes de P1 ne sont pas lisibles. Un composant qui
    chercherait une image pour la page 312 n'afficherait donc rien."""
    code = source(TOC_EDITOR)
    assert "PdfPane" in code, (
        "TocEditor must open the PDF page of an entry through PdfPane (UI-14, UI-01)"
    )
    assert re.search(r"\bpdfUrl\b|\burl\b", code), "PdfPane needs the URL of the source PDF (UI-14)"
    pane = source(PDF_PANE)
    assert re.search(r"\bpage\b", pane), "PdfPane renders an arbitrary page by its number"


def test_the_toc_correction_goes_through_the_put_route() -> None:
    """Vérifie UI-14 : l'action de validation de la TDM envoie la table corrigée à
    `PUT /books/{slug}/toc` (§12, corps `TocReplacement` : `{entries}`), appelé depuis la
    couche de données avec le client généré (API-04)."""
    assert_route_called("/books/{slug}/toc", "get")
    caller = assert_route_called("/books/{slug}/toc", "put")
    assert re.search(r"\bentries\b", caller), (
        "the body of PUT /books/{slug}/toc is a TocReplacement: {entries} (UI-14)"
    )


def test_the_toc_correction_invalidates_the_document_it_reruns() -> None:
    """Vérifie UI-14, SEQ-06 : une correction de la TDM relance P7 et P8 et remet le
    document à `awaiting_validation`. L'interface doit donc relire le document et ses
    artefacts après l'écriture — sinon l'écran continuerait d'afficher la structure et le
    plan construits sur l'ancienne table, c'est-à-dire exactement ce que la relance
    invalide."""
    caller = assert_route_called("/books/{slug}/toc", "put")
    assert "invalidateQueries" in caller, (
        "the toc mutation must invalidate the document and its artifacts (SEQ-06)"
    )


FORBIDDEN_IN_TOC_INPUT = ("source", "match_score", "matched_text")


@pytest.mark.parametrize("field", FORBIDDEN_IN_TOC_INPUT)
def test_the_toc_input_contract_refuses_provenance_and_scores(field: str) -> None:
    """Vérifie UI-14, P6-06, GEN-14 : `TocEntryInput` n'accepte ni `source`, ni
    `match_score`, ni `matched_text`. Les deux derniers sont les mesures de P6, que seul
    P6 peut produire ; la provenance est posée par le noyau, et un client capable de
    l'envoyer pourrait faire passer une entrée tapée à la main pour une entrée extraite.
    Le test fixe le contrat ; les tests Vitest vérifient que le corps envoyé ne les
    porte pas, alors même que les entrées reçues, elles, les portent."""
    properties = schema("TocEntryInput")["properties"]
    assert isinstance(properties, dict)
    assert field not in properties, (
        f"TocEntryInput must not accept {field}: it is the core's to set (UI-14, GEN-14)"
    )
    entry = schema("TocEntry")["properties"]
    assert isinstance(entry, dict)
    assert field in entry, f"sanity check: TocEntry does carry {field} (P6-06)"


# --- UI-16 : éditeur du plan de résumés ---------------------------------------------


PLAN_UNIT_FIELDS = ("title", "nodes", "tokens", "rationale")


@pytest.mark.parametrize("field", PLAN_UNIT_FIELDS)
def test_plan_editor_shows_the_four_fields_of_each_unit(field: str) -> None:
    """Vérifie UI-16, P8-03 : chaque unité est affichée avec son titre, ses nœuds
    (`nodes`), sa taille (`tokens`) et sa justification (`rationale`). Sans les nœuds et
    la taille, une fusion est décidée à l'aveugle ; sans la justification, le choix du
    modèle n'est pas discutable.

    Portée : contrat statique — le champ est lu par le composant. Son rendu et son
    édition sont vérifiés par `PlanEditor.test.tsx`."""
    code = source(PLAN_EDITOR)
    assert re.search(rf"\b{field}\b", code), f"PlanEditor must show SummaryUnit.{field} (UI-16)"


PLAN_OPERATIONS = ("merge", "split", "save")


@pytest.mark.parametrize("operation", PLAN_OPERATIONS)
def test_plan_editor_offers_merge_split_and_validation(operation: str) -> None:
    """Vérifie UI-16, P8-08 : le plan est modifiable — fusion, scission, renommage — et
    validable. Le renommage est l'édition du titre d'une unité, vérifiée par
    `test_plan_editor_shows_the_four_fields_of_each_unit` et par les tests Vitest ; la
    fusion, la scission et l'enregistrement sont des commandes propres."""
    code = source(PLAN_EDITOR)
    assert re.search(rf"data-plan-{operation}\b", code), (
        f"PlanEditor must offer the {operation} control (data-plan-{operation}) (UI-16)"
    )


def test_the_plan_revision_goes_through_the_put_route() -> None:
    """Vérifie UI-16, P8-08 : l'enregistrement passe par
    `PUT /books/{slug}/summary-plan` (§12, corps `PlanReplacement` :
    `{plan: {strategy, rationale, units, levels}}`), appelé depuis la couche de données
    avec le client généré (API-04)."""
    assert_route_called("/books/{slug}/summary-plan", "get")
    caller = assert_route_called("/books/{slug}/summary-plan", "put")
    for field in ("strategy", "rationale", "units", "levels"):
        assert re.search(rf"\b{field}\b", caller) or re.search(
            rf"\b{field}\b", source(PLAN_EDITOR)
        ), f"the revised plan must carry {field} (PlanInput, P8-07)"


def test_an_invalid_plan_is_refused_by_the_server_and_the_gap_is_shown() -> None:
    """Vérifie UI-16, P8-05, P8-08 : un plan révisé à la main est **refusé** s'il viole
    un invariant (`INVALID_SUMMARY_PLAN`), jamais réparé — une réparation jetterait
    silencieusement les fusions que la personne vient de faire. L'écart doit donc être
    **affiché** : le refus remonte avec son code (API-05) et l'éditeur le rend."""
    caller = assert_route_called("/books/{slug}/summary-plan", "put")
    assert "INVALID_SUMMARY_PLAN" in caller, (
        "the plan mutation must surface the refusal code INVALID_SUMMARY_PLAN (API-05, P8-05)"
    )
    code = source(PLAN_EDITOR)
    assert re.search(r"data-plan-error\b", code), (
        "PlanEditor must display the refusal and the invariant violations (UI-16, P8-05)"
    )


def test_the_plan_input_contract_refuses_provenance() -> None:
    """Vérifie UI-16, P8-08 : `PlanInput` n'accepte pas `source`. La provenance `manual`
    d'un plan révisé est posée par la route, et c'est elle qui protège la révision d'une
    prochaine passe automatique (GEN-15)."""
    properties = schema("PlanInput")["properties"]
    assert isinstance(properties, dict)
    for field in ("source", "corrected", "generated_by"):
        assert field not in properties, (
            f"PlanInput must not accept {field}: the core sets it (P8-08, GEN-14)"
        )


def test_the_generated_plan_and_toc_are_identified_as_generated_content() -> None:
    """Vérifie UI-14, UI-16, UI-05 : un plan de résumés est proposé par un modèle (P8-04)
    et une TDM vérifiée est rédigée par un modèle puis appariée par P6 (ADR-008) : les
    deux sont des contenus générés, et doivent être identifiés comme tels par le
    composant `GeneratedBadge` déjà en place (T-045). Sans cela une entrée `fuzzy` et une
    entrée corrigée à la main se présenteraient de la même façon."""
    for path in (TOC_EDITOR, PLAN_EDITOR):
        assert "GeneratedBadge" in source(path), (
            f"{path.name} shows model-produced content and must carry the badge (UI-05)"
        )


# --- UI-22 : revue et validation d'un document ---------------------------------------


def test_review_screen_shows_the_quality_alerts_with_their_code_and_message() -> None:
    """Vérifie UI-22, SEQ-09 : l'écran de revue affiche les alertes de qualité du
    document (`Book.validation.alerts`, `QualityAlert{code, message}`). Ce sont elles qui
    rendent la revue obligatoire quel que soit `review_gate` : les masquer reviendrait à
    faire valider un document dont on cache qu'il est douteux."""
    code = source(REVIEW_PAGE)
    assert re.search(r"\balerts\b", code), "Review.tsx must show Book.validation.alerts (UI-22)"
    for field in ("code", "message"):
        assert re.search(rf"\b{field}\b", code), (
            f"each alert is shown with its {field} (QualityAlert.{field}, UI-22)"
        )
    properties = schema("QualityAlert")["properties"]
    assert isinstance(properties, dict)
    assert set(properties) == {"code", "message"}, f"QualityAlert changed shape: {properties}"


def test_review_screen_changes_the_document_kind() -> None:
    """Vérifie UI-22, P3-10 : le type de document est **modifiable** pendant la revue
    (`book` / `article`), par `PATCH /books/{slug}/document-kind`. C'est la correction la
    plus lourde de la revue : `article` → `book` relance P4 à P8, et l'inverse saute P4
    et P6."""
    code = source(REVIEW_PAGE)
    assert re.search(r"\bdocument_kind\b", code), (
        "Review.tsx must show and change Book.document_kind (UI-22)"
    )
    enum = schema("DocumentKind")["enum"]
    assert isinstance(enum, list)
    for kind in enum:
        assert re.search(rf"[\"']{kind}[\"']", code), (
            f"the review must offer the {kind!r} document kind (UI-22, P3-08)"
        )
    assert_route_called("/books/{slug}/document-kind", "patch")


def test_review_screen_shows_the_metadata_of_the_document() -> None:
    """Vérifie UI-22 : la revue affiche les métadonnées du document — c'est l'un des deux
    seuls objets que la validation d'un article porte (SEQ-03), et le seul moyen de voir
    qu'un titre a été deviné sur la mauvaise page avant de lancer la génération."""
    code = source(REVIEW_PAGE)
    assert re.search(r"\bmetadata_explicit\b", code), (
        "Review.tsx must show Book.metadata_explicit (UI-22)"
    )


def test_review_screen_reuses_the_toc_and_plan_components() -> None:
    """Vérifie UI-22, UI-14, UI-16, UI-01 : la revue montre « la TDM (écran UI-14) » et
    « le plan de résumés (écran UI-16) ». Ces deux écrans sont donc des composants
    réutilisables, montés à la fois dans la revue et sur leur propre URL — dupliquer leur
    rendu dans `Review.tsx` ferait deux éditeurs à maintenir, dont un seul serait
    corrigé."""
    code = source(REVIEW_PAGE)
    for component in ("TocEditor", "PlanEditor"):
        assert f"<{component}" in code, (
            f"Review.tsx must mount {component}, not duplicate it (UI-22, UI-14, UI-16)"
        )
    for path in (TOC_EDITOR, PLAN_EDITOR):
        assert "Review" not in source(path), (
            f"{path.name} must not depend on the review screen: it also lives on its own URL"
        )


def test_review_screen_shows_the_low_confidence_pages_with_their_image() -> None:
    """Vérifie UI-22, P5-08 : les pages à faible confiance sont listées **avec leur
    image**. Elles viennent du condensé de revue (`ReviewSummary.low_confidence_pages`,
    `GET /books/{slug}/review`) ; leur image est rendue par `PdfPane` depuis le PDF
    source, puisqu'aucune image n'est pré-calculée pour une page quelconque. Approuver
    une extraction en cachant quelles pages sont les moins sûres est précisément ce que
    P5-08 interdit."""
    properties = schema("ReviewSummary")["properties"]
    assert isinstance(properties, dict)
    assert "low_confidence_pages" in properties, (
        "ReviewSummary must report the low-confidence pages (UI-22, P5-08)"
    )
    assert_route_called("/books/{slug}/review", "get")

    code = source(REVIEW_PAGE)
    assert re.search(r"low_confidence_pages|lowConfidencePages", code), (
        "Review.tsx must list the low-confidence pages (UI-22)"
    )
    assert "PdfPane" in code, (
        "the image of a low-confidence page is rendered by PdfPane from the source PDF (UI-22)"
    )


def test_review_screen_validates_and_starts_the_generation() -> None:
    """Vérifie UI-22, SEQ-05, SEQ-07 : l'action « Valider et lancer la génération » passe
    par `POST /books/{slug}/validate` (corps `{changed: string[]}`). La validation
    enregistre l'auteur, l'horodatage et la liste des éléments modifiés pendant la revue
    (SEQ-05), puis déclenche la séquence B."""
    caller = assert_route_called("/books/{slug}/validate", "post")
    assert re.search(r"\bchanged\b", caller), (
        "the validate body is {changed: string[]} (ValidateRequest, SEQ-05)"
    )
    properties = schema("ValidateRequest")["properties"]
    assert isinstance(properties, dict)
    assert set(properties) == {"changed"}, f"ValidateRequest changed shape: {properties}"


def test_review_screen_reports_the_elements_changed_during_the_review() -> None:
    """Vérifie UI-22, SEQ-05 : la liste `changed` envoyée à la validation emploie le
    vocabulaire du noyau — `toc`, `summary_plan`, `document_kind`, les trois valeurs que
    `core.review_edits` inscrit dans `Validation.changed`. Un autre vocabulaire ferait
    deux listes incomparables dans le même champ, la route fusionnant les deux
    (`dict.fromkeys`)."""
    code = source(REVIEW_PAGE)
    for element in ("toc", "summary_plan", "document_kind"):
        assert re.search(rf"[\"']{element}[\"']", code), (
            f"the review must report {element!r} among the changed elements (SEQ-05)"
        )


def test_review_screen_only_validates_a_document_awaiting_validation() -> None:
    """Vérifie UI-22, SEQ-02 : l'écran ne propose la validation que « pour un document à
    l'état `awaiting_validation` ». Dans tout autre état la route répond
    `INVALID_STATE_TRANSITION` : proposer le bouton quand même, c'est promettre une
    action que l'API refusera."""
    code = source(REVIEW_PAGE)
    assert re.search(r"[\"']awaiting_validation[\"']", code), (
        "Review.tsx must condition the validation on state == awaiting_validation (SEQ-02)"
    )
    enum = schema("DocumentState")["enum"]
    assert isinstance(enum, list)
    assert "awaiting_validation" in enum, f"awaiting_validation is not a DocumentState: {enum}"


def test_review_of_an_article_does_not_ask_to_validate_a_table_of_contents() -> None:
    """Vérifie UI-22, SEQ-03 : pour un article, « la validation DOIT porter uniquement
    sur le plan, réduit à une unité unique, et sur les métadonnées ». P6 est au statut
    `skipped` et il n'y a aucune TDM vérifiée : afficher un éditeur de TDM vide ferait
    valider un objet qui n'existe pas.

    Portée : ce test fixe un **contrat statique** — l'écran distingue le cas de l'article.
    Il ne prouve pas que la distinction est juste ; c'est
    `web/src/pages/Review.test.tsx` (« n'affiche pas de TDM pour un article ») qui rend
    l'éditeur avec `document_kind: "article"` et vérifie qu'aucune entrée n'apparaît."""
    code = source(REVIEW_PAGE)
    assert re.search(r"[\"']article[\"']", code), (
        "Review.tsx must treat an article differently: no table of contents (SEQ-03)"
    )


# --- règles communes aux composants du ticket ---------------------------------------


@pytest.mark.parametrize("path", [p.relative_to(SRC).as_posix() for p in TICKET_FILES])
def test_the_components_never_call_the_api_nor_fetch_directly(path: str) -> None:
    """Vérifie UI-14, UI-16, UI-22 : ni l'éditeur de TDM, ni l'éditeur de plan, ni
    l'écran de revue n'appellent `apiClient` ou `fetch` — ils reçoivent leurs données en
    props et remontent leurs écritures par rappel. C'est ce qui rend les tests Vitest
    possibles sans réseau (QA-06), et la précondition d'UI-03."""
    code = source(SRC / path)
    assert "apiClient" not in code, f"{path} must receive its data from a hook, not call the API"
    assert not FETCH_CALL.search(code), (
        f"{path} must not call fetch: the API client is generated (API-04)"
    )


@pytest.mark.parametrize("path", [p.relative_to(SRC).as_posix() for p in TICKET_FILES])
def test_the_components_show_document_text_through_the_text_container(path: str) -> None:
    """Vérifie UI-14, UI-16, UI-22, NFR-ML-04 : ces composants affichent du texte venu du
    document — titres d'entrées de TDM, titres d'unités, titre et auteurs — qui peut être
    arabe ou mêler plusieurs écritures. Ils passent donc par le conteneur
    `components/Text.tsx`, ou portent `dir="auto"`."""
    code = source(SRC / path)
    assert TEXT_IMPORT.search(code) or DIR_AUTO.search(code), (
        f'{path} must display document text through <Text> or carry dir="auto" (NFR-ML-04)'
    )


@pytest.mark.parametrize("path", [p.relative_to(SRC).as_posix() for p in TICKET_FILES])
def test_every_label_of_the_components_comes_from_the_translation_file(path: str) -> None:
    """Vérifie UI-14, UI-16, UI-22, UI-04 : chaque composant tire ses libellés de
    `fr.json` par `t("…")`, et toutes les clés qu'il utilise y existent — un libellé
    manquant s'afficherait sous forme de clé brute."""
    keys = translation_keys(SRC / path)
    assert keys, f"{path} must take its labels from the translation file (UI-04)"
    known = set(translations())
    assert keys <= known, f"{path}: keys missing from fr.json: {sorted(keys - known)}"


SCREEN_ROUTES = {
    "TocEditor": r"books/:slug/toc",
    "PlanEditor": r"books/:slug/plan",
    "Review": r"books/:slug/review",
}


@pytest.mark.parametrize(("screen", "pattern"), sorted(SCREEN_ROUTES.items()))
def test_each_screen_of_the_ticket_has_its_own_url(screen: str, pattern: str) -> None:
    """Vérifie UI-14, UI-16, UI-22, UI-01 : les trois écrans du §16.2 livrés ici sont
    atteignables par une URL propre, déclarée dans `web/src/routes.tsx`. La correction de
    la TDM et l'éditeur de plan sont à la fois des écrans et des morceaux de la revue :
    ils sont donc montés deux fois, sur leur propre URL et dans `Review.tsx`."""
    routes = source(SRC / "routes.tsx")
    assert f"<{screen}" in routes, f"{screen} is not mounted by any route (UI-01)"
    assert re.search(pattern, routes), f"{screen} must be routed on a path matching {pattern!r}"


@pytest.mark.parametrize(
    "path",
    ["components/toc/TocEditor.tsx", "components/plan/PlanEditor.tsx", "pages/Review.tsx"],
)
def test_the_files_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-14, UI-16, UI-22 : l'éditeur de TDM, l'éditeur de plan et l'écran de
    revue sont en place."""
    code = source(SRC / path)
    assert code.strip(), f"{path} must not be an empty placeholder"


@pytest.mark.parametrize(
    "path",
    [
        "components/toc/TocEditor.test.tsx",
        "components/plan/PlanEditor.test.tsx",
        "pages/Review.test.tsx",
    ],
)
def test_the_behaviour_tests_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-14, UI-16, UI-22 : le comportement de ces composants est couvert par des
    tests Vitest, que ce fichier ne peut pas remplacer — une entrée mise en évidence selon
    son statut, un zoom qui change l'échelle de l'image, deux unités fusionnées en une
    dont les nœuds sont dans le bon ordre, une unité scindée au nœud choisi, la liste
    `changed` envoyée à la validation : rien de tout cela ne se vérifie par lecture de
    code. Ces tests citent leurs exigences dans leur en-tête de fichier, mais
    `scripts/trace.py` ne les lit pas : d'où ce test, qui garantit leur existence."""
    code = read(SRC / path)
    assert "it(" in code or "test(" in code, f"{path} must contain at least one Vitest case"
