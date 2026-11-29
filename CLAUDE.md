# Delonghi

Pipeline d'ingestion de livres et documents PDF (français, anglais, arabe) : couverture, métadonnées, table des matières vérifiée, structure, résumés, traductions, chunks, exports (JSON, JSONL, Markdown, TEI). Exécutable en local (CLI) et sur GCP (API FastAPI, Cloud Run Jobs, front React).

Projet développé en **spec-driven development** : `SPEC.md` est la référence. Chaque exigence a un identifiant (`P6-04`, `USE-01`…).

## Sources de vérité

| Document | Rôle |
|----------|------|
| `SPEC.md` | Exigences normatives (DOIT / DEVRAIT / PEUT). Fait foi. |
| `docs/tasks/T-NNN.md` | Le ticket en cours : périmètre, exigences, tests à écrire |
| `docs/adr/` | Décisions déjà tranchées. Ne pas les remettre en cause sans ADR. |
| `docs/plan/ROADMAP.md` | Ordre des tickets |
| `docs/TRACEABILITY.md` | Exigences ↔ tickets ↔ tests (généré par `scripts/trace.py`) |
| `docs/design/` | Explications pédagogiques. N'est pas normatif. |

Ne lis pas `SPEC.md` en entier par défaut : lis les sections citées par le ticket.

## Langue

- Code, identifiants, noms de fichiers, messages de commit : **anglais**.
- Documentation, tickets, ADR, docstrings de tests qui citent les exigences : **français**.
- Messages d'erreur et journaux : anglais. Textes de l'interface : français (fichiers i18n).

## Workflow obligatoire pour tout ticket

Utilise `/implement-ticket T-NNN`. Résumé :

1. Lire le ticket, puis les exigences qu'il cite dans `SPEC.md`, puis les ADR liés.
2. Vérifier que les tickets dont il dépend sont terminés.
3. **Écrire les tests d'abord** (de préférence via le sous-agent `test-writer`). Chaque test cite l'exigence vérifiée dans sa docstring : `"""Vérifie P6-04 : …"""`.
4. Lancer les tests et constater qu'ils échouent pour la bonne raison.
5. Implémenter le minimum pour les faire passer.
6. `uv run ruff format . && uv run ruff check . && uv run mypy && uv run pytest`
7. Régénérer la traçabilité : `uv run python scripts/trace.py`.
8. Faire relire par le sous-agent `spec-reviewer`, corriger.
9. Cocher les critères de « terminé » du ticket et passer son statut à `done`.

Un ticket = une branche `t-NNN-court-titre` = une pull request.

## Commandes

```bash
uv sync                                   # installer les dépendances
uv run pytest                             # tests (sans réseau)
uv run pytest -m live                     # tests avec appels réels (clés requises)
uv run ruff format . && uv run ruff check .
uv run mypy                               # strict sur src/delonghi/core
uv run python scripts/trace.py            # régénère docs/TRACEABILITY.md
uv run delonghi --help
```

## Architecture (règles intangibles)

- `src/delonghi/core/` : logique métier. **Aucun import** de bibliothèques GCP, Langfuse, OpenAI, Docling ou de fournisseurs. Le noyau ne parle qu'aux **ports** (ARCH-20 à ARCH-29).
- `src/delonghi/adapters/` : implémentations des ports (`local/`, `gcp/`, `providers/`).
- `src/delonghi/cli/`, `api/`, `worker/` : points d'entrée, sans logique métier.
- Chaque port a un faux en mémoire dans `tests/fakes/` (ARCH-30).
- Tout appel à un modèle passe par `LLMProvider` ou `VisionProvider`, qui alimentent **toujours** `UsageLedger` et `Tracer`.
- Pas d'embeddings, pas d'index (GEN-01). Pas de traduction du texte intégral (GEN-02).
- Les prompts vivent dans `prompts/` et sont versionnés (STEP-04). Ne jamais écrire un prompt en dur dans le code.
- Le chemin d'un artefact suit toujours `runs/{slug}/v{n}/{NN}_{step}/` (§6 de la spec).

## Interdits

- Modifier `SPEC.md` sans demande explicite. Si une exigence semble fausse ou ambiguë, **arrête-toi et signale-le** ; propose la modification via `/spec-change`.
- Ajouter une dépendance non prévue par la spec ou un ADR sans le signaler.
- Faire un appel réseau dans un test non marqué `@pytest.mark.live` (QA-06).
- Lire ou afficher `.env`, écrire des clés dans le code ou la configuration (CFG-06).
- `terraform apply`, `gcloud … deploy`, `git push` : c'est l'humain qui les lance.
- Réutiliser un identifiant d'exigence supprimé.

## Conventions de code

- Python 3.12, typage complet, `mypy --strict` sur le noyau, `ruff` (lint et format).
- Modèles de données : Pydantic v2, dans `src/delonghi/core/models/`.
- Erreurs métier : exceptions typées portant un `code` (`PDF_ENCRYPTED`, `QUOTA_EXCEEDED`, `INVALID_MODEL_OUTPUT`…).
- Temps : toujours via le port `Clock`. Jamais `datetime.now()` dans le noyau.
- Front : React + TypeScript + Vite + shadcn/ui, client API généré depuis OpenAPI.
