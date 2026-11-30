"""Tests de l'adaptateur DeepSeek (AI-01 à AI-05, OBS-07 à OBS-09), rejoués depuis des cassettes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx
import pytest
from openai import OpenAI
from pydantic import BaseModel

from delonghi.adapters.providers.deepseek import (
    DEEPSEEK_BASE_URL,
    DeepSeekProvider,
    deepseek_provider_factory,
    estimate_tokens,
)
from delonghi.core.config import load_config
from delonghi.core.container import AdapterRegistry, BuildContext, build_ports
from delonghi.core.errors import ConfigError, InvalidModelOutputError, ProviderRequestError
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.models import CallStatus, PricingWindow
from delonghi.core.models.usage import UnitPrices
from delonghi.core.ports import (
    CallContext,
    ChatMessage,
    LLMProvider,
    LLMRequest,
    Pricing,
    TokenUsage,
)
from tests.fakes import FakeClock, FakeTracer, FakeUsageLedger, fake_registry

CASSETTES = Path(__file__).resolve().parents[2] / "cassettes" / "deepseek"
CONTEXT = CallContext(slug="le-petit-prince-a71c0e94", version=1, step="P3")


class Metadata(BaseModel):
    title: str
    year: int


class Replay:
    """Transport HTTP qui rejoue une cassette et garde les requêtes reçues."""

    def __init__(self, cassette: str) -> None:
        data = json.loads((CASSETTES / cassette).read_text(encoding="utf-8"))
        self.responses: list[dict[str, Any]] = list(data["responses"])
        self.requests: list[dict[str, Any]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append({"url": str(request.url), "body": json.loads(request.content)})
        response = self.responses.pop(0)
        return httpx.Response(response["status"], json=response["body"])


def _client(replay: Replay) -> OpenAI:
    return OpenAI(
        api_key="test-key",
        base_url=DEEPSEEK_BASE_URL,
        max_retries=0,
        http_client=httpx.Client(transport=httpx.MockTransport(replay)),
    )


def _flat_price(provider: str, model: str, usage: TokenUsage, at: object) -> Pricing:
    return Pricing(window=PricingWindow.OFF_PEAK, unit_prices=UnitPrices(input=1.0), cost_usd=0.25)


def _provider(
    cassette: str, **kwargs: Any
) -> tuple[DeepSeekProvider, Replay, FakeUsageLedger, FakeTracer]:
    replay = Replay(cassette)
    ledger, tracer = FakeUsageLedger(), FakeTracer()
    recorder = ModelCallRecorder(
        ledger=ledger, tracer=tracer, clock=FakeClock(), pricing=_flat_price
    )
    options: dict[str, Any] = {"retries": load_config().retries}
    options.update(kwargs)
    provider = DeepSeekProvider(
        client=_client(replay), spec=load_config().models.strong, recorder=recorder, **options
    )
    return provider, replay, ledger, tracer


def _request(**overrides: Any) -> LLMRequest:
    values: dict[str, Any] = {
        "context": CONTEXT,
        "prompt_name": "p3_metadata",
        "prompt_version": "v1",
        "messages": [
            ChatMessage(role="system", content="Extract metadata as JSON."),
            ChatMessage(role="user", content="Le Petit Prince, 1943."),
        ],
    }
    values.update(overrides)
    return LLMRequest.model_validate(values)


# --- AI-01, AI-04 : sortie structurée ---------------------------------------------------------


def test_valid_response_is_parsed_into_schema() -> None:
    """Vérifie AI-01, AI-04 : une réponse valide est parsée dans le schéma demandé, via l'API DeepSeek en mode JSON."""
    provider, replay, _, _ = _provider("structured_valid.json")

    response = provider.complete(_request(output_schema=Metadata))

    assert response.parsed == Metadata(title="Le Petit Prince", year=1943)
    [sent] = replay.requests
    assert sent["url"] == f"{DEEPSEEK_BASE_URL}/chat/completions"
    assert sent["body"]["model"] == "deepseek-v4-pro"
    assert sent["body"]["response_format"] == {"type": "json_object"}
    assert sent["body"]["temperature"] == 0.0
    assert isinstance(provider, LLMProvider)


def test_invalid_response_is_retried_once_with_validation_error() -> None:
    """Vérifie AI-04, OBS-14 : une réponse invalide est tracée en erreur puis déclenche une seule nouvelle tentative avec le message d'erreur."""
    provider, replay, ledger, tracer = _provider("structured_invalid_then_valid.json")

    response = provider.complete(_request(output_schema=Metadata))

    assert response.parsed == Metadata(title="Le Petit Prince", year=1943)
    assert len(replay.requests) == 2
    retry_messages = replay.requests[1]["body"]["messages"]
    assert retry_messages[-2] == {
        "role": "assistant",
        "content": '{"title": "Le Petit Prince", "year": "unknown"}',
    }
    assert retry_messages[-1]["role"] == "user"
    assert "year" in retry_messages[-1]["content"]
    assert [r.status for _, r in ledger.entries] == [CallStatus.ERROR, CallStatus.OK]
    first_end = tracer.generations[0][1]
    assert first_end is not None and "year" in (first_end.error or "")
    assert tracer.generations[1][0].metadata["ai04_retry_prompt"] == "ai04_invalid_output_retry.v1"


def test_second_invalid_response_raises_invalid_model_output() -> None:
    """Vérifie AI-04, OBS-14, USE-07 : une sortie toujours invalide lève `INVALID_MODEL_OUTPUT` ; chaque sortie invalide est une génération en erreur, avec ses tokens."""
    provider, replay, ledger, _ = _provider("structured_invalid_twice.json")

    with pytest.raises(InvalidModelOutputError) as excinfo:
        provider.complete(_request(output_schema=Metadata))

    assert excinfo.value.code == "INVALID_MODEL_OUTPUT"
    assert len(replay.requests) == 2
    assert [r.status for _, r in ledger.entries] == [CallStatus.ERROR, CallStatus.ERROR]
    assert all(r.output_tokens > 0 for _, r in ledger.entries)


def test_text_request_is_not_in_json_mode() -> None:
    """Vérifie AI-01 : sans schéma, la réponse texte est rendue telle quelle, sans mode JSON."""
    provider, replay, _, _ = _provider("text_without_usage.json")

    response = provider.complete(_request())

    assert response.text == "Résumé du chapitre."
    assert response.parsed is None
    assert "response_format" not in replay.requests[0]["body"]


# --- AI-05 : tokens ------------------------------------------------------------------------------


def test_tokens_read_from_response_including_cache() -> None:
    """Vérifie AI-05 : tokens d'entrée (hors cache), en cache et de sortie relevés depuis la réponse."""
    provider, _, ledger, _ = _provider("structured_valid.json")

    response = provider.complete(_request(output_schema=Metadata))

    assert response.usage == TokenUsage(
        input_tokens=1000, cached_input_tokens=200, output_tokens=80
    )
    [(_, record)] = ledger.entries
    assert (record.input_tokens, record.cached_input_tokens, record.output_tokens) == (
        1000,
        200,
        80,
    )
    assert record.estimated is False


def test_tokens_estimated_when_usage_is_missing() -> None:
    """Vérifie AI-05 : à défaut d'usage renvoyé, les tokens sont estimés et marqués `estimated: true`."""
    provider, _, ledger, _ = _provider("text_without_usage.json")

    response = provider.complete(_request())

    assert response.usage.estimated is True
    assert response.usage.output_tokens == estimate_tokens("Résumé du chapitre.")
    assert response.usage.input_tokens == estimate_tokens(
        "Extract metadata as JSON."
    ) + estimate_tokens("Le Petit Prince, 1943.")
    [(_, record)] = ledger.entries
    assert record.estimated is True


def test_estimate_tokens_is_conservative() -> None:
    """Vérifie AI-05 : l'estimation approximative arrondit au-dessus (≈ 3 caractères par token)."""
    assert estimate_tokens("") == 0
    assert estimate_tokens("abc") == 1
    assert estimate_tokens("abcd") == 2


# --- OBS-07, OBS-09 : traçage -------------------------------------------------------------------


def test_tracer_receives_ledger_cost_and_explicit_generation() -> None:
    """Vérifie OBS-07, OBS-09, AI-06 : une génération explicite par appel, avec le coût du registre."""
    provider, _, ledger, tracer = _provider("structured_valid.json")

    provider.complete(_request(output_schema=Metadata))

    [(record_id, record)] = ledger.entries
    [(start, end)] = tracer.generations
    assert (start.provider, start.model, start.name) == (
        "deepseek",
        "deepseek-v4-pro",
        "p3_metadata",
    )
    assert start.parameters == {"temperature": 0.0, "max_tokens": None, "json_mode": True}
    assert end is not None
    assert end.cost_usd == record.cost_usd == 0.25
    assert end.usage_record_id == record_id


def test_temperature_comes_from_configuration_unless_overridden() -> None:
    """Vérifie STEP-03, AI-03 : la température vient de la configuration du modèle, sauf valeur explicite."""
    provider, replay, _, _ = _provider("text_without_usage.json")
    provider.complete(_request(temperature=0.7, max_tokens=300))

    body = replay.requests[0]["body"]
    assert (body["temperature"], body["max_tokens"]) == (0.7, 300)


# --- STEP-08, OBS-14 : erreurs réseau -----------------------------------------------------------


def test_transient_errors_are_retried_and_traced() -> None:
    """Vérifie STEP-08, OBS-14, USE-07 : 503 puis 429 sont réessayés ; chaque échec est tracé et enregistré."""
    clock = FakeClock()
    replay = Replay("transient_then_ok.json")
    ledger, tracer = FakeUsageLedger(), FakeTracer()
    recorder = ModelCallRecorder(ledger=ledger, tracer=tracer, clock=clock, pricing=_flat_price)
    provider = DeepSeekProvider(
        client=_client(replay),
        spec=load_config().models.light,
        recorder=recorder,
        retries=load_config().retries,
    )

    assert provider.complete(_request()).text == "ok"

    assert clock.sleeps == [2, 8]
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


def test_client_errors_are_not_retried() -> None:
    """Vérifie STEP-08 : une erreur 400 (requête invalide) n'est pas réessayée."""
    provider, replay, ledger, _ = _provider("bad_request.json")

    with pytest.raises(ProviderRequestError, match="Invalid model") as excinfo:
        provider.complete(_request())

    assert excinfo.value.code == "PROVIDER_REQUEST_ERROR"

    assert len(replay.requests) == 1
    assert [r.status for _, r in ledger.entries] == [CallStatus.ERROR]


# --- AI-03, GEN-11, GEN-19 : rôles et fabrique -----------------------------------------------------


def _deepseek_registry(built: list[dict[str, Any]]) -> AdapterRegistry:
    registry = fake_registry()

    def client_factory(**kwargs: Any) -> OpenAI:
        built.append(kwargs)
        return _client(Replay("text_without_usage.json"))

    registry.register(
        "llm",
        "deepseek",
        deepseek_provider_factory(env={"DEEPSEEK_API_KEY": "k"}, client_factory=client_factory),
    )
    return registry


def test_roles_resolve_to_configured_models() -> None:
    """Vérifie AI-03, GEN-19 : `light` et `strong` se résolvent vers le couple fournisseur-modèle de la configuration (DeepSeek par défaut)."""
    built: list[dict[str, Any]] = []
    ports = build_ports(load_config(), _deepseek_registry(built))

    light, strong = ports.llm["light"], ports.llm["strong"]
    assert isinstance(light, DeepSeekProvider) and isinstance(strong, DeepSeekProvider)
    assert (light.provider, light.model) == ("deepseek", "deepseek-v4-flash")
    assert (strong.provider, strong.model) == ("deepseek", "deepseek-v4-pro")
    assert built[0] == {"api_key": "k", "base_url": DEEPSEEK_BASE_URL}


def test_same_adapter_locally_and_in_the_cloud() -> None:
    """Vérifie GEN-11 : le même adaptateur DeepSeek sert en local et dans le cloud."""
    built: list[dict[str, Any]] = []
    local = build_ports(load_config(), _deepseek_registry(built), runtime="local")
    cloud = build_ports(load_config(), _deepseek_registry(built), runtime="gcp")

    assert type(local.llm["strong"]) is type(cloud.llm["strong"]) is DeepSeekProvider


def test_missing_api_key_is_a_config_error() -> None:
    """Vérifie CFG-06 : la clé DeepSeek est lue dans l'environnement ; son absence est une erreur explicite."""
    factory = deepseek_provider_factory(env={})
    context = BuildContext(
        config=load_config(),
        runtime="local",
        name="deepseek",
        recorder=ModelCallRecorder(
            ledger=FakeUsageLedger(), tracer=FakeTracer(), clock=FakeClock()
        ),
        model=load_config().models.strong,
    )

    with pytest.raises(ConfigError, match="DEEPSEEK_API_KEY") as excinfo:
        factory(context)
    assert excinfo.value.code == "MISSING_SECRET"


def test_cached_tokens_from_openai_style_details() -> None:
    """Vérifie AI-05 : sans `prompt_cache_hit_tokens`, les tokens en cache viennent de `prompt_tokens_details`."""
    from types import SimpleNamespace

    provider, _, _, _ = _provider("text_without_usage.json")
    usage = SimpleNamespace(
        prompt_tokens=500,
        completion_tokens=40,
        prompt_tokens_details=SimpleNamespace(cached_tokens=120),
    )

    assert provider._usage(usage, [], "") == TokenUsage(
        input_tokens=380, cached_input_tokens=120, output_tokens=40
    )
    bare = SimpleNamespace(prompt_tokens=10, completion_tokens=2, prompt_tokens_details=None)
    assert provider._usage(bare, [], "") == TokenUsage(input_tokens=10, output_tokens=2)


def test_factory_without_model_is_a_config_error() -> None:
    """Vérifie AI-03 : la fabrique exige un modèle et un enregistreur."""
    factory = deepseek_provider_factory(
        env={"DEEPSEEK_API_KEY": "k"}, client_factory=lambda **_: None
    )

    with pytest.raises(ConfigError, match="model spec"):
        factory(BuildContext(config=load_config(), runtime="local", name="deepseek"))


def test_prompts_come_from_the_repository_not_langfuse() -> None:
    """Vérifie OBS-08, STEP-04 : aucune gestion de prompts Langfuse ; seuls le nom et la version du prompt du dépôt sont transmis."""
    root = Path(__file__).resolve().parents[3] / "src"
    sources = "\n".join(p.read_text(encoding="utf-8") for p in root.rglob("*.py"))
    for forbidden in ("get_prompt(", "create_prompt(", "update_prompt("):
        assert forbidden not in sources

    provider, _, _, tracer = _provider("structured_valid.json")
    provider.complete(_request(output_schema=Metadata))
    [(start, _)] = tracer.generations
    assert {"prompt_name", "prompt_version"} <= set(start.metadata)
