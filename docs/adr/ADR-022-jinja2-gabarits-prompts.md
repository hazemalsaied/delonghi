# ADR-022 — Gabarits de prompts rendus avec Jinja2

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-30 |
| Référence | DEC-22 (`SPEC.md` §20) |
| Exigences liées | `STEP-04`, `STEP-03`, `OBS-08` |

## Contexte

Les prompts sont versionnés dans `prompts/` (STEP-04, ADR-018). Leur section `## User` doit insérer des données variables : métadonnées, TDM, listes de pages (boucles). Les gabarits existants utilisent déjà la syntaxe Jinja2 (`{{ var }}`, `{% for %}`), mais aucune dépendance de rendu n'était prévue.

## Décision

La section `## User` (et, au besoin, `## System`) est rendue avec Jinja2 par `PromptRegistry`, en mode `StrictUndefined` : une variable manquante est une erreur. L'échappement HTML est désactivé (texte brut). Les variables déclarées dans l'en-tête (`variables`) doivent toutes être fournies. Jinja2 est une dépendance du noyau, au même titre que `pyyaml` : utilitaire pur, sans réseau.

## Alternatives écartées

- Substitution simple (`str.format` ou remplacement de `{{ var }}`) : pas de boucles ; chaque étape devrait préparer ses listes en texte, ce qui disperse la mise en forme des prompts dans le code.
- Gestion des prompts dans Langfuse : écartée par ADR-018.

## Conséquences

- Les gabarits restent lisibles et relus en pull request ; le rendu est déterministe (STEP-03).
- Une dépendance de plus (`jinja2`), légère et stable.
- Les tests de chaque étape vérifient le rendu avec des variables complètes ; une variable manquante échoue tôt.
