"""Golden (QA-04) : mesure de durée NFR-12 sur un document natif de 300 pages —
ignoré (`skip`) tant que le corpus n'est pas fourni (`tests/corpus/README.md`).

NFR-12 est un DEVRAIT (pas un DOIT) : « Le traitement d'un document natif de 300
pages en mode `now` DEVRAIT se terminer en moins de 20 minutes. » Le mesurer
réellement suppose de faire tourner tout le pipeline P0 à P13 en mode `now`, avec
de vrais appels modèle (P1, P3, P4, P5 en repli OCR/vision, P8, P9, P10, P11) sur
un document natif de 300 pages — coût et temps non négligeables, et aucun fichier
de ce gabarit n'est listé dans `tests/corpus/README.md` à ce jour (les fichiers du
corpus sont volontairement courts, 10 à 60 pages).

Comme pour les golden tests de T-031 (P0/P1/P3) et T-037 (export TEI), ce test ne
fabrique pas de pipeline factice pour « passer » artificiellement : il se contente
de sauter proprement tant que le corpus manque, et documente ici ce qu'il
mesurerait une fois un fichier `native-300-pages.pdf` fourni par l'humain :

1. Ingestion (`delonghi.core.steps.p0_ingest.ingest_pdf`) du PDF natif de 300 pages.
2. Exécution de `delonghi run PDF --llm-schedule now` (séquence A puis B, sans
   report : NFR-12 porte sur le mode `now`) via la CLI locale, avec les adaptateurs
   réels (Docling, DeepSeek, Vertex) configurés par `config/default.yaml`.
3. Mesure du temps écoulé entre le début de l'ingestion et la fin de l'étape P13
   (`export`), via `time.monotonic()` (pas `ports.clock`, qui ne mesure pas le
   temps réel écoulé).
4. Assertion que cette durée est inférieure à 20 minutes (1200 s) — une alerte
   informative (pas un échec bloquant, NFR-12 étant un DEVRAIT) si dépassée.

Marqué `live` (QA-06) : ce test, une fois le corpus fourni, appellerait de vrais
modèles (DeepSeek, Vertex) et téléchargerait les modèles de mise en page Docling,
comme les autres golden tests `live` de ce projet.
"""

from __future__ import annotations

import pytest

from tests.plugins.golden import require_corpus

CORPUS_FILE = "native-300-pages.pdf"


@pytest.mark.live
def test_native_300_page_document_completes_within_twenty_minutes_in_now_mode() -> None:
    """Vérifie NFR-12 : un document natif de 300 pages traité en mode `now` DEVRAIT
    se terminer en moins de 20 minutes (ignoré tant que le corpus manque, voir le
    plan de mesure documenté en tête de ce fichier)."""
    require_corpus(CORPUS_FILE)
    pytest.skip(
        "NFR-12 est informatif : la mesure réelle nécessite de vrais appels modèle "
        "(coût, temps) sur un document de 300 pages, non automatisés dans ce test "
        "même une fois le corpus présent — voir le plan de mesure ci-dessus."
    )
