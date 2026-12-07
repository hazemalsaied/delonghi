"""Tests statiques de l'infrastructure Terraform (INF-01 à INF-09, NFR-01, NFR-02).

Le binaire `terraform` n'est pas disponible dans cet environnement : ces tests
n'exécutent ni `terraform fmt`, ni `terraform validate`, ni aucun `plan`. Ils
vérifient par inspection textuelle des fichiers `.tf` que les exigences
structurelles du ticket sont respectées (régions, mémoire, comptes de service,
seuils de budget...) — une garde-fou rapide, pas un remplacement de
`terraform fmt -check`/`terraform validate` (voir `infra/README.md`), qui restent
la vérification de référence avant toute revue de plan humaine.
"""

from __future__ import annotations

from pathlib import Path

INFRA_DIR = Path(__file__).resolve().parents[2] / "infra"


def _read(*parts: str) -> str:
    return (INFRA_DIR / Path(*parts)).read_text(encoding="utf-8")


def test_root_module_declares_the_google_provider_in_infra_directory() -> None:
    """Vérifie INF-01 : l'infrastructure GCP est décrite en Terraform dans `infra/`
    (fournisseur `google` déclaré dans `infra/main.tf`)."""
    content = _read("main.tf")
    assert 'source  = "hashicorp/google"' in content


def test_every_region_variable_is_constrained_to_europe_west1_or_9() -> None:
    """Vérifie INF-03 : la variable `region` racine n'accepte que europe-west1/9."""
    content = _read("variables.tf")
    assert 'contains(["europe-west1", "europe-west9"], var.region)' in content


def test_api_service_has_zero_minimum_instances() -> None:
    """Vérifie INF-05 : le service Cloud Run `api` a `min_instance_count = 0`."""
    content = _read("modules", "run", "main.tf")
    assert "min_instance_count = 0" in content


def test_worker_runs_as_two_distinct_cloud_run_jobs() -> None:
    """Vérifie ARCH-41 : le worker tourne sous forme de deux Cloud Run
    Jobs distincts, analysis et generation, pas un seul job générique."""
    content = _read("modules", "run", "main.tf")
    assert 'for_each = toset(["analysis", "generation"])' in content
    assert 'name     = "delonghi-worker-${each.value}"' in content


def test_scheduler_targets_the_generation_job_only() -> None:
    """Vérifie SCH-05/ARCH-44 : Cloud Scheduler ne reprend que le job
    `worker-generation` (séquence B), jamais `worker-analysis`."""
    main_content = _read("main.tf")
    assert (
        'worker_generation_job_name      = module.run.worker_job_names["generation"]'
        in main_content
    )
    scheduler_content = _read("modules", "scheduler", "main.tf")
    assert "var.worker_generation_job_name" in scheduler_content
    assert "worker_analysis" not in scheduler_content


def test_worker_memory_variable_requires_at_least_four_gi() -> None:
    """Vérifie INF-06 : la variable `worker_memory` impose au moins 4 Gio."""
    content = _read("variables.tf")
    assert "worker_memory must be at least 4Gi" in content
    assert 'default     = "4Gi"' in content


def test_three_distinct_service_accounts_with_no_project_wide_role() -> None:
    """Vérifie INF-09 : trois comptes de service distincts (api, worker,
    scheduler), aucun rôle `roles/editor` ni `roles/owner`."""
    content = _read("modules", "iam", "main.tf")
    for account_id in ("delonghi-api", "delonghi-worker", "delonghi-scheduler"):
        assert f'account_id   = "{account_id}"' in content
    assert "roles/editor" not in content


def test_every_iam_role_granted_is_within_a_minimal_allowlist() -> None:
    """Vérifie INF-09 (moindre privilège) : seuls des rôles explicitement attendus
    sont accordés — un rôle large comme `roles/run.developer` ou `roles/editor`
    casserait ce test, pas seulement les deux rôles projet les plus évidents."""
    import re

    content = _read("modules", "iam", "main.tf")
    allowed_roles = {
        "roles/datastore.user",
        "roles/storage.objectAdmin",
        "roles/pubsub.publisher",
        "roles/run.invoker",
        "roles/secretmanager.secretAccessor",
    }
    granted_roles = set(re.findall(r'role\s*=\s*"([^"]+)"', content))
    assert granted_roles, "no role grant found in the iam module"
    assert granted_roles <= allowed_roles
    assert "roles/owner" not in content


def test_budget_has_three_threshold_rules_at_fifty_eighty_hundred_percent() -> None:
    """Vérifie NFR-02 : alertes budgétaires à 50 %, 80 % et 100 %."""
    content = _read("modules", "budget", "main.tf")
    for pct in ("0.5", "0.8", "1.0"):
        assert f"threshold_percent = {pct}" in content


def test_budget_default_amount_is_twenty_eur() -> None:
    """Vérifie NFR-01 : le budget mensuel par défaut est 20 €."""
    content = _read("variables.tf")
    assert "budget_amount_eur" in content
    assert "default     = 20" in content


def test_budget_filter_uses_the_project_number_not_the_project_id() -> None:
    """Vérifie NFR-01/NFR-02 : le filtre du budget cible le NUMÉRO de projet
    (résolu via `data.google_project`), pas directement `var.project_id` (un id
    textuel, que l'API Cloud Billing Budgets n'accepte pas pour ce filtre)."""
    content = _read("modules", "budget", "main.tf")
    assert "data.google_project.this.number" in content
    assert 'projects = ["projects/${var.project_id}"]' not in content


def test_firebase_module_configures_identity_platform() -> None:
    """Vérifie INF-02 : Firebase Authentication a bien une ressource Terraform
    propre (`google_identity_platform_config`), pas seulement l'activation de
    l'API `identitytoolkit.googleapis.com`."""
    content = _read("modules", "firebase", "main.tf")
    assert "google_identity_platform_config" in content


def test_demo_bucket_is_the_only_public_resource() -> None:
    """Vérifie NFR-21 (via INF-02) : seul le bucket de démo est accessible à
    `allUsers`, le bucket `runs` ne l'est jamais."""
    content = _read("modules", "storage", "main.tf")
    assert content.count('member = "allUsers"') == 1


def test_firestore_rules_deny_all_direct_client_access() -> None:
    """Vérifie NFR-21 : les règles Firestore interdisent tout accès client direct."""
    rules = _read("modules", "firestore", "firestore.rules")
    assert "allow read, write: if false;" in rules


def test_main_declares_every_inf_02_resource_category() -> None:
    """Vérifie INF-02 : chaque catégorie de ressource listée par l'exigence a un
    module correspondant appelé depuis la racine."""
    content = _read("main.tf")
    for module_name in (
        "iam",
        "storage",
        "firestore",
        "pubsub",
        "artifact_registry",
        "secrets",
        "run",
        "scheduler",
        "firebase",
        "budget",
    ):
        assert f'module "{module_name}"' in content


def test_pubsub_topics_cover_every_event_of_spec_section_15() -> None:
    """Vérifie INF-02 : un topic par événement de `SPEC.md` §15."""
    content = _read("modules", "pubsub", "main.tf")
    for topic in (
        "ingestion-requested",
        "step-completed",
        "analysis-completed",
        "analysis-validated",
        "generation-requested",
        "book-ingested",
        "book-updated",
    ):
        assert f'"{topic}"' in content


def test_api_and_worker_images_are_distinct_variables() -> None:
    """Vérifie INF-04 : l'image `api` et l'image `worker` sont deux variables
    distinctes (jamais la même image pour les deux services)."""
    content = _read("variables.tf")
    assert 'variable "api_image"' in content
    assert 'variable "worker_image"' in content


def test_secrets_never_carry_a_value_in_terraform() -> None:
    """Vérifie CFG-06 : les secrets sont des conteneurs vides, sans
    `secret_data` ni version créée par Terraform."""
    content = _read("modules", "secrets", "main.tf")
    assert "secret_data" not in content
    assert "google_secret_manager_secret_version" not in content


def test_api_image_never_bundles_docling_or_tesseract() -> None:
    """Vérifie INF-04 : rien dans la définition Terraform du service `api` ne
    référence Docling ni Tesseract (qui restent réservés à l'image `worker`)."""
    content = _read("modules", "run", "main.tf").lower()
    api_section = content.split("google_cloud_run_v2_job")[0]
    assert "docling" not in api_section
    assert "tesseract" not in api_section


def test_each_worker_job_selects_its_own_entry_point() -> None:
    """Vérifie ARCH-41 : chaque Cloud Run Job passe le module qu'il doit exécuter.

    `Dockerfile.worker` a pour `ENTRYPOINT` `python -m` et pour `CMD` l'analyse : sans
    `args` explicites, le job `worker-generation` exécuterait la séquence A.
    """
    content = _read("modules", "run", "main.tf")
    assert 'args = ["delonghi.worker.${each.value}"]' in content
    assert "WORKER_ENTRYPOINT" not in content


def test_the_scheduler_overrides_the_args_to_run_the_resume_module() -> None:
    """Vérifie ARCH-44, SCH-05 : la tâche Scheduler exécute `delonghi.worker.resume`.

    Elle cible le job `worker-generation`, dont les `args` lancent la séquence B :
    sans surcharge, la reprise relancerait l'analyse.
    """
    content = _read("modules", "scheduler", "main.tf")
    assert '"delonghi.worker.resume"' in content
    assert "containerOverrides" in content


def test_the_containers_receive_the_environment_variables_the_code_requires() -> None:
    """Vérifie ARCH-07, CFG-01 : les noms de variables sont ceux que lit `gcp_runtime`.

    `GOOGLE_CLOUD_PROJECT` et `DELONGHI_RUNS_BUCKET` sont obligatoires (sinon
    `ConfigError` au démarrage), et `DELONGHI_PRICING` conditionne SCH-03 : sans
    grille tarifaire, aucun job `off_peak` n'est jamais reporté.
    """
    content = _read("modules", "run", "main.tf")
    for name in (
        "GOOGLE_CLOUD_PROJECT",
        "DELONGHI_RUNS_BUCKET",
        "DELONGHI_CONFIG",
        "DELONGHI_PRICING",
    ):
        assert f'name  = "{name}"' in content, name
    assert 'name  = "RUNS_BUCKET"' not in content
    assert 'name  = "DELONGHI_PRESETS_DIR"' in content


def test_the_model_secrets_are_injected_by_reference_only() -> None:
    """Vérifie CFG-06 : les conteneurs reçoivent une référence Secret Manager, jamais une valeur."""
    content = _read("modules", "run", "main.tf")
    assert "secret_key_ref" in content
    assert "model_secret_ids" in content
    assert "secret_data" not in content
