---
name: spec-change
description: Procédure pour proposer puis appliquer une modification de SPEC.md (version, historique, ADR, traçabilité). À utiliser quand une exigence doit être ajoutée, modifiée ou supprimée.
argument-hint: "[description du changement]"
disable-model-invocation: true
---

Changement demandé : $ARGUMENTS

## 1. Analyser (sans rien modifier)

1. Identifie les exigences concernées dans `SPEC.md` (identifiants), et les ADR, tickets et tests qui les citent (`grep -rn "<ID>" docs tests src`).
2. Détecte les conflits avec d'autres exigences ou décisions.
3. Détermine le type de version (§0.3) : majeure (contrat de données, CLI ou API incompatible), mineure (ajout), corrective (clarification).
4. Présente à l'humain : le texte actuel, le texte proposé, les impacts (tickets, tests, schémas), les conflits, le numéro de version. **Attends sa validation.**

## 2. Appliquer (après validation)

5. Modifie `SPEC.md` :
   - nouvelles exigences : nouvel identifiant à la suite du domaine, jamais un identifiant supprimé ;
   - suppression : remplacer le texte par « *Supprimée en vX.Y.Z.* » ;
   - version dans l'en-tête et ligne dans l'historique (§22).
6. Si c'est une décision structurante : crée `docs/adr/ADR-NNN-titre.md` depuis `docs/adr/TEMPLATE.md`, ajoute la ligne DEC au §20. Marque l'éventuel ADR remplacé.
7. Mets à jour les tickets impactés (ou crée-en un nouveau si le périmètre change).
8. `uv run python scripts/trace.py --check` et signale les exigences devenues non couvertes.
9. Commit : `spec: <résumé> (vX.Y.Z)`.
