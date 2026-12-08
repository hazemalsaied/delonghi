// Exigence visée : UI-16 — plan de résumés : unités avec leur titre, leurs nœuds
// (`nodes`), leur taille (`tokens`) et leur justification (`rationale`) ; fusion,
// scission, renommage, validation (P8-03, P8-08). L'enregistrement passe par
// `PUT /books/{slug}/summary-plan` (corps `PlanInput` :
// `{strategy, rationale, units, levels}`).
//
// Un plan révisé à la main est **refusé** par le serveur s'il viole un invariant
// (`INVALID_SUMMARY_PLAN`, P8-05), jamais réparé : réparer jetterait silencieusement les
// fusions qu'on vient de faire. L'écart doit donc être affiché, et les invariants que
// l'éditeur peut vérifier lui-même (fusion d'unités non consécutives) signalés avant
// l'envoi plutôt qu'après un refus.
//
// Le composant est à la fois un écran du §16.2 (`/books/:slug/plan`) et un morceau de
// l'écran de revue (UI-22) : il reçoit le plan **en props** et remonte la révision par
// `onSave`, sans jamais parler à l'API (QA-06).
//
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-16 est
// assurée par `tests/unit/web/test_review_screens.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { PlanEditor } from "@/components/plan/PlanEditor";
import { I18nProvider } from "@/i18n";

type PlanInput = components["schemas"]["PlanInput"];
type SummaryPlan = components["schemas"]["SummaryPlan"];
type SummaryUnit = components["schemas"]["SummaryUnit"];

const SLUG = "muqaddima-0a1b2c3d";

// Quatre unités, dont une qui regroupe déjà trois nœuds : une unité à un seul nœud ne
// permet de tester ni la scission, ni l'ordre des nœuds d'une fusion.
const UNITS: SummaryUnit[] = [
  {
    id: "u1",
    kind: "node",
    title: "Préface",
    nodes: ["n1"],
    tokens: 1_200,
    rationale: "Nœud isolé plus court que min_tokens, sans voisin regroupable.",
    parent_unit: null,
    char_start: null,
    char_end: null,
  },
  {
    id: "u2",
    kind: "aggregate",
    title: "Chapitres I à III",
    nodes: ["n2", "n3", "n4"],
    tokens: 4_800,
    rationale: "Trois chapitres courts du même livre.",
    parent_unit: null,
    char_start: null,
    char_end: null,
  },
  {
    id: "u3",
    kind: "node",
    title: "الفصل الرابع",
    nodes: ["n5"],
    tokens: 2_500,
    rationale: "Chapitre de taille suffisante.",
    parent_unit: null,
    char_start: null,
    char_end: null,
  },
  {
    id: "u4",
    kind: "node",
    title: "Conclusion",
    nodes: ["n6"],
    tokens: 900,
    rationale: "Nœud final court.",
    parent_unit: null,
    char_start: null,
    char_end: null,
  },
] as unknown as SummaryUnit[];

const PLAN = {
  strategy: "mixed",
  rationale: "Regroupement des chapitres courts, nœuds longs laissés seuls.",
  units: UNITS,
  levels: ["unit", "book"],
  corrected: false,
  source: "generated",
  generated_by: {
    provider: "vertex",
    model: "deepseek-v4.1-flash",
    prompt_version: "1.0.0",
  },
} as unknown as SummaryPlan;

function renderEditor(plan: SummaryPlan = PLAN, error: Error | null = null) {
  const onSave = vi.fn();
  const result = render(
    <MemoryRouter initialEntries={[`/books/${SLUG}/plan`]}>
      <I18nProvider>
        <PlanEditor plan={plan} error={error} onSave={onSave} />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onSave };
}

function control(container: HTMLElement, selector: string): HTMLInputElement {
  const node = container.querySelector(selector);
  expect(node, `missing control: ${selector}`).not.toBeNull();
  return node as HTMLInputElement;
}

/** L'unique appel à `onSave` : le corps de `PUT /books/{slug}/summary-plan`. */
function saved(onSave: ReturnType<typeof vi.fn>): PlanInput {
  expect(onSave, "the validation control must call onSave once").toHaveBeenCalledTimes(1);
  return onSave.mock.calls[0]![0] as PlanInput;
}

function save(container: HTMLElement): void {
  fireEvent.click(control(container, "[data-plan-save]"));
}

function select(container: HTMLElement, ...ids: string[]): void {
  for (const id of ids) {
    fireEvent.click(control(container, `[data-plan-select="${id}"]`));
  }
}

function unitsOf(onSave: ReturnType<typeof vi.fn>): SummaryUnit[] {
  return (saved(onSave).units ?? []) as SummaryUnit[];
}

describe("PlanEditor — les unités du plan (UI-16, P8-03)", () => {
  it("affiche chaque unité avec son titre, ses nœuds, sa taille et sa justification", () => {
    const { container } = renderEditor();
    const rows = [...container.querySelectorAll("[data-plan-unit]")];
    expect(rows.map((row) => row.getAttribute("data-plan-unit"))).toEqual([
      "u1",
      "u2",
      "u3",
      "u4",
    ]);

    const second = container.querySelector('[data-plan-unit="u2"]')!;
    expect(control(container, '[data-plan-title="u2"]').value).toBe("Chapitres I à III");
    expect(
      [...second.querySelectorAll("[data-plan-node]")].map((node) =>
        node.getAttribute("data-plan-node"),
      ),
    ).toEqual(["n2", "n3", "n4"]);
    expect(second).toHaveAttribute("data-plan-tokens", "4800");
    // La justification du modèle doit être lisible : sans elle, son regroupement n'est
    // pas discutable.
    expect(second.textContent).toContain("Trois chapitres courts");
  });

  it("affiche la stratégie et les niveaux de réduction du plan", () => {
    // P8-07 : ce sont les niveaux que P9 utilisera. Les cacher laisserait valider un
    // plan sans savoir quels résumés il produira.
    const { container } = renderEditor();
    expect(container.querySelector("[data-plan-strategy]")?.getAttribute("data-plan-strategy")).toBe(
      "mixed",
    );
    const levels = [...container.querySelectorAll("[data-plan-level]")].map((level) =>
      level.getAttribute("data-plan-level"),
    );
    expect(levels).toEqual(["unit", "book"]);
  });

  it("identifie le plan comme contenu généré", () => {
    // UI-05, P8-04 : le regroupement est décidé par un modèle.
    const { container } = renderEditor();
    expect(container.querySelector("[data-generated]")).not.toBeNull();
  });
});

describe("PlanEditor — renommage (UI-16, P8-08)", () => {
  it("renomme une unité sans toucher au reste du plan", () => {
    const { container, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-plan-title="u3"]'), {
      target: { value: "الفصل الرابع: في الدول" },
    });
    save(container);

    const plan = saved(onSave);
    const units = (plan.units ?? []) as SummaryUnit[];
    expect(units.map((unit) => unit.id)).toEqual(["u1", "u2", "u3", "u4"]);
    expect(units[2]!.title).toBe("الفصل الرابع: في الدول");
    expect(units[2]!.nodes).toEqual(["n5"]);
    expect(units[0]!.title).toBe("Préface");
    // La stratégie, la justification globale et les niveaux appartiennent au plan et ne
    // sont pas réinventés par l'éditeur.
    expect(plan.strategy).toBe("mixed");
    expect(plan.levels).toEqual(["unit", "book"]);
    expect(plan.rationale).toBe(PLAN.rationale);
  });

  it("n'envoie ni provenance ni drapeau de correction", () => {
    // `PlanInput` n'accepte ni `source`, ni `corrected`, ni `generated_by` : la
    // provenance `manual` est posée par la route, et c'est elle qui protège la révision
    // d'une prochaine passe automatique (GEN-15).
    const { container, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-plan-title="u1"]'), { target: { value: "Avant-propos" } });
    save(container);

    const body = JSON.stringify(saved(onSave));
    expect(body).not.toContain("generated_by");
    expect(body).not.toContain("corrected");
    expect(body).not.toContain('"source"');
  });
});

describe("PlanEditor — fusion (UI-16, P8-05)", () => {
  it("fusionne deux unités consécutives en une seule", () => {
    const { container, onSave } = renderEditor();
    select(container, "u3", "u4");
    fireEvent.click(control(container, "[data-plan-merge]"));
    save(container);

    const units = unitsOf(onSave);
    expect(units.length).toBe(3);
    // L'unité fusionnée prend la place de la première des deux : une unité ne regroupe
    // que des nœuds consécutifs (P8-05 a), et l'ordre du plan est celui du document.
    expect(units.map((unit) => unit.nodes)).toEqual([["n1"], ["n2", "n3", "n4"], ["n5", "n6"]]);
    const merged = units[2]!;
    expect(merged.kind).toBe("aggregate");
    expect(merged.tokens).toBe(3_400);
    expect(merged.title.length).toBeGreaterThan(0);
    // Les identifiants restent uniques : P8-05 (c) exige que chaque nœud résumable soit
    // couvert exactement une fois, et deux unités de même identifiant rendraient la
    // vérification impossible.
    expect(new Set(units.map((unit) => unit.id)).size).toBe(3);
  });

  it("fusionne trois unités consécutives d'un coup", () => {
    const { container, onSave } = renderEditor();
    select(container, "u2", "u3", "u4");
    fireEvent.click(control(container, "[data-plan-merge]"));
    save(container);

    const units = unitsOf(onSave);
    expect(units.map((unit) => unit.nodes)).toEqual([["n1"], ["n2", "n3", "n4", "n5", "n6"]]);
    expect(units[1]!.tokens).toBe(4_800 + 2_500 + 900);
  });

  it("refuse de fusionner des unités non consécutives, et le dit", () => {
    // P8-05 (a) : une unité ne regroupe que des nœuds consécutifs. Envoyer la fusion
    // ferait refuser tout le plan par le serveur, qui ne répare pas : autant la refuser
    // ici, en montrant pourquoi.
    const { container, onSave } = renderEditor();
    select(container, "u1", "u3");
    fireEvent.click(control(container, "[data-plan-merge]"));

    expect(onSave).not.toHaveBeenCalled();
    const error = container.querySelector("[data-plan-error]");
    expect(error, "the invariant violation must be shown").not.toBeNull();
    expect((error?.textContent ?? "").length).toBeGreaterThan(0);
    expect(container.querySelectorAll("[data-plan-unit]").length).toBe(4);
  });

  it("ne fusionne pas une seule unité avec elle-même", () => {
    const { container, onSave } = renderEditor();
    select(container, "u2");
    fireEvent.click(control(container, "[data-plan-merge]"));
    fireEvent.click(control(container, "[data-plan-save]"));

    // Le plan enregistré est inchangé : la fusion n'a rien fait.
    expect(unitsOf(onSave).map((unit) => unit.id)).toEqual(["u1", "u2", "u3", "u4"]);
  });
});

describe("PlanEditor — scission (UI-16, P8-06)", () => {
  it("scinde une unité au nœud choisi, en conservant l'ordre", () => {
    const { container, onSave } = renderEditor();
    // La coupe se fait **avant** le nœud choisi : `n3` ouvre la seconde unité.
    fireEvent.click(control(container, '[data-plan-split-at="n3"]'));
    save(container);

    const units = unitsOf(onSave);
    expect(units.length).toBe(5);
    expect(units.map((unit) => unit.nodes)).toEqual([
      ["n1"],
      ["n2"],
      ["n3", "n4"],
      ["n5"],
      ["n6"],
    ]);
    // Chaque nœud résumable reste couvert exactement une fois (P8-05 c), et la taille
    // totale est conservée — le serveur la recalculera de toute façon depuis la
    // structure, mais un total faussé ici serait affiché à l'humain avant l'envoi.
    expect(units[1]!.tokens + units[2]!.tokens).toBe(4_800);
    expect(new Set(units.map((unit) => unit.id)).size).toBe(5);
    expect(units[3]!.nodes).toEqual(["n5"]);
  });

  it("n'offre pas de scinder une unité d'un seul nœud", () => {
    // P8-06 : scinder un nœud se fait aux frontières de ses enfants ou de ses
    // paragraphes, avec `char_start`/`char_end` que l'interface ne peut pas calculer.
    // Une unité à un nœud ne se scinde donc pas ici.
    const { container } = renderEditor();
    const unit = container.querySelector('[data-plan-unit="u3"]')!;
    expect(unit.querySelectorAll("[data-plan-split-at]").length).toBe(0);
  });

  it("n'offre pas de couper avant le premier nœud d'une unité", () => {
    // Couper avant `n2` produirait une unité vide, qui ne couvre aucun nœud.
    const { container } = renderEditor();
    expect(container.querySelector('[data-plan-split-at="n2"]')).toBeNull();
    expect(container.querySelector('[data-plan-split-at="n4"]')).not.toBeNull();
  });
});

describe("PlanEditor — plan reconstruit par un rerun (UI-16, SEQ-06)", () => {
  it("suit le plan rechargé après une relance de P8, sans garder les unités d'avant", () => {
    // Le scénario que la revue doit rendre impossible : corriger la TDM relance P7 et P8
    // (SEQ-06), le plan est reconstruit, et TanStack Query le recharge **en arrière-plan**
    // sans démonter le composant. Un état local figé au premier rendu continuerait
    // d'afficher les unités d'avant, et « Enregistrer » les réécrirait par-dessus le plan
    // reconstruit — avec la provenance `manual`, donc à l'abri de toute passe
    // automatique ultérieure (GEN-15). L'annulation serait silencieuse.
    const { container, rerender, onSave } = renderEditor();
    expect(container.querySelectorAll("[data-plan-unit]").length).toBe(4);

    const rebuilt = {
      ...PLAN,
      units: [
        { ...UNITS[0]!, id: "v1", title: "Préface (reconstruit)", nodes: ["n1"], tokens: 1_000 },
        { ...UNITS[1]!, id: "v2", title: "Chapitre I", nodes: ["n2"], tokens: 2_000 },
      ],
    } as unknown as SummaryPlan;
    rerender(
      <MemoryRouter initialEntries={[`/books/${SLUG}/plan`]}>
        <I18nProvider>
          <PlanEditor plan={rebuilt} error={null} onSave={onSave} />
        </I18nProvider>
      </MemoryRouter>,
    );

    expect(
      [...container.querySelectorAll("[data-plan-unit]")].map((unit) =>
        unit.getAttribute("data-plan-unit"),
      ),
    ).toEqual(["v1", "v2"]);

    save(container);
    expect(unitsOf(onSave).map((unit) => unit.id)).toEqual(["v1", "v2"]);
  });

  it("garde la saisie en cours quand le rechargement ne change rien", () => {
    // Un refetch de fond renvoie un nouvel objet au contenu identique : écarter la
    // saisie à ce moment-là effacerait ce que l'utilisateur est en train de taper.
    const { container, rerender, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-plan-title="u1"]'), {
      target: { value: "Avant-propos" },
    });

    rerender(
      <MemoryRouter initialEntries={[`/books/${SLUG}/plan`]}>
        <I18nProvider>
          <PlanEditor
            plan={{ ...PLAN, units: UNITS.map((unit) => ({ ...unit })) } as unknown as SummaryPlan}
            error={null}
            onSave={onSave}
          />
        </I18nProvider>
      </MemoryRouter>,
    );

    expect(control(container, '[data-plan-title="u1"]').value).toBe("Avant-propos");
  });
});

describe("PlanEditor — refus du serveur (UI-16, P8-05)", () => {
  it("affiche le code du refus plutôt que de réparer le plan", () => {
    const { container } = renderEditor(PLAN, new Error("INVALID_SUMMARY_PLAN"));
    const error = container.querySelector("[data-plan-error]");
    expect(error, "the refusal must be shown").not.toBeNull();
    // Le code fait partie du message : c'est ce qui permet de dire qu'un invariant a été
    // violé, et non qu'un réseau a lâché (API-05).
    expect(error?.textContent).toContain("INVALID_SUMMARY_PLAN");
    // Le plan édité reste à l'écran : un refus ne doit pas faire perdre les fusions.
    expect(container.querySelectorAll("[data-plan-unit]").length).toBe(4);
  });

  it("reste lisible pour un plan d'article réduit à une unité", () => {
    // P8-09, SEQ-03 : pour un article, le plan est une unité unique, et la validation ne
    // porte que sur lui et les métadonnées.
    const single = {
      ...PLAN,
      strategy: "single",
      units: [UNITS[0]],
      // P8-09 : pour un article, le seul niveau est `book`.
      levels: ["book"],
    } as unknown as SummaryPlan;
    const { container } = renderEditor(single);
    expect(container.querySelectorAll("[data-plan-unit]").length).toBe(1);
    expect(container.querySelectorAll("[data-plan-split-at]").length).toBe(0);
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderEditor();
    expect(container.textContent ?? "").not.toMatch(/\bplan\.[a-zA-Z.]+/);
  });
});
