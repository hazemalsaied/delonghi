"""Tests statiques du socle du front React (UI-01, UI-02, UI-04, UI-05, API-04).

Pourquoi des tests **Python** pour du TypeScript : `scripts/trace.py` ne lit les
identifiants d'exigences que dans les docstrings des `tests/**/test_*.py`. Des tests
Vitest, écrits en TypeScript, sont donc invisibles pour la traçabilité. Comme pour
T-040 (Terraform) et T-044 (Dockerfiles), la traçabilité des exigences du front passe
par ce fichier, qui inspecte **statiquement** les fichiers de `web/`.

Les tests de comportement des composants (rendu, connexion Google simulée) sont écrits
en Vitest, dans `web/src/**/*.test.tsx` ; ils ne citent aucun identifiant puisqu'ils ne
peuvent pas être tracés.

Contraintes : aucun appel réseau (QA-06) et aucun appel à `npm` ni à `node` — ces tests
doivent tourner dans la CI Python, où la chaîne d'outils front n'est pas installée. On
se limite donc à de la lecture de fichiers, du JSON et des expressions régulières. Les
assertions portent sur du contenu, jamais sur un espacement exact (T-044 a montré que
c'est fragile).
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web"
SRC = WEB / "src"


# --- outils de lecture ---------------------------------------------------------------


def read(path: Path) -> str:
    """Le texte d'un fichier du front, avec un message explicite s'il manque."""
    assert path.is_file(), f"missing front-end file: {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def package_json() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(read(WEB / "package.json"))
    return data


def tsx_sources(*, include_tests: bool = False) -> dict[Path, str]:
    """Les sources TSX/TS de `web/src/`, hors fichiers de test par défaut."""
    assert SRC.is_dir(), "missing front-end sources: web/src/"
    files = sorted(p for p in SRC.rglob("*.ts*") if p.suffix in {".ts", ".tsx"})
    if not include_tests:
        files = [p for p in files if not p.name.endswith((".test.tsx", ".test.ts"))]
    # Sans cette garde, les tests qui balaient les sources (textes en dur, clés de
    # traduction) passeraient à vide tant que le front n'est pas écrit.
    assert files, "no TypeScript source found under web/src/ (apart from test files)"
    return {p: p.read_text(encoding="utf-8") for p in files}


def strip_comments(text: str) -> str:
    """Retire les commentaires `//` et `/* */` : un commentaire n'est pas du JSX."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.DOTALL)
    return re.sub(r"(?m)^\s*//.*$", " ", text)


# --- UI-01 : React + TypeScript + Vite + shadcn/ui + TanStack Query + pdf.js ---------

RUNTIME_DEPENDENCIES = (
    "react",
    "react-dom",
    "@tanstack/react-query",
    "pdfjs-dist",
)
DEV_DEPENDENCIES = ("vite", "typescript", "@vitejs/plugin-react")
SHADCN_DEPENDENCIES = ("class-variance-authority", "clsx", "tailwind-merge")


def test_package_declares_the_required_runtime_dependencies() -> None:
    """Vérifie UI-01 : React, TanStack Query et `pdf.js` (paquet `pdfjs-dist`) sont
    déclarés en dépendances d'exécution du front."""
    dependencies = package_json().get("dependencies", {})
    missing = [name for name in RUNTIME_DEPENDENCIES if name not in dependencies]
    assert not missing, f"missing runtime dependencies in web/package.json: {missing}"


def test_package_declares_vite_and_typescript_as_dev_dependencies() -> None:
    """Vérifie UI-01 : la construction se fait avec Vite et TypeScript, déclarés en
    dépendances de développement (ils ne partent pas dans le bundle)."""
    dev = package_json().get("devDependencies", {})
    missing = [name for name in DEV_DEPENDENCIES if name not in dev]
    assert not missing, f"missing dev dependencies in web/package.json: {missing}"


def test_package_exposes_the_expected_npm_scripts() -> None:
    """Vérifie UI-01 : les scripts de développement, de construction, de vérification
    de types et de test existent, puisque l'application est construite avec Vite."""
    scripts = package_json().get("scripts", {})
    missing = [name for name in ("dev", "build", "typecheck", "test") if name not in scripts]
    assert not missing, f"missing npm scripts in web/package.json: {missing}"
    assert "vite build" in scripts["build"], "`build` must run the Vite build"


def test_vite_config_and_tsconfig_exist() -> None:
    """Vérifie UI-01 : l'application est bien un projet Vite + TypeScript (présence de
    `vite.config.ts`, de `tsconfig.json` et du point d'entrée HTML de la monopage)."""
    config = read(WEB / "vite.config.ts")
    assert "@vitejs/plugin-react" in config, "the Vite config must enable the React plugin"
    read(WEB / "tsconfig.json")
    index = read(WEB / "index.html")
    # La monopage charge son unique point d'entrée React.
    assert "/src/main.tsx" in index


def test_typescript_is_configured_in_strict_mode() -> None:
    """Vérifie UI-01 : TypeScript est en mode `strict` et l'alias `@/*` pointe sur
    `src/`. Lecture en texte (un `tsconfig.json` admet des commentaires, que
    `json.loads` refuserait)."""
    tsconfig = read(WEB / "tsconfig.json")
    assert re.search(r'"strict"\s*:\s*true', tsconfig), '`"strict": true` is required'
    assert re.search(r'"@/\*"', tsconfig), 'the "@/*" path alias is expected'


def test_shadcn_ui_is_installed_as_copied_components() -> None:
    """Vérifie UI-01 : shadcn/ui n'est pas un paquet npm mais des composants copiés
    dans le projet. On vérifie donc le fichier de configuration de sa CLI
    (`components.json`), l'utilitaire `cn` qu'il attend et ses dépendances."""
    components = json.loads(read(WEB / "components.json"))
    assert "tailwind" in components, "components.json must configure Tailwind for shadcn/ui"
    aliases = components.get("aliases", {})
    assert "components" in aliases and "utils" in aliases

    utils = read(SRC / "lib" / "utils.ts")
    assert re.search(r"export\s+(function|const)\s+cn\b", utils), "web/src/lib/utils.ts exports cn"
    assert "tailwind-merge" in utils and "clsx" in utils

    dependencies = package_json().get("dependencies", {})
    missing = [name for name in SHADCN_DEPENDENCIES if name not in dependencies]
    assert not missing, f"missing shadcn/ui dependencies in web/package.json: {missing}"


# --- UI-02 : hébergement Firebase ---------------------------------------------------


def test_firebase_hosting_serves_the_vite_build_as_a_single_page_app() -> None:
    """Vérifie UI-02 : `web/firebase.json` décrit un hébergement Firebase dont le
    répertoire public est la sortie de Vite (`dist`) et qui réécrit toutes les routes
    vers `/index.html`, sans quoi une URL profonde d'une monopage renvoie 404."""
    config = json.loads(read(WEB / "firebase.json"))
    hosting = config.get("hosting")
    assert hosting is not None, "firebase.json must declare a `hosting` section (UI-02)"
    if isinstance(hosting, list):
        assert len(hosting) == 1
        hosting = hosting[0]

    assert hosting.get("public") == "dist", "Firebase Hosting must serve the Vite build (dist/)"

    rewrites = hosting.get("rewrites", [])
    catch_all = [r for r in rewrites if r.get("source") == "**"]
    assert catch_all, "a `**` rewrite is required for a single-page application"
    assert all(r.get("destination") == "/index.html" for r in catch_all)


# --- UI-04 : interface en français, textes dans les fichiers de traduction ----------


# Les clés d'un fichier de traduction peuvent être imbriquées : on les compare aplaties
# en notation pointée, qui est la forme passée à `t("…")`.
def flatten(data: dict[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for key, value in data.items():
        path = f"{prefix}{key}"
        if isinstance(value, dict):
            flat.update(flatten(value, f"{path}."))
        else:
            flat[path] = str(value)
    return flat


def translations() -> dict[str, str]:
    return flatten(json.loads(read(SRC / "i18n" / "fr.json")))


T_CALL = re.compile(r"\bt\(\s*[\"'`]([^\"'`]+)[\"'`]\s*[,)]")


def translation_keys_used() -> dict[Path, set[str]]:
    """Les clés passées à `t("…")` dans chaque source, fichiers de test exclus."""
    return {path: set(T_CALL.findall(text)) for path, text in tsx_sources().items()}


def test_french_translation_file_is_valid_json_and_not_empty() -> None:
    """Vérifie UI-04 : l'interface est en français via un fichier de traduction, qui
    est bien du JSON valide et porte des libellés."""
    keys = translations()
    assert keys, "web/src/i18n/fr.json must contain translations"
    assert all(value.strip() for value in keys.values()), "no empty French label"


def test_every_translation_key_used_in_the_components_exists_in_french() -> None:
    """Vérifie UI-04 : toute clé passée à `t("…")` dans les sources du front existe
    dans `fr.json` — sinon l'interface afficherait la clé au lieu du français."""
    known = translations()
    unknown = {
        path.relative_to(WEB).as_posix(): sorted(keys - set(known))
        for path, keys in translation_keys_used().items()
        if keys - set(known)
    }
    assert not unknown, f"translation keys missing from fr.json: {unknown}"


def test_no_translation_key_is_orphan() -> None:
    """Vérifie UI-04 : aucune clé de `fr.json` n'est orpheline (plus utilisée par
    aucun composant), pour que le fichier de traduction reste le reflet de
    l'interface."""
    used: set[str] = set()
    for keys in translation_keys_used().values():
        used |= keys
    orphans = sorted(set(translations()) - used)
    assert not orphans, f"unused keys in fr.json: {orphans}"


# Caractères qui n'apparaissent pas dans une phrase destinée à l'humain et qui
# signalent du code capté par erreur entre deux chevrons (`() => …`, générique
# TypeScript, fin d'instruction).
CODE_CHARACTERS = set('();=/[]"`$\\|')
HUMAN_ATTRIBUTES = ("placeholder", "title", "aria-label", "alt")
# `(?<!=)` écarte la flèche d'une fonction : dans `signInWithGoogle: () => Promise<void>`,
# le `>` appartient à `=>` et le texte capté serait « Promise ». Une balise JSX ne se
# termine jamais par `=>`, donc la règle ne fait perdre aucune détection.
JSX_TEXT = re.compile(r"(?<!=)>([^<>{}]+)<")
JSX_ATTRIBUTE = re.compile(
    r"\b(" + "|".join(HUMAN_ATTRIBUTES) + r")\s*=\s*[\"']([^\"']*)[\"']",
)


def looks_like_human_text(value: str) -> bool:
    """Vrai si `value` est un texte destiné à être lu : il contient au moins une lettre,
    fait plus d'un caractère et ne ressemble pas à du code."""
    text = value.strip()
    if len(text) < 2 or not any(char.isalpha() for char in text):
        return False
    return not (CODE_CHARACTERS & set(text))


def hardcoded_strings() -> dict[str, list[str]]:
    """Les textes en dur trouvés dans le JSX : contenu entre balises et attributs
    destinés à l'humain. Les expressions entre accolades (`{t("…")}`) sont ignorées
    par construction, puisque `{` et `}` sont exclus de la capture."""
    found: dict[str, list[str]] = {}
    for path, text in tsx_sources().items():
        if path.suffix != ".tsx":
            continue
        source = strip_comments(text)
        offenders = [m.strip() for m in JSX_TEXT.findall(source) if looks_like_human_text(m)]
        offenders += [
            f"{name}={value!r}"
            for name, value in JSX_ATTRIBUTE.findall(source)
            if looks_like_human_text(value)
        ]
        if offenders:
            found[path.relative_to(WEB).as_posix()] = offenders
    return found


def test_components_contain_no_hardcoded_visible_text() -> None:
    """Vérifie UI-04 : aucun texte visible n'est écrit en dur dans le JSX des
    composants — tout libellé passe par `t("…")` et `fr.json`.

    Portée du test : il lit le texte entre balises JSX (`>Texte<`) et les attributs
    `placeholder`, `title`, `aria-label` et `alt`, dans `web/src/**/*.tsx` hors
    fichiers `*.test.tsx`. Ce qu'il **ne** voit pas : une chaîne passée par une
    variable ou une constante (`const LABEL = "Bibliothèque"` puis `{LABEL}`), une
    chaîne construite par concaténation, un texte venu d'un fichier de données, et le
    contenu d'un `dangerouslySetInnerHTML`. Il ignore aussi ce qui n'est pas du texte
    humain : une chaîne sans lettre, une chaîne d'un seul caractère, et une capture qui
    contient des caractères de code (parenthèses, `=`, `;`…), inévitables quand `>`
    appartient en réalité à `=>` ou à un générique TypeScript."""
    found = hardcoded_strings()
    assert not found, f'hardcoded user-visible strings in JSX (use t("…")): {found}'


def test_the_hardcoded_text_detector_flags_a_hardcoded_label() -> None:
    """Vérifie UI-04 : le détecteur de textes en dur est lui-même efficace — un
    libellé écrit en dur dans du JSX est bien repéré, et une chaîne traduite ne l'est
    pas. Sans cette garantie, le test ci-dessus pourrait passer à vide."""
    assert looks_like_human_text("Bibliothèque")
    assert looks_like_human_text("Envoyer le document")
    assert not looks_like_human_text(" ")
    assert not looks_like_human_text(":")
    assert not looks_like_human_text("42")
    assert not looks_like_human_text("() => setOpen(true)")

    hardcoded = '<button title="Envoyer">Valider la table des matières</button>'
    assert [m for m in JSX_TEXT.findall(hardcoded) if looks_like_human_text(m)]
    assert [v for _, v in JSX_ATTRIBUTE.findall(hardcoded) if looks_like_human_text(v)]

    # Le `(?<!=)` de JSX_TEXT : une annotation de type n'est pas un libellé…
    assert not JSX_TEXT.findall("signInWithGoogle: () => Promise<void>;")
    # … mais un texte précédé d'une accolade fermante reste bien vu, c'est la forme
    # la plus courante d'un libellé en dur après un gestionnaire d'événement.
    after_handler = "<Button onClick={() => validate()}>Valider la table</Button>"
    assert [m for m in JSX_TEXT.findall(after_handler) if looks_like_human_text(m)]

    translated = '<button title={t("toc.send")}>{t("toc.validate")}</button>'
    assert not [m for m in JSX_TEXT.findall(translated) if looks_like_human_text(m)]
    assert not [v for _, v in JSX_ATTRIBUTE.findall(translated) if looks_like_human_text(v)]


def test_the_i18n_provider_exposes_a_translation_hook() -> None:
    """Vérifie UI-04 : l'internationalisation est prévue dans le code — un fournisseur
    et un hook de traduction, alimentés par le fichier français, et montés à la racine
    de l'application."""
    i18n = read(SRC / "i18n" / "index.tsx")
    assert "I18nProvider" in i18n and "useT" in i18n
    assert "fr.json" in i18n, "the provider must load the French translation file"
    main = read(SRC / "main.tsx")
    assert "I18nProvider" in main, "the I18n provider must wrap the application"
    assert "QueryClientProvider" in main, "TanStack Query provider is expected (UI-01)"


# --- UI-05 : identification visuelle des contenus générés ---------------------------


def test_generated_badge_component_exists_and_is_identifiable() -> None:
    """Vérifie UI-05 : un composant dédié identifie visuellement un contenu généré, et
    porte un attribut `data-generated` qui permet de le repérer dans les tests de rendu
    comme dans le DOM."""
    badge = read(SRC / "components" / "GeneratedBadge.tsx")
    assert "data-generated" in badge, "the badge must carry a data-generated marker"


def test_generated_badge_label_comes_from_the_translation_file() -> None:
    """Vérifie UI-05, UI-04 : le libellé du badge de contenu généré vient de l'i18n
    (aucun texte en dur) et sa clé existe dans `fr.json`."""
    path = SRC / "components" / "GeneratedBadge.tsx"
    read(path)
    keys = translation_keys_used().get(path, set())
    assert keys, 'GeneratedBadge must take its label from t("…")'
    known = translations()
    assert keys <= set(known), (
        f"GeneratedBadge keys missing from fr.json: {sorted(keys - set(known))}"
    )
    assert path.relative_to(WEB).as_posix() not in hardcoded_strings()


# --- API-04 : client TypeScript généré depuis la spécification OpenAPI --------------
#
# Le script d'export doit pouvoir s'exécuter sans `tests/` (il est lancé en
# développement, et `tests/` n'est pas un paquet distribué) : c'est donc à
# `scripts/export_openapi.py` de construire ses propres bouchons de ports pour monter
# l'application FastAPI en mémoire, pas à ce test de les lui fournir. Un export de
# schéma n'exécute aucune route : des bouchons inertes suffisent.


def export_openapi_module() -> Any:
    import scripts.export_openapi as module

    return module


def test_openapi_export_script_builds_the_specification_offline() -> None:
    """Vérifie API-04, API-01 : un script dédié écrit la spécification OpenAPI de
    l'application FastAPI dans `web/openapi.json`, en construisant l'application en
    mémoire — il n'interroge pas une API en cours d'exécution (QA-06)."""
    source = read(ROOT / "scripts" / "export_openapi.py")
    assert "create_app" in source, "the script must build the FastAPI app in memory"
    for forbidden in ("httpx", "requests", "urllib", "TestClient", "uvicorn"):
        assert forbidden not in source, f"the export must not go through the network ({forbidden})"
    assert "web/openapi.json" in source.replace("\\", "/") or '"openapi.json"' in source

    module = export_openapi_module()
    spec = module.build_openapi()
    assert spec["openapi"].startswith("3."), "a valid OpenAPI document is expected"
    assert spec["paths"], "the exported specification must describe the API routes"


def test_committed_openapi_matches_the_application() -> None:
    """Vérifie API-04 : la spécification committée dans `web/openapi.json` est
    identique à celle que l'application produit aujourd'hui. Sinon le client
    TypeScript généré dérive silencieusement du contrat de l'API.

    Pour corriger un échec de ce test : `uv run python scripts/export_openapi.py`
    puis, dans `web/`, `npm run gen:api` pour régénérer `web/src/api/schema.d.ts`, et
    committer les deux fichiers."""
    committed = json.loads(read(WEB / "openapi.json"))
    current = export_openapi_module().build_openapi()
    assert committed == current, (
        "web/openapi.json is stale: run `uv run python scripts/export_openapi.py` "
        "and `npm run gen:api` in web/, then commit both files"
    )


def test_npm_script_generates_the_typescript_client_from_openapi() -> None:
    """Vérifie API-04 : un script npm génère le client TypeScript depuis
    `web/openapi.json` vers `web/src/api/schema.d.ts` (le test ne lance pas npm)."""
    scripts = package_json().get("scripts", {})
    assert "gen:api" in scripts, "a `gen:api` npm script is expected"
    command = scripts["gen:api"]
    assert "openapi-typescript" in command, "the client is generated by openapi-typescript"
    assert "openapi.json" in command and "schema.d.ts" in command
    assert "openapi-typescript" in package_json().get("devDependencies", {})


def test_generated_api_schema_is_marked_as_generated() -> None:
    """Vérifie API-04 : `web/src/api/schema.d.ts` porte en tête un commentaire
    indiquant qu'il est généré et ne doit pas être édité à la main.

    L'en-tête est celui qu'écrit `openapi-typescript` (« auto-generated […] do not make
    direct changes to the file »). On ne l'ajoute pas soi-même : toute ligne ajoutée au
    fichier serait effacée à la régénération suivante."""
    header = "\n".join(read(SRC / "api" / "schema.d.ts").splitlines()[:8]).lower()
    assert "generated" in header or "généré" in header
    warnings = ("do not edit", "do not make direct changes", "ne pas", "à la main")
    assert any(warning in header for warning in warnings), header


FETCH_CALL = re.compile(r"\bfetch\s*\(")
FETCH_ALLOWED = ("api/client.ts",)


def test_no_module_calls_fetch_outside_the_generated_client() -> None:
    """Vérifie API-04 : aucun appel `fetch` vers l'API n'est écrit à la main — tout
    passe par le client typé par le schéma généré, sans quoi un chemin ou un corps
    erroné ne serait plus une erreur de compilation.

    Seul `web/src/api/client.ts` peut nommer `fetch` : c'est lui qui le fournit à
    `openapi-fetch`. Les fichiers de test en sont exclus (ils le bouchonnent)."""
    offenders = {
        path.relative_to(WEB).as_posix(): FETCH_CALL.findall(strip_comments(text))
        for path, text in tsx_sources().items()
        if not path.as_posix().endswith(FETCH_ALLOWED) and FETCH_CALL.search(strip_comments(text))
    }
    assert not offenders, f"hand-written fetch call to the API (use apiClient): {offenders}"


def test_api_client_uses_the_generated_types() -> None:
    """Vérifie API-04 : le client du front est typé par le schéma généré, et non par
    des types écrits à la main."""
    client = read(SRC / "api" / "client.ts")
    assert re.search(r"from\s+[\"'][^\"']*schema[\"']|schema\.d|./schema", client), (
        "web/src/api/client.ts must import the generated schema types"
    )


@pytest.mark.parametrize("path", ["main.tsx", "App.tsx", "auth/AuthProvider.tsx"])
def test_front_entry_points_exist(path: str) -> None:
    """Vérifie UI-01 : le socle de la monopage est en place (point d'entrée,
    application racine et fournisseur d'authentification)."""
    read(SRC / path)
