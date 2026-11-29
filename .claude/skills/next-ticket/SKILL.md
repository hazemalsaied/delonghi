---
name: next-ticket
description: Indique le prochain ticket à traiter selon la roadmap et les dépendances.
disable-model-invocation: true
allowed-tools: Read Grep Glob
---

1. Lis `docs/plan/ROADMAP.md` et l'en-tête (`status`, `depends_on`, `phase`) de chaque `docs/tasks/T-*.md`.
2. Liste les tickets `in_progress` (il ne devrait y en avoir qu'un).
3. Liste les tickets `todo` dont toutes les dépendances sont `done`, dans l'ordre de la roadmap.
4. Recommande le premier, avec une phrase sur son objet et son estimation. Ne commence pas le travail.
