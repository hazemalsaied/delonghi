# Delonghi

> Nom de code. Pipeline d'ingestion de livres et documents PDF, en français, anglais et arabe.

Delonghi transforme un PDF en données structurées : couverture, métadonnées explicites et thématiques, table des matières vérifiée, structure hiérarchique, contenu (avec notes, images, tableaux et figures), résumés dans la langue du livre, traductions pour l'indexation, chunks et exports (JSON, JSONL, Markdown, XML TEI). Chaque appel à un modèle est tracé et chiffré.

Le pipeline tourne en ligne de commande sur un poste local, et sur Google Cloud (API FastAPI, Cloud Run Jobs, interface React). Une validation humaine sépare l'analyse du document (séquence A) de la génération des résumés et des exports (séquence B).

**État** : en cours de développement. Démonstration en ligne : *à venir*.

## Documentation

| Document | Contenu |
|----------|---------|
| [`SPEC.md`](SPEC.md) | Spécification de référence (exigences identifiées) |
| [`docs/design/`](docs/design/) | Explication des choix de conception |
| [`docs/adr/`](docs/adr/) | Décisions d'architecture |
| [`docs/plan/ROADMAP.md`](docs/plan/ROADMAP.md) | Phases et tickets |
| [`docs/tasks/`](docs/tasks/) | Tickets de développement |
| [`docs/TRACEABILITY.md`](docs/TRACEABILITY.md) | Matrice exigences ↔ tickets ↔ tests |

## Développement

Le projet suit une démarche de **spec-driven development** avec [Claude Code](https://code.claude.com/docs). La configuration se trouve dans [`CLAUDE.md`](CLAUDE.md) et [`.claude/`](.claude/) :

- `/next-ticket` : prochain ticket à traiter ;
- `/implement-ticket T-NNN` : implémentation d'un ticket en TDD ;
- `/trace` : état de la couverture des exigences ;
- `/spec-change` : procédure de modification de la spécification.

Prérequis : Python 3.12, [uv](https://docs.astral.sh/uv/), Tesseract (langues `fra`, `eng`, `ara`), `jq` (hooks de Claude Code), Node.js 22 (front), Docker.

```bash
uv sync
cp .env.example .env     # renseigner les clés
uv run pytest
uv run delonghi --help
```

*(Les commandes ci-dessus seront disponibles à partir du ticket T-001.)*
