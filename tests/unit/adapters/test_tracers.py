"""Tests des traceurs `NoopTracer` et `LangfuseTracer` (§17.2, OBS-01 à OBS-17)."""

from __future__ import annotations

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

import pytest

from delonghi.adapters.providers.langfuse_tracer import (
    LangfuseTracer,
    langfuse_tracer_factory,
    noop_tracer_factory,
)
from delonghi.adapters.providers.noop_tracer import NoopTracer
from delonghi.core.config import load_config
from delonghi.core.container import AdapterRegistry, BuildContext
from delonghi.core.models import CallStatus, PricingWindow
from delonghi.core.ports import GenerationEnd, GenerationStart, TokenUsage, Tracer
from delonghi.core.tracing import flushing

# --- client Langfuse simulé ------------------------------------------------------------------------


@dataclass
class Observation:
    kind: str
    name: str
    parent: Observation | None
    attributes: dict[str, Any]
    updates: list[dict[str, Any]] = field(default_factory=list)
    trace: dict[str, Any] = field(default_factory=dict)

    def update(self, **kwargs: Any) -> None:
        self.updates.append(kwargs)


class SimulatedLangfuse:
    """Imite l'API du SDK Langfuse v3 utilisée par l'adaptateur."""

    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.observations: list[Observation] = []
        self._stack: list[Observation] = []
        self.flushed = 0

    def _check(self) -> None:
        if self.fail:
            raise ConnectionError("langfuse unreachable")

    @contextmanager
    def _start(self, kind: str, name: str, attributes: dict[str, Any]) -> Iterator[Observation]:
        self._check()
        obs = Observation(kind, name, self._stack[-1] if self._stack else None, attributes)
        self.observations.append(obs)
        self._stack.append(obs)
        try:
            yield obs
        finally:
            self._stack.pop()

    def start_as_current_span(self, *, name: str, **kwargs: Any) -> Any:
        return self._start("span", name, kwargs)

    def start_as_current_generation(self, *, name: str, **kwargs: Any) -> Any:
        return self._start("generation", name, kwargs)

    def update_current_trace(self, **kwargs: Any) -> None:
        self._check()
        root = self._stack[0]
        root.trace.update(kwargs)

    def flush(self) -> None:
        self._check()
        self.flushed += 1


def _start(name: str = "p9_summarize_map") -> GenerationStart:
    return GenerationStart(
        name=name,
        provider="deepseek",
        model="deepseek-v4-pro",
        parameters={"temperature": 0.0, "max_tokens": 2000},
        input=[{"role": "user", "content": "Résume ce chapitre."}],
        metadata={"prompt_name": name, "prompt_version": "v1"},
    )


def _end(status: CallStatus = CallStatus.OK, error: str | None = None) -> GenerationEnd:
    return GenerationEnd(
        output="Résumé.",
        usage=TokenUsage(input_tokens=1200, cached_input_tokens=300, output_tokens=250),
        cost_usd=0.0123,
        pricing_window=PricingWindow.OFF_PEAK,
        latency_ms=850,
        status=status,
        error=error,
        usage_record_id="usage-7",
    )


def _tracer(client: SimulatedLangfuse, **kwargs: Any) -> LangfuseTracer:
    options: dict[str, Any] = {"capture_io": "full", "sample_rate": 1.0, "environment": "test"}
    options.update(kwargs)
    return LangfuseTracer(client, **options)


def _run_step(tracer: Tracer) -> None:
    """Une étape avec deux sous-opérations et trois appels."""
    with (
        tracer.session("le-petit-prince-a71c0e94/v1", user_id="u1"),
        tracer.trace(
            "P9_summarize",
            tags=["step:P9", "mode:oneshot"],
            metadata={
                "slug": "le-petit-prince-a71c0e94",
                "version": 1,
                "job_id": "job-1",
                "batch_id": None,
            },
        ),
    ):
        with tracer.span("unit:u-01"):
            for _ in range(2):
                with tracer.generation(_start()) as generation:
                    generation.end(_end())
        with (
            tracer.span("level:book"),
            tracer.generation(_start("p9_summarize_reduce")) as generation,
        ):
            generation.end(_end())


# --- OBS-03 : NoopTracer ---------------------------------------------------------------------------


def test_noop_tracer_satisfies_port_and_does_nothing() -> None:
    """Vérifie OBS-03, ARCH-29 : `NoopTracer` implémente le port et n'émet rien."""
    tracer = NoopTracer()
    assert isinstance(tracer, Tracer)
    _run_step(tracer)
    tracer.flush()


def _context(tracer_name: str = "langfuse") -> BuildContext:
    config = load_config({"observability": {"tracer": tracer_name}})
    return BuildContext(config=config, runtime="local", name=tracer_name)


def test_factory_without_keys_gives_noop_tracer() -> None:
    """Vérifie OBS-03 : sans `LANGFUSE_PUBLIC_KEY` ni `LANGFUSE_SECRET_KEY`, le traceur est `NoopTracer`."""
    factory = langfuse_tracer_factory(env={})
    registry = AdapterRegistry()
    registry.register("tracer", "langfuse", factory)

    assert isinstance(registry.create("tracer", _context()), NoopTracer)
    assert isinstance(
        langfuse_tracer_factory(env={"LANGFUSE_PUBLIC_KEY": "pk"})(_context()), NoopTracer
    )


def test_factory_under_pytest_stays_noop_even_with_keys() -> None:
    """Vérifie OBS-03, QA-06 : dans les tests, le traceur est `NoopTracer` même si des clés sont présentes."""
    env = {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk", "PYTEST_CURRENT_TEST": "x"}
    built: list[object] = []

    tracer = langfuse_tracer_factory(env=env, client_factory=lambda **kw: built.append(kw))(
        _context()
    )

    assert isinstance(tracer, NoopTracer)
    assert built == []


def test_noop_factory_for_tracer_noop() -> None:
    """Vérifie OBS-03 : `observability.tracer: noop` choisit l'adaptateur `noop`."""
    registry = AdapterRegistry()
    registry.register("tracer", "noop", noop_tracer_factory)

    assert isinstance(registry.create("tracer", _context("noop")), NoopTracer)


def test_concurrent_traces_do_not_mix_sessions() -> None:
    """Vérifie OBS-04 : des unités exécutées en parallèle gardent chacune leur session."""
    import threading

    client = SimulatedLangfuse()
    tracer = _tracer(client)
    barrier = threading.Barrier(2)
    seen: dict[str, object] = {}

    def run(session: str) -> None:
        with tracer.session(session):
            barrier.wait()
            seen[session] = tracer._session.get()[0]

    threads = [threading.Thread(target=run, args=(s,)) for s in ("a/v1", "b/v1")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert seen == {"a/v1": "a/v1", "b/v1": "b/v1"}


def test_factory_with_keys_builds_langfuse_tracer_with_config() -> None:
    """Vérifie OBS-02, OBS-17, CFG-06 : avec les clés (lues dans l'environnement), le client reçoit l'hôte de la configuration."""
    built: dict[str, Any] = {}

    def client_factory(**kwargs: Any) -> SimulatedLangfuse:
        built.update(kwargs)
        return SimulatedLangfuse()

    env = {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk", "PYTEST_CURRENT_TEST": "x"}
    tracer = langfuse_tracer_factory(env=env, client_factory=client_factory, allow_in_tests=True)(
        _context()
    )

    assert isinstance(tracer, LangfuseTracer)
    assert built["public_key"] == "pk"
    assert built["host"] == "https://cloud.langfuse.com"
    assert tracer.environment == "test"


@pytest.mark.parametrize(
    ("env", "expected"),
    [({}, "local"), ({"CLOUD_RUN_JOB": "worker-analysis"}, "prod"), ({"K_SERVICE": "api"}, "prod")],
)
def test_factory_resolves_environment(env: dict[str, str], expected: str) -> None:
    """Vérifie OBS-05 : `environment: auto` est déduit du contexte d'exécution."""
    keys = {"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"}
    tracer = langfuse_tracer_factory(
        env={**keys, **env}, client_factory=lambda **_: SimulatedLangfuse()
    )(_context())
    assert isinstance(tracer, LangfuseTracer)
    assert tracer.environment == expected


# --- OBS-04, OBS-05, OBS-06 : hiérarchie et attributs ----------------------------------------------


def test_hierarchy_of_a_step_with_two_suboperations_and_three_calls() -> None:
    """Vérifie OBS-04, AI-06 : session = version, trace = étape, span = sous-opération, generation = appel."""
    client = SimulatedLangfuse()
    _run_step(_tracer(client))

    kinds = [(o.kind, o.name, o.parent.name if o.parent else None) for o in client.observations]
    assert kinds == [
        ("span", "P9_summarize", None),
        ("span", "unit:u-01", "P9_summarize"),
        ("generation", "p9_summarize_map", "unit:u-01"),
        ("generation", "p9_summarize_map", "unit:u-01"),
        ("span", "level:book", "P9_summarize"),
        ("generation", "p9_summarize_reduce", "level:book"),
    ]
    root = client.observations[0]
    assert root.trace["session_id"] == "le-petit-prince-a71c0e94/v1"
    assert root.trace["name"] == "P9_summarize"


def test_trace_tags_and_metadata() -> None:
    """Vérifie OBS-05 : `session_id`, `user_id`, tags `step`, `mode`, `env`, métadonnées du job."""
    client = SimulatedLangfuse()
    _run_step(_tracer(client, environment="prod"))

    trace = client.observations[0].trace
    assert trace["user_id"] == "u1"
    assert trace["tags"] == ["step:P9", "mode:oneshot", "env:prod"]
    assert trace["metadata"] == {
        "slug": "le-petit-prince-a71c0e94",
        "version": 1,
        "job_id": "job-1",
        "batch_id": None,
    }


def test_generation_attributes() -> None:
    """Vérifie OBS-06, OBS-07 : modèle, paramètres, entrée, sortie, tokens, latence, coût du registre, métadonnées."""
    client = SimulatedLangfuse()
    _run_step(_tracer(client))

    generation = client.observations[2]
    assert generation.attributes["model"] == "deepseek-v4-pro"
    assert generation.attributes["model_parameters"] == {"temperature": 0.0, "max_tokens": 2000}
    assert generation.attributes["input"] == [{"role": "user", "content": "Résume ce chapitre."}]
    assert generation.attributes["metadata"]["provider"] == "deepseek"
    assert generation.attributes["metadata"]["prompt_version"] == "v1"
    [update] = generation.updates
    assert update["output"] == "Résumé."
    assert update["usage_details"] == {"input": 1200, "cached_input": 300, "output": 250}
    assert update["cost_details"] == {"total": 0.0123}
    assert update["metadata"] == {
        "pricing_window": "off_peak",
        "usage_record_id": "usage-7",
        "latency_ms": 850,
        "status": "ok",
    }
    assert update["level"] == "DEFAULT"


def test_failed_call_is_an_error_generation() -> None:
    """Vérifie OBS-14 : un appel en erreur crée une génération au statut d'erreur, avec le message."""
    client = SimulatedLangfuse()
    tracer = _tracer(client)

    with tracer.trace("P3_metadata"), tracer.generation(_start()) as generation:
        generation.end(_end(CallStatus.ERROR, error="INVALID_MODEL_OUTPUT: missing title"))

    [update] = client.observations[1].updates
    assert update["level"] == "ERROR"
    assert update["status_message"] == "INVALID_MODEL_OUTPUT: missing title"


# --- OBS-11 : capture_io ---------------------------------------------------------------------------


def test_metadata_only_sends_no_input_or_output() -> None:
    """Vérifie OBS-11 : avec `capture_io: metadata_only`, ni entrée ni sortie ne sont transmises."""
    client = SimulatedLangfuse()
    _run_step(_tracer(client, capture_io="metadata_only"))

    for generation in (o for o in client.observations if o.kind == "generation"):
        assert "input" not in generation.attributes
        assert all("output" not in update for update in generation.updates)
        assert generation.updates[0]["usage_details"]["input"] == 1200


def test_vision_image_is_never_sent() -> None:
    """Vérifie OBS-11 : pour un appel de vision, l'entrée est le prompt et la référence de page, jamais l'image."""
    client = SimulatedLangfuse()
    tracer = _tracer(client)
    start = _start("p4_toc_visual").model_copy(
        update={
            "input": {
                "prompt": "Reproduis la TDM.",
                "page": {"slug": "s", "version": 1, "index": 3},
            }
        }
    )

    with tracer.trace("P4_toc_draft"), tracer.generation(start) as generation:
        generation.end(_end())

    sent = client.observations[1].attributes["input"]
    assert sent == {"prompt": "Reproduis la TDM.", "page": {"slug": "s", "version": 1, "index": 3}}


def test_binary_input_is_dropped_defensively() -> None:
    """Vérifie OBS-11 : garde-fou défensif (les modèles refusent déjà les octets) — rien qui contienne des octets n'est transmis."""
    client = SimulatedLangfuse()
    tracer = _tracer(client)
    start = _start().model_copy(update={"input": None})

    with tracer.trace("P4"), tracer.generation(start) as generation:
        generation.end(_end())

    assert tracer._safe_io(b"\x89PNG") is None
    assert tracer._safe_io({"image": [b"\x89PNG"]}) is None
    assert tracer._safe_io(["ok", {"a": 1}]) == ["ok", {"a": 1}]


# --- OBS-12, OBS-13 : robustesse -------------------------------------------------------------------


def test_langfuse_errors_never_fail_the_call(caplog: pytest.LogCaptureFixture) -> None:
    """Vérifie OBS-13 : une exception du client Langfuse ne fait pas échouer l'appel et produit un `warning`."""
    client = SimulatedLangfuse(fail=True)
    tracer = _tracer(client)
    calls: list[str] = []

    with caplog.at_level(logging.WARNING, logger="delonghi.adapters.providers.langfuse_tracer"):
        with (
            tracer.session("s/v1"),
            tracer.trace("P9"),
            tracer.span("u"),
            tracer.generation(_start()) as g,
        ):
            calls.append("model called")
            g.end(_end())
        tracer.flush()

    assert calls == ["model called"]
    assert any(
        r.levelno == logging.WARNING and "langfuse" in r.getMessage().lower()
        for r in caplog.records
    )


def test_flush_is_called_at_exit_even_after_an_exception() -> None:
    """Vérifie OBS-12 : le tampon du traceur est vidé en fin de processus, y compris en cas d'erreur."""
    client = SimulatedLangfuse()
    tracer = _tracer(client)

    with flushing(tracer):
        pass
    with pytest.raises(RuntimeError), flushing(tracer):
        raise RuntimeError("step crashed")

    assert client.flushed == 2


# --- OBS-17 : échantillonnage ----------------------------------------------------------------------


def test_sample_rate_zero_sends_nothing() -> None:
    """Vérifie OBS-17 : `sample_rate: 0` n'envoie aucune trace."""
    client = SimulatedLangfuse()
    _run_step(_tracer(client, sample_rate=0.0))
    assert client.observations == []


def test_sample_rate_one_sends_everything() -> None:
    """Vérifie OBS-17 : `sample_rate: 1.0` envoie toutes les traces."""
    client = SimulatedLangfuse()
    tracer = _tracer(client, sample_rate=1.0)
    for _ in range(3):
        _run_step(tracer)
    assert sum(o.name == "P9_summarize" for o in client.observations) == 3


def test_sampling_is_decided_per_trace() -> None:
    """Vérifie OBS-17 : la décision d'échantillonnage vaut pour toute la trace (générations comprises)."""
    client = SimulatedLangfuse()
    draws = iter([0.9, 0.1])
    tracer = _tracer(client, sample_rate=0.5, sampler=lambda: next(draws))

    _run_step(tracer)  # 0.9 ≥ 0.5 : écartée
    _run_step(tracer)  # 0.1 < 0.5 : envoyée

    assert [o.kind for o in client.observations].count("generation") == 3
