/**
 * Couche de données du suivi d'un job (UI-20).
 *
 * **Ce qu'une relance invalide.** `POST /books/{slug}/steps/{step}/rerun` remet les
 * étapes qui dépendent de celle relancée à `pending` (STEP-09) : le job affiché est donc
 * périmé dès la réponse, et le document avec lui — un plan de résumés déjà revu peut
 * avoir été effacé. La réponse `RerunPlanned` est conservée pour que l'écran puisse dire
 * ce qui a été invalidé, au lieu de le laisser découvrir au rechargement suivant.
 *
 * **L'exécution immédiate ne lance rien** : elle ramène l'échéance des étapes
 * `scheduled` à maintenant, et c'est le worker qui les exécute (SCH-08, ARCH-06). Le job
 * renvoyé porte les nouvelles échéances.
 *
 * **Découvrabilité du job d'un document (SEQ-16).** `useBookJobs` est ce qui rend
 * `GET /jobs/{job_id}` atteignable depuis la fiche : sans lui, le `job_id` n'existait
 * que dans la réponse du lancement (`POST /jobs`), perdue dès que l'écran était quitté.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { apiClient } from "@/api/client";
import type { components } from "@/api/schema";

type IngestionJob = components["schemas"]["IngestionJob"];
type RerunPlanned = components["schemas"]["RerunPlanned"];

/** Les erreurs de l'API portent un code (`{error: {code, message}}`, API-05). */
function fail(error: unknown, fallback: string): never {
  const code = (error as { error?: { code?: string } } | undefined)?.error?.code;
  throw new Error(code ?? fallback);
}

export function useJob(jobId: string) {
  return useQuery<IngestionJob>({
    queryKey: ["jobs", jobId],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/jobs/{job_id}", {
        params: { path: { job_id: jobId } },
      });
      return data ?? fail(error, "JOB_NOT_FOUND");
    },
  });
}

/** Les jobs d'un document, du plus récent au plus ancien (SEQ-16). */
export function useBookJobs(slug: string) {
  return useQuery<IngestionJob[]>({
    queryKey: ["books", slug, "jobs"],
    enabled: slug !== "",
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/books/{slug}/jobs", {
        params: { path: { slug } },
      });
      return data ?? fail(error, "DOCUMENT_NOT_FOUND");
    },
  });
}

export function useRerunStep(slug: string, jobId: string) {
  const queryClient = useQueryClient();
  return useMutation<RerunPlanned, Error, string>({
    mutationFn: async (step) => {
      const { data, error } = await apiClient.POST("/books/{slug}/steps/{step}/rerun", {
        params: { path: { slug, step } },
      });
      return data ?? fail(error, "RERUN_REFUSED");
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["jobs", jobId] });
      // Les étapes en aval repassent `pending` : le document, sa TDM et son plan ne sont
      // plus ceux que l'écran a lus (STEP-09).
      void queryClient.invalidateQueries({ queryKey: ["books", slug] });
    },
  });
}

export function useRunNow(jobId: string) {
  const queryClient = useQueryClient();
  return useMutation<IngestionJob, Error, void>({
    mutationFn: async () => {
      const { data, error } = await apiClient.POST("/jobs/{job_id}/run-now", {
        params: { path: { job_id: jobId } },
      });
      return data ?? fail(error, "RUN_NOW_REFUSED");
    },
    onSuccess: (job) => {
      queryClient.setQueryData(["jobs", jobId], job);
      void queryClient.invalidateQueries({ queryKey: ["jobs", jobId] });
    },
  });
}
