# ADR-017 — Langfuse Cloud derrière un port Tracer

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-17 (`SPEC.md` §20) |
| Exigences liées | `ARCH-29`, `OBS-01`, `OBS-03`, `OBS-07`, `OBS-12` |

## Contexte

Il faut observer chaque appel aux modèles (prompts, réponses, tokens, latence, erreurs) pour déboguer, évaluer et montrer le projet, sans coût et sans coupler le noyau à un outil.

## Décision

Le traçage passe par le port `Tracer`. L'adaptateur `LangfuseTracer` utilise Langfuse Cloud (offre Hobby, région Europe) ; `NoopTracer` est utilisé sans clés et dans les tests. Hiérarchie : session = version de document, trace = exécution d'étape, span = sous-opération, génération = appel au modèle. Le coût transmis est celui du `UsageLedger`, qui reste la référence.

## Alternatives écartées

- Langfuse auto-hébergé : Postgres, ClickHouse, Redis, stockage objet ; coût très supérieur au budget.
- LangSmith, Phoenix : moins adaptés ou moins connus de l'auteur.

## Conséquences

- Observabilité professionnelle sans coût.
- Quota de 50 000 unités par mois et 30 jours de rétention : le registre interne reste nécessaire.
- Vidage du tampon obligatoire en fin de processus.
