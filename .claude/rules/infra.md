---
paths:
  - "infra/**/*"
  - "Dockerfile*"
  - ".github/workflows/**/*"
---

# Règles d'infrastructure

- Toute ressource GCP est décrite en Terraform dans `infra/` (INF-01). Aucune ressource créée à la main ou par `gcloud` dans un script.
- Ne jamais lancer `terraform apply`, `terraform destroy` ni `gcloud … deploy` : préparer le plan (`terraform plan`) et laisser l'humain appliquer.
- Région `europe-west1` (ou `europe-west9`) pour tout, sauf les modèles gérés de Vertex AI en région `global` (INF-03, ADR-023).
- Images distinctes : `api` (légère, sans Docling ni Tesseract) et `worker` (Docling, Tesseract `fra`/`eng`/`ara`, modèles Docling embarqués au build) (INF-04, P5-12).
- Comptes de service au moindre privilège (INF-09). Secrets dans Secret Manager (CFG-06).
- Garde-fous budgétaires : alertes à 50 %, 80 % et 100 % de 20 € (NFR-02), `min-instances = 0` pour l'API (INF-05).
