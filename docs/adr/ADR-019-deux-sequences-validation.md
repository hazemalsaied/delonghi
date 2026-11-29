# ADR-019 — Deux séquences séparées par une validation humaine

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-19 (`SPEC.md` §20) |
| Exigences liées | `SEQ-01`, `SEQ-02`, `SEQ-08`, `SEQ-09`, `ARCH-41` |

## Contexte

Une TDM ou un plan de résumés erroné gaspille les appels LLM les plus coûteux (résumés, traductions). L'humain doit pouvoir valider avant la génération.

## Décision

Le pipeline est découpé en séquence A (P0 à P8, analyse) et séquence B (P9 à P13, génération), exécutées par deux Cloud Run Jobs distincts. Entre les deux, le document attend une validation humaine de la TDM et du plan (`review_gate: required` par défaut), avec validation groupée possible en batch. Les alertes de qualité rendent la revue obligatoire même en mode `auto`.

## Alternatives écartées

- Pipeline continu avec pause optionnelle : moins de contrôle, coût gaspillé en cas d'erreur.

## Conséquences

- Humain dans la boucle au bon moment.
- Les étapes coûteuses ne tournent que sur des bases validées.
- Délai entre analyse et génération.
