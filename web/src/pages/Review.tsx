/**
 * Revue et validation d'un document (UI-22), pour un document seul.
 *
 * C'est le seul écran où une personne décide : la séquence B ne démarre pas avant la
 * validation humaine de la TDM vérifiée et du plan (SEQ-02). Tout ce qui permet de
 * décider est donc réuni ici — les alertes de qualité qui ont rendu la revue obligatoire
 * (SEQ-09), le type du document, les métadonnées, la table des matières, le plan, et les
 * pages que P5 a mal lues.
 *
 * **Les pages à faible confiance sont dessinées depuis le PDF original.** Aucune étape ne
 * rend l'image d'une page quelconque : P1 ne fait des vignettes que des premières et
 * dernières pages (P1-01, P1-02), P4 des pages de TDM, P2 de la couverture. Chercher un
 * fichier pré-calculé pour la page 412 n'afficherait rien ; `PdfPane` la dessine avec
 * `pdf.js`, ce qui donne en plus l'original et non une image rééchantillonnée.
 *
 * **Deux temps, et non un seul.** Une correction de la TDM ou du type part immédiatement :
 * elle relance des étapes et laisse le document en revue (SEQ-06). Seule « Valider et
 * lancer la génération » décide. Grouper les deux ferait valider un plan construit sur
 * l'ancienne table.
 *
 * `changed` emploie le vocabulaire du noyau — `toc`, `summary_plan`, `document_kind` —
 * que la route fusionne avec ce que les corrections ont déjà inscrit (SEQ-05).
 *
 * La seconde moitié d'UI-22 — liste des documents en attente d'un batch, sélection
 * multiple et validation groupée (SEQ-10) — est le ticket T-060 : aucune route du §12 ne
 * permet aujourd'hui de lister les documents d'un batch.
 */

import { useState } from "react";

import type { components } from "@/api/schema";
import { PlanEditor } from "@/components/plan/PlanEditor";
import { PdfPane } from "@/components/reader/PdfPane";
import { Text } from "@/components/Text";
import { TocEditor } from "@/components/toc/TocEditor";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";

type Book = components["schemas"]["Book"];
type DocumentKind = components["schemas"]["DocumentKind"];
type PlanInput = components["schemas"]["PlanInput"];
type SummaryPlan = components["schemas"]["SummaryPlan"];
type TocEntryInput = components["schemas"]["TocEntryInput"];
type TocView = components["schemas"]["TocView"];

type ReviewProps = {
  book: Book;
  toc: TocView;
  plan: SummaryPlan | null;
  /** Le refus du serveur sur le plan (`INVALID_SUMMARY_PLAN`), montré au contact de
   * l'édition et non seulement dans une bannière générique (API-05, P8-05). */
  planError?: Error | null;
  /** Les pages que P5 a marquées `low_confidence` (P5-08, `GET /review`). */
  lowConfidencePages: number[];
  pdfUrl?: string;
  onSaveToc: (entries: TocEntryInput[]) => void;
  onSavePlan: (plan: PlanInput) => void;
  onChangeKind: (kind: DocumentKind) => void;
  onValidate: (changed: string[]) => void;
};

/** Le vocabulaire de `Validation.changed`, tel que `core.review_edits` l'inscrit. */
const CHANGED_TOC = "toc";
const CHANGED_PLAN = "summary_plan";
const CHANGED_KIND = "document_kind";

function asText(value: unknown): string {
  if (value === null || value === undefined) {
    return "";
  }
  return Array.isArray(value) ? value.map((item) => String(item)).join(", ") : String(value);
}

export function Review({
  book,
  toc,
  plan,
  planError,
  lowConfidencePages,
  pdfUrl,
  onSaveToc,
  onSavePlan,
  onChangeKind,
  onValidate,
}: ReviewProps) {
  const t = useT();
  // Ce que *cette* revue a changé. La route fusionne avec ce que les corrections ont
  // déjà enregistré, donc l'écran déclare seulement ce qu'il a vu passer (SEQ-05).
  const [changed, setChanged] = useState<string[]>([]);
  const alerts = book.validation?.alerts ?? [];
  const isArticle = book.document_kind === "article";
  const awaiting = book.state === "awaiting_validation";

  const kindLabels: Record<string, string> = {
    book: t("review.kind.book"),
    article: t("review.kind.article"),
  };

  const note = (what: string) =>
    setChanged((previous) => (previous.includes(what) ? previous : [...previous, what]));

  return (
    <section className="space-y-8 p-4">
      <header className="space-y-1">
        <Text as="h1" className="text-lg font-semibold">
          {t("review.title")}
        </Text>
        <Text className="text-xs text-muted-foreground">{book.slug}</Text>
      </header>

      <section className="space-y-2">
        <Text as="h2" className="text-sm font-semibold">
          {t("review.alerts")}
        </Text>
        {alerts.length === 0 ? (
          <div data-alerts-empty>
            <Text className="text-sm text-muted-foreground">{t("review.noAlert")}</Text>
          </div>
        ) : (
          <ul className="space-y-1">
            {alerts.map((alert) => (
              <li
                key={alert.code}
                data-alert={alert.code}
                className="rounded-md border border-amber-500 p-2"
              >
                <Text className="text-sm">{alert.message}</Text>
                <Text className="text-xs text-muted-foreground">{alert.code}</Text>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-3">
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted-foreground">{t("review.documentKind")}</span>
          <select
            data-document-kind
            value={book.document_kind ?? "book"}
            onChange={(event) => {
              const kind = event.target.value as DocumentKind;
              // Le changement part tout de suite : il relance P4 à P8 (article → livre)
              // ou saute P4 et P6 (livre → article), et le document reste en revue.
              onChangeKind(kind);
              note(CHANGED_KIND);
            }}
            className="w-48 rounded-md border border-border bg-background px-2 py-1 text-sm"
          >
            <option value="book">{kindLabels.book}</option>
            <option value="article">{kindLabels.article}</option>
          </select>
        </label>

        <div data-review-metadata className="space-y-1">
          <Text as="h2" className="text-sm font-semibold">
            {t("review.metadata")}
          </Text>
          <ul className="space-y-1">
            {Object.entries(book.metadata_explicit ?? {}).map(([name, field]) => (
              <li key={name} className="flex flex-wrap gap-2 text-xs">
                <span className="text-muted-foreground">{name}</span>
                <Text>{asText(field.value)}</Text>
                <span className="text-muted-foreground">{field.source}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      {/* SEQ-03 : un article n'a pas de table des matières à vérifier — P6 est `skipped`.
          Un éditeur vide ferait valider un objet qui n'existe pas. */}
      {isArticle ? null : (
        <TocEditor
          entries={toc.entries}
          pageImages={toc.page_images}
          pdfUrl={pdfUrl}
          onSave={(entries) => {
            onSaveToc(entries);
            note(CHANGED_TOC);
          }}
        />
      )}

      {plan === null ? (
        <div data-plan-missing>
          <Text className="text-sm text-muted-foreground">{t("review.noPlan")}</Text>
        </div>
      ) : (
        <PlanEditor
          plan={plan}
          error={planError ?? null}
          onSave={(revised) => {
            onSavePlan(revised);
            note(CHANGED_PLAN);
          }}
        />
      )}

      <section className="space-y-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("review.lowConfidence")}
        </Text>
        {lowConfidencePages.length === 0 ? (
          <div data-low-confidence-empty>
            <Text className="text-sm text-muted-foreground">{t("review.noLowConfidence")}</Text>
          </div>
        ) : (
          <ul className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {lowConfidencePages.map((page) => (
              <li key={page} data-low-confidence-page={page} className="space-y-1">
                <Text className="text-xs text-muted-foreground">
                  {`${t("review.page")} ${page}`}
                </Text>
                {pdfUrl === undefined ? null : <PdfPane url={pdfUrl} page={page} />}
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="space-y-2">
        {awaiting ? null : (
          <div data-review-not-pending>
            <Text className="text-sm text-muted-foreground">{t("review.notPending")}</Text>
          </div>
        )}
        <Button data-review-validate disabled={!awaiting} onClick={() => onValidate(changed)}>
          {t("review.validate")}
        </Button>
      </section>
    </section>
  );
}
