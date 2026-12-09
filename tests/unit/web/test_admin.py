"""Tests statiques de l'administration (UI-21) et de son tableau de bord (NFR-41, SEQ-11).

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Les tests
Vitest, écrits en TypeScript, sont invisibles pour la traçabilité. Comme pour T-045 à
T-048 et T-060 (`test_front_socle.py`, `test_document_screens.py`,
`test_review_screens.py`, `test_batch_review.py`, dont ce fichier reprend la méthode), la
traçabilité des exigences du front passe par ce fichier, qui inspecte **statiquement**
`web/`.

**Périmètre.** UI-21 réunit cinq volets — demandes, utilisateurs (rôles et quotas),
configuration par défaut et presets, profils partagés, tableau de bord — qui vivent
chacun dans son écran sous `web/src/pages/admin/`. Les comportements (un refus sans motif
indisponible, un `PATCH` partiel, un indicateur absent qui ne s'affiche pas « 0 ») sont
couverts par des tests Vitest à côté des écrans :

- `web/src/pages/admin/Requests.test.tsx`
- `web/src/pages/admin/Users.test.tsx`
- `web/src/pages/admin/Config.test.tsx`
- `web/src/pages/admin/SharedProfiles.test.tsx`
- `web/src/pages/admin/Dashboard.test.tsx`

Ce fichier ne couvre **pas** NFR-40 (journaux structurés) ni le calcul des indicateurs
côté API : ils sont couverts par `tests/unit/test_logging.py` et
`tests/unit/api/test_admin_dashboard.py`.

**La proportion de pages en repli vision est exigée comme les autres.** Elle a longtemps
été déclarée incalculable, à tort : `PageText.ocr_fallback` marque chaque page retraitée
par le `VisionProvider` (P5-11) et P5 persiste ce drapeau dans
`05_extract/pages.jsonl`. L'indicateur est donc servi par la route, et l'écran doit
l'afficher comme les huit autres.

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

ADMIN = SRC / "pages" / "admin"
ADMIN_DATA = SRC / "api" / "admin.ts"

#: Un écran par volet d'UI-21, dans l'ordre de l'exigence.
SCREENS = {
    "Requests": ADMIN / "Requests.tsx",
    "Users": ADMIN / "Users.tsx",
    "Config": ADMIN / "Config.tsx",
    "SharedProfiles": ADMIN / "SharedProfiles.tsx",
    "Dashboard": ADMIN / "Dashboard.tsx",
}

#: L'URL de chaque volet : chemin absolu, ou segment relatif sous une route `/admin`.
SCREEN_SEGMENTS = {
    "Requests": "requests",
    "Users": "users",
    "Config": "config",
    "SharedProfiles": "profiles",
    "Dashboard": "dashboard",
}

FETCH_CALL = re.compile(r"\bfetch\s*\(")
DIR_AUTO = re.compile(r"""dir\s*=\s*(["']auto["']|\{\s*["']auto["']\s*\})""")
TEXT_IMPORT = re.compile(r"""from\s+["'](?:@/components/Text|\.{1,2}(?:/\w+)*/Text)["']""")
TEMPLATED_T = re.compile(r"\bt\(\s*`")
QUOTED = re.compile(r"""["']([A-Za-z_][A-Za-z0-9_]*)["']""")
ADMIN_GUARD = re.compile(r"""atLeast\(\s*[^,()]+(?:\([^()]*\))?[^,()]*,\s*["']admin["']\s*\)""")

REQUESTS_ROUTE = "/requests"
APPROVE_ROUTE = "/requests/{request_id}/approve"
REJECT_ROUTE = "/requests/{request_id}/reject"
USERS_ROUTE = "/admin/users"
USER_ROUTE = "/admin/users/{user_id}"
CONFIG_ROUTE = "/admin/config"
DASHBOARD_ROUTE = "/admin/dashboard"
PROFILES_ROUTE = "/translation-profiles"
PROFILE_ROUTE = "/translation-profiles/{profile_id}"

#: Les indicateurs de NFR-41, tels que `GET /admin/dashboard` les sert.
NFR41_INDICATORS = (
    "documents_by_status",
    "duration_by_step",
    "runs_by_step",
    "error_rate",
    "pages_processed",
    "manual_toc_ratio",
    "cost_by_document",
    "cost_by_model",
    "cost_by_month",
    "vision_fallback_ratio",
)


def source(path: Path) -> str:
    """Le code d'un fichier du front, commentaires retirés."""
    return strip_comments(read(path))


def data_layer_files() -> dict[Path, str]:
    """Le code de la couche de données (`web/src/api/`, `web/src/hooks/`), par fichier."""
    files = {
        path: strip_comments(text)
        for path, text in tsx_sources().items()
        if path.is_relative_to(SRC / "api") or path.is_relative_to(SRC / "hooks")
    }
    assert files, "missing data layer: web/src/api/ or web/src/hooks/"
    return files


def data_layer() -> str:
    return " ".join(data_layer_files().values())


def openapi() -> dict[str, object]:
    document: dict[str, object] = json.loads(read(WEB / "openapi.json"))
    return document


def api_routes() -> dict[str, list[str]]:
    """Les routes de `web/openapi.json` et leurs méthodes : le contrat publié par l'API,
    duquel le client du front est généré (API-04)."""
    paths = openapi()["paths"]
    assert isinstance(paths, dict)
    return {path: sorted(item) for path, item in paths.items()}


def schema(name: str) -> dict[str, object]:
    components = openapi()["components"]
    assert isinstance(components, dict)
    schemas = components["schemas"]
    assert isinstance(schemas, dict)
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


def enum_of(name: str) -> list[str]:
    """Les valeurs d'une énumération, lues dans le client **généré** (`schema.d.ts`).

    Le client généré est la seule vue du domaine qu'ait le front : lire l'énumération
    ailleurs laisserait passer un libellé manquant pour une valeur que le front voit
    pourtant (API-04).
    """
    text = read(SRC / "api" / "schema.d.ts")
    declaration = re.search(rf"^\s*{name}:\s*([^;]+);", text, flags=re.MULTILINE)
    assert declaration is not None, f"{name} is absent from the generated client schema.d.ts"
    values = re.findall(r"\"([^\"]+)\"", declaration.group(1))
    assert values, f"{name} has no string value in schema.d.ts: {declaration.group(1)!r}"
    return values


# --- les fichiers du volet d'administration -----------------------------------------


@pytest.mark.parametrize("name", sorted(SCREENS))
def test_each_panel_of_the_administration_has_its_own_screen(name: str) -> None:
    """Vérifie UI-21 : l'administration a un écran par volet de l'exigence — demandes,
    utilisateurs (rôles et quotas), configuration par défaut et presets, profils partagés,
    tableau de bord —, tous sous `web/src/pages/admin/`.

    Un seul écran monolithique rendrait l'URL d'UI-01 unique pour cinq usages, et chaque
    volet dépend de lectures différentes : une erreur sur le tableau de bord masquerait la
    file des demandes."""
    code = source(SCREENS[name])
    assert code.strip(), f"{SCREENS[name].name} must not be an empty placeholder"
    assert f"export function {name}" in code or f"export const {name}" in code, (
        f"{SCREENS[name].name} must export the component {name} (UI-21)"
    )


def test_the_administration_has_its_own_data_layer() -> None:
    """Vérifie UI-21, API-04 : les lectures et écritures de l'administration vivent dans
    `web/src/api/admin.ts`, derrière le client généré. Les écrans restent des fonctions de
    leurs props, ce qui rend leur comportement testable sans réseau (QA-06)."""
    code = source(ADMIN_DATA)
    assert code.strip(), "web/src/api/admin.ts must not be an empty placeholder"
    assert "apiClient" in code, "the admin data layer must go through the generated client"


@pytest.mark.parametrize("name", sorted(SCREENS))
def test_the_administration_screens_never_call_the_api_nor_fetch_directly(name: str) -> None:
    """Vérifie UI-21, API-04 : aucun écran d'administration n'appelle `apiClient` ni
    `fetch` — seuls `api/client.ts` et `api/artifactFiles.ts` nomment `fetch`. Les écrans
    reçoivent leurs données en props et remontent leurs écritures par rappel."""
    code = source(SCREENS[name])
    assert not FETCH_CALL.search(code), (
        f"{SCREENS[name].name} must not call fetch: the API client is generated (API-04)"
    )
    assert "apiClient" not in code, (
        f"{SCREENS[name].name} must receive its data from a hook, not call the API"
    )


# --- UI-21 : les routes que l'administration consomme --------------------------------


def test_the_pending_requests_are_read_through_the_generated_client() -> None:
    """Vérifie UI-21, ROLE-05 : la file des demandes est lue par `GET /requests`, qui rend
    **toutes** les demandes à un `admin` (ROLE-13). C'est la seule lecture qui existe :
    aucune route ne donne une demande seule."""
    assert_route_called(REQUESTS_ROUTE, "get")


def test_a_request_is_approved_with_its_configuration_and_its_preset() -> None:
    """Vérifie UI-21, ROLE-05 : approuver passe par
    `POST /requests/{request_id}/approve`, dont le corps porte `config`, `preset`,
    `llm_schedule` et `review_gate` (`ApproveBody`). C'est l'`admin` qui fixe la
    configuration du job créé : un corps vide lancerait l'ingestion sur la configuration
    par défaut sans que personne l'ait choisie."""
    caller = assert_route_called(APPROVE_ROUTE, "post")
    assert set(properties("ApproveBody")) == {"config", "preset", "llm_schedule", "review_gate"}
    for field in ("config", "preset"):
        assert re.search(rf"\b{field}\b", caller), (
            f"the body of POST {APPROVE_ROUTE} carries {field} (ApproveBody)"
        )


def test_a_rejection_carries_its_reason() -> None:
    """Vérifie UI-21, ROLE-05 : refuser passe par `POST /requests/{request_id}/reject`,
    dont le corps exige `reason` (`RejectBody`, champ obligatoire). Le motif est conservé
    dans `IngestionRequest.admin_comment` : c'est la seule explication que le demandeur
    recevra, donc un refus sans motif n'est pas acceptable — et serait de toute façon
    refusé par l'API (422)."""
    caller = assert_route_called(REJECT_ROUTE, "post")
    assert set(properties("RejectBody")) == {"reason"}
    assert schema("RejectBody")["required"] == ["reason"], (
        "RejectBody.reason is mandatory: an empty rejection would be refused (422)"
    )
    assert re.search(r"\breason\b", caller), f"the body of POST {REJECT_ROUTE} carries reason"
    assert "admin_comment" in properties("IngestionRequest"), (
        "sanity check: the reason is kept in IngestionRequest.admin_comment"
    )


def test_the_requests_screen_shows_the_rights_declaration_and_the_status() -> None:
    """Vérifie UI-21, NFR-32 : chaque demande est présentée avec son demandeur
    (`user_id`), le document déposé (`upload_uri`), la déclaration de droits
    (`rights_declaration`, horodatée par le serveur) et son statut.

    La déclaration de droits est la raison d'être de la validation : approuver sans
    l'avoir sous les yeux ferait de ROLE-05 une formalité."""
    code = source(SCREENS["Requests"])
    for field in ("user_id", "upload_uri", "rights_declaration", "status"):
        assert re.search(rf"\b{field}\b", code), f"Requests.tsx must show IngestionRequest.{field}"
    assert re.search(r"data-request\b", code), (
        "each request must be addressable as data-request, as in Batches.tsx (UI-21)"
    )


def test_the_users_their_roles_and_their_quotas_are_read_and_patched() -> None:
    """Vérifie UI-21, ROLE-05, ROLE-14 : les utilisateurs sont lus par `GET /admin/users`
    et modifiés par `PATCH /admin/users/{user_id}`, dont le corps porte `role`, `quotas`
    et `disabled`. Les quotas sont ceux de ROLE-14
    (`Quotas{pages_per_month, cost_per_month_usd, pending_requests}`)."""
    assert_route_called(USERS_ROUTE, "get")
    caller = assert_route_called(USER_ROUTE, "patch")
    for field in ("role", "quotas", "disabled"):
        assert re.search(rf"\b{field}\b", caller), (
            f"the body of PATCH {USER_ROUTE} carries {field} (UserUpdate)"
        )
    assert set(properties("Quotas")) == {
        "pages_per_month",
        "cost_per_month_usd",
        "pending_requests",
    }
    code = source(SCREENS["Users"])
    for field in ("role", "quotas", "disabled"):
        assert re.search(rf"\b{field}\b", code), f"Users.tsx must offer to edit User.{field}"


def test_the_default_configuration_is_read_and_written_as_a_fragment() -> None:
    """Vérifie UI-21, DATA-13, CFG-05 : la configuration par défaut est lue par
    `GET /admin/config` (réponse `ConfigView{config, presets}`) et écrite par
    `PUT /admin/config` (corps `ConfigBody{config}`).

    Le corps ne porte **que** `config` : les presets sont des fichiers (CFG-05) et un corps
    qui tenterait de les redéfinir serait refusé. L'écran ne peut donc pas les proposer en
    écriture."""
    assert_route_called(CONFIG_ROUTE, "get")
    caller = assert_route_called(CONFIG_ROUTE, "put")
    assert set(properties("ConfigBody")) == {"config"}, (
        "PUT /admin/config takes only the fragment: presets stay files (CFG-05)"
    )
    # `>=` et non `==` : rien dans la spec ne fixe la forme de cette réponse. T-062 y
    # ajoute `defaults`, le fragment `AdminDefaults` **brut** : sans lui, le formulaire ne
    # peut pas se préremplir et tout réglage non resaisi est effacé au premier `PUT`.
    # L'écran doit donc lire ce champ, et non la seule configuration résolue.
    assert set(properties("ConfigView")) >= {"config", "presets", "defaults"}
    assert re.search(r"\bdefaults\b", source(SCREENS["Config"])), (
        "Config.tsx must open the form on the stored AdminDefaults fragment (DATA-13, T-062)"
    )
    assert re.search(r"\bconfig\b", caller), "the body of PUT /admin/config carries config"


def test_the_dashboard_is_read_through_the_generated_client() -> None:
    """Vérifie UI-21, NFR-41 : le tableau de bord est lu par `GET /admin/dashboard`, qui
    agrège les indicateurs. Rien n'est recalculé dans le front : un indicateur dérivé côté
    client dériverait de celui de l'API."""
    assert_route_called(DASHBOARD_ROUTE, "get")


def test_the_shared_profiles_are_read_created_and_modified() -> None:
    """Vérifie UI-21, ROLE-05, P11-04 : les profils de traduction sont lus par
    `GET /translation-profiles`, créés par `POST` et modifiés par
    `PATCH /translation-profiles/{profile_id}`. Un profil `shared` n'est modifiable que
    par un `admin` : c'est la raison pour laquelle le volet existe ici."""
    assert_route_called(PROFILES_ROUTE, "get")
    assert_route_called(PROFILES_ROUTE, "post")
    assert_route_called(PROFILE_ROUTE, "patch")
    assert "shared" in properties("TranslationProfile"), (
        "sanity check: TranslationProfile.shared distinguishes a shared profile (ROLE-05)"
    )
    code = source(SCREENS["SharedProfiles"])
    assert re.search(r"\bshared\b", code), (
        "SharedProfiles.tsx must distinguish shared profiles from personal ones (ROLE-05)"
    )


@pytest.mark.parametrize(
    ("path", "method"),
    [(APPROVE_ROUTE, "post"), (REJECT_ROUTE, "post"), (USER_ROUTE, "patch"), (CONFIG_ROUTE, "put")],
)
def test_each_administration_write_invalidates_what_it_changes(path: str, method: str) -> None:
    """Vérifie UI-21 : approuver, refuser, modifier un utilisateur et enregistrer la
    configuration par défaut changent ce que les écrans affichent. Chaque écriture invalide
    donc ses lectures, sans quoi la file des demandes continuerait de proposer d'approuver
    une demande déjà approuvée — que l'API refuserait."""
    caller = assert_route_called(path, method)
    assert "invalidateQueries" in caller, (
        f"{method.upper()} {path} must invalidate the queries it makes stale"
    )


# --- UI-01 : l'administration est atteignable, et réservée à l'`admin` ---------------


@pytest.mark.parametrize("name", sorted(SCREENS))
def test_each_administration_panel_is_reachable_by_its_own_url(name: str) -> None:
    """Vérifie UI-21, UI-01 : chaque volet de l'administration est atteignable par une URL
    propre, déclarée dans `web/src/routes.tsx` sous `/admin`. Un volet sans URL ne
    s'atteindrait qu'en traversant un autre écran, et ne serait ni partageable ni
    rechargeable."""
    routes = source(SRC / "routes.tsx")
    assert f"<{name}" in routes, f"{name} is not mounted by any route (UI-01)"
    segment = SCREEN_SEGMENTS[name]
    assert re.search(rf"""path=["'](?:/admin/)?{segment}["']""", routes), (
        f"{name} must be routed under /admin/{segment} (UI-01)"
    )
    assert "/admin" in routes, "the administration must live under a /admin path (UI-01)"


def test_the_administration_is_offered_to_the_admin_role_only() -> None:
    """Vérifie UI-21, ROLE-05, ROLE-10 : l'administration n'est offerte qu'au rôle `admin`,
    et la comparaison passe par `atLeast(role, "admin")` — les rôles sont cumulatifs
    (ROLE-10), et une égalité écrite en dur casserait au premier rôle ajouté.

    Le rôle vient de `GET /me`, jamais d'un jeton décodé dans le front : les routes
    `/admin/*` exigent de toute façon ce rôle côté serveur, et ce test ne vérifie que ce
    que l'interface **propose** — proposer une action refusée est un piège à clics."""
    guarded = {
        path: text
        for path, text in tsx_sources().items()
        if ADMIN_GUARD.search(strip_comments(text))
        and (path.name == "routes.tsx" or path.is_relative_to(ADMIN) or path.name == "App.tsx")
    }
    assert guarded, (
        'the admin area must be guarded by atLeast(role, "admin") in routes.tsx, App.tsx '
        "or a guard under pages/admin/ (ROLE-05, ROLE-10)"
    )
    assert "useMe" in source(SRC / "routes.tsx") or any(
        "useMe" in strip_comments(text) for text in guarded.values()
    ), "the role must come from GET /me, not from a token decoded in the front (API-02)"


# --- CFG-03 : le panel de configuration vient du JSON Schema -------------------------


def test_the_default_configuration_panel_is_built_from_the_json_schema() -> None:
    """Vérifie UI-21, CFG-03 : le volet de configuration réutilise `ConfigForm`, construit
    depuis `schemas/v1/config.schema.json`. Un second formulaire écrit à la main dériverait
    du modèle dès la première option ajoutée."""
    code = source(SCREENS["Config"])
    assert "ConfigForm" in code, (
        "Config.tsx must reuse ConfigForm, built from the JSON Schema (CFG-03)"
    )
    assert re.search(r"""from\s+["'][^"']*config-form/ConfigForm["']""", code), (
        "Config.tsx must import ConfigForm rather than re-implement it (CFG-03)"
    )


def test_the_configuration_panel_names_no_configuration_option() -> None:
    """Vérifie UI-21, CFG-03 : « le front DOIT construire le panel de configuration à
    partir de ce schéma ». L'écran ne nomme donc **aucune** option de `PipelineConfig` :
    une liste de champs recopiée ici serait une seconde source de vérité, muette sur toute
    option ajoutée au modèle."""
    document = json.loads(read(WEB / "config.schema.json"))
    options: set[str] = set(document.get("properties", {}))
    for definition in document.get("$defs", {}).values():
        options |= set(definition.get("properties", {}))
    assert options, "sanity check: web/config.schema.json declares configuration options"

    quoted = set(QUOTED.findall(source(SCREENS["Config"])))
    assert not (quoted & options), (
        "Config.tsx must not name configuration options, the schema does: "
        f"{sorted(quoted & options)} (CFG-03)"
    )


def test_the_shipped_presets_are_listed_from_the_api_and_never_edited() -> None:
    """Vérifie UI-21, CFG-05 : les presets `fast`, `quality` et `arabic_scanned` sont
    définis dans `config/presets/` et servis par `GET /admin/config`. L'écran les affiche
    tels quels : il n'en écrit aucun nom en dur et n'offre ni création ni modification,
    puisque `PUT /admin/config` refuse un corps qui tenterait de les redéfinir."""
    code = source(SCREENS["Config"])
    shipped = json.loads(read(WEB / "presets.json"))
    assert set(shipped) >= {"fast", "quality", "arabic_scanned"}, (
        f"sanity check: the three presets of CFG-05 are shipped, got {shipped}"
    )
    quoted = set(QUOTED.findall(code))
    assert not (quoted & set(shipped)), (
        f"Config.tsx must list the presets served by the API, not hardcode them: "
        f"{sorted(quoted & set(shipped))} (CFG-05)"
    )
    assert re.search(r"data-admin-preset\b", code), (
        "each preset must be addressable as data-admin-preset (CFG-05)"
    )


# --- UI-04 : aucune valeur du domaine affichée brute ---------------------------------


def _has_literal_label(value: str, stem: str) -> bool:
    """Vrai si `value` est associée à un appel littéral `t("…")` quelque part.

    On cherche la forme `"<valeur>": t("clé")`, comme `lib/documentState.ts` le fait pour
    les états d'un document : c'est ce qui permet à `tsc` de vérifier l'exhaustivité d'un
    `Record<Role, string>` et à la garde d'UI-04 de voir la clé. Citer la valeur toute
    seule — un `ROLE_ORDER` qui l'énumère, une comparaison — ne prouve aucun libellé, donc
    ne compte pas.

    Les tables peuvent vivre dans un écran d'administration ou dans un module partagé dont
    le nom évoque la valeur (`lib/roles.ts`, `lib/requestStatus.ts`) : on cherche les deux.
    """
    candidates = " ".join(
        strip_comments(text)
        for path, text in tsx_sources().items()
        if path.is_relative_to(ADMIN) or stem in path.stem.lower()
    )
    return re.search(rf"""["']{value}["']\s*:\s*t\(\s*["'][^"']+["']""", candidates) is not None


@pytest.mark.parametrize("name", sorted(SCREENS))
def test_every_label_of_the_administration_comes_from_the_translation_file(name: str) -> None:
    """Vérifie UI-21, UI-04 : chaque écran d'administration tire ses libellés de `fr.json`
    par `t("…")`, et toutes les clés qu'il utilise y existent — un libellé manquant
    s'afficherait sous forme de clé brute."""
    keys = translation_keys(SCREENS[name])
    assert keys, f"{SCREENS[name].name} must take its labels from the translation file (UI-04)"
    known = set(translations())
    assert keys <= known, f"{SCREENS[name].name}: keys missing from fr.json: {sorted(keys - known)}"


@pytest.mark.parametrize("name", sorted(SCREENS))
def test_the_administration_uses_no_templated_translation_key(name: str) -> None:
    """Vérifie UI-21, UI-04 : aucun appel ``t(`…${valeur}`)``. Un gabarit échappe à la
    garde des clés : une clé manquante ne se verrait qu'à l'exécution, sous la forme d'une
    clé brute affichée à l'utilisateur."""
    assert not TEMPLATED_T.search(source(SCREENS[name])), (
        "a templated t(`…`) call escapes the key guard: write the keys in clear (UI-04)"
    )


def test_every_role_has_its_own_label() -> None:
    """Vérifie UI-21, UI-04, ROLE-05 : chaque valeur de `Role` du client généré a son
    libellé littéral. Un rôle affiché brut (`oneshot`) est un terme d'implémentation ;
    surtout, c'est la valeur que l'`admin` attribue, et attribuer un rôle qu'on ne sait pas
    nommer est la meilleure façon de donner le mauvais."""
    roles = enum_of("Role")
    assert roles == ["viewer", "tester", "oneshot", "batch", "admin"], (
        f"sanity check: the cumulative roles of ROLE-10, got {roles}"
    )
    missing = [role for role in roles if not _has_literal_label(role, "role")]
    assert not missing, (
        f'each Role must be mapped to its own literal t("…") label: missing {missing} (UI-04)'
    )


def test_every_request_status_has_its_own_label() -> None:
    """Vérifie UI-21, UI-04 : chaque valeur de `RequestStatus` (`pending`, `approved`,
    `rejected`) a son libellé littéral. Le statut est ce qui dit si la demande attend
    encore une décision : l'afficher brut laisse l'`admin` deviner."""
    statuses = enum_of("RequestStatus")
    assert statuses == ["pending", "approved", "rejected"], (
        f"sanity check: the three statuses of IngestionRequest, got {statuses}"
    )
    missing = [status for status in statuses if not _has_literal_label(status, "request")]
    assert not missing, (
        'each RequestStatus must be mapped to its own literal t("…") label: '
        f"missing {missing} (UI-04)"
    )


@pytest.mark.parametrize("name", ["Requests", "Users", "SharedProfiles"])
def test_the_administration_shows_user_text_through_the_text_container(name: str) -> None:
    """Vérifie UI-21, NFR-ML-04 : ces écrans affichent du texte qui peut être arabe ou mixte
    — le nom du fichier déposé, la déclaration de droits, le nom affiché d'un utilisateur,
    le nom d'un profil. Ils passent donc par le conteneur `components/Text.tsx`, ou portent
    `dir="auto"`."""
    code = source(SCREENS[name])
    assert TEXT_IMPORT.search(code) or DIR_AUTO.search(code), (
        f'{SCREENS[name].name} must display text through <Text> or carry dir="auto"'
    )


# --- NFR-41 et SEQ-11 : le tableau de bord ------------------------------------------


@pytest.mark.parametrize("indicator", NFR41_INDICATORS)
def test_the_dashboard_screen_shows_each_indicator_served_by_the_api(indicator: str) -> None:
    """Vérifie UI-21, NFR-41 : le tableau de bord présente chaque indicateur servi par
    `GET /admin/dashboard` — documents par statut, durée et nombre d'exécutions par étape,
    taux d'erreur, pages traitées, proportion de TDM corrigée manuellement, coût par
    document, par modèle et par mois.

    La « proportion de pages en repli vision » en fait partie : `NFR41_INDICATORS` la
    contient, la route la sert depuis le drapeau `ocr_fallback` de chaque page (P5-11), et
    le test qui la réclame explicitement est juste en dessous."""
    assert indicator in properties("Dashboard"), (
        f"sanity check: GET /admin/dashboard serves {indicator} (NFR-41)"
    )
    code = source(SCREENS["Dashboard"])
    assert re.search(rf"\b{indicator}\b", code), (
        f"Dashboard.tsx must show the {indicator} indicator (NFR-41)"
    )


def test_the_dashboard_shows_the_vision_fallback_share_without_recomputing_it() -> None:
    """Vérifie UI-21, NFR-41 : la proportion de pages en repli vision est servie par
    `GET /admin/dashboard` et affichée telle quelle.

    L'écran ne la recalcule pas : le numérateur est le drapeau `ocr_fallback` de chaque
    page, que seule l'API lit (`05_extract/pages.jsonl`), et une proportion dérivée côté
    client dériverait de celle de l'API."""
    field = sorted(key for key in properties("Dashboard") if "vision" in key)
    assert field == ["vision_fallback_ratio"], (
        f"GET /admin/dashboard must serve the vision fallback share (NFR-41), got {field}"
    )
    code = source(SCREENS["Dashboard"])
    assert re.search(r"\bvision_fallback_ratio\b", code), (
        "Dashboard.tsx must show the vision fallback share (NFR-41)"
    )
    assert "ocr_fallback" not in code, (
        "the share is served aggregated: the front never reads the per-page flag (UI-21)"
    )


def test_the_dashboard_lists_the_documents_awaiting_validation_for_too_long() -> None:
    """Vérifie UI-21, SEQ-11 : un document à l'état `awaiting_validation` depuis plus de
    `stale_after_days` est signalé dans le tableau de bord, avec son `slug` — sans lui, le
    signalement ne mène à rien.

    Le nom du champ est lu dans le contrat publié plutôt qu'écrit ici : l'indicateur
    appartient à `GET /admin/dashboard`, et le dupliquer en dur ferait deux sources de
    vérité."""
    field = sorted(key for key in properties("Dashboard") if "stale" in key or "awaiting" in key)
    assert field, (
        "GET /admin/dashboard must report the documents awaiting validation for too long "
        "(SEQ-11): no property of Dashboard mentions it"
    )
    code = source(SCREENS["Dashboard"])
    assert any(re.search(rf"\b{key}\b", code) for key in field), (
        f"Dashboard.tsx must list the documents flagged by SEQ-11 ({field})"
    )
    assert re.search(r"data-dashboard-stale\b", code), (
        "each flagged document must be addressable as data-dashboard-stale (SEQ-11)"
    )


# --- les tests de comportement, que ce fichier ne remplace pas -----------------------


@pytest.mark.parametrize("name", sorted(SCREENS))
def test_the_behaviour_tests_of_the_administration_exist(name: str) -> None:
    """Vérifie UI-21, NFR-41, SEQ-11 : le comportement de chaque volet est couvert par des
    tests Vitest, que ce fichier ne peut pas remplacer — un refus sans motif indisponible,
    un `PATCH` qui ne porte que le champ modifié, un `admin` qui ne peut pas se retirer son
    propre rôle, un refus `INVALID_CONFIG` affiché sans perdre la saisie, un indicateur
    absent qui ne s'affiche pas « 0 % » : rien de cela ne se vérifie par lecture de code.

    Ces tests citent leurs exigences dans leur en-tête et dans leurs `describe`, mais
    `scripts/trace.py` ne les lit pas : d'où ce test, qui garantit leur existence."""
    path = SCREENS[name].with_suffix(".test.tsx")
    code = read(path)
    assert "it(" in code or "test(" in code, f"{path.name} must contain at least one Vitest case"
