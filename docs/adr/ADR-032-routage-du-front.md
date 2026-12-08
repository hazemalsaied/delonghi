# ADR-032 — Routage du front avec React Router

| Champ | Valeur |
|-------|--------|
| Statut | Proposée |
| Date | 2026-12-08 |
| Référence | DEC-32 (`SPEC.md` §20) — **à ajouter via `/spec-change`** |
| Exigences liées | `UI-01`, `UI-02`, `UI-10` à `UI-23` |

## Contexte

UI-01 énumère les briques du front — React, TypeScript, Vite, shadcn/ui, TanStack Query
et `pdf.js` — mais ne dit rien du routage. Or le §19 décrit **quatorze écrans** (UI-10 à
UI-23), et T-046 est le premier ticket qui en livre deux : la bibliothèque et le lecteur.

Deux exigences imposent de vraies URL plutôt qu'un simple état local :

- UI-02 héberge le front sur Firebase Hosting en monopage. L'URL d'un lecteur doit être
  partageable et rechargeable, ce qui suppose un chemin (`/books/{slug}`) et la
  réécriture `**` → `/index.html` déjà en place.
- UI-10 (accueil public) et UI-03 (écrans de démonstration accessibles au `viewer`,
  sans appel à l'API) distinguent des zones aux droits et aux sources de données
  différents. Cette séparation se décrit par des routes.

Le projet a déjà tranché par ADR chaque ajout de bibliothèque au périmètre d'un
composant (ADR-028 `rapidfuzz`, ADR-029 `tiktoken`, ADR-030 `lxml`) ; la règle de
`.claude/rules/spec.md` demande un ADR pour toute décision structurante.

## Décision

Le routage du front utilise **`react-router-dom`** (version 7), en mode `BrowserRouter`.

- Les routes sont déclarées en un seul endroit, `web/src/routes.tsx`.
- C'est la couche de routage, et non les écrans, qui charge les données : un écran reste
  une fonction de ses props. C'est ce qui permettra à T-051 d'alimenter les écrans
  accessibles au `viewer` depuis des JSON statiques, sans appel à l'API (UI-03, NFR-03),
  en ne remplaçant que les hooks de `web/src/api/`.
- Routes livrées par T-046 : `/library` (UI-11) et `/books/:slug` (UI-12) ; `/` redirige
  vers `/library`.

## Alternatives écartées

- **Un routeur écrit à la main** (lecture de `location.pathname`, `history.pushState`) :
  tenable pour deux écrans, mais il faudrait réimplémenter les paramètres de route, les
  routes imbriquées, la navigation protégée par rôle (ROLE-10 à ROLE-13) et la
  restauration de défilement pour quatorze écrans. Du code à maintenir sans valeur
  propre au projet.
- **Un routage par état local, sans URL** : contredit UI-02 — une URL de lecteur ne
  serait ni partageable ni rechargeable — et empêcherait de distinguer la vitrine
  publique (UI-10) du reste de l'application.
- **TanStack Router** : cohérent avec TanStack Query, déjà exigé par UI-01, et typé de
  bout en bout. Écarté pour l'instant au profit de l'option la plus répandue et la plus
  documentée, dont les tests de rendu (`MemoryRouter`) sont triviaux. À reconsidérer
  seulement si le typage des routes devient un problème réel.

## Conséquences

- Positives : URL partageables, séparation nette écrans / chargement des données,
  `MemoryRouter` rend les écrans testables sans navigateur.
- Négatives : une dépendance d'exécution de plus dans le bundle du front (≈ 20 kB
  compressés) ; le routeur devient un point de passage obligé pour la navigation par
  rôle, qu'il faudra traiter en T-050.
- À surveiller : React Router change de modèle à chaque version majeure. La version est
  épinglée dans `web/package.json`, et une montée de version majeure doit être traitée
  comme un changement à part entière, pas comme une mise à jour de routine.

## Ce qui reste à faire

Cet ADR est **proposé**, pas accepté : conformément à `.claude/rules/spec.md`, une
décision structurante demande aussi une ligne `DEC-32` au §20 de `SPEC.md`, que seul
l'humain peut faire ajouter via `/spec-change`. Tant que ce n'est pas fait, la
dépendance est livrée et signalée, mais la décision n'est pas formellement actée.
