# ADR-011 — Chunking hybride unique

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-11 (`SPEC.md` §20) |
| Exigences liées | `P12-01`, `P12-02`, `P12-04`, `P12-06` |

## Contexte

Les chunks alimenteront un index qui pourra appliquer un re-classement (cross-encoder) ou ColBERT. Plusieurs stratégies compliqueraient le contrat de données.

## Décision

Une seule stratégie : chunks dans les limites des nœuds de la structure, 512 tokens au plus, 64 de recouvrement, coupure aux paragraphes puis aux phrases, tableaux jamais coupés, titres injectés (`text_with_titles`). Base : HybridChunker de Docling.

## Alternatives écartées

- Plusieurs jeux de chunks : complexité sans bénéfice prouvé pour la V1.
- Chunking sémantique : exige des embeddings (exclus).

## Conséquences

- Contrat de données simple et stable.
- Identifiants de chunks stables entre versions.
