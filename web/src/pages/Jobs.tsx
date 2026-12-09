/**
 * Suivi d'un job (UI-20) : état du document, séquence, statut par étape, heure prévue
 * d'une étape planifiée, relevé, relance et exécution immédiate.
 *
 * **L'état du document et le statut du job ne se confondent pas.** Un job de séquence A
 * au statut `done` laisse le document `awaiting_validation` : l'un dit que la machine a
 * fini, l'autre qu'un humain doit agir. Les mélanger ferait attendre une suite qui ne
 * viendra pas sans validation (SEQ-02), et c'est pourquoi les deux sont affichés côte à
 * côte.
 *
 * **L'heure prévue d'une étape `scheduled` n'est pas un détail.** Sans elle, un job en
 * heures creuses paraît bloqué : rien ne distingue « reprend à 22:00 » de « ne repartira
 * jamais », et l'utilisateur relance une étape qui n'a aucun problème — en repayant les
 * appels de modèle qu'elle avait déjà engagés.
 *
 * **« Journaux » : le relevé du job, et non les journaux de la plateforme.** Le §12
 * n'expose aucune route de journaux, et NFR-40 décrit ceux de Cloud Logging. Ce que
 * `GET /jobs/{job_id}` rend est le relevé lui-même : par étape, son statut, ses
 * horodatages, ses artefacts et son erreur enregistrée (`StepError{code, message,
 * trace}`, STEP-07). C'est ce que l'écran montre ; inventer une route n'aurait rien
 * montré du tout.
 *
 * Les sept statuts d'étape ont chacun leur libellé : `skipped` (désactivée par la
 * configuration) et `failed` sont deux fins d'étape très différentes, et les confondre
 * ferait chercher une panne là où il y a un réglage.
 */

import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";
import { useDocumentStateLabel } from "@/lib/documentState";
import { atLeast } from "@/lib/roles";

type IngestionJob = components["schemas"]["IngestionJob"];
type DocumentState = components["schemas"]["DocumentState"];
type RerunPlanned = components["schemas"]["RerunPlanned"];
type Role = components["schemas"]["Role"];

type JobsProps = {
  job: IngestionJob;
  /** L'état du document (§5.3), `null` s'il n'a pas été chargé. */
  documentState: DocumentState | null;
  /** La dernière relance planifiée, pour dire ce qu'elle a invalidé (STEP-09). */
  rerun: RerunPlanned | null;
  /** SCH-08 : l'exécution immédiate exige le rôle `batch`. Garde distincte de la relance. */
  canRunNow: boolean;
  /** Le rôle de l'appelant, venu de `GET /me` (ROLE-11) ; `undefined` tant qu'il charge. */
  role: Role | undefined;
  /** Le propriétaire du document (`Book.owner_id`), `null` s'il n'a pas pu être lu. */
  ownerId: string | null;
  /** L'identifiant de l'appelant, pour savoir s'il possède le document (ROLE-13). */
  currentUserId: string;
  onRerunStep: (step: string) => void;
  onRunNow: () => void;
};

/** L'horodatage dans le fuseau du lecteur ; la valeur brute à défaut. */
function moment(value: string | null | undefined): string {
  if (value === null || value === undefined) {
    return "";
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("fr");
}

export function Jobs({
  job,
  documentState,
  rerun,
  canRunNow,
  role,
  ownerId,
  currentUserId,
  onRerunStep,
  onRunNow,
}: JobsProps) {
  const t = useT();
  const documentStateLabel = useDocumentStateLabel();
  /**
   * Qui peut relancer une étape (ROLE-10, ROLE-13).
   *
   * `POST /books/{slug}/steps/{step}/rerun` exige le rôle `oneshot` et le document de
   * l'appelant (`owned_book`) ; un `admin` passe outre. Une relance **dépense des appels
   * de modèle** : l'offrir à qui ne peut pas la faire, c'est promettre une dépense qui
   * sera refusée, et sur le document d'un autre, révéler qu'il existe (ROLE-13).
   *
   * Garde distincte de `canRunNow` (SCH-08, rôle `batch`) : avancer l'échéance d'une
   * étape déjà planifiée et relancer une étape ne sont ni la même action ni le même
   * droit, et les confondre donnerait l'une à qui n'a que l'autre.
   *
   * `ownerId` à `null` — document illisible — n'offre rien : le suivi reste affiché,
   * puisque c'est précisément à cela qu'il sert quand un document est bloqué (UI-20),
   * mais sans action dont on ne peut pas vérifier le destinataire.
   *
   * Cette garde n'est pas une garde de sécurité : le rôle vient d'une réponse mise en
   * cache, et c'est le serveur qui décide. Le bandeau d'échec reste affiché s'il refuse.
   */
  const canRerun =
    atLeast(role, "oneshot") && (ownerId === currentUserId || atLeast(role, "admin"));

  // Clés citées et écrites en clair : la garde d'UI-04 lit les appels littéraux à
  // `t("…")`, et un test statique exige un libellé par valeur de `StepStatus` (§5.1).
  const stepStatusLabels: Record<string, string> = {
    "pending": t("jobs.stepStatus.pending"),
    "scheduled": t("jobs.stepStatus.scheduled"),
    "running": t("jobs.stepStatus.running"),
    "review": t("jobs.stepStatus.review"),
    "done": t("jobs.stepStatus.done"),
    "failed": t("jobs.stepStatus.failed"),
    "skipped": t("jobs.stepStatus.skipped"),
  };
  const sequenceLabels: Record<string, string> = {
    "A": t("jobs.sequence.a"),
    "B": t("jobs.sequence.b"),
  };

  const steps = job.steps ?? [];
  const hasScheduled = steps.some((step) => step.status === "scheduled");

  return (
    <section className="space-y-6 p-4">
      <header className="space-y-1">
        <Text as="h1" className="text-lg font-semibold">
          {t("jobs.title")}
        </Text>
        {/* La version est affichée parce que l'état montré à côté est celui du document
            **courant** : pour un job ancien, ce n'est pas la même version (NAM-12). */}
        <Text className="text-xs text-muted-foreground">{`${job.slug} · v${job.version}`}</Text>
      </header>

      <div className="flex flex-wrap items-center gap-4 text-sm">
        {documentState === null ? null : (
          <span data-job-state className="rounded-md border border-border px-2 py-1">
            {`${t("jobs.documentState")} ${documentStateLabel(documentState)}`}
          </span>
        )}
        <span data-job-status={job.status} className="rounded-md border border-border px-2 py-1">
          {`${t("jobs.jobStatus")} ${stepStatusLabels[job.status] ?? job.status}`}
        </span>
        <span data-job-sequence={job.sequence} className="rounded-md border border-border px-2 py-1">
          {`${t("jobs.sequenceLabel")} ${sequenceLabels[job.sequence] ?? job.sequence}`}
        </span>
        <Button
          data-job-run-now
          // La route avance l'échéance des étapes `scheduled` : sans étape planifiée elle
          // n'a rien à avancer, et la commande serait un clic sans effet (SCH-08).
          disabled={!canRunNow || !hasScheduled}
          onClick={onRunNow}
        >
          {t("jobs.runNow")}
        </Button>
      </div>

      {rerun === null ? null : (
        <div className="space-y-1 rounded-md border border-amber-500 p-3">
          <Text className="text-sm">{`${t("jobs.rerunPlanned")} ${rerun.step}`}</Text>
          {/* STEP-09 : relancer P6 remet P7 et P8 à `pending`, donc efface le plan de
              résumés déjà revu. L'utilisateur doit le voir maintenant, et non le
              découvrir au rechargement suivant. */}
          <ul className="flex flex-wrap gap-2 text-xs">
            {rerun.invalidated.map((step) => (
              <li key={step} data-rerun-invalidated={step} className="rounded bg-muted px-1">
                {step}
              </li>
            ))}
          </ul>
        </div>
      )}

      <ul className="space-y-2">
        {steps.map((step) => (
          <li
            key={step.step}
            data-job-step={step.step}
            className="space-y-2 rounded-md border border-border p-3"
          >
            <div className="flex flex-wrap items-center gap-3 text-sm">
              <span className="font-medium">{step.step}</span>
              <span data-step-status={step.step} className="text-muted-foreground">
                {stepStatusLabels[step.status] ?? step.status}
              </span>

              {/* Seulement tant que l'étape attend sa fenêtre : laissée sur une étape
                  `running`, l'heure annoncerait une attente déjà terminée. */}
              {step.status === "scheduled" && step.scheduled_for ? (
                <span data-step-scheduled-for={step.step} className="text-xs text-amber-700 dark:text-amber-400">
                  {`${t("jobs.scheduledFor")} ${moment(step.scheduled_for)}`}
                </span>
              ) : null}

              {step.started_at ? (
                <span data-step-started-at={step.step} className="text-xs text-muted-foreground">
                  {`${t("jobs.startedAt")} ${moment(step.started_at)}`}
                </span>
              ) : null}
              {step.ended_at ? (
                <span data-step-ended-at={step.step} className="text-xs text-muted-foreground">
                  {`${t("jobs.endedAt")} ${moment(step.ended_at)}`}
                </span>
              ) : null}

              {canRerun ? (
                <Button
                  data-step-rerun={step.step}
                  variant="outline"
                  // Relancer une étape `running` la ferait tourner deux fois : la route
                  // planifie la relance sans attendre la fin de l'exécution en cours.
                  disabled={step.status === "running"}
                  onClick={() => onRerunStep(step.step)}
                >
                  {t("jobs.rerun")}
                </Button>
              ) : null}
            </div>

            {(step.artifact_uris ?? []).length === 0 ? null : (
              <ul className="space-y-1 text-xs text-muted-foreground">
                {(step.artifact_uris ?? []).map((uri) => (
                  <li key={uri} data-step-artifact={uri} dir="auto">
                    {uri}
                  </li>
                ))}
              </ul>
            )}

            {step.error === null || step.error === undefined ? null : (
              <div
                data-step-error={step.error.code}
                className="space-y-1 rounded-md border border-destructive p-2 text-xs"
              >
                <Text>{step.error.message}</Text>
                <Text className="text-muted-foreground">{step.error.code}</Text>
                {step.error.trace === null || step.error.trace === undefined ? null : (
                  <details data-step-trace={step.step}>
                    <summary className="cursor-pointer">{t("jobs.trace")}</summary>
                    <pre className="overflow-auto whitespace-pre-wrap">{step.error.trace}</pre>
                  </details>
                )}
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
