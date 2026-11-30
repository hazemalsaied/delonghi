"""Tests de la configuration du pipeline (§10, CFG-01 à CFG-06)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from delonghi.core.config import (
    PRESETS,
    PipelineConfig,
    deep_merge,
    dump_config_yaml,
    load_config,
    load_config_files,
    resolve_environment,
    resolve_head_pages,
    resolve_llm_schedule,
    resolve_translation_targets,
)
from delonghi.core.errors import ConfigError, DelonghiError, UndeterminedLanguageError
from delonghi.core.models import Environment, JobMode, LlmSchedule, ReviewGate
from delonghi.core.schema_export import render_schemas

REPO_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = REPO_ROOT / "config"
DEFAULT_YAML = CONFIG_DIR / "default.yaml"
PRESETS_DIR = CONFIG_DIR / "presets"


def _yaml(path: Path) -> dict[str, Any]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _key_paths(data: dict[str, Any], prefix: tuple[str, ...] = ()) -> set[tuple[str, ...]]:
    paths: set[tuple[str, ...]] = set()
    for key, value in data.items():
        path = (*prefix, key)
        paths.add(path)
        if isinstance(value, dict):
            paths |= _key_paths(value, path)
    return paths


# --- CFG-01 : modèle unique et valeurs par défaut ---------------------------------------------


def test_default_yaml_matches_model_defaults() -> None:
    """Vérifie CFG-01 : `config/default.yaml` se charge et correspond aux valeurs par défaut du modèle."""
    assert PipelineConfig.model_validate(_yaml(DEFAULT_YAML)) == PipelineConfig()


def test_default_yaml_declares_every_model_key() -> None:
    """Vérifie CFG-01 : `config/default.yaml` documente toutes les clés de premier niveau du modèle."""
    assert set(_yaml(DEFAULT_YAML)) == set(PipelineConfig.model_fields)


def test_model_defaults_follow_reference_configuration() -> None:
    """Vérifie CFG-01 : quelques valeurs de la configuration de référence du §10."""
    config = PipelineConfig()

    assert config.version == 1
    assert config.languages == ["fra", "eng", "ara"]
    assert config.steps.preanalysis.head_pages == "auto"
    assert config.steps.preanalysis.tail_pages == 8
    assert config.steps.extract.ocr.fallback == "none"
    assert config.steps.extract.ocr.min_confidence == 0.75
    assert config.steps.summarize.lengths_tokens.book == 2500
    assert config.steps.translate.targets == "auto"
    assert config.scheduling.llm_schedule == "auto"
    assert config.scheduling.on_window_end == "finish_step"
    assert config.review.review_gate is ReviewGate.REQUIRED
    assert config.observability.environment == "auto"
    assert config.limits.max_upload_mb == 200


def test_load_config_without_layers_returns_defaults() -> None:
    """Vérifie CFG-01 : sans surcharge, la configuration chargée est celle par défaut."""
    assert load_config() == PipelineConfig()


# --- CFG-02 : validation stricte, même modèle pour le YAML et l'API -----------------------------


def test_unknown_top_level_key_is_rejected() -> None:
    """Vérifie CFG-02 : une clé inconnue au premier niveau lève une erreur de validation explicite."""
    with pytest.raises(ValidationError, match="unknown_section"):
        PipelineConfig.model_validate({"unknown_section": {}})


def test_unknown_nested_key_is_rejected() -> None:
    """Vérifie CFG-02 : une clé inconnue dans un sous-modèle est refusée, avec son chemin."""
    with pytest.raises(ValidationError, match=r"steps\.extract\.ocr\.colour"):
        load_config({"steps": {"extract": {"ocr": {"colour": "red"}}}})


def test_invalid_enum_value_is_rejected() -> None:
    """Vérifie CFG-02 : une valeur hors domaine est refusée (mode OCR)."""
    with pytest.raises(ValidationError):
        load_config({"steps": {"extract": {"ocr": {"mode": "sometimes"}}}})


def test_inconsistent_bounds_are_rejected() -> None:
    """Vérifie CFG-02 : des bornes incohérentes sont refusées (min_tokens > max_tokens, chevauchement)."""
    with pytest.raises(ValidationError):
        load_config({"steps": {"summary_plan": {"min_tokens": 5000, "max_tokens": 1000}}})
    with pytest.raises(ValidationError):
        load_config({"steps": {"chunk": {"max_tokens": 100, "overlap_tokens": 100}}})


def test_api_payload_validates_with_same_model() -> None:
    """Vérifie CFG-02 : une requête JSON (API) est validée par le même modèle que le YAML."""
    payload = json.loads('{"steps": {"translate": {"targets": ["eng"]}}}')
    config = PipelineConfig.model_validate(payload)

    assert config.steps.translate.targets == ["eng"]


def test_load_config_files_merges_layers_in_order(tmp_path: Path) -> None:
    """Vérifie CFG-02 : le YAML de la CLI surcharge les couches précédentes, clé par clé."""
    user = tmp_path / "user.yaml"
    user.write_text("steps:\n  chunk:\n    max_tokens: 256\n", encoding="utf-8")

    config = load_config_files(PRESETS_DIR / "fast.yaml", user)

    assert config.steps.chunk.max_tokens == 256
    assert config.steps.chunk.overlap_tokens == 64
    assert config.steps.export.formats == ["json", "jsonl"]


def test_load_config_files_rejects_non_mapping(tmp_path: Path) -> None:
    """Vérifie CFG-02 : un YAML qui n'est pas un dictionnaire lève une erreur typée."""
    bad = tmp_path / "bad.yaml"
    bad.write_text("- a\n- b\n", encoding="utf-8")

    with pytest.raises(ConfigError) as excinfo:
        load_config_files(bad)

    assert isinstance(excinfo.value, DelonghiError)
    assert excinfo.value.code == "INVALID_CONFIG"


def test_empty_yaml_file_is_an_empty_layer(tmp_path: Path) -> None:
    """Vérifie CFG-02 : un fichier YAML vide n'apporte aucune surcharge."""
    empty = tmp_path / "empty.yaml"
    empty.write_text("# rien\n", encoding="utf-8")

    assert load_config_files(empty) == PipelineConfig()


def test_deep_merge_replaces_lists_and_keeps_siblings() -> None:
    """Vérifie CFG-02 : la fusion est récursive sur les dictionnaires et remplace les listes."""
    base = {"a": {"b": 1, "c": [1, 2]}, "d": 3}
    merged = deep_merge(base, {"a": {"c": [9]}})

    assert merged == {"a": {"b": 1, "c": [9]}, "d": 3}
    assert base == {"a": {"b": 1, "c": [1, 2]}, "d": 3}


# --- CFG-03 : JSON Schema -------------------------------------------------------------------


def test_config_schema_is_rendered() -> None:
    """Vérifie CFG-03 : `config.schema.json` est généré à partir de `PipelineConfig`."""
    schemas = render_schemas()
    assert "config.schema.json" in schemas

    schema = json.loads(schemas["config.schema.json"])
    assert schema["$id"].endswith("/v1/config.schema.json")
    assert schema["additionalProperties"] is False
    assert {"steps", "models", "scheduling", "review", "observability"} <= set(schema["properties"])


# --- CFG-04 : sérialisation déterministe -----------------------------------------------------


def test_effective_config_dump_is_deterministic_and_round_trips() -> None:
    """Vérifie CFG-04 : la configuration effective est sérialisée de façon déterministe et relisible."""
    config = load_config({"steps": {"translate": {"targets": ["eng", "ara"]}}})

    first = dump_config_yaml(config)
    second = dump_config_yaml(load_config(yaml.safe_load(first)))

    assert first == second
    assert first.endswith("\n")
    assert load_config(yaml.safe_load(first)) == config


def test_effective_config_dump_does_not_depend_on_layer_key_order() -> None:
    """Vérifie CFG-04 : l'ordre des clés dans les surcharges ne change pas la sérialisation."""
    a = load_config({"review": {"review_gate": "auto", "stale_after_days": 10}})
    b = load_config({"review": {"stale_after_days": 10, "review_gate": "auto"}})

    assert dump_config_yaml(a) == dump_config_yaml(b)


# --- CFG-05 : presets --------------------------------------------------------------------------


def test_expected_presets_exist() -> None:
    """Vérifie CFG-05 : les presets `fast`, `quality` et `arabic_scanned` sont fournis."""
    assert set(PRESETS) == {"fast", "quality", "arabic_scanned"}
    assert {p.stem for p in PRESETS_DIR.glob("*.yaml")} == set(PRESETS)


@pytest.mark.parametrize("name", ["fast", "quality", "arabic_scanned"])
def test_preset_loads_and_only_overrides_existing_keys(name: str) -> None:
    """Vérifie CFG-05 : chaque preset se charge et ne surcharge que des clés existantes."""
    preset = _yaml(PRESETS_DIR / f"{name}.yaml")

    assert _key_paths(preset) <= _key_paths(_yaml(DEFAULT_YAML))
    load_config(preset)


def test_presets_differ_from_defaults() -> None:
    """Vérifie CFG-05 : les presets ont un effet (valeurs propres à chacun)."""
    fast = load_config_files(PRESETS_DIR / "fast.yaml")
    quality = load_config_files(PRESETS_DIR / "quality.yaml")
    arabic = load_config_files(PRESETS_DIR / "arabic_scanned.yaml")

    assert fast.steps.translate.targets == []
    assert quality.steps.extract.ocr.fallback == "vision"
    assert arabic.steps.extract.ocr.mode == "force"
    assert arabic.languages[0] == "ara"


# --- CFG-06 : pas de secrets -----------------------------------------------------------------


@pytest.mark.parametrize(
    "layer",
    [
        {"models": {"strong": {"api_key": "x"}}},
        {"observability": {"langfuse_secret_key": "x"}},
        {"secret": "x"},
        {"models": {"light": {"provider": "deepseek", "model": "m", "token": "x"}}},
    ],
)
def test_secret_like_keys_are_refused(layer: dict[str, Any]) -> None:
    """Vérifie CFG-06 : une clé ressemblant à un secret (`api_key`, `secret`…) est refusée explicitement."""
    with pytest.raises(ValidationError, match="secrets are not allowed"):
        load_config(layer)


@pytest.mark.parametrize(
    "value",
    [
        "sk-0123456789abcdef0123456789abcdef",
        "sk-lf-1234abcd-5678",
        "AIzaSyA1234567890abcdefghijklmnopqrstu",
    ],
)
def test_secret_like_values_are_refused(value: str) -> None:
    """Vérifie CFG-06 : une valeur ressemblant à une clé d'API est refusée, quelle que soit la clé."""
    with pytest.raises(ValidationError, match="secrets are not allowed"):
        load_config({"steps": {"translate": {"profile": value}}})


def test_shipped_yaml_files_contain_no_secret() -> None:
    """Vérifie CFG-06 : la configuration par défaut et les presets ne contiennent aucun secret."""
    for path in [DEFAULT_YAML, *sorted(PRESETS_DIR.glob("*.yaml"))]:
        load_config(_yaml(path))


# --- Résolution des valeurs `auto` -----------------------------------------------------------


@pytest.mark.parametrize(("page_count", "expected"), [(1, 15), (300, 15), (301, 23), (900, 23)])
def test_head_pages_auto(page_count: int, expected: int) -> None:
    """Vérifie P1-01 : `head_pages: auto` vaut 15 jusqu'à 300 pages, 23 au-delà."""
    assert resolve_head_pages("auto", page_count) == expected


def test_head_pages_explicit_value_wins() -> None:
    """Vérifie P1-01 : une valeur explicite de `head_pages` surcharge le calcul automatique."""
    assert resolve_head_pages(5, 1000) == 5


@pytest.mark.parametrize(
    ("main_language", "expected"),
    [
        ("fra", ["eng", "ara"]),
        ("eng", ["fra", "ara"]),
        ("ara", ["fra", "eng"]),
    ],
)
def test_translation_targets_auto(main_language: str, expected: list[str]) -> None:
    """Vérifie P11-03 : `targets: auto` donne les langues de {fra, eng, ara} différentes de la langue principale."""
    assert resolve_translation_targets("auto", main_language) == expected


@pytest.mark.parametrize("main_language", ["und", "deu", ""])
def test_translation_targets_auto_with_unknown_language_is_reported(main_language: str) -> None:
    """Vérifie P11-03 : sans langue principale connue, `targets: auto` n'est pas résolu et le problème est signalé."""
    with pytest.raises(UndeterminedLanguageError) as excinfo:
        resolve_translation_targets("auto", main_language)

    assert excinfo.value.code == "UNDETERMINED_LANGUAGE"
    assert isinstance(excinfo.value, DelonghiError)


def test_translation_targets_explicit_with_unknown_language_are_kept() -> None:
    """Vérifie P11-03 : des cibles explicites restent utilisables même si la langue principale est `und`."""
    assert resolve_translation_targets(["eng", "ara"], "und") == ["eng", "ara"]


def test_translation_targets_explicit_excludes_main_language() -> None:
    """Vérifie P11-03 : des cibles explicites sont conservées, sans la langue principale."""
    assert resolve_translation_targets(["ara", "fra"], "fra") == ["ara"]
    assert resolve_translation_targets([], "fra") == []


@pytest.mark.parametrize(
    ("value", "mode", "expected"),
    [
        ("auto", JobMode.BATCH, LlmSchedule.OFF_PEAK),
        ("auto", JobMode.ONESHOT, LlmSchedule.NOW),
        ("now", JobMode.BATCH, LlmSchedule.NOW),
        ("off_peak", JobMode.ONESHOT, LlmSchedule.OFF_PEAK),
    ],
)
def test_llm_schedule_auto(value: str, mode: JobMode, expected: LlmSchedule) -> None:
    """Vérifie SCH-07 : `llm_schedule: auto` vaut `off_peak` en batch et `now` en oneshot."""
    assert resolve_llm_schedule(value, mode) is expected


@pytest.mark.parametrize(
    ("running_tests", "in_cloud", "expected"),
    [
        (True, False, Environment.TEST),
        (True, True, Environment.TEST),
        (False, True, Environment.PROD),
        (False, False, Environment.LOCAL),
    ],
)
def test_environment_auto(running_tests: bool, in_cloud: bool, expected: Environment) -> None:
    """Vérifie OBS-05 : `environment: auto` est déduit du contexte (`test`, `prod` ou `local`)."""
    assert resolve_environment("auto", running_tests=running_tests, in_cloud=in_cloud) is expected


def test_environment_explicit_value_wins() -> None:
    """Vérifie OBS-05 : une valeur explicite de `environment` n'est pas recalculée."""
    assert resolve_environment("local", running_tests=True, in_cloud=True) is Environment.LOCAL


def test_secret_like_value_in_list_is_refused() -> None:
    """Vérifie CFG-06 : une valeur ressemblant à une clé d'API est refusée aussi dans une liste."""
    with pytest.raises(ValidationError, match=r"languages\[1\]"):
        load_config({"languages": ["fra", "sk-0123456789abcdef0123"]})


def test_invalid_yaml_raises_config_error(tmp_path: Path) -> None:
    """Vérifie CFG-02 : un YAML mal formé lève une erreur typée `INVALID_CONFIG`."""
    bad = tmp_path / "bad.yaml"
    bad.write_text("steps: [unclosed\n", encoding="utf-8")

    with pytest.raises(ConfigError, match="invalid YAML"):
        load_config_files(bad)


def test_error_code_can_be_overridden() -> None:
    """Une erreur métier porte un `code`, surchargeable à la levée (règles du noyau)."""
    assert ConfigError("x").code == "INVALID_CONFIG"
    assert ConfigError("x", code="CONFIG_NOT_FOUND").code == "CONFIG_NOT_FOUND"


def test_invalid_file_layer_raises_config_error(tmp_path: Path) -> None:
    """Vérifie CFG-02 : une clé inconnue dans un fichier lève `ConfigError` (`INVALID_CONFIG`) qui nomme le fichier."""
    user = tmp_path / "user.yaml"
    user.write_text("steps:\n  chunk:\n    size: 3\n", encoding="utf-8")

    with pytest.raises(ConfigError, match=r"user\.yaml") as excinfo:
        load_config_files(user)

    assert excinfo.value.code == "INVALID_CONFIG"
    assert isinstance(excinfo.value.__cause__, ValidationError)


@pytest.mark.parametrize(
    "layer",
    [
        {"languages": ["fra", "fra"]},
        {"steps": {"translate": {"targets": ["eng", "eng"]}}},
        {"steps": {"toc": {"draft": {"visual_for_languages": ["ara", "ara"]}}}},
    ],
)
def test_duplicate_languages_are_rejected(layer: dict[str, Any]) -> None:
    """Vérifie CFG-02 : une liste de langues avec doublons est refusée."""
    with pytest.raises(ValidationError, match="duplicates"):
        load_config(layer)
