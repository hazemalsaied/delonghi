"""Tests de l'outillage de test : garde réseau, golden, corpus et cassettes (QA-04 à QA-06)."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from tests.fakes.http_replay import CassetteRecorder, Replay
from tests.plugins.golden import require_corpus

PLUGINS = ["-p", "tests.plugins.network_guard", "-p", "tests.plugins.golden"]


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


def test_golden_mismatch_fails_and_update_rewrites(pytester: pytest.Pytester) -> None:
    """Vérifie QA-05 : sans `--update-golden`, une différence fait échouer ; avec, le fichier attendu est réécrit."""
    pytester.makepyfile(
        """
        def test_output(golden):
            golden.check("sample/out.json", '{"value": 2}\\n')
        """
    )
    expected = pytester.path / "expected"
    (expected / "sample").mkdir(parents=True)
    (expected / "sample" / "out.json").write_text('{"value": 1}\n', encoding="utf-8")

    failing = pytester.runpytest_inprocess(*PLUGINS, f"--golden-dir={expected}")
    failing.assert_outcomes(failed=1)
    failing.stdout.fnmatch_lines(["*--update-golden*"])

    updated = pytester.runpytest_inprocess(*PLUGINS, f"--golden-dir={expected}", "--update-golden")
    updated.assert_outcomes(passed=1)
    assert (expected / "sample" / "out.json").read_text(encoding="utf-8") == '{"value": 2}\n'

    again = pytester.runpytest_inprocess(*PLUGINS, f"--golden-dir={expected}")
    again.assert_outcomes(passed=1)


def test_missing_golden_file_fails_with_hint(pytester: pytest.Pytester) -> None:
    """Vérifie QA-05 : un fichier attendu absent fait échouer avec l'indication `--update-golden`."""
    pytester.makepyfile(
        """
        def test_output(golden):
            golden.check("new.txt", "x\\n")
        """
    )
    result = pytester.runpytest_inprocess(*PLUGINS, f"--golden-dir={pytester.path / 'expected'}")
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*--update-golden*"])


def test_missing_corpus_file_skips_with_explicit_message(tmp_path: Path) -> None:
    """Vérifie QA-04 : un PDF du corpus manquant fait passer le test en `skip` avec un message explicite."""
    with pytest.raises(pytest.skip.Exception, match=r"fr-scanned\.pdf.*tests/corpus/README\.md"):
        require_corpus("fr-scanned.pdf", corpus_dir=tmp_path)

    present = tmp_path / "fr-scanned.pdf"
    present.write_bytes(b"%PDF")
    assert require_corpus("fr-scanned.pdf", corpus_dir=tmp_path) == present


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
