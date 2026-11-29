# ADR-006 — Cloud Storage pour les fichiers, Firestore pour l'état

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-06 (`SPEC.md` §20) |
| Exigences liées | `DATA-10`, `DATA-11`, `DATA-12`, `P12-08` |

## Contexte

Le projet doit rester sous 20 €/mois, sans coût fixe, tout en permettant des requêtes sur les documents, jobs et demandes.

## Décision

Les fichiers (PDF, images, artefacts, chunks, exports) sont dans Cloud Storage. L'état (documents, jobs, demandes, profils, registre de consommation, utilisateurs) est dans Firestore. Les chunks restent en JSONL dans Cloud Storage.

## Alternatives écartées

- Cloud Storage seul : pas de requêtes, écritures concurrentes risquées.
- Cloud SQL Postgres : relationnel et adapté à la future plateforme, mais coût fixe d'environ 10 $/mois.

## Conséquences

- Coût quasi nul grâce au niveau gratuit de Firestore.
- Modélisation NoSQL à faire avec soin ; documents limités à 1 Mio.
- Migration vers Postgres possible par simple changement d'adaptateur.
