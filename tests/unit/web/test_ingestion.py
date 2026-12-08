"""Tests statiques de l'écran de dépôt et du suivi d'un job (UI-19, UI-20).

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Les tests
Vitest, écrits en TypeScript, sont invisibles pour la traçabilité. Comme pour T-045 à
T-048 et T-060 (`test_front_socle.py`, `test_reader.py`, `test_document_screens.py`,
`test_review_screens.py`, `test_batch_review.py`, dont ce fichier reprend la méthode),
la traçabilité des exigences du front passe donc par ce fichier, qui inspecte
**statiquement** `web/`.

Les tests de comportement — un champ inconnu du code qui apparaît quand même dans le
panel, un corps de requête réduit aux seules valeurs modifiées, un `tester` qui ne voit
pas le mode de planification, l'heure prévue d'une étape `scheduled` — sont écrits en
Vitest, à côté des composants :

- `web/src/components/config-form/ConfigForm.test.tsx`
- `web/src/pages/NewIngestion.test.tsx`
- `web/src/pages/Jobs.test.tsx`

**Deux instantanés et leur garde.** CFG-03 exige que le panel soit construit depuis
`schemas/v1/config.schema.json`, qu'aucune route du §12 ne sert et que Firebase Hosting
ne sert pas. Les noms des presets (CFG-05) ne sont exposés que par `GET /admin/config`,
réservée à l'`admin`, alors que l'écran de dépôt ne l'est pas. `scripts/export_front_config.py`
en dépose donc une copie dans `web/config.schema.json` et `web/presets.json`, comme
`export_openapi.py` dépose `web/openapi.json`. La contrepartie d'un instantané est une
garde : deux tests de ce fichier échouent dès que l'une des copies dérive de sa source,
exactement comme `test_committed_openapi_matches_the_application` le fait pour l'OpenAPI.

**Ce que ce fichier ne teste pas.** UI-20 cite des « journaux » pour lesquels le §12
n'expose aucune route (NFR-40 décrit les journaux de la plateforme, pas une lecture par
job). Ce que l'écran peut montrer est le **relevé** du job : par étape, son statut, ses
horodatages, ses artefacts et son erreur (STEP-07). C'est ce qui est testé ici, et un
test dédié vérifie qu'aucune route de journaux n'est inventée.

Contraintes : aucun appel réseau (QA-06), aucun appel à `npm` ni à `node` — ces tests
tournent dans la CI Python, où la chaîne d'outils front n'est pas installée. On se limite
à de la lecture de fichiers, du JSON et des expressions régulières, et les assertions
portent sur du contenu, jamais sur un espacement exact.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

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

PAGES = SRC / "pages"
CONFIG_FORM_DIR = SRC / "components" / "config-form"

NEW_INGESTION_PAGE = PAGES / "NewIngestion.tsx"
JOBS_PAGE = PAGES / "Jobs.tsx"
CONFIG_FORM = CONFIG_FORM_DIR / "ConfigForm.tsx"
INGESTION_DATA = SRC / "api" / "ingestion.ts"
JOBS_DATA = SRC / "api" / "jobs.ts"

TICKET_FILES = (CONFIG_FORM, NEW_INGESTION_PAGE, JOBS_PAGE)

# Les deux instantanés livrés avec l'image et leurs sources dans le dépôt.
SCHEMA_COPY = WEB / "config.schema.json"
PRESETS_COPY = WEB / "presets.json"
SCHEMA_SOURCE = ROOT / "schemas" / "v1" / "config.schema.json"
PRESETS_SOURCE = ROOT / "config" / "presets"

ME_ROUTE = "/me"
UPLOADS_ROUTE = "/uploads"
REQUESTS_ROUTE = "/requests"
JOBS_ROUTE = "/jobs"
BATCHES_ROUTE = "/batches"
JOB_ROUTE = "/jobs/{job_id}"
RUN_NOW_ROUTE = "/jobs/{job_id}/run-now"
RERUN_ROUTE = "/books/{slug}/steps/{step}/rerun"

DIR_AUTO = re.compile(r"""dir\s*=\s*(["']auto["']|\{\s*["']auto["']\s*\})""")
TEXT_IMPORT = re.compile(r"""from\s+["'](?:@/components/Text|\.{1,2}(?:/\w+)*/Text)["']""")
FETCH_CALL = re.compile(r"\bfetch\s*\(")


def source(path: Path) -> str:
    """Le code d'un fichier du front, commentaires retirés."""
    return strip_comments(read(path))


def config_form_sources() -> dict[Path, str]:
    """Le code du panel de configuration (`web/src/components/config-form/`).

    Le périmètre du ticket est un dossier, pas un fichier : la traversée du schéma peut
    vivre à côté du composant. Les gardes de CFG-03 portent donc sur tout le dossier.
    """
    files = {
        path: strip_comments(text)
        for path, text in tsx_sources().items()
        if path.is_relative_to(CONFIG_FORM_DIR)
    }
    assert files, "missing configuration panel: web/src/components/config-form/"
    return files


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


def assert_route_called(path: str, method: str, *, by: Path | None = None) -> str:
    """La route existe dans l'OpenAPI committé et la couche de données l'appelle.

    `by` restreint la recherche à un module précis : `POST /uploads` est déjà appelée par
    `api/documents.ts` pour la couverture (UI-15), donc chercher l'appel n'importe où dans
    la couche de données laisserait passer un dépôt d'ingestion qui ne téléverse rien.

    Renvoie le code du module qui appelle la route, pour les tests qui veulent vérifier ce
    qui entoure l'appel (le corps envoyé, l'invalidation du cache).
    """
    routes = api_routes()
    assert path in routes, f"route absent from web/openapi.json: {path}"
    assert method.lower() in routes[path], f"{path} has no {method.upper()}: {routes[path]}"

    modules = data_layer_files() if by is None else {by: source(by)}
    call = re.compile(rf"{method.upper()}\(\s*[\"']{re.escape(path)}[\"']")
    callers = [text for text in modules.values() if call.search(text)]
    where = "the data layer" if by is None else by.relative_to(SRC).as_posix()
    assert callers, (
        f"{where} must call {path} with the generated client as "
        f'apiClient.{method.upper()}("{path}", …) (§12, API-04)'
    )
    return callers[0]


# --- UI-19, CFG-03 : un panel construit depuis le JSON Schema ------------------------


def test_the_configuration_panel_is_built_from_the_published_json_schema() -> None:
    """Vérifie UI-19, CFG-03 : le panel de configuration lit le JSON Schema publié
    (`schemas/v1/config.schema.json`, copié en `web/config.schema.json`) au lieu de
    décrire ses champs en TypeScript.

    Le schéma n'est servi par aucune route du §12 et Firebase Hosting ne sert pas
    `schemas/` : il est livré avec l'image et importé comme un module JSON, comme
    `web/openapi.json` l'est par la génération du client (API-04).

    L'import est cherché dans le **chargement** (`routes.tsx`) autant que dans l'écran :
    un écran ne charge pas ses données dans ce projet, il les reçoit en props — c'est ce
    que `test_the_screens_never_call_the_api_nor_fetch_directly` impose par ailleurs, et
    c'est la précondition d'UI-03. Ce qui compte pour CFG-03 est que les champs viennent
    du schéma et non d'une liste écrite en TypeScript, ce que vérifie
    `test_the_configuration_options_are_not_duplicated_in_the_code`."""
    assert SCHEMA_COPY.is_file(), (
        "missing web/config.schema.json: run `uv run python scripts/export_front_config.py`"
    )
    sources = (
        " ".join(config_form_sources().values())
        + source(NEW_INGESTION_PAGE)
        + source(SRC / "routes.tsx")
    )
    assert re.search(r"config\.schema\.json", sources), (
        "the configuration panel must read config.schema.json, not list its fields (CFG-03)"
    )
    # En deux temps, pour que la garde ne se relâche pas : le schéma est importé, **et**
    # transmis à l'écran. Chercher seulement l'un ou l'autre laisserait passer un import
    # devenu inutile et un écran qui décrirait de nouveau ses champs.
    routes = source(SRC / "routes.tsx")
    assert re.search(r"configSchema=\{", routes), (
        "the imported schema must be handed to NewIngestion, not merely imported (CFG-03)"
    )


def test_the_configuration_options_are_not_duplicated_in_the_code() -> None:
    """Vérifie UI-19, CFG-03 : « Ne pas dupliquer les options dans le code ». Aucun nom
    d'option du schéma n'est écrit en dur dans le panel ni dans l'écran de dépôt : ajouter
    une propriété à `PipelineConfig` doit l'ajouter au formulaire **sans toucher au code**,
    et un champ nommé dans le code serait un champ que le schéma ne commande plus.

    Le test porte sur les noms composés (`max_tokens`, `min_verified_ratio`…), qui ne
    peuvent pas être des identifiants du formulaire par coïncidence.

    Trois noms sont exclus parce qu'ils désignent **aussi** autre chose que l'option de
    configuration homonyme : `llm_schedule` et `review_gate` sont des champs de
    `JobRequest`, que l'écran de dépôt envoie pour lui-même (SCH-07, SEQ-08), et
    `summary_plan` est un champ de `ReviewSummary` que le chargement lit pour l'écran de
    revue (UI-22). Les interdire ferait échouer le test sur du code qui ne parle pas du
    tout de configuration."""
    elsewhere_in_the_api = {"llm_schedule", "review_gate", "summary_plan"}
    option_names = {
        name
        for name in _schema_property_names(json.loads(read(SCHEMA_COPY)))
        if "_" in name and name not in elsewhere_in_the_api
    }
    assert len(option_names) > 20, "sanity check: the configuration schema has nested options"

    inspected = dict(config_form_sources())
    inspected[NEW_INGESTION_PAGE] = source(NEW_INGESTION_PAGE)
    # Le chargement du schéma vit dans `routes.tsx` : c'est donc là, autant que dans
    # l'écran, qu'un nom d'option écrit en dur passerait inaperçu.
    inspected[SRC / "routes.tsx"] = source(SRC / "routes.tsx")
    for path, text in inspected.items():
        named = sorted(name for name in option_names if re.search(rf"\b{name}\b", text))
        assert not named, (
            f"{path.relative_to(SRC).as_posix()} names configuration options in the code: "
            f"{named}. The panel is generated from the JSON Schema (CFG-03)"
        )


def test_the_nested_configuration_is_traversed_through_its_references() -> None:
    """Vérifie UI-19, CFG-03 : le schéma réel est imbriqué — `properties.steps` renvoie à
    `$defs/StepsConfig` par `$ref`, qui renvoie lui-même à `$defs/ChunkConfig`. Le panel
    résout donc les `$ref` et descend dans les sous-objets : s'arrêter au premier niveau
    n'afficherait que neuf champs sur une centaine, et `steps.chunk.max_tokens` — réglage
    que la configuration existe pour exposer — serait inatteignable."""
    published = json.loads(read(SCHEMA_COPY))
    steps = published["properties"]["steps"]
    assert "$ref" in steps, "sanity check: properties.steps is a $ref to $defs/StepsConfig"
    assert "$defs" in published, "sanity check: the schema carries its definitions in $defs"

    code = " ".join(config_form_sources().values())
    for token in (r"\$ref", r"\$defs"):
        assert re.search(token, code), (
            f"the configuration panel must resolve {token} to reach the nested options (CFG-03)"
        )


def test_the_configuration_sent_is_a_partial_set_of_overrides() -> None:
    """Vérifie UI-19, CFG-03, DATA-13 : le corps envoyé à `POST /jobs` ne porte que les
    valeurs **modifiées** (`JobRequest.config`, objet libre dont le défaut est `{}`).

    La précédence de fusion est référence < `AdminDefaults` < preset < requête : envoyer
    tout le formulaire, défauts compris, écraserait la configuration par défaut de
    l'`admin` et le preset choisi par l'utilisateur lui-même — le preset ne servirait
    plus à rien. Que le formulaire n'émette que les valeurs touchées est vérifié par
    `ConfigForm.test.tsx`."""
    config = properties("JobRequest")["config"]
    assert isinstance(config, dict)
    assert config.get("default") == {}, (
        "JobRequest.config must default to an empty object: the request only carries "
        "overrides (DATA-13)"
    )
    batch_config = properties("BatchRequest")["config"]
    assert isinstance(batch_config, dict)
    assert batch_config.get("default") == {}


def test_the_presets_offered_come_from_the_files_shipped_with_the_image() -> None:
    """Vérifie UI-19, CFG-05 : l'écran de dépôt propose les presets `fast`, `quality` et
    `arabic_scanned`, lus de `web/presets.json`.

    Ils ne sont pas écrits dans le code : un preset ajouté à `config/presets/` doit
    apparaître à l'écran. La seule route qui les expose, `GET /admin/config`, est réservée
    à l'`admin` alors que l'écran de dépôt ne l'est pas (ROLE-03) ; les presets étant des
    fichiers livrés avec l'image et non un état modifiable par l'API, les lire au moment
    de la construction est fidèle à ce qu'ils sont."""
    assert PRESETS_COPY.is_file(), (
        "missing web/presets.json: run `uv run python scripts/export_front_config.py`"
    )
    names = json.loads(read(PRESETS_COPY))
    assert set(names) == {"fast", "quality", "arabic_scanned"}, names

    code = source(NEW_INGESTION_PAGE)
    # Comme pour le schéma, l'import vit dans le chargement (`routes.tsx`) : un écran
    # reçoit ses données en props. Ce que ce test garantit, c'est qu'aucun nom de preset
    # n'est écrit dans l'écran — vérifié juste en dessous.
    assert re.search(r"presets\.json", code + source(SRC / "routes.tsx")), (
        "the preset names must come from presets.json, not from the code (CFG-05)"
    )
    for name in names:
        assert not re.search(rf"[\"']{name}[\"']", code), (
            f"the preset {name!r} must not be written in the code: it is read from "
            "presets.json (CFG-05)"
        )


def test_the_committed_configuration_schema_matches_the_published_one() -> None:
    """Vérifie CFG-03 : `web/config.schema.json` est identique à
    `schemas/v1/config.schema.json`. C'est la contrepartie de l'instantané : sans cette
    garde, une option ajoutée à `PipelineConfig` serait publiée dans le schéma, absente du
    panel, et personne ne le verrait — ce qui est exactement ce que CFG-03 interdit.

    Pour corriger un échec : `uv run python scripts/export_front_config.py`, puis
    committer la copie."""
    assert SCHEMA_SOURCE.is_file(), f"missing published schema: {SCHEMA_SOURCE}"
    assert json.loads(read(SCHEMA_COPY)) == json.loads(read(SCHEMA_SOURCE)), (
        "web/config.schema.json is stale: run "
        "`uv run python scripts/export_front_config.py` and commit the copy (CFG-03)"
    )


def test_the_committed_presets_match_the_preset_directory() -> None:
    """Vérifie CFG-05 : `web/presets.json` liste exactement les presets de
    `config/presets/`. Sans cette garde, un preset ajouté au dépôt n'apparaîtrait jamais
    dans l'écran de dépôt, et un preset supprimé continuerait d'y être proposé — pour être
    refusé par `POST /jobs`.

    Pour corriger un échec : `uv run python scripts/export_front_config.py`, puis
    committer la copie."""
    assert PRESETS_SOURCE.is_dir(), f"missing preset directory: {PRESETS_SOURCE} (CFG-05)"
    expected = sorted(path.stem for path in PRESETS_SOURCE.glob("*.yaml"))
    assert json.loads(read(PRESETS_COPY)) == expected, (
        "web/presets.json is stale: run "
        "`uv run python scripts/export_front_config.py` and commit the copy (CFG-05)"
    )


# --- UI-19 : le dépôt, selon le rôle de l'appelant -----------------------------------


def test_the_bytes_are_deposited_on_a_signed_url_and_never_through_the_api() -> None:
    """Vérifie UI-19, NFR-20, API-03 : le téléversement passe par `POST /uploads` puis par
    l'URL signée (`putToSignedUrl`), et l'API ne reçoit jamais les octets du PDF — elle ne
    reçoit que l'`upload_uri` (`UploadResponse{upload_uri, signed_url}`).

    Un PDF de 200 Mo (`limits.max_upload_mb`) traversant Cloud Run serait payé deux fois et
    limité par la taille de requête de la plateforme."""
    assert_route_called(UPLOADS_ROUTE, "post", by=INGESTION_DATA)
    code = source(INGESTION_DATA)
    assert "putToSignedUrl" in code, (
        "the ingestion data layer must deposit the bytes on the signed URL (NFR-20)"
    )
    assert set(properties("UploadResponse")) == {"upload_uri", "signed_url"}


def test_the_role_of_the_caller_decides_the_submission_route() -> None:
    """Vérifie UI-19, ROLE-10, ROLE-03, ROLE-04 : le chemin d'envoi dépend du rôle lu par
    `GET /me` (`User.role`, rôles cumulatifs `viewer < tester < oneshot < batch < admin`).

    Un `tester` ne peut pas lancer de job : lui proposer un bouton de lancement
    promettrait une action que l'API refuserait (API-03). C'est le rôle, et non un essai
    suivi d'un 403, qui détermine la soumission."""
    assert_route_called(ME_ROUTE, "get")
    role = schema("Role")["enum"]
    assert role == ["viewer", "tester", "oneshot", "batch", "admin"], role
    user_role = properties("User")["role"]
    assert isinstance(user_role, dict)
    assert user_role.get("$ref", "").endswith("/Role")

    code = source(NEW_INGESTION_PAGE) + source(INGESTION_DATA)
    for name in ("tester", "oneshot", "batch"):
        assert re.search(rf"[\"']{name}[\"']", code), (
            f"the submission must distinguish the role {name!r} (ROLE-10)"
        )


def test_a_tester_submits_a_request_carrying_a_rights_declaration() -> None:
    """Vérifie UI-19, NFR-32 : la demande d'un `tester` passe par `POST /requests`, avec
    `{upload_uri, rights_declaration}`. Un `tester` ne lance pas de job : sa demande est
    validée par un `admin` (ROLE-02), d'où une route distincte de `POST /jobs`."""
    caller = assert_route_called(REQUESTS_ROUTE, "post", by=INGESTION_DATA)
    assert set(properties("RequestBody")) == {"upload_uri", "rights_declaration"}
    for field in ("upload_uri", "rights_declaration"):
        assert re.search(rf"\b{field}\b", caller), (
            f"the body of POST /requests carries {field} (NFR-32)"
        )


def test_the_rights_declaration_is_timestamped_by_the_server_not_by_the_client() -> None:
    """Vérifie UI-19, NFR-32 : le front n'envoie que le **texte** de la déclaration
    (`DeclarationBody{text}`) ; l'horodatage est posé par le serveur, qui le conserve dans
    `RightsDeclaration{text, declared_at}`.

    Une date venue du client serait celle de l'horloge du navigateur, réglable : une
    déclaration de droits horodatée par celui qui la fait ne prouve rien."""
    assert set(properties("DeclarationBody")) == {"text"}, (
        "the client states the text only: the server stamps the time (NFR-32)"
    )
    assert set(properties("RightsDeclaration")) == {"text", "declared_at"}
    code = source(INGESTION_DATA) + source(NEW_INGESTION_PAGE)
    assert "declared_at" not in code, (
        "the front must not send declared_at: the server timestamps the declaration (NFR-32)"
    )


def test_a_single_document_is_launched_through_the_one_shot_route() -> None:
    """Vérifie UI-19, ROLE-03 : un document seul déposé par un `oneshot` part en
    `POST /jobs` (`JobRequest{upload_uri, original_filename, preset, config, llm_schedule,
    review_gate}`). Le nom d'origine du fichier accompagne l'URI : c'est de lui que le slug
    est dérivé (NAM-01) et c'est le seul nom que l'utilisateur reconnaisse."""
    caller = assert_route_called(JOBS_ROUTE, "post", by=INGESTION_DATA)
    assert set(properties("JobRequest")) == {
        "upload_uri",
        "original_filename",
        "preset",
        "config",
        "llm_schedule",
        "review_gate",
    }
    for field in ("upload_uri", "original_filename", "preset", "config", "llm_schedule"):
        assert re.search(rf"\b{field}\b", caller), f"the body of POST /jobs carries {field} (UI-19)"


def test_several_documents_are_launched_through_the_batch_route() -> None:
    """Vérifie UI-19, ROLE-04 : un dépôt multiple part en **un seul** appel
    `POST /batches` (`BatchRequest{items, preset, config, llm_schedule, review_gate}`,
    chaque item portant `{upload_uri, original_filename}`), qui exige le rôle `batch`.

    Une boucle de `POST /jobs` ne formerait pas un lot : les jobs ne partageraient pas de
    `batch_id`, et ni la revue groupée (SEQ-10) ni la liste des batchs (SEQ-13) ne les
    retrouveraient ensemble."""
    caller = assert_route_called(BATCHES_ROUTE, "post", by=INGESTION_DATA)
    assert set(properties("BatchRequest")) == {
        "items",
        "preset",
        "config",
        "llm_schedule",
        "review_gate",
    }
    assert set(properties("BatchItem")) == {"upload_uri", "original_filename"}
    assert re.search(r"\bitems\b", caller), "the body of POST /batches carries items (UI-19)"


def test_the_scheduling_mode_offered_is_the_published_enumeration() -> None:
    """Vérifie UI-19, SCH-07 : le choix du mode de planification se fait sur les valeurs de
    `LlmSchedule` (`now`, `off_peak`), avec le défaut de SCH-07 — `off_peak` pour un lot,
    `now` pour un document seul. Les heures creuses sont le seul levier de coût d'un lot
    (NFR-01) : c'est le défaut qui compte, pas la seule existence du contrôle.

    Le défaut effectif et l'absence de ce choix pour un `tester` sont vérifiés par
    `NewIngestion.test.tsx`."""
    enum = schema("LlmSchedule")["enum"]
    assert enum == ["now", "off_peak"], enum
    code = source(NEW_INGESTION_PAGE)
    for value in enum:
        assert re.search(rf"[\"']{value}[\"']", code), (
            f"the scheduling control must offer {value!r} (LlmSchedule, SCH-07)"
        )


def test_a_batch_launch_invalidates_the_batch_listing_it_creates() -> None:
    """Vérifie UI-19, SEQ-13 : lancer un lot crée un `batch_id` que `GET /batches` liste.
    Sans invalidation, la liste des batchs resterait celle d'avant le lancement et le lot
    qu'on vient de déposer serait introuvable — donc sa revue groupée inatteignable."""
    caller = assert_route_called(BATCHES_ROUTE, "post", by=INGESTION_DATA)
    assert "invalidateQueries" in caller, (
        "a launch must invalidate the listings it changes (batches, books) (SEQ-13)"
    )


# --- UI-20 : le suivi d'un job -------------------------------------------------------


def test_the_tracking_reads_the_job_and_its_steps() -> None:
    """Vérifie UI-20 : le suivi lit `GET /jobs/{job_id}` (`IngestionJob`), qui porte la
    séquence en cours (`sequence`), le statut du job (`status`) et le relevé de chaque
    étape (`steps[]`). C'est la seule route du §12 qui décrive l'avancement d'un job."""
    assert_route_called(JOB_ROUTE, "get", by=JOBS_DATA)
    for field in ("slug", "sequence", "status", "steps", "llm_schedule"):
        assert field in properties("IngestionJob"), f"IngestionJob must carry {field} (UI-20)"
    assert schema("Sequence")["enum"] == ["A", "B"]


def test_the_tracking_shows_the_state_of_the_document() -> None:
    """Vérifie UI-20, SEQ-12 : le suivi affiche l'état du document (§5.3), et non seulement
    le statut du job. Les deux ne disent pas la même chose : un job de séquence A au statut
    `done` laisse le document `awaiting_validation`, c'est-à-dire en attente d'une action
    **humaine** — information que `IngestionJob.status` ne porte pas.

    Les sept libellés existent déjà dans `lib/documentState.ts`, écrits en clair
    (UI-04)."""
    enum = schema("DocumentState")["enum"]
    assert isinstance(enum, list)
    assert len(enum) == 7, enum
    code = source(JOBS_PAGE)
    assert re.search(r"data-job-state\b", code), (
        "Jobs.tsx must show the document state as data-job-state (§5.3, UI-20)"
    )
    assert "useDocumentStateLabel" in code, (
        "reuse lib/documentState.ts rather than a second copy of the seven labels (UI-04)"
    )


def test_the_tracking_shows_the_status_of_each_step() -> None:
    """Vérifie UI-20, STEP-05 : le suivi affiche le statut de chaque étape, sur les sept
    valeurs du §5.1 (`pending`, `scheduled`, `running`, `review`, `done`, `failed`,
    `skipped`). Chacune a son libellé : `skipped` (désactivée par la configuration) et
    `failed` sont deux fins d'étape très différentes, et les confondre ferait chercher une
    panne là où il y a un réglage."""
    enum = schema("StepStatus")["enum"]
    assert isinstance(enum, list)
    assert len(enum) == 7, enum
    code = source(JOBS_PAGE)
    assert re.search(r"data-job-step\b", code), "Jobs.tsx must show one row per step (UI-20)"
    assert re.search(r"data-step-status\b", code), (
        "each step must show its status as data-step-status (UI-20)"
    )
    labelled = [value for value in enum if re.search(rf"[\"']{value}[\"']", code)]
    assert set(labelled) == set(enum), (
        f"each StepStatus must have its own literal label: missing {sorted(set(enum) - set(labelled))}"
    )


def test_the_tracking_shows_the_due_time_of_a_scheduled_step() -> None:
    """Vérifie UI-20, SCH-03 : une étape `scheduled` affiche son heure prévue
    (`JobStep.scheduled_for`, début de la prochaine fenêtre creuse). Sans elle, un job en
    heures creuses paraît bloqué : rien ne distingue « reprend à 10:00 » de « ne repartira
    jamais », et l'utilisateur relance une étape qui n'a aucun problème."""
    assert "scheduled_for" in properties("JobStep")
    code = source(JOBS_PAGE)
    assert re.search(r"data-step-scheduled-for\b", code), (
        "a scheduled step must show its due time as data-step-scheduled-for (SCH-03)"
    )
    assert re.search(r"\bscheduled_for\b", code), "Jobs.tsx must read JobStep.scheduled_for"


def test_the_tracking_shows_the_report_of_each_step_rather_than_logs() -> None:
    """Vérifie UI-20, STEP-07 : « journaux » n'a pas de route dans le §12 — NFR-40 décrit
    les journaux structurés de la plateforme, lisibles dans Cloud Logging, et aucune route
    ne les sert par job. Ce que l'écran montre est le **relevé** du job : par étape, ses
    horodatages (`started_at`, `ended_at`), ses artefacts (`artifact_uris`) et son erreur.

    Ce test fixe aussi l'absence : aucun module n'appelle une route de journaux, pour ne
    pas inventer un contrat que l'API ne tient pas."""
    for field in ("started_at", "ended_at", "artifact_uris", "error"):
        assert field in properties("JobStep"), f"JobStep must carry {field} (STEP-07)"
    code = source(JOBS_PAGE)
    for attribute in ("data-step-started-at", "data-step-ended-at", "data-step-artifact"):
        assert re.search(rf"{attribute}\b", code), f"Jobs.tsx must show {attribute} (UI-20)"

    assert not any("/logs" in path for path in api_routes()), (
        "sanity check: §12 exposes no log route"
    )
    for path, text in data_layer_files().items():
        assert "/logs" not in text, (
            f"{path.relative_to(SRC).as_posix()} calls a log route that §12 does not expose"
        )


def test_the_tracking_shows_the_recorded_error_of_a_failed_step() -> None:
    """Vérifie UI-20, STEP-07 : une étape en échec affiche l'erreur enregistrée avec son
    code, son message et sa trace (`StepError{code, message, trace}`). Le code seul ne dit
    rien à l'utilisateur, le message seul ne permet pas de qualifier la panne, et la trace
    est ce qui rend le signalement utile."""
    assert set(properties("StepError")) == {"code", "message", "trace"}
    code = source(JOBS_PAGE)
    assert re.search(r"data-step-error\b", code), (
        "a failed step must show its error as data-step-error (STEP-07)"
    )
    assert re.search(r"data-step-trace\b", code), (
        "the trace of a failed step must be reachable as data-step-trace (STEP-07)"
    )


def test_a_step_is_rerun_through_its_route_and_the_invalidated_steps_are_shown() -> None:
    """Vérifie UI-20, STEP-09 : la relance d'une étape passe par
    `POST /books/{slug}/steps/{step}/rerun`, qui répond `RerunPlanned{job_id, step,
    scheduled_for, invalidated}`. L'écran montre les étapes invalidées : relancer P6
    remet P7 et P8 à `pending`, donc efface le plan de résumés déjà validé — ce que
    l'utilisateur doit voir, et non découvrir au rechargement suivant."""
    caller = assert_route_called(RERUN_ROUTE, "post", by=JOBS_DATA)
    assert set(properties("RerunPlanned")) == {"job_id", "step", "scheduled_for", "invalidated"}
    assert "invalidateQueries" in caller, (
        "a rerun changes the job and the document: both are stale afterwards (STEP-09)"
    )
    code = source(JOBS_PAGE)
    assert re.search(r"data-step-rerun\b", code), (
        "Jobs.tsx must offer the rerun of a step as data-step-rerun (STEP-09)"
    )
    assert re.search(r"data-rerun-invalidated\b", code), (
        "the steps invalidated by a rerun must be shown as data-rerun-invalidated (STEP-09)"
    )


def test_a_scheduled_job_can_be_forced_to_run_immediately() -> None:
    """Vérifie UI-20, SCH-08 : l'écran offre l'exécution immédiate d'un job planifié
    (`POST /jobs/{job_id}/run-now`), réservée au rôle `batch`. La route avance l'échéance
    des étapes `scheduled` sans les exécuter : un job qui n'a aucune étape `scheduled` n'a
    rien à avancer, et proposer la commande y serait une action sans effet.

    Que la commande soit refusée en l'absence d'étape `scheduled` est vérifié par
    `Jobs.test.tsx`."""
    caller = assert_route_called(RUN_NOW_ROUTE, "post", by=JOBS_DATA)
    assert "invalidateQueries" in caller, (
        "forcing a job forward changes its steps: the job is stale afterwards (SCH-08)"
    )
    code = source(JOBS_PAGE)
    assert re.search(r"data-job-run-now\b", code), (
        "Jobs.tsx must offer the immediate execution as data-job-run-now (SCH-08)"
    )
    assert re.search(r"[\"']scheduled[\"']", code), (
        "the immediate execution is only offered for a job with scheduled steps (SCH-08)"
    )


# --- règles communes aux écrans du ticket --------------------------------------------


@pytest.mark.parametrize("path", [p.relative_to(SRC).as_posix() for p in TICKET_FILES])
def test_the_screens_never_call_the_api_nor_fetch_directly(path: str) -> None:
    """Vérifie UI-19, UI-20, UI-03, API-04 : ni le panel de configuration, ni l'écran de
    dépôt, ni le suivi n'appellent `apiClient` ou `fetch` — ils reçoivent leurs données en
    props et remontent leurs écritures par rappel. C'est ce qui rend les tests Vitest
    possibles sans réseau (QA-06), et ce qui garde le dépôt des octets dans
    `api/artifactFiles.ts`, seul module autorisé à nommer `fetch` avec `api/client.ts`."""
    code = source(SRC / path)
    assert "apiClient" not in code, f"{path} must receive its data from a hook, not call the API"
    assert not FETCH_CALL.search(code), (
        f"{path} must not call fetch: the API client is generated (API-04)"
    )


@pytest.mark.parametrize(
    "path", [p.relative_to(SRC).as_posix() for p in (NEW_INGESTION_PAGE, JOBS_PAGE)]
)
def test_the_screens_show_document_text_through_the_text_container(path: str) -> None:
    """Vérifie UI-19, UI-20, NFR-ML-04 : ces écrans affichent du texte venu du document —
    le nom d'origine des fichiers déposés, qui peut être arabe — et des messages d'erreur.
    Ils passent donc par le conteneur `components/Text.tsx`, ou portent `dir="auto"`."""
    code = source(SRC / path)
    assert TEXT_IMPORT.search(code) or DIR_AUTO.search(code), (
        f'{path} must display document text through <Text> or carry dir="auto" (NFR-ML-04)'
    )


@pytest.mark.parametrize("path", [p.relative_to(SRC).as_posix() for p in TICKET_FILES])
def test_every_label_of_the_screens_comes_from_the_translation_file(path: str) -> None:
    """Vérifie UI-19, UI-20, UI-04 : chaque libellé vient de `fr.json` par `t("…")`, et
    toutes les clés utilisées y existent — une clé manquante s'afficherait telle quelle à
    l'écran. Le panel de configuration tire en plus ses libellés de champs du schéma
    (`title`, `description`) : ce sont des données, pas des chaînes du code (CFG-03)."""
    keys = translation_keys(SRC / path)
    known = set(translations())
    assert keys <= known, f"{path}: keys missing from fr.json: {sorted(keys - known)}"


@pytest.mark.parametrize(
    "path", [p.relative_to(SRC).as_posix() for p in (NEW_INGESTION_PAGE, JOBS_PAGE)]
)
def test_the_screens_of_the_ticket_are_translated(path: str) -> None:
    """Vérifie UI-19, UI-20, UI-04 : l'écran de dépôt et le suivi affichent des libellés —
    titres, états, commandes — et les prennent tous dans `fr.json`."""
    assert translation_keys(SRC / path), (
        f"{path} must take its labels from the translation file (UI-04)"
    )


SCREEN_ROUTES = {
    "NewIngestion": r"/ingestion\"",
    "Jobs": r"/jobs/:jobId",
}


@pytest.mark.parametrize(("screen", "pattern"), sorted(SCREEN_ROUTES.items()))
def test_each_screen_of_the_ticket_has_its_own_url(screen: str, pattern: str) -> None:
    """Vérifie UI-19, UI-20, UI-01 : le dépôt est atteignable sur `/ingestion` et le suivi
    d'un job sur `/jobs/:jobId`, déclarés dans `web/src/routes.tsx`. Le suivi est adressé
    par le `job_id` parce que `GET /jobs/{job_id}` est la seule lecture qu'offre le §12."""
    routes = source(SRC / "routes.tsx")
    assert f"<{screen}" in routes, f"{screen} is not mounted by any route (UI-01)"
    assert re.search(pattern, routes), f"{screen} must be routed on a path matching {pattern!r}"


@pytest.mark.parametrize(
    "path",
    [
        "api/ingestion.ts",
        "api/jobs.ts",
        "components/config-form/ConfigForm.tsx",
        "pages/NewIngestion.tsx",
        "pages/Jobs.tsx",
    ],
)
def test_the_files_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-19, UI-20 : la couche de données du dépôt et du suivi, le panel de
    configuration générique, l'écran de dépôt et l'écran de suivi sont en place."""
    code = source(SRC / path)
    assert code.strip(), f"{path} must not be an empty placeholder"


@pytest.mark.parametrize(
    "path",
    [
        "components/config-form/ConfigForm.test.tsx",
        "pages/NewIngestion.test.tsx",
        "pages/Jobs.test.tsx",
    ],
)
def test_the_behaviour_tests_of_the_ticket_exist(path: str) -> None:
    """Vérifie UI-19, UI-20, CFG-03 : le comportement de ces écrans est couvert par des
    tests Vitest, que ce fichier ne peut pas remplacer — un champ ajouté au schéma qui
    apparaît dans le formulaire sans toucher au code, un corps réduit aux seules valeurs
    modifiées, un `tester` privé du choix de planification, l'heure prévue d'une étape
    `scheduled` : rien de cela ne se vérifie par lecture de code. Ces tests citent leurs
    exigences dans leur en-tête de fichier, mais `scripts/trace.py` ne les lit pas : d'où
    ce test, qui garantit leur existence."""
    code = read(SRC / path)
    assert "it(" in code or "test(" in code, f"{path} must contain at least one Vitest case"


# --- lecture du JSON Schema ----------------------------------------------------------


def _schema_property_names(node: Any) -> set[str]:
    """Tous les noms de propriétés d'un JSON Schema, `$defs` compris.

    Ce n'est pas une résolution de `$ref` : on cherche seulement les noms qu'un
    formulaire généré ne doit pas avoir besoin d'écrire.
    """
    names: set[str] = set()
    if isinstance(node, dict):
        for key, value in node.items():
            if key == "properties" and isinstance(value, dict):
                names |= set(value)
            names |= _schema_property_names(value)
    elif isinstance(node, list):
        for item in node:
            names |= _schema_property_names(item)
    return names
