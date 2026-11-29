# ADR-012 — Slug ASCII translittéré avec suffixe de hash

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-12 (`SPEC.md` §20) |
| Exigences liées | `NAM-01`, `NAM-03`, `NAM-05` |

## Contexte

Les artefacts doivent être rangés sous un nom lisible en ligne de commande, alors que les titres contiennent de l'arabe et des accents. La translittération de l'arabe perd de l'information.

## Décision

Chaque document reçoit un slug `{base}-{h8}` : titre ou nom de fichier translittéré en ASCII (`anyascii`), normalisé, tronqué à 60 caractères, suivi des 8 premiers caractères hexadécimaux du SHA-256. Le slug ne change jamais.

## Alternatives écartées

- UUID seul : unique mais illisible.
- Translittération savante (ISO 233, ALA-LC) : produit des caractères non ASCII.

## Conséquences

- Chemins lisibles et uniques.
- Détection des doublons par le hash.
