# ADR-013 — Planification des étapes LLM aux heures creuses

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-13 (`SPEC.md` §20) |
| Exigences liées | `SCH-01`, `SCH-03`, `SCH-05`, `SCH-07` |

## Contexte

DeepSeek facture environ deux fois moins cher hors heures pleines (en semaine, 9 h-12 h et 14 h-18 h, heure de Pékin ; week-end entièrement creux, au moment de la rédaction).

## Décision

Pour les jobs Batch, les étapes appelant un modèle DeepSeek passent au statut `scheduled` en heures pleines et sont reprises par Cloud Scheduler au début de la fenêtre creuse suivante. Les fenêtres sont configurables. Les jobs One Shot s'exécutent immédiatement par défaut.

## Alternatives écartées

- Exécution immédiate toujours : plus simple, environ deux fois plus cher.
- API batch asynchrone d'un fournisseur : spécifique à chaque fournisseur.

## Conséquences

- Économie notable sur les batchs.
- Délai de traitement plus long pour les batchs, accepté.
