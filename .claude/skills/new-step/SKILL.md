---
name: new-step
description: Crée le squelette d'une étape du pipeline (P0 à P13) conforme au contrat STEP de SPEC.md, avec son fichier de tests vide.
argument-hint: "[P<N>] [nom_snake_case]"
disable-model-invocation: true
---

Crée le squelette de l'étape $0 nommée `$1`.

1. Lis dans `SPEC.md` : §5 (contrat STEP-01 à STEP-09), §5.2 (dépendances de $0), et la section de l'étape $0 au §7.
2. Crée `src/delonghi/core/steps/p<N>_$1.py` :
   - une classe conforme au protocole `Step` (`id = "$0"`, `name = "$1"`, `depends_on` d'après §5.2, `sequence` A ou B) ;
   - une méthode `run(ctx: StepContext) -> StepResult` qui lève `NotImplementedError` ;
   - des modèles Pydantic d'entrée et de sortie dans `src/delonghi/core/models/`, avec `schema_version` ;
   - les chemins d'artefacts via `delonghi.core.paths` (`step_dir(slug, version, "$0")`).
3. Enregistre l'étape dans le registre des étapes (`delonghi.core.steps.REGISTRY`).
4. Crée `tests/unit/steps/test_p<N>_$1.py` avec une fonction de test par exigence de l'étape, chacune marquée `pytest.skip("à écrire")` et portant la docstring `"""Vérifie $0-NN : …"""`.
5. Lance `uv run ruff check . && uv run mypy` et corrige.
6. Ne pas implémenter la logique : c'est le rôle du ticket correspondant.
