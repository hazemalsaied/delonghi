/**
 * Tableau de bord (UI-21, NFR-41, SEQ-11).
 *
 * Tout vient de `GET /admin/dashboard`, qui agrège : rien n'est recalculé ici. Un
 * indicateur dérivé côté client dériverait de celui de l'API dès que l'un des deux
 * changerait, et c'est l'API qui a les données sous les yeux.
 *
 * **Un indicateur absent ne vaut pas zéro.** Un taux d'erreur manquant affiché « 0 % » se
 * lit « tout va bien », ce qui est le pire contresens possible sur un écran de
 * supervision ; une moyenne sans exécution donnerait `NaN`. L'absence s'affiche donc
 * comme une absence, sans aucun chiffre.
 *
 * **Les taux sont affichés comme des taux.** `error_rate` vaut `0.125` : rendu tel quel,
 * il se lirait « 0,1 » — un ordre de grandeur en moins.
 *
 * **La durée par étape est un cumul, pas une moyenne.** `duration_by_step` somme les
 * secondes et `runs_by_step` compte les exécutions chronométrées : les deux sont montrés,
 * sans quoi la somme se lirait comme une durée d'étape.
 *
 * **Chaque document signalé par SEQ-11 mène à sa revue.** Un signalement qui ne mène à
 * rien n'est pas une alerte : SEQ-11 existe pour que quelqu'un valide enfin.
 *
 * La proportion de pages en repli vision est servie agrégée par la route, qui lit le
 * drapeau `ocr_fallback` de chaque page (P5-11). L'écran l'affiche sans jamais la
 * reconstituer : il ne voit pas les pages.
 */

import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";
import { useDocumentStateLabel } from "@/lib/documentState";

type DashboardData = components["schemas"]["Dashboard"];

type DashboardProps = { dashboard: DashboardData };

type Table = Record<string, number> | null | undefined;

/** Un nombre, ou `null` quand la donnée manque : jamais `NaN`, jamais un zéro inventé. */
function finite(value: number | null | undefined): number | null {
  return value === null || value === undefined || !Number.isFinite(value) ? null : value;
}

function entries(table: Table): [string, number][] {
  return Object.entries(table ?? {});
}

/** Un taux en pourcentage, sans décimale inutile : « 8 % » et non « 8,0 % ». */
function percent(value: number): string {
  const scaled = value * 100;
  return `${Number.isInteger(scaled) ? scaled.toFixed(0) : scaled.toFixed(1)} %`;
}

export function Dashboard({ dashboard }: DashboardProps) {
  const t = useT();
  const documentStateLabel = useDocumentStateLabel();
  const absent = t("admin.dashboard.noData");

  const stale = dashboard.stale_awaiting_validation ?? [];
  const runs = dashboard.runs_by_step ?? {};
  const errorRate = finite(dashboard.error_rate);
  const manualToc = finite(dashboard.manual_toc_ratio);
  const pages = finite(dashboard.pages_processed);
  // Part des pages extraites qui sont passées par le repli vision de P5 (NFR-41) :
  // servie agrégée par la route, jamais recalculée ici.
  const visionFallback = finite(dashboard.vision_fallback_ratio);
  const states = entries(dashboard.documents_by_status);
  const durations = entries(dashboard.duration_by_step);
  const runEntries = entries(dashboard.runs_by_step);

  return (
    <section className="space-y-6 p-4">
      <Text as="h1" className="text-lg font-semibold">
        {t("admin.dashboard.title")}
      </Text>

      <div className="grid gap-4 md:grid-cols-3">
        <Indicator name="error_rate" title={t("admin.dashboard.errorRate")}>
          <span>{errorRate === null ? absent : percent(errorRate)}</span>
        </Indicator>
        <Indicator name="pages_processed" title={t("admin.dashboard.pages")}>
          <span>{pages === null ? absent : pages.toFixed(0)}</span>
        </Indicator>
        <Indicator name="manual_toc_ratio" title={t("admin.dashboard.manualToc")}>
          <span>{manualToc === null ? absent : percent(manualToc)}</span>
        </Indicator>
        <Indicator name="vision_fallback_ratio" title={t("admin.dashboard.visionFallback")}>
          <span>{visionFallback === null ? absent : percent(visionFallback)}</span>
        </Indicator>
      </div>

      <Indicator name="documents_by_status" title={t("admin.dashboard.byState")}>
        {states.length === 0 ? (
          <span>{absent}</span>
        ) : (
          <ul className="flex flex-wrap gap-3 text-xs">
            {states.map(([state, count]) => (
              <li key={state} data-dashboard-state={state} className="rounded bg-muted px-2 py-1">
                {/* Le libellé du §5.3, jamais la valeur brute (UI-04). */}
                {`${documentStateLabel(state)} ${count}`}
              </li>
            ))}
          </ul>
        )}
      </Indicator>

      <Indicator name="duration_by_step" title={t("admin.dashboard.byStep")}>
        {durations.length === 0 ? (
          <span>{absent}</span>
        ) : (
          <ul className="space-y-1 text-xs">
            {durations.map(([step, seconds]) => {
              const count = finite(runs[step]);
              const total = finite(seconds);
              return (
                <li key={step} data-dashboard-step={step} className="flex flex-wrap gap-3">
                  <span className="font-medium">{step}</span>
                  <span>{`${t("admin.dashboard.totalSeconds")} ${
                    total === null ? absent : total.toFixed(1)
                  }`}</span>
                  {/* La moyenne n'a de sens qu'avec au moins une exécution chronométrée :
                      sans elle, la division donnerait `NaN` ou `Infinity`. */}
                  <span>{`${t("admin.dashboard.average")} ${
                    total === null || count === null || count === 0
                      ? absent
                      : (total / count).toFixed(1)
                  }`}</span>
                </li>
              );
            })}
          </ul>
        )}
      </Indicator>

      <Indicator name="runs_by_step" title={t("admin.dashboard.runs")}>
        {runEntries.length === 0 ? (
          <span>{absent}</span>
        ) : (
          <ul className="flex flex-wrap gap-3 text-xs">
            {runEntries.map(([step, count]) => (
              <li key={step} data-dashboard-runs={step} className="rounded bg-muted px-2 py-1">
                {`${step} ${count}`}
              </li>
            ))}
          </ul>
        )}
      </Indicator>

      <div className="grid gap-4 md:grid-cols-3">
        <Costs
          name="cost_by_document"
          title={t("admin.dashboard.costByDocument")}
          table={dashboard.cost_by_document}
          absent={absent}
        />
        <Costs
          name="cost_by_model"
          title={t("admin.dashboard.costByModel")}
          table={dashboard.cost_by_model}
          absent={absent}
        />
        <Costs
          name="cost_by_month"
          title={t("admin.dashboard.costByMonth")}
          table={dashboard.cost_by_month}
          absent={absent}
        />
      </div>

      <div className="space-y-1">
        <Text as="h2" className="text-sm font-semibold">
          {t("admin.dashboard.stale")}
        </Text>
        <Text className="text-xs text-muted-foreground">{t("admin.dashboard.staleHint")}</Text>
        {stale.length === 0 ? (
          <div data-dashboard-stale-empty>
            <Text className="text-xs text-muted-foreground">{t("admin.dashboard.noStale")}</Text>
          </div>
        ) : (
          <ul className="space-y-1 text-xs">
            {stale.map((slug) => (
              <li key={slug} data-dashboard-stale={slug}>
                <Link to={`/books/${slug}/review`} className="hover:underline">
                  {slug}
                </Link>
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}

/**
 * Un indicateur, repéré par le nom du champ que l'API sert.
 *
 * Le repère porte ce nom plutôt qu'un libellé : c'est ce qui permet de vérifier que
 * chaque indicateur de NFR-41 est présent, et qu'aucun autre n'a été inventé.
 */
function Indicator({
  name,
  title,
  children,
}: {
  name: string;
  title: string;
  children: ReactNode;
}) {
  return (
    <div
      data-dashboard-indicator={name}
      className="space-y-1 rounded-md border border-border p-3 text-sm"
    >
      <Text as="h2" className="text-sm font-semibold">
        {title}
      </Text>
      {children}
    </div>
  );
}

function Costs({
  name,
  title,
  table,
  absent,
}: {
  name: string;
  title: string;
  table: Table;
  absent: string;
}) {
  const rows = entries(table);
  return (
    <Indicator name={name} title={title}>
      {rows.length === 0 ? (
        <span>{absent}</span>
      ) : (
        <ul className="space-y-1 text-xs">
          {rows.map(([key, cost]) => (
            <li key={key} data-dashboard-cost={key} className="flex justify-between gap-2">
              {/* La clé peut être le slug d'un document arabe (NFR-ML-04). */}
              <Text as="span">{key}</Text>
              <span>{`${(finite(cost) ?? 0).toFixed(4)} USD`}</span>
            </li>
          ))}
        </ul>
      )}
    </Indicator>
  );
}
