# ADR-031 — Déclenchement des Cloud Run Jobs par souscription Pub/Sub push

| Champ | Valeur |
|-------|--------|
| Statut | Acceptée |
| Date | 2026-12-07 |
| Référence | DEC-31 (`SPEC.md` §20) |
| Exigences liées | `API-02`, `API-06`, `ARCH-40`, `ARCH-07`, `ARCH-41`, `ARCH-44`, `EVT-01`, `INF-09` |

## Contexte

ADR-007 a décidé que « Pub/Sub transporte les événements » et que le traitement est exécuté par des Cloud Run Jobs, mais n'a pas dit **comment** un message Pub/Sub démarre un Job. Le reste de la chaîne est en place depuis T-043 et T-044 : l'API publie `ingestion.requested` et `generation.requested` (ARCH-40), et les trois points d'entrée du worker lisent les identifiants de jobs à traiter dans `DELONGHI_JOB_IDS`.

Ce chaînon manque, et son absence est bloquante : `infra/modules/pubsub` ne crée que des topics, personne ne positionne `DELONGHI_JOB_IDS`, et aucun document n'est donc traité sans déclenchement manuel (`gcloud run jobs execute --args=…`).

La contrainte structurante est que **Pub/Sub push exige une cible HTTP**, alors qu'un Cloud Run Job n'écoute rien : il s'exécute puis se termine. Un message ne peut donc pas atteindre un Job directement.

Trois options se présentent, dont deux sont crédibles.

## Décision

Une **souscription Pub/Sub push** pointe sur une route dédiée de l'API, authentifiée par le compte de service de la souscription. Cette route n'exécute aucune étape : elle traduit l'événement en un appel `jobs:run` de l'API Cloud Run Admin v2, en passant les identifiants de jobs par `overrides.containerOverrides[].env` (`DELONGHI_JOB_IDS`) et, pour la génération, les `args` du point d'entrée voulu.

Conséquences de forme, pour que la décision soit vérifiable :

- le mécanisme est **le même** que celui que Cloud Scheduler utilise déjà pour la reprise des étapes planifiées (`infra/modules/scheduler`, ARCH-44/SCH-05) : un POST sur `jobs:run` avec des `containerOverrides`. Il n'y a donc qu'un seul motif de déclenchement à comprendre et à maintenir, pas deux ;
- l'abstraction du lancement est un `Protocol` de la couche API, à l'image de `TokenVerifier` (`delonghi.api.auth`), et **non un port du noyau** : le noyau ne lance jamais de job, et un port qu'il n'utilise pas n'aurait pas sa place dans `delonghi.core.ports` (ARCH-20 à ARCH-29) ;
- ARCH-06 reste respectée : démarrer un Job est un appel d'infrastructure asynchrone, pas l'exécution d'une étape dans le cycle de la requête — API-06 le rappelle explicitement ;
- l'authentification de cette route est une **exception à API-02**, qui a dû être amendée pour la nommer : un jeton OIDC Google émis pour le compte de service de la souscription n'est pas un jeton Firebase Authentication, et API-02 interdisait donc le mécanisme tel qu'il était écrit (v1.14.0) ;
- INF-09 reste respectée sans élargissement : le compte de service de l'API porte déjà `roles/run.invoker`, qui couvre `run.jobs.run`. Aucun nouveau rôle n'est accordé.

## Alternatives écartées

- **Eventarc visant directement les Cloud Run Jobs** : plus direct, sans surface HTTP supplémentaire et entièrement en Terraform. Écartée faute de pouvoir vérifier, dans l'environnement de développement, que les Jobs sont une cible Eventarc valide ni quelle forme y prend le passage des overrides ; écrire ce Terraform à l'aveugle exposait à un `terraform apply` en échec, découvert au déploiement. À reconsidérer si cette capacité est confirmée : elle supprimerait la route de déclenchement et le détour par l'API.
- **Cloud Workflows** orchestrant les Jobs : déjà écartée par ADR-007 comme candidat V2.
- **Interrogation périodique (`polling`) par Cloud Scheduler** : simple et sans Pub/Sub, mais ajoute une latence égale au pas de scrutation et consomme des exécutions à vide, contre l'esprit de NFR-01 (budget) et de INF-05 (rien ne tourne hors usage).

## Conséquences

- La chaîne ARCH-40 → ARCH-07 se ferme : une ingestion publiée est traitée sans intervention.
- Un seul motif de déclenchement (`jobs:run` + overrides) sert Pub/Sub et Cloud Scheduler.
- Aucun nouveau rôle IAM, aucun nouveau port du noyau.
- **À surveiller** : la route de déclenchement devient une surface publique de l'API, à n'ouvrir qu'au compte de service de la souscription — c'est le point à vérifier en revue et à tester. Pub/Sub réessaie en cas d'échec, donc le déclenchement doit être idempotent : relancer un job déjà terminé ne doit pas dupliquer le travail (STEP-03 garantit l'idempotence des étapes, mais le lancement lui-même doit l'être aussi).
- La forme exacte du corps `overrides` de l'API Cloud Run v2 reste à confirmer sur une exécution réelle, comme pour la tâche Scheduler (voir `infra/README.md`).
