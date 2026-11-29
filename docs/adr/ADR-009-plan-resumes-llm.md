# ADR-009 — Plan de résumés par LLM, sans embeddings

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-09 (`SPEC.md` §20) |
| Exigences liées | `P8-01`, `P8-04`, `P8-05`, `SEQ-02` |

## Contexte

Les unités à résumer dépendent de la structure du livre : chapitres de taille raisonnable, chapitres trop courts à regrouper, sections à agréger. Des seuils fixes ignorent la logique du livre. Le projet exclut les embeddings.

## Décision

Un modèle léger propose le plan à partir de la TDM, des tailles en tokens et d'extraits de chaque nœud. Le code vérifie des invariants (contiguïté, frontières de partie, couverture exacte, tailles bornées) et corrige ou rejette. Le plan est modifiable et validé par l'humain.

## Alternatives écartées

- Seuils de tokens fixes seuls : déterministe mais aveugle au sens.
- Regroupement par embeddings : exclu (GEN-01).

## Conséquences

- Plans cohérents avec la logique du livre.
- Dépendance à un appel LLM, encadrée par les invariants et la validation humaine.
