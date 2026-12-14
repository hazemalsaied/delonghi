"""Outils de lecture partagés par les tests statiques du front (T-045, T-046).

Ce n'est pas un fichier de test : il ne contient aucune assertion d'exigence, seulement
la lecture des fichiers de `web/`. Les identifiants d'exigences restent dans les
docstrings des `test_*.py`, les seules que `scripts/trace.py` lise.

Pourquoi des tests Python pour un livrable TypeScript : `scripts/trace.py` ne lit que
les docstrings Python, donc les tests Vitest sont invisibles pour la traçabilité. Comme
pour T-040 (Terraform) et T-044 (Dockerfiles), la traçabilité des exigences du front
passe par des tests Python qui inspectent **statiquement** `web/`.

Contraintes communes : aucun appel réseau (QA-06), aucun appel à `npm` ni à `node` —
ces tests tournent dans la CI Python, où la chaîne d'outils front n'est pas installée.
On se limite donc à de la lecture de fichiers, du JSON et des expressions régulières,
et les assertions portent sur du contenu, jamais sur un espacement exact.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
WEB = ROOT / "web"
SRC = WEB / "src"


def read(path: Path) -> str:
    """Le texte d'un fichier du front, avec un message explicite s'il manque."""
    assert path.is_file(), f"missing front-end file: {path.relative_to(ROOT)}"
    return path.read_text(encoding="utf-8")


def package_json() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(read(WEB / "package.json"))
    return data


def strip_comments(text: str) -> str:
    """Retire les commentaires `//` et `/* */` : un commentaire n'est pas du code."""
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.DOTALL)
    return re.sub(r"(?m)^\s*//.*$", " ", text)


def tsx_sources(*, include_tests: bool = False) -> dict[Path, str]:
    """Les sources TS/TSX de `web/src/`, hors fichiers de test par défaut.

    La garde finale évite qu'un test qui balaie les sources (textes en dur, clés de
    traduction orphelines) passe à vide si `web/src/` ne contient que des tests.
    """
    assert SRC.is_dir(), "missing front-end sources: web/src/"
    files = sorted(p for p in SRC.rglob("*.ts*") if p.suffix in {".ts", ".tsx"})
    if not include_tests:
        files = [p for p in files if not p.name.endswith((".test.tsx", ".test.ts"))]
    assert files, "no TypeScript source found under web/src/ (apart from test files)"
    return {p: p.read_text(encoding="utf-8") for p in files}


def sources_matching(pattern: str) -> dict[Path, str]:
    """Les sources dont le chemin contient `pattern` (insensible à la casse)."""
    return {
        path: text
        for path, text in tsx_sources().items()
        if pattern.lower() in path.relative_to(SRC).as_posix().lower()
    }


# --- traductions ---------------------------------------------------------------------


def flatten(data: dict[str, Any], prefix: str = "") -> dict[str, str]:
    """Les clés d'un fichier de traduction, aplaties en notation pointée."""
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
    """Les clés passées à `t("…")` dans chaque source, fichiers de test exclus.

    Les commentaires sont retirés d'abord, comme dans `translation_keys` et
    `hardcoded_strings` : une clé citée en prose — un commentaire qui explique pourquoi
    les libellés d'une énumération sont écrits en clair plutôt qu'en gabarit — n'est pas
    une clé que l'interface affiche, et la compter rendrait la garde fausse dans les
    deux sens (clé inexistante signalée, clé réellement orpheline couverte).
    """
    return {path: set(T_CALL.findall(strip_comments(text))) for path, text in tsx_sources().items()}


def translation_keys(*paths: Path) -> set[str]:
    """Les clés passées à `t("…")` dans les fichiers donnés (lus hors commentaires)."""
    keys: set[str] = set()
    for path in paths:
        keys |= set(T_CALL.findall(strip_comments(read(path))))
    return keys


# --- détection des textes en dur dans le JSX ----------------------------------------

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


# --- appels `fetch` écrits à la main -------------------------------------------------

FETCH_CALL = re.compile(r"\bfetch\s*\(")

FETCH_ALLOWED = ("api/client.ts", "api/artifactFiles.ts", "demo/catalog.ts", "demo/reader.ts")
"""Les seuls modules autorisés à nommer `fetch`.

`api/client.ts` le fournit à `openapi-fetch` (API-04). `api/artifactFiles.ts` charge les
artefacts par URL signée (NFR-20) : une URL signée Cloud Storage n'est pas l'API et
n'apparaît dans aucun schéma OpenAPI, donc le client généré ne peut pas la servir.

`demo/catalog.ts` lit les JSON statiques de la démonstration, servis par Firebase
Hosting (UI-03, ADR-014) : c'est précisément le chemin de données qui **ne doit pas**
passer par l'API, puisque les écrans du `viewer` ne l'appellent jamais (NFR-03). Un
fichier statique n'apparaît dans aucun schéma OpenAPI, donc le client généré ne peut pas
le servir non plus.

`demo/reader.ts` (T-064) lit, par le même chemin, les artefacts d'**un** document de
démonstration — le PDF source, l'extraction, les chunks — publiés sous `/demo/files/`
par `scripts/build_demo.py` : même raison que `demo/catalog.ts`, pour un document plutôt
que pour le catalogue.
"""


def hand_written_fetch() -> dict[str, list[str]]:
    """Les modules qui nomment `fetch` hors de la couche de données."""
    return {
        path.relative_to(WEB).as_posix(): FETCH_CALL.findall(strip_comments(text))
        for path, text in tsx_sources().items()
        if not path.as_posix().endswith(FETCH_ALLOWED) and FETCH_CALL.search(strip_comments(text))
    }


# --- hébergement ---------------------------------------------------------------------


def hosting_config() -> dict[str, Any]:
    """La section `hosting` de `web/firebase.json`."""
    config = json.loads(read(WEB / "firebase.json"))
    hosting = config.get("hosting")
    assert hosting is not None, "firebase.json must declare a `hosting` section"
    if isinstance(hosting, list):
        assert len(hosting) == 1
        hosting = hosting[0]
    return dict(hosting)
