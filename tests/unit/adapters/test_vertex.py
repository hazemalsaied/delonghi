"""Tests de l'adaptateur Vertex AI (AI-02, OBS-10, OBS-11), rejoués depuis des cassettes."""

from __future__ import annotations

import base64
from typing import Any

import pytest
from openai import OpenAI
from pydantic import BaseModel

from delonghi.adapters.providers.vertex import (
    VertexChatProvider,
    VertexVisionProvider,
    vertex_base_url,
    vertex_llm_factory,
    vertex_vision_factory,
)
from delonghi.core.config import load_config
from delonghi.core.container import BuildContext, build_ports
from delonghi.core.errors import ConfigError
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.ports import CallContext, ChatMessage, LLMRequest, VisionProvider, VisionRequest
from tests.fakes import FakeClock, FakeTracer, FakeUsageLedger, fake_registry
from tests.fakes.http_replay import Replay

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32
CONTEXT = CallContext(slug="le-petit-prince-a71c0e94", version=1, step="P5")


class Toc(BaseModel):
    entries: list[dict[str, str]]


def _recorder() -> tuple[ModelCallRecorder, FakeUsageLedger, FakeTracer]:
    ledger, tracer = FakeUsageLedger(), FakeTracer()
    return ModelCallRecorder(ledger=ledger, tracer=tracer, clock=FakeClock()), ledger, tracer


def _auth(tokens: list[str] | None = None) -> Any:
    issued = iter(tokens or ["token-1", "token-2", "token-3", "token-4"])
    return lambda: ((lambda: next(issued)), "adc-project")


def _client_factory(replay: Replay, built: list[dict[str, Any]]) -> Any:
    def make(**kwargs: Any) -> OpenAI:
        built.append(kwargs)
        import httpx

        return OpenAI(
            **kwargs, max_retries=0, http_client=httpx.Client(transport=replay.transport())
        )

    return make


def _vision(
    cassette: str, *, config_layer: dict[str, Any] | None = None, env: dict[str, str] | None = None
):
    replay, built = Replay(f"vertex/{cassette}"), []
    recorder, ledger, tracer = _recorder()
    config = load_config(config_layer or {})
    provider = vertex_vision_factory(
        env=env if env is not None else {"GOOGLE_CLOUD_PROJECT": "demo-project"},
        auth=_auth(),
        client_factory=_client_factory(replay, built),
    )(
        BuildContext(
            config=config,
            runtime="local",
            name="vertex",
            recorder=recorder,
            model=config.models.vision,
        )
    )
    return provider, replay, built, ledger, tracer


def _page(**overrides: Any) -> VisionRequest:
    values: dict[str, Any] = {
        "context": CONTEXT,
        "prompt_name": "p5_ocr_fallback",
        "prompt_version": "v1",
        "prompt": "Transcribe the page.",
        "image": PNG,
        "page_index": 7,
    }
    values.update(overrides)
    return VisionRequest.model_validate(values)


# --- AI-02 : point d'accès et modèle par défaut --------------------------------------------------


def test_base_url_global_and_regional() -> None:
    """Vérifie AI-02 : point d'accès compatible OpenAI de Vertex AI, global ou régional."""
    assert vertex_base_url("p", "global") == (
        "https://aiplatform.googleapis.com/v1/projects/p/locations/global/endpoints/openapi"
    )
    assert vertex_base_url("p", "europe-west1") == (
        "https://europe-west1-aiplatform.googleapis.com/v1/projects/p/locations/europe-west1/endpoints/openapi"
    )


def test_page_png_is_sent_and_text_returned() -> None:
    """Vérifie AI-02 : une page PNG est envoyée au modèle de vision par défaut et le texte est retourné."""
    provider, replay, built, _, _ = _vision("vision_ocr_text.json")

    response = provider.analyze(_page())

    assert isinstance(provider, VertexVisionProvider)
    assert isinstance(provider, VisionProvider)
    assert response.text.startswith("CHAPITRE PREMIER")
    assert (response.provider, response.model) == ("vertex", "deepseek-v4.1-flash-maas")
    [sent] = replay.requests
    assert sent["url"] == (
        "https://aiplatform.googleapis.com/v1/projects/demo-project/locations/global"
        "/endpoints/openapi/chat/completions"
    )
    assert sent["headers"]["authorization"] == "Bearer token-2"
    content = sent["body"]["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "Transcribe the page."}
    assert (
        content[1]["image_url"]["url"] == "data:image/png;base64," + base64.b64encode(PNG).decode()
    )
    assert built[0]["api_key"] == "token-1"


def test_ledger_records_tokens_and_one_page() -> None:
    """Vérifie AI-02, USE-01 : le registre enregistre les tokens et la page traitée (facturation au token)."""
    provider, _, _, ledger, _ = _vision("vision_ocr_text.json")

    provider.analyze(_page())

    [(_, record)] = ledger.entries
    assert (record.provider, record.model) == ("vertex", "deepseek-v4.1-flash-maas")
    assert (record.input_tokens, record.output_tokens, record.pages) == (1850, 120, 1)


def test_generation_is_explicit_with_page_reference_and_no_image() -> None:
    """Vérifie OBS-10, OBS-11 : génération créée explicitement, avec la référence de page et sans l'image."""
    provider, _, _, _, tracer = _vision("vision_ocr_text.json")

    provider.analyze(_page())

    [(start, end)] = tracer.generations
    assert start.input == {
        "prompt": "Transcribe the page.",
        "page": {"slug": "le-petit-prince-a71c0e94", "version": 1, "index": 7},
    }
    assert "base64" not in repr(start) and "PNG" not in repr(start)
    assert (start.provider, start.model, start.name) == (
        "vertex",
        "deepseek-v4.1-flash-maas",
        "p5_ocr_fallback",
    )
    assert end is not None and end.usage.pages == 1


def test_structured_vision_output_is_validated() -> None:
    """Vérifie AI-04, P4-05 : la reproduction structurée d'une TDM est validée contre le schéma demandé."""
    provider, replay, _, _, _ = _vision("vision_toc_structured.json")

    response = provider.analyze(_page(prompt_name="p4_toc_visual", output_schema=Toc))

    assert response.parsed == Toc(entries=[{"title": "Chapitre I", "page": "7"}])
    assert replay.requests[0]["body"]["response_format"] == {"type": "json_object"}


# --- AI-03 : réattribution du rôle vision --------------------------------------------------------


def test_vision_role_can_be_reassigned_to_gemini() -> None:
    """Vérifie AI-03, AI-02 : le rôle `vision` peut être réattribué à Gemini par configuration."""
    layer = {
        "models": {
            "vision": {"provider": "vertex", "model": "google/gemini-3.8-flash", "region": "global"}
        }
    }
    provider, replay, _, _, _ = _vision("gemini_vision.json", config_layer=layer)

    response = provider.analyze(_page())

    assert response.text == "Texte reconnu."
    assert replay.requests[0]["body"]["model"] == "google/gemini-3.8-flash"


def test_container_wires_vertex_vision_from_configuration() -> None:
    """Vérifie AI-02, ARCH-32 : le conteneur construit le fournisseur `vertex` du rôle `vision` d'après la configuration."""
    registry = fake_registry()
    replay, built = Replay("vertex/vision_ocr_text.json"), []
    registry.register(
        "vision",
        "vertex",
        vertex_vision_factory(
            env={"GOOGLE_CLOUD_PROJECT": "demo"},
            auth=_auth(),
            client_factory=_client_factory(replay, built),
        ),
    )

    ports = build_ports(load_config(), registry)

    assert isinstance(ports.vision, VertexVisionProvider)
    assert ports.vision.model == "deepseek-v4.1-flash-maas"


def test_vertex_text_provider_for_optional_roles() -> None:
    """Vérifie AI-03 : un rôle texte peut utiliser un modèle géré de Vertex AI (Gemini), avec un jeton frais à chaque appel."""
    replay, built = Replay("vertex/chat_text.json"), []
    recorder, ledger, _ = _recorder()
    spec = load_config(
        {"models": {"strong": {"provider": "vertex", "model": "google/gemini-3.8-flash"}}}
    ).models.strong
    provider = vertex_llm_factory(
        env={"GOOGLE_CLOUD_PROJECT": "demo"},
        auth=_auth(),
        client_factory=_client_factory(replay, built),
    )(
        BuildContext(
            config=load_config(), runtime="gcp", name="vertex", recorder=recorder, model=spec
        )
    )

    response = provider.complete(
        LLMRequest(
            context=CONTEXT,
            prompt_name="p9_summarize_map",
            prompt_version="v1",
            messages=[ChatMessage(role="user", content="Résume.")],
        )
    )

    assert isinstance(provider, VertexChatProvider)
    assert response.text == "Réponse."
    assert replay.requests[0]["headers"]["authorization"] == "Bearer token-2"
    assert ledger.entries[0][1].pages is None


# --- configuration et secrets --------------------------------------------------------------------


def test_project_falls_back_to_adc_project() -> None:
    """Vérifie CFG-06 : sans `GOOGLE_CLOUD_PROJECT`, le projet des identifiants par défaut est utilisé."""
    _, _, built, _, _ = _vision("vision_ocr_text.json", env={})
    assert "/projects/adc-project/" in built[0]["base_url"]


def test_missing_project_is_a_config_error() -> None:
    """Vérifie CFG-06 : sans projet (ni variable ni ADC), l'erreur de configuration est explicite."""
    recorder, _, _ = _recorder()
    factory = vertex_vision_factory(
        env={}, auth=lambda: ((lambda: "t"), None), client_factory=lambda **_: None
    )

    with pytest.raises(ConfigError) as excinfo:
        factory(
            BuildContext(
                config=load_config(),
                runtime="local",
                name="vertex",
                recorder=recorder,
                model=load_config().models.vision,
            )
        )
    assert excinfo.value.code == "MISSING_SETTING"


def test_factory_without_model_is_a_config_error() -> None:
    """Vérifie AI-02 : la fabrique exige un modèle et un enregistreur."""
    with pytest.raises(ConfigError, match="model spec"):
        vertex_llm_factory(env={}, auth=_auth())(
            BuildContext(config=load_config(), runtime="local", name="vertex")
        )


def test_vision_rate_limit_is_retried_with_a_fresh_token() -> None:
    """Vérifie STEP-08, OBS-14, USE-07 : un 429 est réessayé avec un jeton frais ; l'échec est tracé et enregistré."""
    from delonghi.core.models import CallStatus

    provider, replay, _, ledger, tracer = _vision("vision_rate_limited_then_ok.json")

    assert provider.analyze(_page()).text == "ok"

    assert [r["headers"]["authorization"] for r in replay.requests] == [
        "Bearer token-2",
        "Bearer token-3",
    ]
    assert [r.status for _, r in ledger.entries] == [CallStatus.ERROR, CallStatus.OK]
    assert [end.status for _, end in tracer.generations if end] == [CallStatus.ERROR, CallStatus.OK]


def test_vision_invalid_output_retry_resends_image_but_never_traces_it() -> None:
    """Vérifie AI-04, OBS-11 : la nouvelle tentative renvoie l'image au modèle, sans jamais la tracer."""
    provider, replay, _, _, tracer = _vision("vision_toc_invalid_then_valid.json")

    response = provider.analyze(_page(prompt_name="p4_toc_visual", output_schema=Toc))

    assert response.parsed == Toc(entries=[{"title": "Chapitre I", "page": "7"}])
    retry = replay.requests[1]["body"]["messages"]
    assert retry[0]["content"][1]["type"] == "image_url"
    assert retry[1] == {"role": "assistant", "content": '{"items": []}'}
    assert all("base64" not in repr(start) for start, _ in tracer.generations)
    assert tracer.generations[1][0].metadata["ai04_retry_prompt"] == "ai04_invalid_output_retry.v1"
