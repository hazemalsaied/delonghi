"""Tests statiques des actions conditionnées au rôle et au propriétaire (T-059).

Exigences : ROLE-05, ROLE-10, ROLE-11, ROLE-12, ROLE-13, UI-18.

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Les tests
Vitest, écrits en TypeScript, sont invisibles pour la traçabilité. Ce fichier reprend
donc la méthode de `test_front_socle.py`, `test_document_screens.py` et `test_admin.py` :
il inspecte **statiquement** `web/` (et, pour les minima de rôle, les routes de l'API).

**Ce que ce fichier ne prouve pas.** Une garde d'interface n'est pas une garde de
sécurité : elle ne fait que cesser de proposer ce que le serveur refuserait. La décision
reste celle des routes — `require_role`, `owned_book`, `_writable_or_error` —, couvertes
par `tests/unit/api/`. D'où le test qui exige que le bandeau d'échec de T-047 reste
affiché : si l'écran filtrait *à la place* du serveur, le refus deviendrait invisible et
le filtre deviendrait la seule protection apparente.

**Le minimum exigé n'est jamais recopié ici** : il est lu dans le `require_role(...)` de
la route concernée. Recopier « tester » ou « oneshot » dans ce fichier en ferait une
seconde source de vérité, muette le jour où la route change d'avis.

Les comportements — un bouton absent, une case désactivée, un profil possédé qui reste
modifiable — sont couverts par des tests Vitest à côté des écrans :

- `web/src/pages/TranslationProfiles.test.tsx`
- `web/src/pages/Book.test.tsx`
- `web/src/pages/Cover.test.tsx`
- `web/src/pages/Translations.test.tsx`
- `web/src/pages/Jobs.test.tsx` (T-063 : la relance d'une étape)

Contraintes : aucun appel réseau (QA-06), aucun appel à `npm` ni à `node` — ces tests
tournent dans la CI Python, où la chaîne d'outils front n'est pas installée. On se limite
à de la lecture de fichiers et à des expressions régulières, et les assertions portent sur
du contenu, jamais sur un espacement exact.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.unit.web._front import ROOT, SRC, read, strip_comments, tsx_sources

PAGES = SRC / "pages"
ROUTES_FILE = SRC / "routes.tsx"
ROLES_LIB = SRC / "lib" / "roles.ts"
API_ROUTES = ROOT / "src" / "delonghi" / "api" / "routes"

BOOK_PAGE = PAGES / "Book.tsx"
COVER_PAGE = PAGES / "Cover.tsx"
TRANSLATIONS_PAGE = PAGES / "Translations.tsx"
PROFILES_PAGE = PAGES / "TranslationProfiles.tsx"

TICKET_SCREENS = {
    "Book": BOOK_PAGE,
    "Cover": COVER_PAGE,
    "Translations": TRANSLATIONS_PAGE,
    "TranslationProfiles": PROFILES_PAGE,
}

#: Pour chaque écran, l'écriture qu'il propose : module de l'API, méthode, chemin.
#: C'est de ce `require_role(...)` que le minimum attendu de l'écran est tiré.
WRITE_OF_SCREEN = {
    "Book": ("metadata", "patch", "/books/{slug}/metadata"),
    "Cover": ("cover", "post", "/books/{slug}/cover"),
    "Translations": ("translations", "post", "/books/{slug}/translations"),
    "TranslationProfiles": (
        "translation_profiles",
        "patch",
        "/translation-profiles/{profile_id}",
    ),
}

#: Les écrans d'un document : l'API y vérifie le propriétaire par `owned_book` (ROLE-13).
DOCUMENT_SCREENS = ("Book", "Cover", "Translations")

#: Les actions qui dépensent des appels de modèle (ROLE-10) : traduire, rectifier une
#: couverture. Chacune est offerte au minimum qu'exige sa route, et pas moins.
MODEL_SPENDING = ("Cover", "Translations")

DECORATOR = re.compile(r"""@router\.(get|post|patch|put|delete)\(\s*["']([^"']*)["']""")
ROLE_EQUALITY = re.compile(
    r"""\brole\w*\s*[=!]==?\s*["'](viewer|tester|oneshot|batch|admin)["']"""
    r"""|["'](?:viewer|tester|oneshot|batch|admin)["']\s*[=!]==?\s*\brole\w*"""
)


def source(path: Path) -> str:
    """Le code d'un fichier du front, commentaires retirés."""
    return strip_comments(read(path))


def api_source(module: str) -> str:
    return read(API_ROUTES / f"{module}.py")


def _handlers(module: str) -> dict[tuple[str, str], str]:
    """Le corps de chaque gestionnaire de `module`, indexé par (méthode, chemin complet).

    Le chemin est préfixé par celui de l'`APIRouter` quand il en déclare un, comme
    `/translation-profiles`.
    """
    text = api_source(module)
    prefix = re.search(r"""APIRouter\(\s*prefix=["']([^"']*)["']""", text)
    base = prefix.group(1) if prefix else ""
    found = list(DECORATOR.finditer(text))
    assert found, f"no @router handler found in api/routes/{module}.py"
    blocks: dict[tuple[str, str], str] = {}
    for index, match in enumerate(found):
        end = found[index + 1].start() if index + 1 < len(found) else len(text)
        blocks[(match.group(1), base + match.group(2))] = text[match.start() : end]
    return blocks


def handler(module: str, method: str, path: str) -> str:
    blocks = _handlers(module)
    key = (method, path)
    assert key in blocks, f"api/routes/{module}.py has no {method.upper()} {path}: {sorted(blocks)}"
    return blocks[key]


def required_role(module: str, method: str, path: str) -> str:
    """Le rôle minimum qu'exige la route, lu dans son `require_role(Role.X)`."""
    roles = re.findall(r"require_role\(\s*Role\.([A-Z]+)\s*\)", handler(module, method, path))
    assert roles, f"{method.upper()} {path} declares no require_role(...) in {module}.py"
    return roles[0].lower()


def guards_at_least(code: str, role: str) -> bool:
    """Vrai si `code` compare un rôle à `role` par `atLeast` (jamais par égalité)."""
    pattern = re.compile(rf"""atLeast\(\s*[^,()]*(?:\([^()]*\))?[^,()]*,\s*["']{role}["']\s*\)""")
    return pattern.search(code) is not None


def screens_and_routes() -> dict[str, str]:
    """Le code des quatre écrans du ticket et celui de `routes.tsx`."""
    code = {name: source(path) for name, path in TICKET_SCREENS.items()}
    code["routes"] = source(ROUTES_FILE)
    return code


# --- ROLE-11 : le rôle et l'identité viennent de `GET /me` ---------------------------


def test_the_role_and_the_identity_come_from_the_me_route() -> None:
    """Vérifie ROLE-11 : l'authentification passe par Firebase, mais le rôle et l'identité
    de l'appelant sont lus par `GET /me` (`useMe`), jamais déduits du jeton décodé côté
    client.

    Un rôle décodé dans le front est une affirmation du client : il dirait ce que le
    porteur du jeton prétend être, et non ce que l'API reconnaîtra. `web/src/api/client.ts`
    est le seul endroit qui touche au jeton, et il ne fait que le joindre à la requête.
    """
    routes = source(ROUTES_FILE)
    assert "useMe" in routes, (
        "routes.tsx must read the caller's role and identity from GET /me (useMe)"
    )
    assert re.search(r"""from\s+["']@/api/ingestion["']""", routes), (
        "useMe must be imported from the data layer, which calls GET /me (API-04)"
    )

    forbidden = re.compile(r"\batob\s*\(|jwt|parseJwt|decodeToken|\bclaims\b", re.IGNORECASE)
    offenders = {
        path.relative_to(SRC).as_posix(): forbidden.findall(strip_comments(text))
        for path, text in tsx_sources().items()
        if forbidden.search(strip_comments(text))
    }
    assert not offenders, (
        f"the front must not decode the identity token to learn a role: {offenders} (ROLE-11)"
    )


@pytest.mark.parametrize("name", sorted(TICKET_SCREENS))
def test_each_screen_receives_the_caller_role_from_the_route(name: str) -> None:
    """Vérifie ROLE-11, UI-18 : chaque écran concerné reçoit le rôle de l'appelant **en
    prop**, posé par `routes.tsx` depuis `useMe`.

    Les données sont chargées dans `routes.tsx` et l'écran reste une fonction de ses props :
    c'est ce qui rend son comportement vérifiable sans réseau (QA-06), et ce qui permettra
    aux documents de démonstration d'être servis par des JSON statiques (UI-03).
    """
    code = source(TICKET_SCREENS[name])
    assert re.search(r"\brole\b", code), f"{name}.tsx must take the caller's role as a prop"
    routes = source(ROUTES_FILE)
    passed = re.compile(rf"<{name}\b[^>]*?\brole=", re.DOTALL)
    assert passed.search(routes), f"routes.tsx must pass role={{…}} to <{name}> (ROLE-11)"


@pytest.mark.parametrize("name", sorted(TICKET_SCREENS))
def test_each_screen_that_shows_owned_objects_receives_the_caller_identity(name: str) -> None:
    """Vérifie ROLE-13, UI-18 : les quatre écrans affichent des objets possédés — un
    document (`Book.owner_id`) ou un profil (`TranslationProfile.owner`) —, donc chacun
    reçoit aussi l'identifiant de l'appelant.

    Le rôle seul ne suffit pas : « modifier » dépend du propriétaire autant que du rôle,
    et l'API le vérifie par `owned_book` et `_writable_or_error`. Le nom de la prop suit le
    précédent de `pages/admin/Users.tsx` (`currentUserId`).
    """
    code = source(TICKET_SCREENS[name])
    assert "currentUserId" in code, (
        f"{name}.tsx must take currentUserId as a prop to tell its own objects apart (ROLE-13)"
    )
    routes = source(ROUTES_FILE)
    passed = re.compile(rf"<{name}\b[^>]*?\bcurrentUserId=", re.DOTALL)
    assert passed.search(routes), f"routes.tsx must pass currentUserId={{…}} to <{name}>"


# --- ROLE-10 : les rôles sont cumulatifs, donc comparés par `atLeast` ----------------


def test_no_role_is_compared_by_equality_in_the_front() -> None:
    """Vérifie ROLE-10 : « les rôles DOIVENT être cumulatifs dans l'ordre
    `viewer < tester < oneshot < batch < admin` ». Aucune comparaison de rôle par égalité
    (`role === "admin"`) dans `web/src/` : tout passe par `atLeast`.

    Une égalité dit la même chose aujourd'hui et devient fausse au premier rôle ajouté :
    `role === "oneshot"` priverait un `batch` et un `admin` de l'action, alors qu'ils en
    ont le droit. `lib/roles.ts` est la seule exception, puisque c'est lui qui compare.
    """
    offenders = {
        path.relative_to(SRC).as_posix(): ROLE_EQUALITY.findall(strip_comments(text))
        for path, text in tsx_sources().items()
        if path != ROLES_LIB and ROLE_EQUALITY.search(strip_comments(text))
    }
    assert not offenders, (
        f"compare roles through atLeast(role, minimum), never by equality: {offenders} (ROLE-10)"
    )
    assert "ROLE_ORDER" in source(ROLES_LIB) and "atLeast" in source(ROLES_LIB), (
        "sanity check: lib/roles.ts holds the cumulative order and the comparison (ROLE-10)"
    )


@pytest.mark.parametrize("name", sorted(TICKET_SCREENS))
def test_each_screen_requires_the_same_minimum_as_its_api_route(name: str) -> None:
    """Vérifie ROLE-10, UI-18 : le minimum exigé par l'écran est celui qu'exige la route
    qu'il appelle, lu dans son `require_role(...)` — `tester` pour les métadonnées et la
    couverture, `oneshot` pour une traduction et pour le CRUD des profils.

    Le minimum n'est pas recopié dans ce test : un écran plus permissif que sa route
    reproposerait l'action refusée, un écran plus strict priverait un utilisateur d'un
    droit qu'il a. La comparaison passe par `atLeast`, les rôles étant cumulatifs.
    """
    module, method, path = WRITE_OF_SCREEN[name]
    minimum = required_role(module, method, path)
    code = source(TICKET_SCREENS[name])
    assert guards_at_least(code, minimum), (
        f'{name}.tsx must guard its write with atLeast(role, "{minimum}"), '
        f"the minimum required by {method.upper()} {path} (ROLE-10)"
    )


@pytest.mark.parametrize("name", MODEL_SPENDING)
def test_the_actions_that_spend_model_calls_are_offered_to_the_entitled_role_only(
    name: str,
) -> None:
    """Vérifie ROLE-10, ROLE-13 : lancer une traduction (P11) et rectifier une couverture
    (P2) dépensent des appels de modèle. Ces actions ne sont offertes qu'au rôle qui en a le
    droit, et seulement sur un document que l'appelant possède.

    Les deux routes passent par `owned_book` : offrir le bouton à qui ne possède pas le
    document est une dépense proposée à vide, que l'API refusera par un 404.
    """
    module, method, path = WRITE_OF_SCREEN[name]
    block = handler(module, method, path)
    assert "owned_book" in block, (
        f"sanity check: {method.upper()} {path} checks ownership through owned_book (ROLE-13)"
    )
    code = source(TICKET_SCREENS[name])
    assert guards_at_least(code, required_role(module, method, path))
    assert "owner_id" in code, (
        f"{name}.tsx must compare Book.owner_id to currentUserId before offering the "
        "action, as owned_book does (ROLE-13)"
    )


@pytest.mark.parametrize("name", DOCUMENT_SCREENS)
def test_a_write_is_only_offered_on_a_document_the_caller_owns(name: str) -> None:
    """Vérifie ROLE-13 : « un utilisateur NE DOIT accéder qu'à ses propres documents et aux
    documents de démonstration, sauf s'il est `admin` ». Les écrans d'un document ne
    proposent donc leurs écritures que sur un document possédé, ou à un `admin`.

    C'est exactement ce que fait `owned_book` côté serveur : un document de démonstration
    est **lisible** par tous, ce qui rend l'écran atteignable sans que l'écriture le soit.
    """
    module, method, path = WRITE_OF_SCREEN[name]
    assert "owned_book" in handler(module, method, path), (
        f"sanity check: {method.upper()} {path} is reserved to the owner or an admin"
    )
    code = source(TICKET_SCREENS[name])
    assert "owner_id" in code and "currentUserId" in code, (
        f"{name}.tsx must only offer its write when Book.owner_id is the caller's, or to "
        'an admin — atLeast(role, "admin") (ROLE-13)'
    )
    assert guards_at_least(code, "admin"), (
        f'{name}.tsx must keep the write for an admin on any document: atLeast(role, "admin")'
    )


# --- ROLE-05 et UI-18 : les profils de traduction partagés ---------------------------


def test_a_shared_profile_is_only_writable_by_an_admin() -> None:
    """Vérifie ROLE-05, UI-18 : « la gestion […] des profils de traduction partagés »
    appartient à l'`admin`. `_writable_or_error` répond 403 `FORBIDDEN` sur un profil
    `shared` dont l'appelant n'est pas `admin` : l'écran cesse donc d'offrir « Modifier »
    et « Supprimer » sur un tel profil.

    `GET /translation-profiles` rend aussi les profils partagés d'autres utilisateurs :
    sans cette garde, chaque profil partagé de la liste porte deux boutons qui échouent.
    """
    text = api_source("translation_profiles")
    assert re.search(r"profile\.shared and not is_admin", text) and "403" in text, (
        "sanity check: _writable_or_error refuses a shared profile to a non-admin (ROLE-05)"
    )
    code = source(PROFILES_PAGE)
    assert re.search(r"\bshared\b", code), "TranslationProfiles.tsx must read profile.shared"
    assert guards_at_least(code, "admin"), (
        'TranslationProfiles.tsx must guard a shared profile with atLeast(role, "admin") '
        "(ROLE-05, ROLE-10)"
    )
    assert "currentUserId" in code, (
        "the owner decides too: a profile of one's own stays writable (ROLE-05)"
    )


def test_sharing_a_profile_is_reserved_to_an_admin() -> None:
    """Vérifie ROLE-05, UI-18 : créer un profil `shared` et partager un profil existant
    exigent `admin` (`create_profile` et `update_profile` répondent 403 sinon). La case
    « partagé » n'est donc modifiable que par un `admin`.

    L'offrir à tous fait de chaque création un aller-retour perdu : le formulaire entier est
    refusé à cause d'une case que l'utilisateur n'avait pas le droit de cocher.
    """
    text = api_source("translation_profiles")
    create = handler("translation_profiles", "post", "/translation-profiles")
    update = handler("translation_profiles", "patch", "/translation-profiles/{profile_id}")
    for name, block in (("create_profile", create), ("update_profile", update)):
        assert "Role.ADMIN" in block and "403" in block, (
            f"sanity check: {name} refuses sharing to a non-admin (ROLE-05)"
        )
    assert "shared" in text
    code = source(PROFILES_PAGE)
    assert re.search(r"""data-profile-field=["']shared["']""", code), (
        "sanity check: the sharing control is addressable as data-profile-field='shared'"
    )
    assert guards_at_least(code, "admin"), (
        'the sharing control must be disabled unless atLeast(role, "admin") (ROLE-05)'
    )


def test_the_existence_of_another_users_private_profile_is_never_revealed() -> None:
    """Vérifie ROLE-13 : un profil d'un autre utilisateur, non partagé, répond **404** et
    non 403 — l'existence n'est pas révélée. Le front n'a donc aucune route pour en
    demander un hors de la liste : seul `GET /translation-profiles`, déjà filtré par le
    serveur, alimente l'écran.

    Si le front lisait un profil par identifiant, une interface qui distingue « absent » de
    « interdit » retournerait l'information que le 404 protège.
    """
    text = api_source("translation_profiles")
    assert re.search(r"TRANSLATION_PROFILE_NOT_FOUND", text) and "404" in text, (
        "sanity check: an invisible profile answers 404, not 403 (ROLE-13)"
    )
    listing = handler("translation_profiles", "get", "/translation-profiles")
    assert "p.shared or p.owner == user.id" in listing, (
        "sanity check: the listing is filtered server-side (ROLE-13)"
    )
    layer = " ".join(
        strip_comments(text)
        for path, text in tsx_sources().items()
        if path.is_relative_to(SRC / "api")
    )
    assert "/translation-profiles/{profile_id}" in layer, (
        "sanity check: the data layer addresses a single profile for writes"
    )
    assert not re.search(r"""GET\(\s*["']/translation-profiles/\{profile_id\}["']""", layer), (
        "the front must not read a profile by id: the filtered listing is the only source (ROLE-13)"
    )


# --- ROLE-12 : le `viewer` n'est pas authentifié -------------------------------------


@pytest.mark.parametrize("name", sorted(TICKET_SCREENS))
def test_an_unknown_role_is_offered_nothing(name: str) -> None:
    """Vérifie ROLE-12, ROLE-11 : « le rôle `viewer` NE DOIT PAS nécessiter
    d'authentification ». `GET /me` peut donc être absent — en attente, en erreur, ou sans
    utilisateur connecté —, et le rôle passé à l'écran est alors `undefined`.

    `atLeast(undefined, …)` est faux, donc rien n'est offert : c'est le repli sûr. Le rôle
    est passé en lecture optionnelle (`me.data?.role`), de façon qu'une lecture de `/me` en
    échec n'offre pas par défaut une action réservée.
    """
    routes = source(ROUTES_FILE)
    element = re.search(rf"<{name}\b.*?/>", routes, flags=re.DOTALL)
    assert element is not None, f"routes.tsx must mount <{name}>"
    assert re.search(r"me\.data\?\.\s*(role|id)", element.group(0)), (
        f"<{name}> must receive the role as me.data?.role, so an absent GET /me offers "
        "nothing (ROLE-12)"
    )
    assert "undefined" in source(ROLES_LIB), (
        "sanity check: atLeast(undefined, minimum) is false — the safe fallback (ROLE-12)"
    )


# --- la garde d'interface ne remplace pas la décision du serveur ----------------------


@pytest.mark.parametrize("name", sorted(TICKET_SCREENS))
def test_the_failure_banner_of_the_refusal_stays_in_place(name: str) -> None:
    """Vérifie ROLE-05, ROLE-13 : l'écran **filtre**, il ne remplace pas la décision du
    serveur. Le bandeau d'échec de T-047 (`<Failures>`, `data-action-error`) reste donc
    monté sur chacune de ces routes.

    Une garde d'interface n'est pas une garde de sécurité : le rôle lu par `GET /me` peut
    être périmé, le propriétaire d'un objet peut changer, et l'API reste seule juge
    (`require_role`, `owned_book`, `_writable_or_error`). Retirer le bandeau sous prétexte
    que l'écran filtre rendrait ces refus invisibles — exactement le défaut que T-047
    corrigeait.
    """
    routes = source(ROUTES_FILE)
    wrapper = re.search(
        rf"function {name}(?:s)?Route\(\).*?\n\}}", routes, flags=re.DOTALL
    ) or re.search(rf"function \w*Route\(\)[^{{]*\{{.*?<{name}\b.*?\n\}}", routes, flags=re.DOTALL)
    assert wrapper is not None, f"routes.tsx must load the data of <{name}> in its own wrapper"
    assert "<Failures" in wrapper.group(0), (
        f"the route of <{name}> must keep the T-047 failure banner: the screen filters, it "
        "does not replace the server's decision (API-05)"
    )
    assert "data-action-error" in routes, (
        "sanity check: the banner carries data-action-error, as T-047 left it"
    )


# --- les tests de comportement, que ce fichier ne remplace pas -----------------------


# --- T-063 : le suivi des jobs, où la relance d'étape dépense des appels de modèle ---
#
# `Jobs.tsx` n'était pas dans le périmètre de T-059 : il offrait « Relancer » sur chaque
# étape à tous les rôles, alors que `POST /books/{slug}/steps/{step}/rerun` exige un rôle
# minimum et le document de l'appelant. Les gardes ci-dessous sont celles des quatre
# écrans précédents, appliquées à cet écran.

JOBS_PAGE = PAGES / "Jobs.tsx"

#: La relance d'une étape : le minimum attendu de l'écran est lu dans ce `require_role`.
RERUN_ROUTE = ("steps", "post", "/books/{slug}/steps/{step}/rerun")

#: L'exécution immédiate (SCH-08) : une **autre** route, donc un autre minimum.
RUN_NOW_ROUTE = ("jobs", "post", "/jobs/{job_id}/run-now")

#: Ce que l'écran doit montrer sans aucun droit d'écriture (UI-20) : c'est sa raison
#: d'être, et une garde de rôle ne doit en emporter aucun.
READABLE_MARKERS = (
    "data-job-step",
    "data-step-status",
    "data-step-scheduled-for",
    "data-step-started-at",
    "data-step-ended-at",
    "data-step-error",
    "data-step-trace",
)


def test_the_job_screen_receives_the_caller_role_and_identity() -> None:
    """Vérifie ROLE-11, ROLE-13, UI-20 : le suivi d'un job reçoit **en props** le rôle de
    l'appelant et son identifiant, posés par `routes.tsx` depuis `useMe`.

    Jusqu'ici l'écran ne recevait que `canRunNow`, qui ne concerne que l'exécution
    immédiate (SCH-08) : il n'avait aucun moyen de savoir si la relance d'une étape lui
    était permise, et la proposait donc à tous. Le rôle vient de `GET /me`, jamais d'un
    jeton décodé côté client, et une lecture absente laisse `undefined` — donc rien
    d'offert (ROLE-12).
    """
    code = source(JOBS_PAGE)
    assert re.search(r"\brole\b", code), "Jobs.tsx must take the caller's role as a prop"
    assert "currentUserId" in code, (
        "Jobs.tsx must take currentUserId as a prop to tell the caller's documents apart (ROLE-13)"
    )
    routes = source(ROUTES_FILE)
    element = re.search(r"<Jobs\b.*?/>", routes, flags=re.DOTALL)
    assert element is not None, "routes.tsx must mount <Jobs>"
    mounted = element.group(0)
    assert re.search(r"\brole=", mounted), "routes.tsx must pass role={…} to <Jobs> (ROLE-11)"
    assert re.search(r"\bcurrentUserId=", mounted), (
        "routes.tsx must pass currentUserId={…} to <Jobs> (ROLE-13)"
    )
    assert re.search(r"me\.data\?\.\s*role", mounted) and re.search(
        r"me\.data\?\.\s*id", mounted
    ), (
        "<Jobs> must receive the role and the identity as me.data?.role and me.data?.id, so "
        "an absent GET /me offers nothing (ROLE-11, ROLE-12)"
    )


def test_the_step_rerun_requires_the_same_minimum_as_its_api_route() -> None:
    """Vérifie ROLE-10, UI-20 : la relance d'une étape n'est offerte qu'au rôle minimum
    qu'exige `POST /books/{slug}/steps/{step}/rerun`, lu dans son `require_role(...)` et non
    recopié ici.

    Une relance dépense des appels de modèle : c'est exactement le genre d'action qu'il ne
    faut pas promettre à qui n'y a pas droit (ROLE-10). La comparaison passe par `atLeast`,
    les rôles étant cumulatifs — une égalité priverait un `batch` d'un droit qu'il a.
    """
    minimum = required_role(*RERUN_ROUTE)
    code = source(JOBS_PAGE)
    assert guards_at_least(code, minimum), (
        f'Jobs.tsx must guard the step rerun with atLeast(role, "{minimum}"), the minimum '
        "required by POST /books/{slug}/steps/{step}/rerun (ROLE-10)"
    )


def test_no_role_is_compared_by_equality_in_the_job_screen() -> None:
    """Vérifie ROLE-10 : « les rôles DOIVENT être cumulatifs dans l'ordre
    `viewer < tester < oneshot < batch < admin` ». Le suivi des jobs ne compare donc aucun
    rôle par égalité : tout passe par `atLeast`.

    `role === "oneshot"` dirait la bonne chose aujourd'hui et retirerait la relance à un
    `batch` et à un `admin`, qui en ont le droit.
    """
    code = source(JOBS_PAGE)
    assert not ROLE_EQUALITY.findall(code), (
        f"Jobs.tsx must compare roles through atLeast: {ROLE_EQUALITY.findall(code)} (ROLE-10)"
    )


def test_the_step_rerun_is_only_offered_on_a_document_the_caller_owns() -> None:
    """Vérifie ROLE-13, UI-20 : « un utilisateur NE DOIT accéder qu'à ses propres documents
    […] sauf s'il est `admin` ». La route de relance passe par `owned_book` : l'écran
    n'offre donc la relance que sur un document de l'appelant, et la garde pour un `admin`.

    L'écran reçoit le propriétaire du document (`ownerId`, posé par `routes.tsx` depuis
    `Book.owner_id`) et le compare à `currentUserId`, comme `owned_book` le fait côté
    serveur. Sans cela, le propriétaire d'un autre document obtiendrait un bouton que
    l'API refuse par un 404 — une dépense proposée à vide.
    """
    assert "owned_book" in handler(*RERUN_ROUTE), (
        "sanity check: POST /books/{slug}/steps/{step}/rerun is reserved to the owner or an "
        "admin (ROLE-13)"
    )
    code = source(JOBS_PAGE)
    assert "ownerId" in code and "currentUserId" in code, (
        "Jobs.tsx must compare the document's owner to currentUserId before offering the "
        "rerun, as owned_book does (ROLE-13)"
    )
    assert guards_at_least(code, "admin"), (
        'Jobs.tsx must keep the rerun for an admin on any document: atLeast(role, "admin")'
    )
    routes = source(ROUTES_FILE)
    element = re.search(r"<Jobs\b.*?/>", routes, flags=re.DOTALL)
    assert element is not None, "routes.tsx must mount <Jobs>"
    assert re.search(r"ownerId=\{[^}]*owner_id", element.group(0)), (
        "routes.tsx must pass the document's owner to <Jobs> (ownerId={book.data?.owner_id "
        "?? null}), the value owned_book compares (ROLE-13)"
    )


def test_the_immediate_run_keeps_a_guard_of_its_own() -> None:
    """Vérifie ROLE-10, UI-20 : l'exécution immédiate (SCH-08) et la relance d'une étape
    sont deux routes, deux minima : les deux gardes ne se confondent pas.

    `POST /jobs/{job_id}/run-now` et `POST /books/{slug}/steps/{step}/rerun` n'exigent pas
    le même rôle. Confondre les deux gardes retirerait la relance à qui y a droit, ou
    offrirait l'exécution immédiate à qui n'y a pas droit — et `canRunNow` seul, qui était
    tout ce que l'écran recevait, ne dit rien de la relance.
    """
    rerun_minimum = required_role(*RERUN_ROUTE)
    run_now_minimum = required_role(*RUN_NOW_ROUTE)
    assert rerun_minimum != run_now_minimum, (
        "sanity check: the two routes declare different minima, so one guard cannot stand "
        "for both (ROLE-10)"
    )
    routes = source(ROUTES_FILE)
    element = re.search(r"<Jobs\b.*?/>", routes, flags=re.DOTALL)
    assert element is not None, "routes.tsx must mount <Jobs>"
    assert guards_at_least(element.group(0), run_now_minimum), (
        f'routes.tsx must keep canRunNow={{atLeast(…, "{run_now_minimum}")}} for the '
        "immediate run (SCH-08)"
    )
    code = source(JOBS_PAGE)
    assert guards_at_least(code, rerun_minimum), (
        f'Jobs.tsx must guard the rerun with its own minimum, atLeast(role, "{rerun_minimum}")'
    )
    assert not guards_at_least(code, run_now_minimum) or "canRunNow" in code, (
        "sanity check: the immediate run keeps its own prop, decided by its own route"
    )


def test_the_job_tracking_stays_readable_without_any_write_right() -> None:
    """Vérifie UI-20, ROLE-13 : « Suivi des jobs : état du document, statut par séquence et
    par étape, heure prévue des étapes `scheduled`, journaux […] ». Tout cela reste affiché
    sans aucun droit d'écriture : c'est ce que l'écran sert d'abord.

    La garde ne retire que les actions. Un `tester`, ou le propriétaire d'un autre
    document, doit encore comprendre pourquoi un document est bloqué — statut par étape,
    horodatages, heure de reprise, erreur enregistrée et sa trace (STEP-07). Un écran qui
    se viderait faute de droit d'écriture perdrait sa raison d'être.
    """
    code = source(JOBS_PAGE)
    for marker in READABLE_MARKERS:
        assert marker in code, f"Jobs.tsx must keep showing {marker} to a read-only caller (UI-20)"
    behaviour = read(JOBS_PAGE.with_suffix(".test.tsx"))
    assert re.search(r"UI-20", behaviour), (
        "Jobs.test.tsx must cover the readability of the tracking without write rights (UI-20)"
    )


def test_the_failure_banner_of_the_job_route_stays_in_place() -> None:
    """Vérifie ROLE-10, ROLE-13 : l'écran de suivi **filtre**, il ne remplace pas la
    décision du serveur. Le bandeau d'échec de T-047 (`<Failures>`, `data-action-error`)
    reste monté sur la route du job.

    Le rôle lu par `GET /me` peut être périmé et le propriétaire d'un document peut
    changer : `require_role` et `owned_book` restent seuls juges. Retirer le bandeau sous
    prétexte que l'écran filtre rendrait un refus invisible — un clic sans effet, et
    l'utilisateur recommence.
    """
    routes = source(ROUTES_FILE)
    wrapper = re.search(r"function \w*Job\w*Route\(\).*?\n\}", routes, flags=re.DOTALL)
    assert wrapper is not None, "routes.tsx must load the data of <Jobs> in its own wrapper"
    assert "<Failures" in wrapper.group(0), (
        "the route of <Jobs> must keep the T-047 failure banner: the screen filters, it does "
        "not replace the server's decision (API-05)"
    )


def test_the_behaviour_tests_of_the_job_rerun_exist() -> None:
    """Vérifie ROLE-10, ROLE-13, UI-20 : le comportement du suivi des jobs est couvert par
    des tests Vitest, que ce fichier ne peut pas remplacer — la relance absente pour un rôle
    sous le minimum, absente sur le document d'autrui, présente pour un `admin`, et le suivi
    toujours lisible sans droit d'écriture.

    Ces tests citent leurs exigences dans leurs `describe`, mais `scripts/trace.py` ne les
    lit pas : d'où ce test, qui garantit leur existence.
    """
    code = read(JOBS_PAGE.with_suffix(".test.tsx"))
    assert re.search(r"ROLE-10", code) and re.search(r"ROLE-13", code), (
        "Jobs.test.tsx must cover the role-aware rerun and cite the requirements"
    )


@pytest.mark.parametrize("name", sorted(TICKET_SCREENS))
def test_the_behaviour_tests_of_the_role_aware_actions_exist(name: str) -> None:
    """Vérifie ROLE-05, ROLE-10, ROLE-13, UI-18 : le comportement est couvert par des tests
    Vitest, que ce fichier ne peut pas remplacer — un bouton absent pour un non-`admin` sur
    un profil partagé, le même bouton présent pour un `admin`, une case « partagé »
    désactivée, un profil possédé qui reste entièrement modifiable.

    Ces tests citent leurs exigences dans leurs `describe`, mais `scripts/trace.py` ne les
    lit pas : d'où ce test, qui garantit leur existence.
    """
    code = read(TICKET_SCREENS[name].with_suffix(".test.tsx"))
    assert re.search(r"ROLE-(05|10|13)", code), (
        f"{name}.test.tsx must cover the role-aware actions and cite the requirement"
    )
