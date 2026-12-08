// Exigences visées : UI-21 (volet « tableau de bord »), NFR-41, SEQ-11 — les indicateurs
// agrégés de la plateforme et les documents qui attendent leur validation depuis trop
// longtemps.
//
// Les données viennent de `GET /admin/dashboard`, qui agrège tout à la volée : rien n'est
// recalculé ici, un indicateur dérivé côté client dériverait de celui de l'API. L'écran
// reçoit la réponse en props (QA-06, UI-03).
//
// **La proportion de pages en repli vision est un indicateur comme les autres.** Elle a
// longtemps été déclarée incalculable, à tort : `PageText.ocr_fallback` marque chaque page
// retraitée par le `VisionProvider` (P5-11) et P5 persiste ce drapeau dans
// `05_extract/pages.jsonl`. La route l'agrège, l'écran l'affiche — et ne la recalcule
// jamais lui-même.
//
// **Un indicateur absent ne vaut pas zéro.** Un taux d'erreur manquant affiché « 0 % » se
// lit comme « tout va bien », et c'est le pire contresens possible sur un tableau de bord
// de supervision. L'absence doit se voir comme une absence.
//
// Traçabilité : `tests/unit/web/test_admin.py`.

import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Dashboard } from "@/pages/admin/Dashboard";

type DashboardData = components["schemas"]["Dashboard"];

/** Les slugs signalés par SEQ-11, servis par `GET /admin/dashboard`.
 *
 * Le nom du champ appartient à l'API : la liste est donc posée sous les deux noms
 * plausibles, pour que ce test porte sur ce que l'écran **affiche** et non sur un nom
 * choisi ici. `tests/unit/web/test_admin.py` lit le nom réel dans `web/openapi.json`. */
const STALE = ["muqaddima-0a1b2c3d", "kalila-9f8e7d6c"];

const INDICATORS = [
  "documents_by_status",
  "duration_by_step",
  "runs_by_step",
  "error_rate",
  "pages_processed",
  "manual_toc_ratio",
  "cost_by_document",
  "cost_by_model",
  "cost_by_month",
  "vision_fallback_ratio",
] as const;

function dashboard(overrides: Record<string, unknown> = {}): DashboardData {
  return {
    documents_by_status: { completed: 3, awaiting_validation: 2, failed: 1 },
    duration_by_step: { P0: 12.5, P6: 240 },
    runs_by_step: { P0: 6, P6: 4 },
    error_rate: 0.125,
    pages_processed: 1420,
    manual_toc_ratio: 0.08,
    cost_by_document: { "muqaddima-0a1b2c3d": 1.42 },
    cost_by_model: { "gpt-x": 1.42 },
    cost_by_month: { "2026-11": 0.9, "2026-12": 0.52 },
    vision_fallback_ratio: 0.2,
    stale_awaiting_validation: STALE,
    ...overrides,
  } as unknown as DashboardData;
}

function renderDashboard(data: DashboardData = dashboard()) {
  return render(
    <MemoryRouter initialEntries={["/admin/dashboard"]}>
      <I18nProvider>
        <Dashboard dashboard={data} />
      </I18nProvider>
    </MemoryRouter>,
  );
}

function indicator(container: HTMLElement, name: string): HTMLElement | null {
  return container.querySelector(`[data-dashboard-indicator="${name}"]`);
}

describe("Dashboard — les indicateurs de NFR-41 (UI-21)", () => {
  it.each(INDICATORS)("affiche l'indicateur %s", (name) => {
    const { container } = renderDashboard();
    const node = indicator(container, name);
    expect(node, `missing indicator: ${name}`).not.toBeNull();
    expect((node?.textContent ?? "").trim(), `empty indicator: ${name}`).not.toBe("");
  });

  it("détaille les documents par statut", () => {
    // « Documents par statut » n'est pas un nombre mais une répartition : n'en montrer que
    // le total masquerait précisément ce qui bloque.
    const { container } = renderDashboard();
    const text = indicator(container, "documents_by_status")?.textContent ?? "";
    expect(text).toContain("3");
    expect(text).toContain("2");
    expect(text).not.toContain("awaiting_validation");
  });

  it("détaille la durée et le nombre d'exécutions par étape", () => {
    // La durée servie est un **cumul** ; `runs_by_step` dit combien d'exécutions elle
    // somme. Afficher la somme seule la ferait lire comme une moyenne.
    const { container } = renderDashboard();
    for (const name of ["duration_by_step", "runs_by_step"]) {
      const text = indicator(container, name)?.textContent ?? "";
      expect(text, name).toContain("P0");
      expect(text, name).toContain("P6");
    }
  });

  it("détaille le coût par document, par modèle et par mois", () => {
    const { container } = renderDashboard();
    expect(indicator(container, "cost_by_document")?.textContent).toContain("muqaddima-0a1b2c3d");
    expect(indicator(container, "cost_by_model")?.textContent).toContain("gpt-x");
    expect(indicator(container, "cost_by_month")?.textContent).toContain("2026-12");
  });

  it("présente les taux comme des taux, et non comme des nombres bruts", () => {
    // `error_rate` vaut 0.125 : affiché tel quel, il se lit « 0,1 » — un ordre de
    // grandeur en moins.
    const { container } = renderDashboard();
    expect(indicator(container, "error_rate")?.textContent).toMatch(/12[.,]5\s*%|13\s*%/);
    expect(indicator(container, "manual_toc_ratio")?.textContent).toMatch(/8\s*%/);
  });

  it("affiche la proportion de pages en repli vision comme un taux", () => {
    // NFR-41 : l'indicateur est servi agrégé par la route. Rendu brut, `0.2` se lirait
    // « 0,2 » au lieu de « 20 % » — un ordre de grandeur en moins, sur la mesure qui dit
    // combien l'extraction a coûté en appels de modèle.
    const { container } = renderDashboard();
    expect(indicator(container, "vision_fallback_ratio")?.textContent).toMatch(/20\s*%/);
  });

  it("n'affiche aucun indicateur que la route ne sert pas", () => {
    const { container } = renderDashboard();
    const names = [...container.querySelectorAll("[data-dashboard-indicator]")].map(
      (node) => node.getAttribute("data-dashboard-indicator") ?? "",
    );
    expect(names.sort()).toEqual([...INDICATORS].sort());
  });

  it("n'affiche ni « 0 % » ni « NaN » pour un repli vision absent", () => {
    const { container } = renderDashboard(dashboard({ vision_fallback_ratio: undefined }));
    const text = (indicator(container, "vision_fallback_ratio")?.textContent ?? "").trim();
    expect(text).not.toMatch(/NaN/);
    expect(text).not.toMatch(/\d/);
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderDashboard();
    expect(container.textContent ?? "").not.toMatch(/\badmin\.[a-zA-Z.]+/);
  });
});

describe("Dashboard — documents en attente depuis trop longtemps (UI-21, SEQ-11)", () => {
  it("liste chaque document signalé avec son slug", () => {
    const { container } = renderDashboard();
    const flagged = [...container.querySelectorAll("[data-dashboard-stale]")];
    expect(flagged.map((item) => item.getAttribute("data-dashboard-stale"))).toEqual(STALE);
  });

  it("mène à la revue du document signalé", () => {
    // Un signalement qui ne mène à rien n'est pas une alerte : SEQ-11 existe pour que
    // quelqu'un valide enfin, ce qui se fait sur `/books/:slug/review` (UI-22).
    const { container } = renderDashboard();
    const link = container.querySelector('[data-dashboard-stale="muqaddima-0a1b2c3d"] a');
    expect(link?.getAttribute("href")).toBe("/books/muqaddima-0a1b2c3d/review");
  });

  it("le dit quand aucun document n'attend depuis trop longtemps", () => {
    // Une liste vide se confond avec un écran cassé, alors que c'est la bonne nouvelle.
    const { container } = renderDashboard(
      dashboard({ stale_awaiting_validation: [] }),
    );
    expect(container.querySelectorAll("[data-dashboard-stale]").length).toBe(0);
    expect(container.querySelector("[data-dashboard-stale-empty]")).not.toBeNull();
  });
});

describe("Dashboard — un indicateur absent n'est pas un indicateur à zéro (UI-21, NFR-41)", () => {
  it("n'affiche ni « 0 » ni « NaN » pour un taux d'erreur absent", () => {
    // Un taux d'erreur manquant affiché « 0 % » se lit « tout va bien » : c'est la pire
    // des réponses sur un écran de supervision.
    const { container } = renderDashboard(dashboard({ error_rate: undefined }));
    const node = indicator(container, "error_rate");
    const text = (node?.textContent ?? "").trim();
    expect(text).not.toMatch(/NaN/);
    expect(text).not.toMatch(/\d/);
  });

  it("n'affiche ni « 0 » ni « NaN » pour un nombre de pages absent", () => {
    const { container } = renderDashboard(dashboard({ pages_processed: undefined }));
    const text = (indicator(container, "pages_processed")?.textContent ?? "").trim();
    expect(text).not.toMatch(/NaN/);
    expect(text).not.toMatch(/\d/);
  });

  it("reste lisible quand une répartition est absente", () => {
    const { container } = renderDashboard(dashboard({ documents_by_status: undefined }));
    const text = (indicator(container, "documents_by_status")?.textContent ?? "").trim();
    expect(text).not.toMatch(/NaN|undefined/);
    // Les autres indicateurs restent affichés : un trou dans la réponse ne doit pas
    // emporter l'écran.
    expect(indicator(container, "pages_processed")?.textContent).toContain("1");
  });
});
