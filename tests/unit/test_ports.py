"""Tests des ports du noyau et de leurs faux en mémoire (§4.2, ARCH-20 à ARCH-32)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import BaseModel

import delonghi.core.ports as ports
from delonghi.core.config import load_config
from delonghi.core.container import AdapterRegistry, adapter_selection, build_ports
from delonghi.core.errors import ArtifactNotFoundError, ConfigError
from delonghi.core.model_calls import ModelCallRecorder
from delonghi.core.models import (
    Book,
    CallStatus,
    DocumentState,
    PricingWindow,
    StepStatus,
)
from delonghi.core.ports import (
    CallContext,
    ChatMessage,
    Clock,
    Event,
    EventPublisher,
    ExternalRecord,
    Extractor,
    LLMProvider,
    LLMRequest,
    MetadataQuery,
    MetadataSource,
    OcrEngine,
    OcrResult,
    StateStore,
    Storage,
    TokenUsage,
    Tracer,
    UsageLedger,
    VisionProvider,
    VisionRequest,
)
from delonghi.core.usage import JsonlMirrorLedger
from tests.fakes import (
    FakeClock,
    FakeEventPublisher,
    FakeExtractor,
    FakeImageProcessor,
    FakeLLMProvider,
    FakeMetadataSource,
    FakeOcrEngine,
    FakePdfReader,
    FakeStateStore,
    FakeStorage,
    FakeTracer,
    FakeUsageLedger,
    FakeVisionProvider,
    ScriptedReply,
    fake_registry,
)

SLUG = "le-petit-prince-1a2b3c4d"
CONTEXT = CallContext(slug=SLUG, version=1, step="P9", unit_id="u-01", job_id="job-1")


class Title(BaseModel):
    title: str


def _recorder() -> tuple[ModelCallRecorder, FakeUsageLedger, FakeTracer, FakeClock]:
    ledger, tracer, clock = FakeUsageLedger(), FakeTracer(), FakeClock()
    return ModelCallRecorder(ledger=ledger, tracer=tracer, clock=clock), ledger, tracer, clock


def _request(**overrides: object) -> LLMRequest:
    values: dict[str, object] = {
        "context": CONTEXT,
        "prompt_name": "p9_summarize",
        "prompt_version": "v1",
        "messages": [ChatMessage(role="user", content="Résume ce chapitre.")],
    }
    values.update(overrides)
    return LLMRequest.model_validate(values)


# --- ARCH-20 à ARCH-30 : dix ports, un faux chacun ---------------------------------------------


def test_core_exposes_the_ten_ports() -> None:
    """Vérifie ARCH-20, ARCH-21, ARCH-22, ARCH-23, ARCH-24, ARCH-25, ARCH-26, ARCH-27, ARCH-28, ARCH-29, ARCH-33, ARCH-34, ARCH-35 : le noyau expose les treize ports du §4.2."""
    expected = {
        "Storage",
        "StateStore",
        "LLMProvider",
        "VisionProvider",
        "OcrEngine",
        "MetadataSource",
        "UsageLedger",
        "Clock",
        "EventPublisher",
        "Tracer",
        "PdfReader",
        "ImageProcessor",
        "Extractor",
    }
    assert expected <= set(ports.__all__)


@pytest.mark.parametrize(
    ("fake", "protocol"),
    [
        (lambda: FakeStorage(), Storage),
        (lambda: FakeStateStore(), StateStore),
        (lambda: FakeLLMProvider(_recorder()[0]), LLMProvider),
        (lambda: FakeVisionProvider(_recorder()[0]), VisionProvider),
        (lambda: FakeOcrEngine(), OcrEngine),
        (lambda: FakeMetadataSource(), MetadataSource),
        (lambda: FakeUsageLedger(), UsageLedger),
        (lambda: FakeClock(), Clock),
        (lambda: FakeEventPublisher(), EventPublisher),
        (lambda: FakeTracer(), Tracer),
        (lambda: FakePdfReader(), ports.PdfReader),
        (lambda: FakeImageProcessor(), ports.ImageProcessor),
        (lambda: FakeExtractor(), Extractor),
    ],
    ids=lambda value: getattr(value, "__name__", ""),
)
def test_each_fake_satisfies_its_protocol(fake: object, protocol: type) -> None:
    """Vérifie ARCH-30 : chaque port dispose d'un faux en mémoire conforme à son protocole."""
    assert callable(fake)
    assert isinstance(fake(), protocol)


def test_fake_storage_round_trip_and_listing() -> None:
    """Vérifie ARCH-20, ARCH-30 : le faux `Storage` lit, écrit et liste par chemin logique."""
    storage = FakeStorage()
    storage.write(f"runs/{SLUG}/v1/00_preflight/report.json", b"{}")
    storage.write(f"runs/{SLUG}/v1/01_preanalysis/pages.jsonl", b"")

    assert storage.read(f"runs/{SLUG}/v1/00_preflight/report.json") == b"{}"
    assert storage.exists(f"runs/{SLUG}/v1/01_preanalysis/pages.jsonl")
    assert storage.list(f"runs/{SLUG}/v1/") == [
        f"runs/{SLUG}/v1/00_preflight/report.json",
        f"runs/{SLUG}/v1/01_preanalysis/pages.jsonl",
    ]
    with pytest.raises(ArtifactNotFoundError) as excinfo:
        storage.read("runs/missing.json")
    assert excinfo.value.code == "ARTIFACT_NOT_FOUND"


@pytest.mark.parametrize("path", ["/etc/passwd", "runs/../secret", "", "runs//x"])
def test_fake_storage_rejects_non_logical_paths(path: str) -> None:
    """Vérifie ARCH-20 : seuls des chemins logiques relatifs sont acceptés."""
    with pytest.raises(ValueError):
        FakeStorage().write(path, b"x")


def test_fake_state_store_saves_and_filters_books() -> None:
    """Vérifie ARCH-21, ARCH-30 : le faux `StateStore` conserve les documents et filtre par état et propriétaire."""
    store = FakeStateStore()
    book = Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1")
    store.save_book(book)
    store.save_book(book.model_copy(update={"slug": "autre-livre-00000000", "owner_id": "u2"}))

    assert store.get_book(SLUG) == book
    assert store.get_book("absent-00000000") is None
    assert [b.slug for b in store.list_books(owner_id="u2")] == ["autre-livre-00000000"]
    assert store.list_books(state=DocumentState.ANALYSIS_PENDING, owner_id="u1") == [book]
    assert store.list_jobs(status=StepStatus.RUNNING) == []


def test_fake_state_store_returns_copies() -> None:
    """Vérifie ARCH-30 : modifier un objet lu ne modifie pas l'état stocké (comme une vraie base)."""
    store = FakeStateStore()
    store.save_book(Book(slug=SLUG, sha256="a" * 64, original_filename="x.pdf", owner_id="u1"))

    store.get_book(SLUG).languages.append("fra")  # type: ignore[union-attr]

    assert store.get_book(SLUG).languages == []  # type: ignore[union-attr]


def test_fake_clock_is_controllable() -> None:
    """Vérifie ARCH-27 : le faux `Clock` donne une heure fixe, avançable, toujours avec fuseau."""
    clock = FakeClock(datetime(2026, 1, 5, 3, 0, tzinfo=UTC))
    clock.advance(timedelta(hours=2))

    assert clock.now() == datetime(2026, 1, 5, 5, 0, tzinfo=UTC)
    with pytest.raises(ValueError):
        FakeClock(datetime(2026, 1, 5))


def test_fake_event_publisher_keeps_events() -> None:
    """Vérifie ARCH-28, EVT-01 : le faux `EventPublisher` conserve les événements publiés."""
    publisher = FakeEventPublisher()
    event = Event(
        event="step.completed",
        slug=SLUG,
        version=1,
        timestamp=FakeClock().now(),
        payload={"job_id": "job-1", "step": "P0", "status": "done"},
    )
    publisher.publish(event)

    assert publisher.events == [event]
    assert event.schema_version


def test_fake_ocr_and_metadata_source_replay_scripts() -> None:
    """Vérifie ARCH-24, ARCH-25, ARCH-30 : les faux OCR et source de métadonnées rejouent leurs réponses."""
    ocr = FakeOcrEngine([OcrResult(text="Bonjour", confidence=0.9)])
    assert ocr.recognize(b"png", languages=["fra"]).text == "Bonjour"
    assert ocr.calls == [["fra"]]

    record = ExternalRecord(source="openlibrary", title="Le Petit Prince")
    source = FakeMetadataSource(name="openlibrary", records=[record])
    assert source.lookup(MetadataQuery(isbn="9782070612758")) == [record]
    assert source.queries[0].isbn == "9782070612758"


# --- FakeLLMProvider scriptable -------------------------------------------------------------


def test_fake_llm_replays_scripted_replies_and_records_calls() -> None:
    """Vérifie ARCH-22, ARCH-30 : `FakeLLMProvider` rejoue ses réponses et enregistre les appels (prompt, version, modèle)."""
    recorder, *_ = _recorder()
    llm = FakeLLMProvider(recorder, ["premier", "second"], model="deepseek-v4-pro")

    first = llm.complete(_request())
    second = llm.complete(_request(prompt_version="v2"))

    assert (first.text, second.text) == ("premier", "second")
    assert [(c.prompt_name, c.prompt_version) for c in llm.calls] == [
        ("p9_summarize", "v1"),
        ("p9_summarize", "v2"),
    ]
    assert first.model == "deepseek-v4-pro"
    assert first.provider == llm.provider == "fake"


def test_fake_llm_parses_structured_output() -> None:
    """Vérifie ARCH-22 : la sortie structurée est validée contre le schéma Pydantic demandé."""
    recorder, *_ = _recorder()
    llm = FakeLLMProvider(recorder, ['{"title": "Le Petit Prince"}', Title(title="Vol de nuit")])

    parsed = llm.complete(_request(output_schema=Title)).parsed
    scripted = llm.complete(_request(output_schema=Title))

    assert parsed == Title(title="Le Petit Prince")
    assert scripted.parsed == Title(title="Vol de nuit")
    assert scripted.text == '{"title":"Vol de nuit"}'


def test_fake_llm_fails_when_script_is_exhausted() -> None:
    """Vérifie ARCH-30 : un appel non prévu par le script échoue clairement."""
    recorder, *_ = _recorder()
    with pytest.raises(AssertionError, match="no scripted reply"):
        FakeLLMProvider(recorder, []).complete(_request())


# --- ARCH-31 : registre de consommation et traceur -----------------------------------------


def test_llm_call_feeds_usage_ledger_and_tracer() -> None:
    """Vérifie ARCH-31, USE-01 : chaque appel déclare fournisseur, modèle et tokens au `UsageLedger` et au `Tracer`."""
    recorder, ledger, tracer, clock = _recorder()
    usage = TokenUsage(input_tokens=1200, cached_input_tokens=200, output_tokens=300)
    llm = FakeLLMProvider(
        recorder,
        [ScriptedReply(text="ok", usage=usage, latency=timedelta(milliseconds=850))],
        provider="deepseek",
        model="deepseek-v4-pro",
    )

    llm.complete(_request())

    [(record_id, record)] = ledger.entries
    assert (record.provider, record.model) == ("deepseek", "deepseek-v4-pro")
    assert (record.input_tokens, record.cached_input_tokens, record.output_tokens) == (
        1200,
        200,
        300,
    )
    assert (record.slug, record.version, record.step, record.unit_id) == (SLUG, 1, "P9", "u-01")
    assert record.prompt_version == "v1"
    assert record.status is CallStatus.OK
    assert record.latency_ms == 850
    assert record.timestamp == clock.now() - timedelta(milliseconds=850)
    assert record.pricing_window is PricingWindow.FLAT

    [(start, end)] = tracer.generations
    assert (start.provider, start.model, start.name) == (
        "deepseek",
        "deepseek-v4-pro",
        "p9_summarize",
    )
    assert start.metadata["prompt_version"] == "v1"
    assert end is not None
    assert end.usage == usage
    assert end.usage_record_id == record_id
    assert end.cost_usd == record.cost_usd
    assert end.status is CallStatus.OK


def test_failed_llm_call_is_recorded_then_reraised() -> None:
    """Vérifie ARCH-31, USE-07, OBS-14 : un appel en erreur est enregistré et tracé au statut d'erreur, puis l'exception remonte."""
    recorder, ledger, tracer, _ = _recorder()
    llm = FakeLLMProvider(recorder, [ScriptedReply(error=TimeoutError("provider timeout"))])

    with pytest.raises(TimeoutError):
        llm.complete(_request())

    [(_, record)] = ledger.entries
    assert record.status is CallStatus.ERROR
    [(_, end)] = tracer.generations
    assert end is not None
    assert end.status is CallStatus.ERROR
    assert end.error == "provider timeout"


def test_failed_call_keeps_billed_tokens() -> None:
    """Vérifie USE-07 : un appel en erreur est enregistré avec les tokens éventuellement facturés."""
    recorder, ledger, tracer, _ = _recorder()
    usage = TokenUsage(input_tokens=900, output_tokens=40)
    llm = FakeLLMProvider(
        recorder, [ScriptedReply(usage=usage, error=ValueError("truncated output"))]
    )

    with pytest.raises(ValueError):
        llm.complete(_request())

    [(_, record)] = ledger.entries
    assert (record.status, record.input_tokens, record.output_tokens) == (CallStatus.ERROR, 900, 40)
    [(_, end)] = tracer.generations
    assert end is not None
    assert end.usage == usage


def test_vision_call_feeds_ledger_and_tracer_without_image() -> None:
    """Vérifie ARCH-31, OBS-11 : un appel de vision déclare ses pages, et la trace ne contient pas l'image."""
    recorder, ledger, tracer, _ = _recorder()
    vision = FakeVisionProvider(
        recorder, ["Table des matières"], provider="vertex", model="deepseek-ocr-maas"
    )
    request = VisionRequest(
        context=CONTEXT,
        prompt_name="p4_toc_visual",
        prompt_version="v1",
        prompt="Reproduis la table des matières.",
        image=b"\x89PNG-binary",
        page_index=7,
    )

    response = vision.analyze(request)

    assert response.text == "Table des matières"
    [(_, record)] = ledger.entries
    assert (record.provider, record.pages) == ("vertex", 1)
    [(start, _)] = tracer.generations
    assert start.input == {
        "prompt": "Reproduis la table des matières.",
        "page": {"slug": SLUG, "version": 1, "index": 7},
    }
    assert "PNG" not in repr(start)


def test_custom_pricing_is_applied_to_ledger_and_trace() -> None:
    """Vérifie ARCH-31, OBS-07 : le coût transmis au traceur est celui du registre."""
    ledger, tracer, clock = FakeUsageLedger(), FakeTracer(), FakeClock()

    def pricing(provider: str, model: str, usage: TokenUsage, at: datetime) -> ports.Pricing:
        return ports.Pricing(
            window=PricingWindow.OFF_PEAK, unit_prices=ports.UnitPrices(), cost_usd=0.42
        )

    recorder = ModelCallRecorder(ledger=ledger, tracer=tracer, clock=clock, pricing=pricing)
    FakeLLMProvider(recorder, ["ok"]).complete(_request())

    [(_, record)] = ledger.entries
    [(_, end)] = tracer.generations
    assert record.cost_usd == 0.42
    assert record.pricing_window is PricingWindow.OFF_PEAK
    assert end is not None
    assert end.cost_usd == 0.42
    assert end.pricing_window is PricingWindow.OFF_PEAK


# --- ARCH-32 : choix des adaptateurs par configuration --------------------------------------


def test_adapter_selection_follows_configuration_and_runtime() -> None:
    """Vérifie ARCH-32 : la sélection des adaptateurs découle de la configuration et du contexte d'exécution."""
    config = load_config(
        {
            "observability": {"tracer": "noop"},
            "models": {"strong": {"provider": "gemini", "model": "g"}},
        }
    )

    local = adapter_selection(config, runtime="local")
    cloud = adapter_selection(config, runtime="gcp")

    assert (local.storage, local.state_store, local.usage_ledger, local.event_publisher) == (
        "local",
        "sqlite",
        "sqlite",
        "log",
    )
    assert (cloud.storage, cloud.state_store, cloud.usage_ledger, cloud.event_publisher) == (
        "gcs",
        "firestore",
        "firestore",
        "pubsub",
    )
    assert local.tracer == "noop"
    assert local.ocr_engine == "tesseract"
    assert local.metadata_sources == ["openlibrary"]
    assert local.llm["light"].provider == "deepseek"
    assert local.llm["strong"].provider == "gemini"
    assert local.vision.provider == "vertex"


def test_container_builds_ports_from_configuration() -> None:
    """Vérifie ARCH-32, AI-03 : le conteneur assemble les adaptateurs d'après la configuration, sans changer le noyau."""

    class NoopStub(FakeTracer):
        pass

    registry = fake_registry()
    registry.register("tracer", "noop", lambda ctx: NoopStub())

    default = build_ports(load_config(), registry)
    changed = build_ports(
        load_config(
            {
                "observability": {"tracer": "noop"},
                "models": {"strong": {"provider": "gemini", "model": "gemini-x"}},
            }
        ),
        registry,
    )

    assert isinstance(default.storage, FakeStorage)
    assert type(default.tracer) is FakeTracer
    assert type(changed.tracer) is NoopStub
    assert default.llm["strong"].provider == "deepseek"
    assert (changed.llm["strong"].provider, changed.llm["strong"].model) == ("gemini", "gemini-x")
    assert default.vision.model == "deepseek-v4.1-flash-maas"
    assert [s.name for s in default.metadata_sources] == ["openlibrary"]


def test_container_wires_providers_to_shared_ledger_and_tracer() -> None:
    """Vérifie ARCH-31, ARCH-32 : les fournisseurs construits alimentent le registre et le traceur du conteneur."""
    built = build_ports(load_config(), fake_registry())
    strong = built.llm["strong"]
    assert isinstance(strong, FakeLLMProvider)
    strong.script(["ok"])

    strong.complete(_request())

    assert isinstance(built.usage_ledger, JsonlMirrorLedger)
    assert isinstance(built.usage_ledger.inner, FakeUsageLedger)
    assert isinstance(built.tracer, FakeTracer)
    assert len(built.usage_ledger.inner.entries) == 1
    assert len(built.tracer.generations) == 1


def test_unknown_adapter_is_a_config_error() -> None:
    """Vérifie ARCH-32 : un adaptateur non enregistré lève une erreur de configuration explicite."""
    config = load_config({"models": {"light": {"provider": "nowhere", "model": "m"}}})

    with pytest.raises(ConfigError, match="nowhere") as excinfo:
        build_ports(config, fake_registry())
    assert excinfo.value.code == "UNKNOWN_ADAPTER"


def test_registry_rejects_factory_returning_wrong_type() -> None:
    """Vérifie ARCH-32 : une fabrique qui ne respecte pas le protocole de son port est refusée."""
    registry = fake_registry()
    registry.register("clock", "system", lambda ctx: object())

    with pytest.raises(ConfigError, match="Clock"):
        build_ports(load_config(), registry)


def test_registry_entries_are_listed() -> None:
    """Vérifie ARCH-32 : le registre indique les adaptateurs disponibles par port."""
    registry = AdapterRegistry()
    registry.register("tracer", "noop", lambda ctx: FakeTracer())

    assert registry.available("tracer") == ["noop"]
    assert registry.available("storage") == []
