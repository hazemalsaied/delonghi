---
paths:
  - "tests/**/*.py"
---

# Règles des tests

- Chaque test cite l'exigence qu'il vérifie, en français, dans sa docstring : `"""Vérifie P6-04 : rupture de segment de décalage."""`. Plusieurs identifiants sont permis. `scripts/trace.py` lit ces docstrings (QA-02).
- Organisation : `tests/unit/` (rapides, faux adaptateurs), `tests/contracts/` (contrat d'un port, paramétré sur chaque implémentation : faux, local, GCP), `tests/golden/` (corpus de référence), `tests/integration/` (émulateurs, API), marqueur `live` pour les appels réels.
- Aucun appel réseau hors `@pytest.mark.live` (QA-06). Les réponses de modèles sont rejouées depuis `tests/cassettes/`.
- Utiliser les faux de `tests/fakes/` pour les ports, et `FakeClock` pour toute logique dépendant de l'heure (T2).
- Les sorties attendues du corpus sont dans `tests/golden/expected/` (QA-05). Les régénérer uniquement avec `--update-golden` et une justification dans la PR.
- Un test doit échouer pour la bonne raison avant l'implémentation : ne pas écrire de tests qui passent trivialement.
- Pas de test qui dépend de l'ordre d'exécution ou de l'heure réelle.
