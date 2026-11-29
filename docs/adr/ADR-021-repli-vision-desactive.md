# ADR-021 — Repli vision désactivé par défaut

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-21 (`SPEC.md` §20) |
| Exigences liées | `P5-08`, `P5-09` |

## Contexte

Repasser les pages à faible confiance OCR par un modèle de vision améliore la qualité, mais ajoute un coût par page.

## Décision

Le repli vision de P5 est désactivé par défaut (`fallback: none`). Les pages à faible confiance sont marquées et présentées à la revue ; le repli peut être activé par configuration (preset `arabic_scanned`, page par page ou document entier).

## Alternatives écartées

- Repli activé par défaut : meilleure qualité, coût difficile à prévoir.

## Conséquences

- Coût maîtrisé.
- Qualité de l'OCR arabe scanné plus faible par défaut : signalée à l'humain.
