/**
 * Couche de données du dépôt (UI-19).
 *
 * **Les octets ne passent jamais par l'API.** `POST /uploads` rend une URL signée en
 * écriture, le fichier y est déposé directement (`putToSignedUrl`, NFR-20), et seule
 * l'`upload_uri` obtenue est ensuite transmise. C'est aussi ce qui permet de déposer un
 * PDF de plusieurs centaines de mégaoctets sans faire passer la requête par Cloud Run.
 *
 * **Le rôle décide de la route**, et il est lu par `GET /me` et non déduit du jeton :
 * un rôle décodé côté client serait une affirmation du client. `POST /requests` pour un
 * `tester`, `POST /jobs` pour un document, `POST /batches` pour plusieurs — ce dernier
 * en **un seul** appel, sans quoi les documents ne partageraient aucun `batch_id` et ni
 * la revue groupée (SEQ-10) ni la liste des lots (SEQ-13) ne les retrouveraient ensemble.
 */

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { putToSignedUrl } from "@/api/artifactFiles";
import { apiClient } from "@/api/client";
import type { components } from "@/api/schema";
import type { IngestionSubmission } from "@/pages/NewIngestion";

type User = components["schemas"]["User"];

/** Les erreurs de l'API portent un code (`{error: {code, message}}`, API-05). */
function fail(error: unknown, fallback: string): never {
  const code = (error as { error?: { code?: string } } | undefined)?.error?.code;
  throw new Error(code ?? fallback);
}

/** Le profil de l'appelant : son rôle décide de ce que l'écran propose (ROLE-02). */
export function useMe() {
  return useQuery<User>({
    queryKey: ["me"],
    queryFn: async () => {
      const { data, error } = await apiClient.GET("/me", {});
      return data ?? fail(error, "PROFILE_UNAVAILABLE");
    },
  });
}

/** Dépose un fichier et renvoie l'`upload_uri` que l'API acceptera (API-03). */
async function upload(file: File): Promise<string> {
  const { data, error } = await apiClient.POST("/uploads", { body: { filename: file.name } });
  const target = data ?? fail(error, "UPLOAD_URL_UNAVAILABLE");
  await putToSignedUrl(target.signed_url, file);
  return target.upload_uri;
}

export type IngestionResult = { kind: IngestionSubmission["kind"]; slugs: string[] };

/**
 * Dépose les fichiers, puis soumet la demande, le job ou le lot.
 *
 * Les téléversements se font en parallèle, la soumission en un appel : c'est l'ordre
 * qu'impose la forme des routes, toutes les trois attendant des `upload_uri` déjà
 * déposées.
 */
export function useSubmitIngestion() {
  const queryClient = useQueryClient();
  return useMutation<IngestionResult, Error, IngestionSubmission>({
    mutationFn: async (submission) => {
      const uris = await Promise.all(submission.files.map(upload));

      if (submission.kind === "request") {
        const { data, error } = await apiClient.POST("/requests", {
          body: {
            upload_uri: uris[0] ?? "",
            // Le texte seul : l'horodatage est posé par le serveur (NFR-32).
            rights_declaration: { text: submission.rightsDeclaration ?? "" },
          },
        });
        const request = data ?? fail(error, "REQUEST_REFUSED");
        return { kind: "request", slugs: [request.id] };
      }

      if (submission.kind === "batch") {
        const { data, error } = await apiClient.POST("/batches", {
          body: {
            items: uris.map((upload_uri, index) => ({
              upload_uri,
              original_filename: submission.files[index]?.name ?? "",
            })),
            preset: submission.preset,
            config: submission.config as Record<string, never>,
            llm_schedule: submission.llmSchedule,
          },
        });
        const created = data ?? fail(error, "BATCH_REFUSED");
        return { kind: "batch", slugs: created.jobs.map((job) => job.slug) };
      }

      const { data, error } = await apiClient.POST("/jobs", {
        body: {
          upload_uri: uris[0] ?? "",
          original_filename: submission.files[0]?.name ?? "",
          preset: submission.preset,
          config: submission.config as Record<string, never>,
          llm_schedule: submission.llmSchedule,
        },
      });
      const job = data ?? fail(error, "JOB_REFUSED");
      return { kind: "job", slugs: [job.slug] };
    },
    onSuccess: (result) => {
      // Un dépôt crée un document, et un lot crée un batch : la bibliothèque et la liste
      // des lots (SEQ-13) sont périmées dès l'écriture.
      void queryClient.invalidateQueries({ queryKey: ["books"] });
      if (result.kind === "batch") {
        void queryClient.invalidateQueries({ queryKey: ["batches"] });
      }
    },
  });
}
