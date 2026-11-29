# ADR-001 — Architecture ports et adaptateurs

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-01 (`SPEC.md` §20) |
| Exigences liées | `ARCH-01`, `ARCH-20`, `ARCH-30`, `ARCH-32`, `GEN-10` |

## Contexte

Le pipeline doit tourner à l'identique en local (CLI) et sur GCP, et être testable sans réseau. Le projet sert aussi de vitrine d'ingénierie logicielle.

## Décision

Le noyau `delonghi.core` contient toute la logique métier et ne dépend d'aucune bibliothèque d'infrastructure ou de fournisseur. Il accède aux services externes par des ports typés (`Storage`, `StateStore`, `LLMProvider`, `VisionProvider`, `OcrEngine`, `MetadataSource`, `UsageLedger`, `Clock`, `EventPublisher`, `Tracer`). Des adaptateurs locaux, GCP et fournisseurs les implémentent. Chaque port a un faux en mémoire.

## Alternatives écartées

- Code couplé directement à GCP : plus rapide au départ, impossible à tester sans cloud.
- Framework de pipeline (Prefect, Dagster, Kedro) : apporte orchestration et interface, mais impose sa structure et une dépendance lourde. Reste envisageable en V2.

## Conséquences

- Tests unitaires rapides et déterministes.
- Changer de base de données ou de fournisseur = écrire un adaptateur.
- Un peu plus de code d'interface au départ.
