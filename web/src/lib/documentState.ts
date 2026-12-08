/**
 * Libellés des états d'un document (§5.3), en un seul endroit.
 *
 * Écrits **en clair**, une entrée par valeur de `DocumentState` : la garde d'UI-04 lit
 * les appels littéraux à `t("…")`, et une clé construite —
 * ``t(`library.states.${state}`)`` — y échapperait. Une clé manquante ne se verrait alors
 * qu'à l'exécution, sous la forme d'une clé brute affichée à l'utilisateur.
 *
 * Partagé parce que plusieurs écrans montrent le même état : la bibliothèque (UI-11) et
 * la revue groupée d'un batch (UI-22). Deux copies de la même table dériveraient à la
 * première valeur ajoutée au domaine.
 */

import type { components } from "@/api/schema";
import { useT } from "@/i18n";

type DocumentState = components["schemas"]["DocumentState"];

/**
 * `Record<DocumentState, …>` et non `Record<string, …>` : c'est `tsc` qui vérifie alors
 * l'exhaustivité, et un état ajouté au domaine fait échouer la compilation au lieu de
 * s'afficher sans libellé.
 */
export function useDocumentStateLabels(): Record<DocumentState, string> {
  const t = useT();
  return {
    "analysis_pending": t("library.states.analysisPending"),
    "analysis_running": t("library.states.analysisRunning"),
    "awaiting_validation": t("library.states.awaitingValidation"),
    "generation_scheduled": t("library.states.generationScheduled"),
    "generation_running": t("library.states.generationRunning"),
    "completed": t("library.states.completed"),
    "failed": t("library.states.failed"),
  };
}

/**
 * Le libellé d'un état quelconque, le code brut à défaut.
 *
 * Les appelants reçoivent l'état sous forme de chaîne libre — une valeur de filtre, un
 * champ d'une réponse — là où la table est exhaustive. Ce lecteur fait la jonction sans
 * renoncer à l'exhaustivité que `tsc` vérifie au-dessus.
 */
export function useDocumentStateLabel(): (state: string) => string {
  const labels = useDocumentStateLabels();
  return (state) => labels[state as DocumentState] ?? state;
}
