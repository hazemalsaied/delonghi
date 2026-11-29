# ADR-015 — Pas d'enjeu RGPD spécifique

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-15 (`SPEC.md` §20) |
| Exigences liées | `GEN-19` |

## Contexte

Projet personnel : seules données personnelles, l'email et le nom issus de la connexion Google.

## Décision

Le projet ne met pas en place de dispositif RGPD spécifique au-delà d'une page de confidentialité minimale. L'envoi de textes à DeepSeek, Vertex AI (us-central1) et Langfuse est accepté.

## Alternatives écartées

- Hébergement strict en Europe de tous les traitements : incompatible avec DEC-03 et DEC-04.

## Conséquences

- Simplicité.
- Décision à réexaminer si le projet devient un service ouvert au public.
