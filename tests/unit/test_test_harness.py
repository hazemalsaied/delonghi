"""Tests de l'outillage de test : garde réseau et cassettes (QA-06)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from tests.fakes.http_replay import CassetteRecorder, Replay

PLUGINS = ["-p", "tests.plugins.network_guard"]


def test_network_call_outside_live_fails(pytester: pytest.Pytester) -> None:
    """Vérifie QA-06 : un test non `live` qui tente une connexion ou une résolution DNS échoue."""
    pytester.makepyfile(
        """
        import socket

        def test_connects():
            socket.create_connection(("192.0.2.1", 80), timeout=1)

        def test_resolves_a_name():
            socket.getaddrinfo("example.org", 80)
        """
    )

    result = pytester.runpytest_inprocess(*PLUGINS)

    result.assert_outcomes(failed=2)
    result.stdout.fnmatch_lines(
        ["*network access is forbidden*192.0.2.1*", "*network access is forbidden*resolving*"]
    )


def test_live_test_may_use_network_guard_free(pytester: pytest.Pytester) -> None:
    """Vérifie QA-06 : pendant un test marqué `live`, la garde réseau laisse passer les connexions."""
    pytester.makeini("[pytest]\nmarkers =\n    live: real calls\n")
    pytester.makepyfile(
        """
        import pytest

        @pytest.mark.live
        def test_live():
            from tests.plugins.network_guard import network_allowed
            assert network_allowed()
        """
    )

    result = pytester.runpytest_inprocess(*PLUGINS)

    result.assert_outcomes(passed=1)


def test_local_unix_sockets_stay_allowed() -> None:
    """Vérifie QA-06 : les sockets locaux (`AF_UNIX`) ne sont pas bloqués par la garde."""
    import shutil
    import socket
    import tempfile

    directory = tempfile.mkdtemp(prefix="dg", dir="/tmp")  # macOS: AF_UNIX paths <= 104 chars
    path = f"{directory}/s.sock"
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    client = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        server.bind(path)
        server.listen(1)
        client.connect(path)
    finally:
        client.close()
        server.close()
        shutil.rmtree(directory, ignore_errors=True)


def test_cassette_is_recorded_then_replayed(tmp_path: Path) -> None:
    """Vérifie QA-06 : une réponse de modèle est enregistrée dans une cassette, puis rejouée à l'identique."""
    upstream = httpx.MockTransport(
        lambda request: httpx.Response(200, json={"echo": json.loads(request.content)})
    )
    cassette = tmp_path / "demo.json"
    recorder = CassetteRecorder(upstream, cassette, provider="demo")

    with httpx.Client(transport=recorder) as client:
        live = client.post("https://api.example/chat", json={"q": 1}).json()
    recorder.save()

    replay = Replay(str(cassette))
    with httpx.Client(transport=replay.transport()) as client:
        replayed = client.post("https://api.example/chat", json={"q": 1}).json()

    assert replayed == live == {"echo": {"q": 1}}
    assert json.loads(cassette.read_text(encoding="utf-8"))["provider"] == "demo"


def test_recorder_keeps_non_json_bodies(tmp_path: Path) -> None:
    """Vérifie QA-06 : une réponse non JSON est enregistrée en texte, sans faire échouer l'appel."""
    upstream = httpx.MockTransport(lambda request: httpx.Response(502, text="Bad gateway"))
    recorder = CassetteRecorder(upstream, tmp_path / "c.json", provider="demo")

    with httpx.Client(transport=recorder) as client:
        assert client.get("https://api.example/x").status_code == 502
    recorder.save()

    assert json.loads((tmp_path / "c.json").read_text(encoding="utf-8"))["responses"] == [
        {"status": 502, "text": "Bad gateway"}
    ]
