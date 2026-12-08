/**
 * Revue groupée d'un batch (UI-22 seconde moitié, SEQ-10).
 *
 * **Les alertes sont là avant la décision.** SEQ-10 demande une validation groupée
 * « après consultation de leurs alertes » : les alertes de chaque document sont donc
 * rendues au premier affichage, dans sa ligne, à côté de sa case à cocher. Derrière un
 * dépliant ou sur un autre écran, on pourrait cocher et valider tout un lot sans les
 * avoir lues — ce qui est exactement ce que l'exigence évite. Et « aucune alerte » est
 * dit explicitement : une zone vide se confond avec un écran incomplet.
 *
 * **Un seul document non prêt suffirait à faire refuser tout le lot.** La validation
 * groupée est une action unique, et la route vérifie l'état de **tous** les slugs avant
 * d'écrire quoi que ce soit (SEQ-10, SEQ-12). Seuls les documents `awaiting_validation`
 * sont donc sélectionnables ; proposer les autres promettrait une action que l'API
 * refuserait, et refuserait pour les documents valides avec eux.
 *
 * **La sélection est filtrée à chaque affichage** sur les documents encore
 * sélectionnables. Après une validation, la liste est relue et les documents validés
 * passent en `generation_scheduled` : un slug resté coché repartirait dans la validation
 * suivante, qui serait refusée pour tout le lot.
 *
 * La revue groupée ne remplace pas l'examen d'un document : les alertes disent qu'il faut
 * regarder, et seul l'écran de revue d'un document seul — sa table des matières, son
 * plan, ses pages douteuses — permet de le faire. Chaque ligne y mène.
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";
import { useDocumentStateLabel } from "@/lib/documentState";

type BatchView = components["schemas"]["BatchView"];

type BatchReviewProps = {
  batch: BatchView;
  /** Un seul appel, portant tous les slugs cochés (SEQ-10). */
  onValidate: (slugs: string[]) => void;
};

const AWAITING = "awaiting_validation";

export function BatchReview({ batch, onValidate }: BatchReviewProps) {
  const t = useT();
  const stateLabel = useDocumentStateLabel();
  const [selected, setSelected] = useState<string[]>([]);

  const documents = batch.documents;
  const selectable = new Set(
    documents.filter((document) => document.state === AWAITING).map((document) => document.slug),
  );

  // La sélection est **purgée**, et pas seulement filtrée à l'affichage. SEQ-12 autorise
  // `awaiting_validation → analysis_running → awaiting_validation` : corriger la table
  // des matières pendant la revue relance P7 et P8 et remet le document en attente
  // (SEQ-06). Un slug seulement filtré réapparaîtrait coché au retour du document, sans
  // action de personne — alors que ses alertes ont pu changer depuis qu'on les a lues, et
  // que SEQ-10 demande une validation « après consultation de leurs alertes ».
  const stale = selected.filter((slug) => !selectable.has(slug));
  if (stale.length > 0) {
    setSelected(selected.filter((slug) => selectable.has(slug)));
  }

  // Dans l'ordre de la liste : la validation groupée porte les slugs cochés, et l'ordre
  // du lot est plus lisible que l'ordre des clics.
  const effective = documents
    .map((document) => document.slug)
    .filter((slug) => selectable.has(slug) && selected.includes(slug));

  const toggle = (slug: string) =>
    setSelected((previous) =>
      previous.includes(slug) ? previous.filter((item) => item !== slug) : [...previous, slug],
    );

  return (
    <section className="space-y-4 p-4">
      <header className="space-y-1">
        <Text as="h1" className="text-lg font-semibold">
          {t("batchReview.title")}
        </Text>
        <Text className="text-xs text-muted-foreground">{batch.batch_id}</Text>
      </header>

      {selectable.size === 0 ? (
        <div data-batch-awaiting-empty>
          <Text className="text-sm text-muted-foreground">{t("batchReview.noneAwaiting")}</Text>
        </div>
      ) : null}

      <ul className="space-y-3">
        {documents.map((document) => {
          const awaiting = document.state === AWAITING;
          return (
            <li
              key={document.slug}
              data-batch-document={document.slug}
              className="space-y-2 rounded-md border border-border p-3"
            >
              <div className="flex flex-wrap items-center gap-3">
                <input
                  data-batch-select={document.slug}
                  type="checkbox"
                  // Désactivée hors `awaiting_validation` : l'inclure ferait refuser la
                  // validation de tout le lot (SEQ-12).
                  disabled={!awaiting}
                  checked={effective.includes(document.slug)}
                  onChange={() => toggle(document.slug)}
                  aria-label={t("batchReview.select")}
                />
                <Text className="text-sm font-medium">{document.original_filename}</Text>
                <span data-batch-state={document.slug} className="text-xs text-muted-foreground">
                  {stateLabel(document.state)}
                </span>
                <Link
                  data-batch-review={document.slug}
                  to={`/books/${document.slug}/review`}
                  className="text-xs underline"
                >
                  {t("batchReview.openReview")}
                </Link>
              </div>

              {document.alerts.length === 0 ? (
                <div data-alerts-empty>
                  <Text className="text-xs text-muted-foreground">
                    {t("batchReview.noAlert")}
                  </Text>
                </div>
              ) : (
                <ul className="space-y-1">
                  {document.alerts.map((alert) => (
                    <li
                      key={alert.code}
                      data-alert={alert.code}
                      className="rounded-md border border-amber-500 p-2 text-xs"
                    >
                      <Text>{alert.message}</Text>
                      <Text className="text-muted-foreground">{alert.code}</Text>
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
      </ul>

      <Button
        data-batch-validate
        disabled={effective.length === 0}
        onClick={() => onValidate(effective)}
      >
        {t("batchReview.validate")}
      </Button>
    </section>
  );
}
