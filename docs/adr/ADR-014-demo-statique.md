# ADR-014 — Démonstration statique sur Firebase Hosting

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-14 (`SPEC.md` §20) |
| Exigences liées | `UI-03`, `NFR-03`, `NFR-10` |

## Contexte

Le lien du projet figurera sur un CV. La démo doit s'afficher instantanément, sans compte, sans coût et sans dépendre de l'état de l'API.

## Décision

Les données des documents de démonstration sont pré-générées en JSON statiques, servis par Firebase Hosting. Les écrans du rôle `viewer` n'appellent jamais l'API.

## Alternatives écartées

- Démo servie par l'API : démarrage à froid, coût par visite, dépendance au quota LLM.

## Conséquences

- Affichage immédiat et coût nul.
- Une étape de publication de la démo à maintenir.
