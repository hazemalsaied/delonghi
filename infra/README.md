# Infrastructure GCP (INF-01)

Toute l'infrastructure GCP est décrite ici en Terraform : Cloud Storage, Firestore,
Pub/Sub, Cloud Run (service `api`), deux Cloud Run Jobs (`worker-analysis`,
`worker-generation`, ARCH-41), Cloud Scheduler,
Secret Manager, Artifact Registry, Firebase Hosting et Firebase Authentication,
budget et alertes (INF-02).

**Règle absolue : Claude Code ne lance jamais `terraform apply` ni `terraform
destroy`.** Seul l'humain applique, après avoir relu le plan (`.claude/rules/infra.md`).

## Structure

```
infra/
├── main.tf              # providers, activation des API, appel des modules
├── variables.tf          # variables racine (project_id, region, images…)
├── outputs.tf            # URL de l'API, noms des buckets, topics…
├── example.tfvars        # exemple de valeurs, à copier en terraform.tfvars (ignoré par git)
└── modules/
    ├── iam/               # comptes de service, rôles minimaux (INF-09)
    ├── storage/           # buckets `runs` et exports de démo (ADR-006, NFR-21)
    ├── firestore/          # base Firestore native + règles de sécurité (ADR-006, NFR-21)
    ├── pubsub/             # topics des événements de §15 (INF-02)
    ├── artifact_registry/  # dépôt d'images Docker (INF-04)
    ├── secrets/            # conteneurs Secret Manager, sans valeur (CFG-06)
    ├── run/                # service Cloud Run `api` + 2 Cloud Run Jobs worker (ADR-007, ARCH-41)
    ├── scheduler/          # reprise des étapes planifiées (SCH-05)
    ├── firebase/           # Firebase Hosting (UI-02)
    └── budget/             # budget et alertes 50/80/100 % (NFR-01, NFR-02)
```

## Procédure d'application manuelle

1. Installer [Terraform](https://developer.hashicorp.com/terraform/install) ≥ 1.6 et
   s'authentifier (`gcloud auth application-default login`).
2. `cd infra && cp example.tfvars terraform.tfvars`, puis renseigner les vraies
   valeurs (`project_id`, `billing_account_id`, noms de buckets, images…).
   `terraform.tfvars` est ignoré par git : ne jamais le committer.
3. `terraform init`
4. `terraform fmt -check` et `terraform validate` : doivent passer sans erreur
   avant toute revue de plan.
5. `terraform plan -out=plan.tfplan` : relire **chaque** ressource créée/modifiée/
   détruite. Vérifier en particulier :
   - toutes les ressources de INF-02 sont présentes ;
   - la région de chaque ressource est `europe-west1` ou `europe-west9` (INF-03) ;
   - `min-instances = 0` pour le service `api` (INF-05) ;
   - chacun des deux Cloud Run Jobs worker (`worker-analysis`, `worker-generation`,
     ARCH-41) a au moins 4 Gio de mémoire (INF-06) ;
   - trois comptes de service distincts (`api`, `worker`, `scheduler`), chacun avec
     des rôles minimaux, jamais `roles/editor` ni `roles/owner` (INF-09) ;
   - le budget est de 20 € avec des règles de seuil à 50 %, 80 % et 100 % (NFR-02).
6. **L'humain**, et lui seul, exécute `terraform apply plan.tfplan`.
7. Après application : définir les valeurs réelles des secrets (`deepseek-api-key`,
   `langfuse-public-key`, `langfuse-secret-key`) via la console ou
   `gcloud secrets versions add <secret> --data-file=-` — jamais via Terraform
   (CFG-06, les valeurs ne doivent jamais transiter par l'état Terraform).
8. Activer manuellement les méthodes de connexion Firebase Authentication souhaitées
   dans la console Firebase : le support Terraform des fournisseurs d'authentification
   Identity Platform est limité et n'est pas couvert par ce module.

## Limite connue, non vérifiée localement

Le binaire `terraform` n'est pas disponible dans l'environnement où ces fichiers ont
été écrits : `terraform fmt -check` et `terraform validate` n'ont **pas** pu être
exécutés avant la revue. Les fichiers ont été écrits avec le plus grand soin
(syntaxe HCL, schémas des ressources du fournisseur `google`/`google-beta` version
`~> 5.0`), mais **la première chose à faire avant toute revue de plan est de lancer
`terraform fmt -check` et `terraform validate` soi-même** (étape 4 ci-dessus) : ce
sont les véritables garants de la conformité de ce module, pas une simple relecture.
Points précis signalés en revue, à vérifier explicitement avant application :
- l'URL exacte de l'API Cloud Run invoquée par Cloud Scheduler
  (`modules/scheduler/main.tf`), contre la documentation GCP en vigueur ;
- que `roles/run.invoker` (accordé au compte de service `api`,
  `modules/iam/main.tf`) couvre bien le déclenchement d'une exécution de Cloud Run
  Job (`run.jobs.run`), pas seulement l'invocation HTTP d'un service.

Ajoutés par T-055 (déclenchement Pub/Sub, ADR-031), et non vérifiés contre une API
réelle non plus :

- la **forme du corps de surcharge** de `POST .../jobs/{job}:run` —
  `{"overrides": {"containerOverrides": [{"args": [...], "env": [{"name", "value"}]}]}}` —
  utilisée à deux endroits qui doivent rester cohérents : la tâche Cloud Scheduler
  (`modules/scheduler/main.tf`) et l'adaptateur
  `delonghi.adapters.gcp.jobs.CloudRunJobLauncher` ;
- le fait que `google_pubsub_subscription.push_config.oidc_token.audience` soit bien
  l'audience que reçoit la route (`modules/pubsub/main.tf`). L'audience est une
  **constante** (`var.trigger_audience`) et non l'URL du service, parce qu'un service
  Cloud Run ne peut pas se référencer lui-même en Terraform ; les deux côtés doivent
  donc porter la même valeur, ce que `tests/unit/test_infra.py` vérifie textuellement ;
- que la liaison `roles/run.invoker` **limitée au service** `api`
  (`google_cloud_run_v2_service_iam_member`, `modules/pubsub/main.tf`) suffise au
  pousseur Pub/Sub, sans rôle au niveau du projet (INF-09).

Rappel : `modules/pubsub` ne crée de souscription que pour `ingestion.requested` et
`generation.requested`. Les cinq autres topics du §15 restent sans consommateur —
c'est voulu, ce sont des événements d'observation.

**Précision sur ADR-031 et INF-09.** L'ADR affirme qu'« aucun nouveau rôle n'est
accordé », en raisonnant sur le compte de service de l'API (qui porte déjà
`roles/run.invoker`). L'implémentation ajoute en réalité un compte de service
`delonghi-pubsub-pusher` (`modules/iam`) et une liaison `roles/run.invoker`
**limitée au service** `api` (`google_cloud_run_v2_service_iam_member`, dans
`modules/pubsub`) : c'est Pub/Sub, et non l'API, qui appelle la route de
déclenchement. Le choix reste conforme à l'esprit de INF-09 — moindre privilège, et
aucune liaison au niveau du projet — mais il contredit la lettre de l'ADR, qu'on ne
réécrit pas une fois acceptée. À garder en tête en relisant le plan : ce compte et
cette liaison sont attendus.

## Estimation de coût (NFR-01)

Objectif : rester sous 20 €/mois en usage nominal (hors pic d'usage volontaire).

| Ressource | Coût nominal estimé |
|-----------|----------------------|
| Cloud Run `api` (`min-instances = 0`, faible trafic démo) | ~0–1 € (niveau gratuit généreux) |
| Cloud Run Jobs `worker-analysis`/`worker-generation` (quelques exécutions/jour chacun, 4 Gio, quelques minutes à quelques dizaines de minutes) | ~1–3 € |
| Cloud Storage (deux buckets, quelques Gio) | < 1 € |
| Firestore (niveau gratuit : 1 Gio stocké, 50 000 lectures/jour) | 0 € en usage nominal |
| Pub/Sub (faible volume de messages) | 0 € (niveau gratuit) |
| Cloud Scheduler (quelques déclenchements/jour) | 0 € (3 jobs gratuits par projet) |
| Secret Manager (3 secrets, peu d'accès) | < 1 € |
| Artifact Registry (quelques images, quelques Gio) | < 1 € |
| Firebase Hosting (niveau gratuit, trafic démo) | 0 € |
| **Coût total estimé** | **≈ 3 à 7 €/mois** |

Le registre de consommation interne (`UsageLedger`, USE-01) et les coûts des appels
aux modèles (DeepSeek, Vertex AI) sont suivis séparément, hors de ce budget
d'infrastructure — voir `config/pricing.yaml` et `docs/design/` pour l'estimation du
coût des modèles. Cette estimation d'infrastructure laisse une marge confortable
sous les 20 €/mois pour absorber cette part variable.
