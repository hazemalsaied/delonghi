"""Vérifie DATA-13, CFG-05, CFG-01, API-03 : `GET`/`PUT /admin/config` lisent et
écrivent l'entité singleton `AdminDefaults`, exposent la liste des presets et
n'autorisent aucune modification des presets (qui restent des fichiers).

Conventions retenues pour l'implémentation (route non encore écrite) :
- `GET /admin/config` : 200, `{"config": <PipelineConfig effective>, "presets": [str, …]}` ;
- `PUT /admin/config` : 200, corps `{"config": <fragment de PipelineConfig>}`, puis
  relecture de l'entité écrite ;
- un fragment invalide est refusé avec 422 (`VALIDATION_ERROR`) ou 400
  (`INVALID_CONFIG`) — les deux sont acceptés ici, l'implémentation documente son choix.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from delonghi.core.models import ADMIN_DEFAULTS_ID, AdminDefaults
from delonghi.core.models.enums import Role
from tests.fakes import FakeClock, FakeStateStore
from tests.unit.api.conftest import auth_header, register_user

PRESETS_DIR = Path(__file__).parents[3] / "config" / "presets"
FRAGMENT = {"steps": {"chunk": {"max_tokens": 256}}}
REFUSED_STATUSES = {400, 422}
REFUSED_CODES = {"VALIDATION_ERROR", "INVALID_CONFIG"}


def _preset_names() -> list[str]:
    return sorted(path.stem for path in PRESETS_DIR.glob("*.yaml"))


def test_get_config_returns_the_effective_defaults(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13, CFG-01 : sans `AdminDefaults` enregistré, `GET /admin/config` renvoie la configuration de référence complète."""
    register_user(fake_state_store, "root", Role.ADMIN)

    response = client.get("/admin/config", headers=auth_header("root"))

    assert response.status_code == 200, response.text
    config = response.json()["config"]
    assert config["version"] == 1
    assert config["languages"] == ["fra", "eng", "ara"]
    assert config["steps"]["chunk"]["max_tokens"] == 512


def test_get_config_lists_the_available_presets(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie CFG-05 : `GET /admin/config` renvoie la liste des presets définis par les fichiers de `config/presets/`."""
    register_user(fake_state_store, "root", Role.ADMIN)

    response = client.get("/admin/config", headers=auth_header("root"))

    assert sorted(response.json()["presets"]) == _preset_names()
    assert sorted(response.json()["presets"]) == ["arabic_scanned", "fast", "quality"]


def test_put_config_persists_the_admin_defaults_entity(
    client: TestClient, fake_state_store: FakeStateStore, fake_clock: FakeClock
) -> None:
    """Vérifie DATA-13 : `PUT /admin/config` écrit l'entité singleton `AdminDefaults` avec le fragment, l'auteur et l'horodatage de l'horloge."""
    register_user(fake_state_store, "root", Role.ADMIN)

    response = client.put("/admin/config", json={"config": FRAGMENT}, headers=auth_header("root"))

    assert response.status_code == 200, response.text
    defaults = fake_state_store.get_admin_defaults()
    assert defaults is not None
    assert defaults.id == ADMIN_DEFAULTS_ID
    assert defaults.config == FRAGMENT
    assert defaults.updated_by == "root"
    assert defaults.updated_at == fake_clock.now()


def test_put_config_is_read_back_merged_over_the_reference(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13 : la configuration effective fusionne `AdminDefaults` au-dessus de la configuration de référence, sans perdre les autres valeurs."""
    register_user(fake_state_store, "root", Role.ADMIN)

    client.put("/admin/config", json={"config": FRAGMENT}, headers=auth_header("root"))
    config = client.get("/admin/config", headers=auth_header("root")).json()["config"]

    assert config["steps"]["chunk"]["max_tokens"] == 256
    assert config["steps"]["chunk"]["overlap_tokens"] == 64
    assert config["version"] == 1


def test_put_config_replaces_the_previous_fragment(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13 : l'entité `AdminDefaults` est unique ; un second `PUT` remplace le fragment précédent au lieu d'en créer un autre."""
    register_user(fake_state_store, "root", Role.ADMIN)
    fake_state_store.save_admin_defaults(AdminDefaults(config={"languages": ["fra"]}))

    client.put("/admin/config", json={"config": FRAGMENT}, headers=auth_header("root"))

    defaults = fake_state_store.get_admin_defaults()
    assert defaults is not None
    assert defaults.config == FRAGMENT


@pytest.mark.parametrize(
    "fragment",
    [
        {"steps": {"chunk": {"max_tokens": 0}}},
        {"steps": {"chunk": {"overlap_tokens": 4096}}},
        {"steps": {"inexistant": {}}},
        {"version": 2},
    ],
)
def test_put_config_refuses_an_invalid_fragment(
    client: TestClient, fake_state_store: FakeStateStore, fragment: dict[str, object]
) -> None:
    """Vérifie DATA-13, CFG-01 : un corps qui ne valide pas comme fragment de `PipelineConfig` est refusé et rien n'est écrit."""
    register_user(fake_state_store, "root", Role.ADMIN)

    response = client.put("/admin/config", json={"config": fragment}, headers=auth_header("root"))

    assert response.status_code in REFUSED_STATUSES, response.text
    assert response.json()["error"]["code"] in REFUSED_CODES
    assert fake_state_store.get_admin_defaults() is None


def test_put_config_refuses_a_secret(client: TestClient, fake_state_store: FakeStateStore) -> None:
    """Vérifie CFG-06 : un fragment contenant un secret est refusé et n'est pas persisté."""
    register_user(fake_state_store, "root", Role.ADMIN)

    response = client.put(
        "/admin/config",
        json={"config": {"models": {"light": {"api_key": "sk-secret"}}}},
        headers=auth_header("root"),
    )

    assert response.status_code in REFUSED_STATUSES, response.text
    assert fake_state_store.get_admin_defaults() is None


def test_put_config_cannot_modify_the_presets(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13, CFG-05 : les presets ne sont pas modifiables par l'API ; un corps qui prétend les redéfinir est refusé et les fichiers de `config/presets/` restent intacts."""
    register_user(fake_state_store, "root", Role.ADMIN)
    before = {path.name: path.read_bytes() for path in PRESETS_DIR.glob("*.yaml")}

    response = client.put(
        "/admin/config",
        json={
            "config": FRAGMENT,
            "presets": {"fast": {"steps": {"chunk": {"max_tokens": 64}}}, "nouveau": {}},
        },
        headers=auth_header("root"),
    )

    assert response.status_code in REFUSED_STATUSES, response.text
    assert {path.name: path.read_bytes() for path in PRESETS_DIR.glob("*.yaml")} == before
    listed = client.get("/admin/config", headers=auth_header("root")).json()["presets"]
    assert sorted(listed) == _preset_names()


@pytest.mark.parametrize("role", [Role.TESTER, Role.ONESHOT, Role.BATCH])
def test_admin_config_requires_admin(
    client: TestClient, fake_state_store: FakeStateStore, role: Role
) -> None:
    """Vérifie ROLE-05, API-03 : gérer la configuration par défaut est réservé à l'`admin`, en lecture comme en écriture."""
    register_user(fake_state_store, "caller", role)

    assert client.get("/admin/config", headers=auth_header("caller")).status_code == 403
    assert (
        client.put(
            "/admin/config", json={"config": FRAGMENT}, headers=auth_header("caller")
        ).status_code
        == 403
    )
    assert fake_state_store.get_admin_defaults() is None


# --- T-062 : le fragment enregistré est relisible (DATA-13, UI-21) -------------------
#
# `GET`/`PUT /admin/config` rendent, en plus de la configuration résolue, le fragment
# `AdminDefaults` **brut** sous `defaults`. Sans lui, le formulaire d'administration ne
# peut pas se préremplir : tout réglage par défaut non resaisi est effacé au premier
# enregistrement. Le §12 décrit la route sans fixer la forme de sa réponse, et DATA-13 ne
# parle que de la persistance et de l'ordre de fusion : le champ est donc une addition,
# pas un changement d'exigence.

NESTED_FRAGMENT = {"steps": {"chunk": {"max_tokens": 900}}}


def test_get_config_returns_the_stored_fragment_not_the_resolved_config(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13, UI-21 : `GET /admin/config` rend sous `defaults` le fragment
    `AdminDefaults` brut, distinct de la configuration résolue : un réglage qui ne vient
    que de la configuration de référence n'y apparaît pas."""
    register_user(fake_state_store, "root", Role.ADMIN)
    fake_state_store.save_admin_defaults(AdminDefaults(config=FRAGMENT))

    body = client.get("/admin/config", headers=auth_header("root")).json()

    assert body["defaults"] == FRAGMENT
    # `version`, `languages` et `overlap_tokens` ne sont pas dans le fragment : ils ne
    # viennent que de la référence, et les y faire figurer les gèlerait en réglage
    # d'administration au premier enregistrement.
    assert "version" not in body["defaults"]
    assert "languages" not in body["defaults"]
    assert "overlap_tokens" not in body["defaults"]["steps"]["chunk"]
    assert body["config"]["version"] == 1
    assert body["config"]["steps"]["chunk"]["overlap_tokens"] == 64
    assert body["config"]["steps"]["chunk"]["max_tokens"] == 256


def test_get_config_returns_an_empty_fragment_when_no_defaults_are_stored(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13, UI-21 : sans entité `AdminDefaults`, `defaults` vaut `{}` — et
    surtout pas la configuration entière, que le formulaire renverrait telle quelle au
    premier enregistrement, figeant toute la référence en réglage d'administration et
    rendant les presets inopérants."""
    register_user(fake_state_store, "root", Role.ADMIN)

    body = client.get("/admin/config", headers=auth_header("root")).json()

    assert body["defaults"] == {}
    assert body["defaults"] != body["config"]
    assert fake_state_store.get_admin_defaults() is None


def test_put_config_is_read_back_as_the_very_same_fragment(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13, UI-21 : aller-retour — ce qu'un `PUT` écrit est exactement ce
    qu'un `GET` suivant rend dans `defaults`, structure imbriquée comprise."""
    register_user(fake_state_store, "root", Role.ADMIN)

    client.put("/admin/config", json={"config": NESTED_FRAGMENT}, headers=auth_header("root"))
    body = client.get("/admin/config", headers=auth_header("root")).json()

    assert body["defaults"] == NESTED_FRAGMENT
    assert body["config"]["steps"]["chunk"]["max_tokens"] == 900


def test_put_config_response_already_carries_the_written_fragment(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13, UI-21 : la réponse du `PUT` porte déjà le fragment qu'il vient
    d'écrire, sous la même forme que celle du `GET` ; l'écran n'a pas besoin d'un second
    appel pour afficher l'état enregistré."""
    register_user(fake_state_store, "root", Role.ADMIN)

    response = client.put(
        "/admin/config", json={"config": NESTED_FRAGMENT}, headers=auth_header("root")
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["defaults"] == NESTED_FRAGMENT
    assert (
        body["defaults"]
        == client.get("/admin/config", headers=auth_header("root")).json()["defaults"]
    )
    assert sorted(body["presets"]) == _preset_names()


def test_put_config_replaces_the_fragment_rendered_by_defaults(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13, UI-21 : `AdminDefaults` est unique ; `defaults` rend le dernier
    fragment écrit, sans garder trace du précédent."""
    register_user(fake_state_store, "root", Role.ADMIN)
    fake_state_store.save_admin_defaults(AdminDefaults(config={"languages": ["fra"]}))

    body = client.put(
        "/admin/config", json={"config": NESTED_FRAGMENT}, headers=auth_header("root")
    ).json()

    assert body["defaults"] == NESTED_FRAGMENT
    assert "languages" not in body["defaults"]


def test_a_refused_fragment_leaves_the_rendered_defaults_untouched(
    client: TestClient, fake_state_store: FakeStateStore
) -> None:
    """Vérifie DATA-13, UI-21 : un fragment refusé n'est pas persisté ; `defaults`
    continue de rendre le fragment précédemment enregistré, et jamais la saisie
    rejetée."""
    register_user(fake_state_store, "root", Role.ADMIN)
    fake_state_store.save_admin_defaults(AdminDefaults(config=FRAGMENT))

    refused = client.put(
        "/admin/config",
        json={"config": {"steps": {"chunk": {"max_tokens": 0}}}},
        headers=auth_header("root"),
    )

    assert refused.status_code in REFUSED_STATUSES, refused.text
    assert refused.json()["error"]["code"] in REFUSED_CODES
    stored = fake_state_store.get_admin_defaults()
    assert stored is not None
    assert stored.config == FRAGMENT
    assert client.get("/admin/config", headers=auth_header("root")).json()["defaults"] == FRAGMENT


@pytest.mark.parametrize("role", [Role.TESTER, Role.ONESHOT, Role.BATCH])
def test_the_stored_fragment_is_never_disclosed_outside_the_admin_role(
    client: TestClient, fake_state_store: FakeStateStore, role: Role
) -> None:
    """Vérifie DATA-13, UI-21, ROLE-05 : rendre le fragment enregistré n'ouvre pas la
    route ; elle reste réservée à l'`admin`, et aucune réponse servie à un autre rôle ne
    porte `defaults`."""
    register_user(fake_state_store, "caller", role)
    fake_state_store.save_admin_defaults(AdminDefaults(config=FRAGMENT))

    response = client.get("/admin/config", headers=auth_header("caller"))

    assert response.status_code == 403
    assert "defaults" not in response.json()
    assert (
        client.put(
            "/admin/config", json={"config": NESTED_FRAGMENT}, headers=auth_header("caller")
        ).status_code
        == 403
    )


def test_get_config_uses_the_injected_presets_directory(
    api_deps: object, fake_state_store: FakeStateStore, tmp_path: Path
) -> None:
    """Vérifie CFG-05 : le répertoire des presets est injectable, pour un déploiement qui
    copie `config/` ailleurs que dans l'arborescence du dépôt (dépendance de T-044)."""
    from fastapi.testclient import TestClient

    from delonghi.api.app import create_app

    register_user(fake_state_store, "root", Role.ADMIN)
    (tmp_path / "maison.yaml").write_text("languages: [fra]\n", encoding="utf-8")
    api_deps.presets_dir = tmp_path  # type: ignore[attr-defined]

    response = TestClient(create_app(api_deps)).get(  # type: ignore[arg-type]
        "/admin/config", headers=auth_header("root")
    )

    assert response.status_code == 200, response.text
    assert response.json()["presets"] == ["maison"]


def test_get_config_fails_loudly_when_the_presets_are_missing(
    api_deps: object, fake_state_store: FakeStateStore, tmp_path: Path
) -> None:
    """Vérifie CFG-05 : un répertoire de presets absent est une erreur serveur bruyante (500),
    jamais une liste vide qui laisserait croire qu'aucun preset n'existe."""
    from fastapi.testclient import TestClient

    from delonghi.api.app import create_app

    register_user(fake_state_store, "root", Role.ADMIN)
    api_deps.presets_dir = tmp_path / "absent"  # type: ignore[attr-defined]

    client = TestClient(create_app(api_deps), raise_server_exceptions=False)  # type: ignore[arg-type]
    response = client.get("/admin/config", headers=auth_header("root"))

    assert response.status_code == 500, response.text
    assert response.json()["error"]["code"] == "PRESETS_UNAVAILABLE"
