"""Tests statiques de la liste des batchs et de l'écran de revue groupée (UI-22 seconde
moitié, SEQ-10, SEQ-13).

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Les tests
Vitest, écrits en TypeScript, sont invisibles pour la traçabilité. Comme pour T-045 à
T-048 (`test_front_socle.py`, `test_reader.py`, `test_document_screens.py`,
`test_review_screens.py`, dont ce fichier reprend la méthode), la traçabilité des
exigences du front passe donc par ce fichier, qui inspecte **statiquement** `web/`.

**Périmètre.** `test_review_screens.py` couvre UI-22 pour un **document seul**. Ce
fichier couvre sa seconde moitié : « Pour un batch : liste des documents en attente avec
leurs alertes, sélection multiple et validation groupée (SEQ-10) ». Elle était
inatteignable avant la v1.17.0 de la spécification : `batch_id` n'existe que sur
`IngestionJob` et aucune route ne listait les batchs. SEQ-13 a ajouté les deux lectures
dont l'écran vit (`GET /batches`, `GET /batches/{batch_id}`).

Les tests de comportement — une case à cocher refusée pour un document qui n'attend pas,
un seul appel portant tous les slugs cochés, une alerte lisible avant la validation —
sont écrits en Vitest, à côté des écrans :

- `web/src/pages/Batches.test.tsx`
- `web/src/pages/BatchReview.test.tsx`

Contraintes : aucun appel réseau (QA-06), aucun appel à `npm` ni à `node` — ces tests
tournent dans la CI Python, où la chaîne d'outils front n'est pas installée. On se limite
à de la lecture de fichiers, du JSON et des expressions régulières, et les assertions
portent sur du contenu, jamais sur un espacement exact.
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

BATCHES_PAGE = PAGES / "Batches.tsx"
BATCH_REVIEW_PAGE = PAGES / "BatchReview.tsx"
BATCHES_DATA = SRC / "api" / "batches.ts"

TICKET_FILES = (BATCHES_PAGE, BATCH_REVIEW_PAGE)

DIR_AUTO = re.compile(r"""dir\s*=\s*(["']auto["']|\{\s*["']auto["']\s*\})""")
TEXT_IMPORT = re.compile(r"""from\s+["'](?:@/components/Text|\.{1,2}(?:/\w+)*/Text)["']""")
FETCH_CALL = re.compile(r"\bfetch\s*\(")
TEMPLATED_T = re.compile(r"\bt\(\s*`")

BATCHES_ROUTE = "/batches"
BATCH_ROUTE = "/batches/{batch_id}"
BATCH_VALIDATE_ROUTE = "/batches/{batch_id}/validate"


def source(path: Path) -> str:
    """Le code d'un fichier du front, commentaires retirés."""
    return strip_comments(read(path))


def data_layer_files() -> dict[Path, str]:
    """Le code de la couche de données (`web/src/api/`, `web/src/hooks/`), par fichier.

    Les écrans ne parlent jamais à l'API : les appels vivent ici, derrière le client
    généré. C'est donc ici qu'on cherche les routes du §12 que ce ticket consomme.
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
    """Les routes de `web/openapi.json` et leurs méthodes : le contrat publié par l'API,
    duquel le client du front est généré (API-04)."""
    document = json.loads(read(WEB / "openapi.json"))
    return {path: sorted(item) for path, item in document["paths"].items()}


def schema(name: str) -> dict[str, object]:
    """Un schéma de `web/openapi.json` — le contrat que le client généré impose."""
    schemas = json.loads(read(WEB / "openapi.json"))["components"]["schemas"]
    assert name in schemas, f"schema absent from web/openapi.json: {name}"
    return dict(schemas[name])


def properties(name: str) -> dict[str, object]:
    found = schema(name)["properties"]
    assert isinstance(found, dict)
    return dict(found)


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


# --- SEQ-13 : les deux lectures dont l'écran vit -------------------------------------


def test_the_batch_listing_is_read_through_the_generated_client() -> None:
    """Vérifie SEQ-13, UI-22, API-04 : la couche de données lit `GET /batches`, la route
    qui rend un `batch_id` **découvrable**. Sans elle, l'identifiant d'un lot n'existe que
    dans la réponse de `POST /batches` au lancement (UI-19), perdue dès que l'écran est
    quitté : la revue groupée serait inatteignable."""
    assert_route_called(BATCHES_ROUTE, "get")


def test_the_batch_listing_carries_the_counts_the_screen_shows() -> None:
    """Vérifie SEQ-13, SEQ-10 : chaque ligne de `GET /batches` porte le nombre de
    documents du batch, combien attendent leur validation et la date du lot
    (`BatchSummary{batch_id, documents, awaiting_validation, created_at}`).

    SEQ-10 fait attendre chaque document **individuellement** : sans le décompte des
    documents en attente, il faudrait ouvrir chaque batch pour trouver celui qui attend
    quelque chose."""
    assert set(properties("BatchSummary")) == {
        "batch_id",
        "documents",
        "awaiting_validation",
        "created_at",
    }
    code = source(BATCHES_PAGE)
    for field in ("documents", "awaiting_validation"):
        assert re.search(rf"\b{field}\b", code), f"Batches.tsx must show BatchSummary.{field}"


def test_the_documents_of_a_batch_are_read_with_their_state_and_alerts() -> None:
    """Vérifie SEQ-13, SEQ-09 : `GET /batches/{batch_id}` renvoie les documents du batch
    avec leur état (§5.3) et leurs alertes de qualité
    (`BatchDocument{slug, original_filename, state, alerts}`).

    Ce sont les deux données dont la revue groupée vit : l'état dit lequel attend sa
    validation, les alertes disent ce que l'humain doit avoir lu avant de valider. Le nom
    d'origine du fichier est joint, un slug n'étant pas lisible."""
    assert_route_called(BATCH_ROUTE, "get")
    assert set(properties("BatchView")) == {"batch_id", "documents"}
    assert set(properties("BatchDocument")) == {"slug", "original_filename", "state", "alerts"}


def test_the_batch_is_not_carried_by_the_document_itself() -> None:
    """Vérifie SEQ-13 : un batch n'est pas une entité persistée et sa liste est dérivée
    des jobs partageant le même `batch_id` (§14.2). Le contrat publié au front ne porte
    donc **aucun** `batch_id` sur `Book` : le dupliquer sur le document ferait deux
    sources de vérité, et l'écran pourrait lire la mauvaise."""
    assert "batch_id" not in properties("Book"), (
        "Book must not carry batch_id: it belongs to IngestionJob (SEQ-13)"
    )
    assert "batch_id" in properties("IngestionJob"), (
        "sanity check: batch_id is a field of IngestionJob (§14.2)"
    )


# --- UI-22, SEQ-10 : la revue groupée ------------------------------------------------


def test_batch_review_shows_the_quality_alerts_with_their_code_and_message() -> None:
    """Vérifie UI-22, SEQ-09, SEQ-10 : l'écran de revue groupée affiche les alertes de
    chaque document (`QualityAlert{code, message}`), code **et** message.

    SEQ-10 demande une validation groupée « après consultation de leurs alertes » : une
    case à cocher sans alerte sous les yeux n'est pas une consultation, et masquer les
    alertes reviendrait à faire valider d'un clic un lot dont on cache qu'il est
    douteux. Que les alertes soient rendues sans interaction préalable, à côté de la case
    à cocher, est vérifié par `BatchReview.test.tsx`."""
    code = source(BATCH_REVIEW_PAGE)
    assert re.search(r"\balerts\b", code), "BatchReview.tsx must show the alerts of each document"
    for field in ("code", "message"):
        assert re.search(rf"\b{field}\b", code), (
            f"each alert is shown with its {field} (QualityAlert.{field}, UI-22)"
        )
    assert re.search(r"data-alert\b", code), (
        "each alert must be addressable as data-alert, as in Review.tsx (UI-22)"
    )
    assert set(properties("QualityAlert")) == {"code", "message"}


def test_batch_review_offers_multiple_selection_and_one_grouped_validation() -> None:
    """Vérifie UI-22, SEQ-10 : l'écran offre une case à cocher par document
    (`data-batch-select`) et **une** commande de validation groupée
    (`data-batch-validate`).

    « Valider plusieurs documents en une seule action » exclut une boucle côté client :
    un appel par document rendrait le lot à moitié validé si le troisième était refusé,
    ce qui est précisément ce que la validation groupée évite."""
    code = source(BATCH_REVIEW_PAGE)
    assert re.search(r"data-batch-select\b", code), (
        "BatchReview.tsx must offer one checkbox per document (data-batch-select) (SEQ-10)"
    )
    assert re.search(r"data-batch-validate\b", code), (
        "BatchReview.tsx must offer a single grouped validation (data-batch-validate) (SEQ-10)"
    )
    assert code.count("data-batch-validate") == 1, (
        "a grouped validation is one action, hence one control (SEQ-10)"
    )


def test_batch_review_only_selects_a_document_awaiting_validation() -> None:
    """Vérifie UI-22, SEQ-10, SEQ-12 : seul un document `awaiting_validation` est
    sélectionnable. Dans tout autre état la validation est refusée
    (`INVALID_STATE_TRANSITION`) : inclure un tel document ferait refuser la validation
    **de tout le lot**, puisque c'est une action unique.

    Portée : contrat statique — l'écran distingue l'état. Que la case soit désactivée et
    que le slug ne parte pas est vérifié par `BatchReview.test.tsx`."""
    code = source(BATCH_REVIEW_PAGE)
    assert re.search(r"[\"']awaiting_validation[\"']", code), (
        "BatchReview.tsx must condition the selection on state == awaiting_validation (SEQ-12)"
    )
    enum = schema("DocumentState")["enum"]
    assert isinstance(enum, list)
    assert "awaiting_validation" in enum, f"awaiting_validation is not a DocumentState: {enum}"


def test_batch_review_says_when_no_document_of_the_batch_awaits_validation() -> None:
    """Vérifie UI-22, SEQ-10 : un batch dont aucun document n'attend sa validation le dit
    (`data-batch-awaiting-empty`). Une liste vide se confond avec un écran cassé, et
    offrir quand même la validation groupée promettrait une action que l'API refuserait
    (SEQ-12)."""
    code = source(BATCH_REVIEW_PAGE)
    assert re.search(r"data-batch-awaiting-empty\b", code), (
        "BatchReview.tsx must state that no document of the batch awaits validation (UI-22)"
    )


def test_batch_review_keeps_access_to_the_individual_review_of_each_document() -> None:
    """Vérifie UI-22 : la revue groupée ne remplace pas l'examen d'un document. Les
    alertes disent qu'il faut regarder ; seul l'écran de revue d'un document seul —
    `/books/:slug/review`, avec sa TDM, son plan et ses pages douteuses — permet de le
    faire. Chaque ligne y mène donc."""
    code = source(BATCH_REVIEW_PAGE)
    assert re.search(r"/books/\$\{[^}]+\}/review|/books/.*?/review", code), (
        "each document of the batch must link to its own review screen /books/:slug/review"
    )
    assert re.search(r"data-batch-review\b", code), (
        "the link to the individual review must be addressable as data-batch-review (UI-22)"
    )


def test_the_grouped_validation_goes_through_the_batch_validate_route() -> None:
    """Vérifie UI-22, SEQ-10 : la validation groupée passe par
    `POST /batches/{batch_id}/validate` (§12, corps `BatchValidateRequest`
    `{slugs, changed}`), appelée depuis la couche de données avec le client généré
    (API-04). Un appel par document (`POST /books/{slug}/validate`) n'est pas « une seule
    action »."""
    caller = assert_route_called(BATCH_VALIDATE_ROUTE, "post")
    for field in ("slugs", "changed"):
        assert re.search(rf"\b{field}\b", caller), (
            f"the body of POST /batches/{{batch_id}}/validate carries {field} (SEQ-10)"
        )
    assert set(properties("BatchValidateRequest")) == {"slugs", "changed"}


def test_the_grouped_validation_invalidates_the_batch_it_changes() -> None:
    """Vérifie UI-22, SEQ-07, SEQ-10 : valider fait passer les documents en
    `generation_scheduled`. La liste du batch, le décompte des documents en attente et la
    bibliothèque sont donc périmés après l'écriture : sans invalidation, l'écran
    continuerait de proposer de valider des documents déjà validés, et la validation
    suivante serait refusée pour tout le lot (SEQ-12)."""
    caller = assert_route_called(BATCH_VALIDATE_ROUTE, "post")
    assert "invalidateQueries" in caller, (
        "the grouped validation must invalidate the batch and the documents it changed (SEQ-07)"
    )


# --- règles communes aux écrans du ticket --------------------------------------------


@pytest.mark.parametrize("path", [p.relative_to(SRC).as_posix() for p in TICKET_FILES])
def test_the_screens_never_call_the_api_nor_fetch_directly(path: str) -> None:
    """Vérifie UI-22, UI-03, API-04 : ni la liste des batchs, ni la revue groupée
    n'appellent `apiClient` ou `fetch` — elles reçoivent leurs données en props et
    remontent la validation par rappel. C'est ce qui rend les tests Vitest possibles sans
    réseau (QA-06)."""
    code = source(SRC / path)
    assert "apiClient" not in code, f"{path} must receive its data from a hook, not call the API"
    assert not FETCH_CALL.search(code), (
        f"{path} must not call fetch: the API client is generated (API-04)"
    )


@pytest.mark.parametrize("path", [p.relative_to(SRC).as_posix() for p in TICKET_FILES])
def test_the_screens_show_document_text_through_the_text_container(path: str) -> None:
    """Vérifie UI-22, NFR-ML-04 : ces écrans affichent du texte venu du document — le nom
    d'origine du fichier, qui peut être arabe — et des messages d'alerte. Ils passent donc
    par le conteneur `components/Text.tsx`, ou portent `dir="auto"`."""
    code = source(SRC / path)
    assert TEXT_IMPORT.search(code) or DIR_AUTO.search(code), (
        f'{path} must display document text through <Text> or carry dir="auto" (NFR-ML-04)'
    )


@pytest.mark.parametrize("path", [p.relative_to(SRC).as_posix() for p in TICKET_FILES])
def test_every_label_of_the_screens_comes_from_the_translation_file(path: str) -> None:
    """Vérifie UI-22, UI-04 : chaque écran tire ses libellés de `fr.json` par `t("…")`, et
    toutes les clés qu'il utilise y existent — un libellé manquant s'afficherait sous
    forme de clé brute."""
    keys = translation_keys(SRC / path)
    assert keys, f"{path} must take its labels from the translation file (UI-04)"
    known = set(translations())
    assert keys <= known, f"{path}: keys missing from fr.json: {sorted(keys - known)}"


def test_the_document_states_are_labelled_by_literal_translation_keys() -> None:
    """Vérifie UI-22, UI-04 : le libellé de l'état d'un document vient de `fr.json` par un
    appel littéral `t("…")`, et non d'un gabarit ``t(`library.states.${state}`)``. Un
    gabarit échappe à la garde des clés : la clé manquante ne serait vue qu'à l'exécution,
    sous forme de clé brute affichée. `Library.tsx` et `TocEditor.tsx` procèdent de même,
    et les sept libellés d'états existent déjà dans `fr.json`
    (`library.states.*`)."""
    code = source(BATCH_REVIEW_PAGE)
    assert not TEMPLATED_T.search(code), (
        "a templated t(`…`) call escapes the key guard: write the keys in clear (UI-04)"
    )
    enum = schema("DocumentState")["enum"]
    assert isinstance(enum, list)
    # Le libellé peut vivre dans l'écran (comme `Library.tsx`) ou dans un module partagé
    # dont le chemin nomme les états : on cherche les deux.
    shared = " ".join(
        strip_comments(text) for path, text in tsx_sources().items() if "state" in path.stem.lower()
    )
    labelled = [state for state in enum if re.search(rf"[\"']{state}[\"']", code + shared)]
    assert len(labelled) == len(enum), (
        "each DocumentState shown by the batch review must have its own literal label: "
        f"missing {sorted(set(enum) - set(labelled))} (UI-04)"
    )


SCREEN_ROUTES = {
    "Batches": r"/batches\"",
    "BatchReview": r"batches/:batchId/review",
}


@pytest.mark.parametrize(("screen", "pattern"), sorted(SCREEN_ROUTES.items()))
def test_each_screen_of_the_ticket_has_its_own_url(screen: str, pattern: str) -> None:
    """Vérifie UI-22, UI-01 : la liste des batchs et la revue groupée sont atteignables
    par une URL propre, déclarée dans `web/src/routes.tsx` — `/batches` et
    `/batches/:batchId/review`. C'est la liste qui rend le `batch_id` découvrable : une
    revue groupée sans URL propre ne s'atteindrait qu'au retour de `POST /batches`."""
    routes = source(SRC / "routes.tsx")
    assert f"<{screen}" in routes, f"{screen} is not mounted by any route (UI-01)"
    assert re.search(pattern, routes), f"{screen} must be routed on a path matching {pattern!r}"


@pytest.mark.parametrize("path", ["api/batches.ts", "pages/Batches.tsx", "pages/BatchReview.tsx"])
def test_the_files_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-22, SEQ-10, SEQ-13 : la couche de données des batchs, la liste des
    batchs et l'écran de revue groupée sont en place."""
    code = source(SRC / path)
    assert code.strip(), f"{path} must not be an empty placeholder"


@pytest.mark.parametrize("path", ["pages/Batches.test.tsx", "pages/BatchReview.test.tsx"])
def test_the_behaviour_tests_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-22, SEQ-10 : le comportement de ces écrans est couvert par des tests
    Vitest, que ce fichier ne peut pas remplacer — une case à cocher désactivée pour un
    document qui n'attend pas, un seul appel portant tous les slugs cochés, une alerte
    lisible avant tout clic, une sélection oubliée après la validation : rien de cela ne
    se vérifie par lecture de code. Ces tests citent leurs exigences dans leur en-tête de
    fichier, mais `scripts/trace.py` ne les lit pas : d'où ce test, qui garantit leur
    existence."""
    code = read(SRC / path)
    assert "it(" in code or "test(" in code, f"{path} must contain at least one Vitest case"
