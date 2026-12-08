/**
 * Liste des batchs de l'utilisateur (UI-22 seconde moitié, SEQ-13).
 *
 * Cet écran existe pour une raison précise : rendre un `batch_id` **retrouvable**. Sans
 * lui, l'identifiant d'un lot n'apparaît que dans la réponse de `POST /batches` au
 * lancement (UI-19) et disparaît avec l'écran — la revue groupée serait alors
 * inatteignable, bien que sa route existe.
 *
 * Le décompte des documents en attente est ce qui lui donne son intérêt : SEQ-10 fait
 * attendre chaque document **individuellement**, donc sans ce nombre il faudrait ouvrir
 * chaque lot pour trouver celui qui demande quelque chose.
 */

import { Link } from "react-router-dom";

import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";

type BatchSummary = components["schemas"]["BatchSummary"];

/** La date du lot, dans le fuseau du lecteur ; la valeur brute à défaut. */
function launchedAt(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("fr");
}

export function Batches({ batches }: { batches: BatchSummary[] }) {
  const t = useT();

  return (
    <section className="space-y-4 p-4">
      <Text as="h1" className="text-lg font-semibold">
        {t("batches.title")}
      </Text>

      {batches.length === 0 ? (
        <div data-batches-empty>
          <Text className="text-sm text-muted-foreground">{t("batches.empty")}</Text>
        </div>
      ) : (
        <ul className="space-y-2">
          {batches.map((batch) => (
            <li
              key={batch.batch_id}
              data-batch={batch.batch_id}
              className="flex flex-wrap items-center gap-4 rounded-md border border-border p-3"
            >
              <Link to={`/batches/${batch.batch_id}/review`} className="text-sm hover:underline">
                {t("batches.review")}
              </Link>
              <Text className="text-xs text-muted-foreground">
                {launchedAt(batch.created_at)}
              </Text>
              {/* `Text` ne transmet pas d'attribut arbitraire : les repères `data-*`
                  vivent donc sur des éléments simples, et le texte du document (le nom
                  de fichier) passe par `Text` là où il y en a. */}
              <span data-batch-documents className="text-xs text-muted-foreground">
                {`${t("batches.documents")} ${batch.documents}`}
              </span>
              <span
                data-batch-awaiting
                className={
                  batch.awaiting_validation > 0
                    ? "text-xs font-medium text-amber-700 dark:text-amber-400"
                    : "text-xs text-muted-foreground"
                }
              >
                {`${t("batches.awaiting")} ${batch.awaiting_validation}`}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
