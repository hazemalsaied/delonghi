# ADR-010 — Résumés dans la langue d'origine, traductions pour l'index

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-11-28 |
| Référence | DEC-10 (`SPEC.md` §20) |
| Exigences liées | `GEN-02`, `GEN-18`, `P9-03`, `P11-01`, `P11-05` |

## Contexte

Le futur index doit être multilingue, sans traduire le texte intégral des livres.

## Décision

Les résumés sont rédigés dans la langue principale du document. Une étape distincte traduit titres, TDM, résumés, thèmes et sujets vers les autres langues de {fra, eng, ara}, avec profils de traduction, glossaires et règle de la forme d'origine des entités nommées à leur première occurrence.

## Alternatives écartées

- Résumés directement dans plusieurs langues : coût multiplié et qualité inégale.
- Traduction du texte intégral : coûteuse et inutile pour l'indexation.

## Conséquences

- Index multilingue à faible coût.
- Contrôle automatique du glossaire et de la règle des entités.
