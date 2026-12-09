"""Tests de l'adaptateur Claude sur Vertex AI (AI-02 à AI-05, OBS-07, OBS-10, OBS-14, USE-02).

Claude n'utilise pas le point d'accès compatible OpenAI de Vertex AI : il passe par l'API
Messages d'Anthropic sur `…/publishers/anthropic/models/{model}:rawPredict`. Les réponses sont
rejouées depuis `tests/cassettes/vertex/claude_*.json` (QA-06 : aucun appel réseau).
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import BaseModel

from delonghi.adapters.providers.vertex_claude import (
    ANTHROPIC_VERSION,
    DEFAULT_MAX_TOKENS,
    VertexClaudeProvider,
    claude_raw_predict_url,
    vertex_claude_llm_factory,
)
from delonghi.core.config import load_config
from delonghi.core.container import BuildContext, build_ports
from delonghi.core.errors import (
    ConfigError,
    InvalidModelOutputError,
    ProviderRequestError,
)
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.models import CallStatus, PricingWindow
from delonghi.core.ports import CallContext, ChatMessage, LLMProvider, LLMRequest, TokenUsage
from delonghi.core.pricing import PricingGrid, compute_pricing
from tests.fakes import FakeClock, FakeTracer, FakeUsageLedger, fake_registry
from tests.fakes.http_replay import Replay

ADAPTER = (
    Path(__file__).resolve().parents[3]
    / "src"
    / "delonghi"
    / "adapters"
    / "providers"
    / "vertex_claude.py"
)
CONTEXT = CallContext(slug="le-petit-prince-a71c0e94", version=1, step="P9")

TEST_MODEL = "claude-under-test"
"""Identifiant de modèle propre aux tests : l'identifiant réel vient de la configuration (AI-03)."""

TEST_REGION = "us-east5"

PRICING = PricingGrid.model_validate(
    {
        "version": 1,
        "effective_from": "2026-01-01",
        "windows": {"claude": {"peak": []}},
        "models": {
            f"claude/{TEST_MODEL}": {
                "verified": True,
                "flat": {"input": 2.0, "cached_input": 0.1, "output": 10.0},
            },
            # Le second millésime du test d'AI-03 : un modèle absent de la grille lève
            # `PriceUnknownError` (USE-02, et c'est bien ce qu'il doit faire), donc le
            # test qui change l'identifiant pour vérifier l'URL a besoin de son prix.
            "claude/claude-other-vintage": {
                "verified": True,
                "flat": {"input": 2.0, "cached_input": 0.1, "output": 10.0},
            },
        },
    }
)
"""Grille de test lue par `compute_pricing`, le code de tarification de `config/pricing.yaml`."""


class Metadata(BaseModel):
    title: str
    year: int


def _model_layer(
    *, model: str = TEST_MODEL, region: str | None = TEST_REGION, role: str = "strong"
) -> dict[str, Any]:
    spec: dict[str, Any] = {"provider": "claude", "model": model}
    if region is not None:
        spec["region"] = region
    return {"models": {role: spec}}


def _auth(tokens: list[str] | None = None) -> Any:
    issued = iter(tokens or [f"token-{n}" for n in range(1, 12)])
    return lambda: ((lambda: next(issued)), "adc-project")


def _provider(
    cassette: str,
    *,
    config_layer: dict[str, Any] | None = None,
    env: dict[str, str] | None = None,
    role: str = "strong",
    clock: FakeClock | None = None,
) -> tuple[Any, Replay, FakeUsageLedger, FakeTracer]:
    replay = Replay(f"vertex/{cassette}")
    ledger, tracer = FakeUsageLedger(), FakeTracer()
    recorder = ModelCallRecorder(
        ledger=ledger,
        tracer=tracer,
        clock=clock or FakeClock(),
        pricing=lambda provider, model, usage, at: compute_pricing(
            PRICING, provider, model, usage, at
        ),
    )
    config = load_config(config_layer if config_layer is not None else _model_layer(role=role))
    provider = vertex_claude_llm_factory(
        env=env if env is not None else {"GOOGLE_CLOUD_PROJECT": "demo-project"},
        auth=_auth(),
        client_factory=lambda: httpx.Client(transport=replay.transport()),
    )(
        BuildContext(
            config=config,
            runtime="local",
            name="claude",
            recorder=recorder,
            model=getattr(config.models, role),
        )
    )
    return provider, replay, ledger, tracer


def _request(**overrides: Any) -> LLMRequest:
    values: dict[str, Any] = {
        "context": CONTEXT,
        "prompt_name": "p9_summarize_map",
        "prompt_version": "v1",
        "messages": [
            ChatMessage(role="system", content="Tu résumes en français."),
            ChatMessage(role="user", content="Résume ce chapitre."),
        ],
    }
    values.update(overrides)
    return LLMRequest.model_validate(values)


# --- AI-02, AI-03 : point d'accès `rawPredict` et corps Messages ---------------------------------


def test_text_role_calls_the_anthropic_raw_predict_endpoint_with_the_adc_token() -> None:
    """Vérifie AI-02, AI-03 : un rôle texte attribué à Claude appelle `…/publishers/anthropic/models/{model}:rawPredict` avec le jeton ADC, `anthropic_version` dans le corps et sans `model` dans le corps."""
    provider, replay, _, _ = _provider("claude_text.json")

    response = provider.complete(_request())

    assert isinstance(provider, VertexClaudeProvider)
    assert isinstance(provider, LLMProvider)
    assert (response.provider, response.model) == ("claude", TEST_MODEL)
    [sent] = replay.requests
    assert sent["url"] == (
        f"https://{TEST_REGION}-aiplatform.googleapis.com/v1/projects/demo-project"
        f"/locations/{TEST_REGION}/publishers/anthropic/models/{TEST_MODEL}:rawPredict"
    )
    assert sent["headers"]["authorization"] == "Bearer token-1"
    assert sent["body"]["anthropic_version"] == ANTHROPIC_VERSION == "vertex-2023-10-16"
    assert "model" not in sent["body"]


def test_url_follows_the_configured_region_and_model() -> None:
    """Vérifie AI-03 : la région et l'identifiant du modèle viennent de la configuration ; les changer change l'URL appelée."""
    layer = _model_layer(model="claude-other-vintage", region="europe-west1")
    provider, replay, _, _ = _provider("claude_text.json", config_layer=layer)

    provider.complete(_request())

    assert replay.requests[0]["url"] == (
        "https://europe-west1-aiplatform.googleapis.com/v1/projects/demo-project"
        "/locations/europe-west1/publishers/anthropic/models/claude-other-vintage:rawPredict"
    )
    assert provider.model == "claude-other-vintage"


def test_raw_predict_url_is_global_or_regional() -> None:
    """Vérifie AI-02, AI-03 : l'URL `rawPredict` suit l'hôte global ou régional de Vertex AI, sans modèle écrit en dur."""
    assert claude_raw_predict_url("p", "global", "m") == (
        "https://aiplatform.googleapis.com/v1/projects/p/locations/global"
        "/publishers/anthropic/models/m:rawPredict"
    )
    assert claude_raw_predict_url("p", "us-east5", "m") == (
        "https://us-east5-aiplatform.googleapis.com/v1/projects/p/locations/us-east5"
        "/publishers/anthropic/models/m:rawPredict"
    )


def test_role_light_can_also_be_assigned_to_claude() -> None:
    """Vérifie AI-03 : le rôle `light` comme le rôle `strong` peut être attribué à Claude par configuration."""
    provider, replay, _, _ = _provider(
        "claude_text.json", config_layer=_model_layer(role="light"), role="light"
    )

    provider.complete(_request())

    assert f"models/{TEST_MODEL}:rawPredict" in replay.requests[0]["url"]


def test_container_wires_claude_from_configuration() -> None:
    """Vérifie AI-03, ARCH-32 : le conteneur construit le fournisseur Claude du rôle `strong` d'après la configuration."""
    registry = fake_registry()
    replay = Replay("vertex/claude_text.json")
    registry.register(
        "llm",
        "claude",
        vertex_claude_llm_factory(
            env={"GOOGLE_CLOUD_PROJECT": "demo-project"},
            auth=_auth(),
            client_factory=lambda: httpx.Client(transport=replay.transport()),
        ),
    )

    ports = build_ports(load_config(_model_layer()), registry)

    strong = ports.llm["strong"]
    assert isinstance(strong, VertexClaudeProvider)
    assert (strong.provider, strong.model) == ("claude", TEST_MODEL)


def test_system_message_goes_to_the_system_field() -> None:
    """Vérifie AI-02 : un message de rôle `system` part dans le champ `system` du corps, et non dans `messages`."""
    provider, replay, _, _ = _provider("claude_text.json")

    provider.complete(_request())

    body = replay.requests[0]["body"]
    assert body["system"] == "Tu résumes en français."
    assert [m["role"] for m in body["messages"]] == ["user"]
    assert body["messages"][0]["content"] == "Résume ce chapitre."


def test_request_without_system_message_has_no_system_field() -> None:
    """Vérifie AI-02 : sans message `system`, le corps ne porte pas de champ `system` vide."""
    provider, replay, _, _ = _provider("claude_text.json")

    provider.complete(_request(messages=[ChatMessage(role="user", content="Résume.")]))

    body = replay.requests[0]["body"]
    assert "system" not in body
    assert [m["role"] for m in body["messages"]] == ["user"]


def test_max_tokens_is_always_present_in_the_body() -> None:
    """Vérifie AI-02 : `max_tokens` est obligatoire pour l'API Messages ; à défaut de valeur demandée, l'adaptateur envoie `DEFAULT_MAX_TOKENS` (8192 : assez pour un résumé ou une TDM structurée longue, sinon la réponse serait tronquée en silence), et Vertex refuserait la requête sans ce champ."""
    provider, replay, _, _ = _provider("claude_text.json")

    provider.complete(_request())

    assert DEFAULT_MAX_TOKENS >= 4096
    assert replay.requests[0]["body"]["max_tokens"] == DEFAULT_MAX_TOKENS


def test_caller_max_tokens_and_temperature_are_forwarded() -> None:
    """Vérifie AI-02, STEP-03 : le `max_tokens` demandé prime sur le défaut, et la température vient de la requête ou de la configuration."""
    provider, replay, _, _ = _provider("claude_text.json")

    provider.complete(_request(max_tokens=512, temperature=0.4))

    body = replay.requests[0]["body"]
    assert (body["max_tokens"], body["temperature"]) == (512, 0.4)


# --- texte rendu ---------------------------------------------------------------------------------


def test_text_is_the_concatenation_of_text_blocks() -> None:
    """Vérifie AI-02 : le texte rendu est la concaténation des blocs `text` de `content`."""
    provider, _, _, _ = _provider("claude_text.json")

    response = provider.complete(_request())

    assert response.text == "Résumé du chapitre. Suite du résumé."


def test_content_without_text_block_raises_a_typed_error() -> None:
    """Vérifie AI-02, AI-04 : un `content` sans aucun bloc `text` lève une erreur typée (`INVALID_MODEL_OUTPUT`) au lieu de rendre une chaîne vide, qu'un appelant prendrait pour un résumé vide."""
    provider, _, ledger, tracer = _provider("claude_no_text_block.json")

    with pytest.raises(InvalidModelOutputError) as excinfo:
        provider.complete(_request())

    assert excinfo.value.code == "INVALID_MODEL_OUTPUT"
    assert [r.status for _, r in ledger.entries] == [CallStatus.ERROR]
    assert [end.status for _, end in tracer.generations if end] == [CallStatus.ERROR]


# --- AI-05, USE-02, OBS-07, OBS-10 : tokens, coût, génération ------------------------------------


def test_tokens_come_from_usage_input_and_output_tokens() -> None:
    """Vérifie AI-05 : les tokens sont relevés depuis `usage.input_tokens` et `usage.output_tokens` de la réponse, sans estimation."""
    provider, _, ledger, _ = _provider("claude_text.json")

    response = provider.complete(_request())

    assert response.usage == TokenUsage(input_tokens=1200, output_tokens=90)
    [(_, record)] = ledger.entries
    assert (record.input_tokens, record.output_tokens, record.estimated) == (1200, 90, False)
    assert record.pages is None


def test_ledger_cost_comes_from_the_pricing_grid() -> None:
    """Vérifie USE-02, USE-01 : le coût enregistré est celui calculé par la grille de `config/pricing.yaml` au moment de l'appel (1200 entrées à 2 $/M + 90 sorties à 10 $/M)."""
    provider, _, ledger, _ = _provider("claude_text.json")

    provider.complete(_request())

    [(_, record)] = ledger.entries
    assert record.pricing_window is PricingWindow.FLAT
    assert record.cost_usd == pytest.approx(1200 * 2.0 / 1e6 + 90 * 10.0 / 1e6)
    assert (record.provider, record.model) == ("claude", TEST_MODEL)


def test_generation_is_explicit_and_carries_the_ledger_cost() -> None:
    """Vérifie OBS-10, OBS-07 : la génération est créée explicitement, avec le coût du registre et l'identifiant de l'enregistrement d'usage."""
    provider, _, ledger, tracer = _provider("claude_text.json")

    response = provider.complete(_request())

    [(record_id, record)] = ledger.entries
    [(start, end)] = tracer.generations
    assert (start.provider, start.model, start.name) == (
        "claude",
        TEST_MODEL,
        "p9_summarize_map",
    )
    assert start.metadata["prompt_version"] == "v1"
    assert end is not None
    assert end.cost_usd == record.cost_usd
    assert end.usage_record_id == record_id == response.usage_record_id


# --- AI-04, OBS-14 : sortie structurée -----------------------------------------------------------


def test_invalid_structured_output_is_retried_with_the_retry_prompt() -> None:
    """Vérifie AI-04, OBS-14 : une sortie structurée invalide est validée dans l'appel tracé (première génération en erreur avec le message de validation), puis réessayée une fois avec le prompt de reprise."""
    provider, replay, ledger, tracer = _provider("claude_structured_invalid_then_valid.json")

    response = provider.complete(_request(output_schema=Metadata))

    assert response.parsed == Metadata(title="Le Petit Prince", year=1943)
    assert len(replay.requests) == 2
    retry_messages = replay.requests[1]["body"]["messages"]
    assert retry_messages[-2] == {
        "role": "assistant",
        "content": '{"title": "Le Petit Prince", "year": "unknown"}',
    }
    assert retry_messages[-1]["role"] == "user" and "year" in retry_messages[-1]["content"]
    assert [r.status for _, r in ledger.entries] == [CallStatus.ERROR, CallStatus.OK]
    first_end = tracer.generations[0][1]
    assert first_end is not None and "year" in (first_end.error or "")
    assert tracer.generations[1][0].metadata["ai04_retry_prompt"] == "ai04_invalid_output_retry.v1"


# --- STEP-08 : nouvelles tentatives --------------------------------------------------------------


def test_transient_statuses_are_retried_following_retries_config() -> None:
    """Vérifie STEP-08, OBS-14 : 503 puis 429 sont rejoués selon `RetriesConfig` (attentes 2 s puis 8 s via le `Clock`), chaque échec étant tracé et enregistré."""
    clock = FakeClock()
    provider, replay, ledger, tracer = _provider("claude_transient_then_ok.json", clock=clock)

    assert provider.complete(_request()).text == "ok"

    assert clock.sleeps == [2, 8]
    assert len(replay.requests) == 3
    assert [r.status for _, r in ledger.entries] == [
        CallStatus.ERROR,
        CallStatus.ERROR,
        CallStatus.OK,
    ]
    assert [end.status for _, end in tracer.generations if end] == [
        CallStatus.ERROR,
        CallStatus.ERROR,
        CallStatus.OK,
    ]


def test_each_attempt_uses_a_fresh_adc_token() -> None:
    """Vérifie AI-02, STEP-08 : chaque tentative demande un jeton ADC frais, les jetons expirant en cours de traitement."""
    provider, replay, _, _ = _provider("claude_transient_then_ok.json")

    provider.complete(_request())

    assert [r["headers"]["authorization"] for r in replay.requests] == [
        "Bearer token-1",
        "Bearer token-2",
        "Bearer token-3",
    ]


def test_timeout_is_transient_and_retried() -> None:
    """Vérifie STEP-08 : un délai dépassé est traité comme une erreur transitoire et rejoué."""
    attempts: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        attempts.append(request)
        if len(attempts) == 1:
            raise httpx.ReadTimeout("timed out", request=request)
        return httpx.Response(
            200,
            json={
                "content": [{"type": "text", "text": "ok"}],
                "stop_reason": "end_turn",
                "usage": {"input_tokens": 10, "output_tokens": 1},
            },
        )

    clock = FakeClock()
    ledger, tracer = FakeUsageLedger(), FakeTracer()
    config = load_config(_model_layer())
    provider = vertex_claude_llm_factory(
        env={"GOOGLE_CLOUD_PROJECT": "demo-project"},
        auth=_auth(),
        client_factory=lambda: httpx.Client(transport=httpx.MockTransport(handler)),
    )(
        BuildContext(
            config=config,
            runtime="local",
            name="claude",
            recorder=ModelCallRecorder(
                ledger=ledger,
                tracer=tracer,
                clock=clock,
                pricing=lambda p, m, u, at: compute_pricing(PRICING, p, m, u, at),
            ),
            model=config.models.strong,
        )
    )

    assert provider.complete(_request()).text == "ok"
    assert len(attempts) == 2
    assert clock.sleeps == [2]


def test_final_client_error_is_not_retried() -> None:
    """Vérifie STEP-08 : une erreur 4xx définitive (400) n'est pas rejouée et lève `PROVIDER_REQUEST_ERROR`."""
    clock = FakeClock()
    provider, replay, ledger, _ = _provider("claude_bad_request.json", clock=clock)

    with pytest.raises(ProviderRequestError, match="Invalid model name") as excinfo:
        provider.complete(_request())

    assert excinfo.value.code == "PROVIDER_REQUEST_ERROR"
    assert len(replay.requests) == 1
    assert clock.sleeps == []
    assert [r.status for _, r in ledger.entries] == [CallStatus.ERROR]


# --- configuration -------------------------------------------------------------------------------


def test_missing_region_is_a_config_error() -> None:
    """Vérifie AI-03 : la région est exigée dans la configuration, l'adaptateur n'en inventant aucune."""
    with pytest.raises(ConfigError) as excinfo:
        _provider("claude_text.json", config_layer=_model_layer(region=None))
    assert excinfo.value.code == "MISSING_SETTING"


def test_missing_project_is_a_config_error() -> None:
    """Vérifie CFG-06 : sans projet (ni `GOOGLE_CLOUD_PROJECT` ni projet ADC), l'erreur de configuration est explicite."""
    recorder = ModelCallRecorder(ledger=FakeUsageLedger(), tracer=FakeTracer(), clock=FakeClock())
    config = load_config(_model_layer())
    factory = vertex_claude_llm_factory(
        env={}, auth=lambda: ((lambda: "t"), None), client_factory=lambda: httpx.Client()
    )

    with pytest.raises(ConfigError) as excinfo:
        factory(
            BuildContext(
                config=config,
                runtime="local",
                name="claude",
                recorder=recorder,
                model=config.models.strong,
            )
        )
    assert excinfo.value.code == "MISSING_SETTING"


def test_factory_without_model_is_a_config_error() -> None:
    """Vérifie AI-03 : la fabrique exige un modèle et un enregistreur."""
    with pytest.raises(ConfigError, match="model spec"):
        vertex_claude_llm_factory(env={"GOOGLE_CLOUD_PROJECT": "p"}, auth=_auth())(
            BuildContext(config=load_config(), runtime="local", name="claude")
        )


# --- test statique : rien d'écrit en dur ---------------------------------------------------------


def test_adapter_hardcodes_no_claude_model_and_no_region() -> None:
    """Vérifie AI-03 : l'adaptateur n'écrit en dur aucun identifiant de modèle Claude ni aucune région Vertex AI ; les deux viennent de la configuration."""
    source = ADAPTER.read_text(encoding="utf-8")

    assert not re.search(r"""['"][^'"\n]*claude[-.@]""", source, re.IGNORECASE)
    assert not re.search(r"\b(?:us|europe|asia|me|australia|africa)-[a-z]+\d", source)
    assert '"global"' not in source and "'global'" not in source


def test_adapter_does_not_import_the_anthropic_sdk() -> None:
    """Vérifie AI-02 : l'appel passe par `httpx`, déjà une dépendance ; aucun SDK `anthropic` n'est importé."""
    tree = ast.parse(ADAPTER.read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])

    assert "anthropic" not in imported
    assert "httpx" in imported
