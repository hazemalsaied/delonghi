"""Vérifie NFR-11 (informatif) : les routes de lecture hors traitement
répondent en moins de 500 ms au P90, hors démarrage à froid. Mesure
indicative, in-process via `TestClient` (pas de vrai démarrage à froid) : un
flake occasionnel sur cette mesure n'indiquerait pas un vrai problème de
performance en production."""

from __future__ import annotations

import time

from fastapi.testclient import TestClient


def test_public_books_p90_latency_is_indicative_of_fast_reads(client: TestClient) -> None:
    """Vérifie NFR-11 : le P90 de quelques appels à GET /public/books reste sous 500 ms (indicatif, in-process)."""
    durations: list[float] = []
    for _ in range(20):
        start = time.perf_counter()
        response = client.get("/public/books")
        durations.append(time.perf_counter() - start)
        assert response.status_code == 200

    durations.sort()
    p90_index = int(len(durations) * 0.9)
    p90 = durations[min(p90_index, len(durations) - 1)]
    assert p90 < 0.5
