---
name: implement-ticket
description: Implémente un ticket docs/tasks/T-NNN.md en TDD, en citant les exigences de SPEC.md. À utiliser pour tout travail de développement sur Delonghi.
argument-hint: "[T-NNN]"
disable-model-invocation: true
---

Implémente le ticket $ARGUMENTS en suivant strictement cette procédure. Ne saute aucune étape.

## 1. Comprendre

1. Lis `docs/tasks/$ARGUMENTS.md`.
2. Vérifie dans son en-tête que chaque ticket de `depends_on` a le statut `done`. Sinon, arrête-toi et indique lesquels manquent.
3. Lis dans `SPEC.md` **uniquement** les exigences citées par le ticket (cherche leurs identifiants), ainsi que les sections qu'il référence.
4. Lis les ADR cités.
5. Si une exigence est ambiguë, contradictoire ou irréalisable : **arrête-toi**, explique le problème et propose une formulation. Ne devine pas.
6. Annonce ton plan en quelques lignes : fichiers créés ou modifiés, tests prévus.

## 2. Préparer

7. Crée la branche : `git switch -c t-NNN-<titre-court>` (si elle n'existe pas).
8. Passe le statut du ticket à `in_progress`.

## 3. Tests d'abord

9. Délègue l'écriture des tests au sous-agent `test-writer`, en lui donnant l'identifiant du ticket. Il ne doit pas lire d'implémentation existante du module.
10. Relis les tests produits : chaque exigence du ticket est-elle couverte ? Chaque docstring cite-t-elle l'identifiant ?
11. Lance-les : `uv run pytest <fichiers> -q`. Ils doivent **échouer**, pour la bonne raison (absence d'implémentation, pas une erreur de syntaxe).

## 4. Implémenter

12. Écris le code minimal qui fait passer les tests, en respectant `CLAUDE.md` et les règles de `.claude/rules/`.
13. Ne modifie pas les tests pour les faire passer, sauf s'ils contredisent la spec : dans ce cas, signale-le.

## 5. Vérifier

14. `uv run ruff format . && uv run ruff check . && uv run mypy && uv run pytest -q`
15. `uv run python scripts/trace.py` : vérifie que les exigences du ticket apparaissent comme couvertes.
16. Délègue une revue au sous-agent `spec-reviewer` avec l'identifiant du ticket. Corrige les écarts bloquants.

## 6. Clore

17. Coche les critères de « terminé » du ticket, passe son statut à `done`.
18. Commit : `T-NNN: <résumé en anglais>` avec en corps la liste des exigences couvertes.
19. Résume pour l'humain : ce qui est fait, ce qui reste ouvert, les éventuelles questions sur la spec. Ne pousse pas la branche.
