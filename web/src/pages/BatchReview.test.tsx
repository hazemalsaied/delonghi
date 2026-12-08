// Exigences visées : UI-22 (seconde moitié), SEQ-10 — revue groupée d'un batch : liste
// des documents du batch avec leur état et leurs alertes de qualité
// (`QualityAlert{code, message}`), sélection multiple, et validation groupée **en une
// seule action** (`POST /batches/{id}/validate`, corps `{slugs, changed}`).
//
// Les données viennent de `GET /batches/{id}` (SEQ-13, `BatchView{batch_id, documents}`,
// chaque document portant `{slug, original_filename, state, alerts}`). L'écran les reçoit
// **en props** et remonte la validation par rappel : aucune requête ici (QA-06, UI-03).
//
// Deux points que la lecture du code ne prouve pas et que ces tests fixent :
//
// 1. un document qui n'est pas `awaiting_validation` n'est pas sélectionnable — SEQ-12
//    fait refuser sa transition, et `POST /batches/{id}/validate` est une action unique :
//    l'inclure ferait refuser la validation de tout le lot ;
// 2. les alertes sont lisibles **avant** la validation. SEQ-10 demande une validation
//    « après consultation de leurs alertes » : une case à cocher sans alerte sous les
//    yeux n'est pas une consultation.
//
// Ce fichier n'est pas traçable par `scripts/trace.py` : la traçabilité d'UI-22 et de
// SEQ-10 pour le batch est portée par `tests/unit/web/test_batch_review.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { BatchReview } from "@/pages/BatchReview";

type BatchView = components["schemas"]["BatchView"];

const BATCH_ID = "9f2c1a7b4d6e";

const ALERTS = [
  { code: "LOW_VERIFIED_RATIO", message: "Trop peu d'entrées vérifiées : 0,42." },
  { code: "TOC_NOT_FOUND", message: "Aucune table des matières trouvée." },
];

const DOCUMENTS = [
  {
    slug: "muqaddima-0a1b2c3d",
    original_filename: "muqaddima.pdf",
    state: "awaiting_validation",
    alerts: ALERTS,
  },
  {
    slug: "discours-1b2c3d4e",
    original_filename: "discours-de-la-methode.pdf",
    state: "awaiting_validation",
    alerts: [],
  },
  {
    slug: "kitab-2c3d4e5f",
    original_filename: "kitab-al-ibar.pdf",
    state: "completed",
    alerts: [],
  },
  {
    slug: "essais-3d4e5f60",
    original_filename: "essais.pdf",
    state: "analysis_running",
    alerts: [],
  },
];

function batch(documents: unknown[] = DOCUMENTS): BatchView {
  return { batch_id: BATCH_ID, documents } as unknown as BatchView;
}

function renderBatchReview(view: BatchView = batch()) {
  const onValidate = vi.fn();
  const result = render(
    <MemoryRouter initialEntries={[`/batches/${BATCH_ID}/review`]}>
      <I18nProvider>
        <BatchReview batch={view} onValidate={onValidate} />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onValidate };
}

function control(container: HTMLElement, selector: string): HTMLInputElement {
  const node = container.querySelector(selector);
  expect(node, `missing control: ${selector}`).not.toBeNull();
  return node as HTMLInputElement;
}

function validateButton(container: HTMLElement): HTMLButtonElement {
  return control(container, "[data-batch-validate]") as unknown as HTMLButtonElement;
}

describe("BatchReview — les documents du batch (UI-22, SEQ-13)", () => {
  it("liste chaque document du batch avec son nom d'origine et son état", () => {
    const { container } = renderBatchReview();
    const rows = [...container.querySelectorAll("[data-batch-document]")];
    expect(rows.map((row) => row.getAttribute("data-batch-document"))).toEqual(
      DOCUMENTS.map((document) => document.slug),
    );
    // Un slug n'est pas un titre : le nom du fichier déposé est ce que la personne
    // reconnaît du lot qu'elle vient de lancer.
    expect(rows[0]?.textContent).toContain("muqaddima.pdf");
    // L'état est affiché en clair, pas sous sa valeur d'énumération (UI-04).
    const state = control(container, '[data-batch-state="kitab-2c3d4e5f"]');
    expect(state.textContent ?? "").not.toMatch(/^completed$/);
    expect(state.textContent?.trim()).not.toBe("");
  });

  it("donne accès à la revue individuelle de chaque document", () => {
    // La revue groupée ne remplace pas l'examen d'un document : les alertes disent
    // qu'il faut regarder, l'écran UI-22 d'un document seul est ce qui permet de le
    // faire (TDM, plan, pages douteuses).
    const { container } = renderBatchReview();
    for (const document of DOCUMENTS) {
      const link = control(container, `[data-batch-review="${document.slug}"]`);
      expect(link.getAttribute("href")).toBe(`/books/${document.slug}/review`);
    }
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderBatchReview();
    expect(container.textContent ?? "").not.toMatch(/\bbatch(Review)?\.[a-zA-Z.]+/);
  });
});

describe("BatchReview — alertes consultables avant la validation (UI-22, SEQ-10)", () => {
  it("affiche les alertes de chaque document, avec leur code et leur message", () => {
    const { container } = renderBatchReview();
    const row = control(container, '[data-batch-document="muqaddima-0a1b2c3d"]');
    for (const alert of ALERTS) {
      const node = row.querySelector(`[data-alert="${alert.code}"]`);
      expect(node, `missing alert: ${alert.code}`).not.toBeNull();
      // Le code seul ne dit rien à l'humain qui valide : le message l'explique.
      expect(node?.textContent).toContain(alert.message);
      expect((node as HTMLElement).hidden).toBe(false);
    }
    expect(row.querySelectorAll("[data-alert]").length).toBe(ALERTS.length);
  });

  it("montre les alertes sans aucune interaction préalable", () => {
    // SEQ-10 : « après consultation de leurs alertes ». Des alertes cachées derrière un
    // dépliant ou un autre écran laisseraient cocher et valider sans les avoir lues :
    // elles doivent être là au premier rendu, à côté de la case à cocher.
    const { container } = renderBatchReview();
    const row = control(container, '[data-batch-document="muqaddima-0a1b2c3d"]');
    expect(row.querySelector("[data-alert]")).not.toBeNull();
    expect(row.querySelector("[data-batch-select]")).not.toBeNull();
  });

  it("dit explicitement qu'un document n'a levé aucune alerte", () => {
    // Une zone vide se confond avec un écran incomplet : « aucune alerte » est une
    // information, et c'est elle qui rend la case à cocher cliquable en conscience.
    const { container } = renderBatchReview();
    const row = control(container, '[data-batch-document="discours-1b2c3d4e"]');
    expect(row.querySelectorAll("[data-alert]").length).toBe(0);
    expect(row.querySelector("[data-alerts-empty]")).not.toBeNull();
  });
});

describe("BatchReview — sélection multiple et validation groupée (UI-22, SEQ-10)", () => {
  it("valide les documents cochés en une seule action", () => {
    const { container, onValidate } = renderBatchReview();
    fireEvent.click(control(container, '[data-batch-select="muqaddima-0a1b2c3d"]'));
    fireEvent.click(control(container, '[data-batch-select="discours-1b2c3d4e"]'));
    fireEvent.click(validateButton(container));

    // Une seule action : un appel, portant tous les slugs cochés — et non un appel par
    // document, qui ferait de la validation groupée une boucle côté client.
    expect(onValidate).toHaveBeenCalledTimes(1);
    expect(new Set(onValidate.mock.calls[0]![0] as string[])).toEqual(
      new Set(["muqaddima-0a1b2c3d", "discours-1b2c3d4e"]),
    );
  });

  it("décoche un document sans toucher aux autres", () => {
    const { container, onValidate } = renderBatchReview();
    fireEvent.click(control(container, '[data-batch-select="muqaddima-0a1b2c3d"]'));
    fireEvent.click(control(container, '[data-batch-select="discours-1b2c3d4e"]'));
    fireEvent.click(control(container, '[data-batch-select="discours-1b2c3d4e"]'));
    fireEvent.click(validateButton(container));

    expect(onValidate.mock.calls[0]![0]).toEqual(["muqaddima-0a1b2c3d"]);
  });

  it("ne valide rien quand aucun document n'est coché", () => {
    const { container, onValidate } = renderBatchReview();
    const button = validateButton(container);
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onValidate).not.toHaveBeenCalled();
  });

  it("ne rend pas sélectionnable un document qui n'attend pas sa validation", () => {
    // SEQ-12 : la transition est refusée pour un document `completed` ou
    // `analysis_running`, et `POST /batches/{id}/validate` est une action unique :
    // l'inclure ferait refuser la validation de tout le lot.
    const { container, onValidate } = renderBatchReview();
    for (const slug of ["kitab-2c3d4e5f", "essais-3d4e5f60"]) {
      const checkbox = control(container, `[data-batch-select="${slug}"]`);
      expect(checkbox.disabled, `${slug} must not be selectable`).toBe(true);
      fireEvent.click(checkbox);
    }
    fireEvent.click(control(container, '[data-batch-select="muqaddima-0a1b2c3d"]'));
    fireEvent.click(validateButton(container));

    expect(onValidate.mock.calls[0]![0]).toEqual(["muqaddima-0a1b2c3d"]);
  });

  it("oublie la sélection d'un document qui vient d'être validé", () => {
    // La validation groupée fait passer les documents en `generation_scheduled` ; la
    // liste est relue ensuite. Garder le slug coché le ferait repartir dans la
    // validation suivante, qui serait refusée pour tout le lot (SEQ-12).
    const { container, rerender, onValidate } = renderBatchReview();
    fireEvent.click(control(container, '[data-batch-select="muqaddima-0a1b2c3d"]'));
    fireEvent.click(control(container, '[data-batch-select="discours-1b2c3d4e"]'));
    fireEvent.click(validateButton(container));

    rerender(
      <MemoryRouter initialEntries={[`/batches/${BATCH_ID}/review`]}>
        <I18nProvider>
          <BatchReview
            batch={batch([
              { ...DOCUMENTS[0]!, state: "generation_scheduled" },
              DOCUMENTS[1]!,
              DOCUMENTS[2]!,
              DOCUMENTS[3]!,
            ])}
            onValidate={onValidate}
          />
        </I18nProvider>
      </MemoryRouter>,
    );

    expect(control(container, '[data-batch-select="muqaddima-0a1b2c3d"]').disabled).toBe(true);
    fireEvent.click(validateButton(container));
    expect(onValidate).toHaveBeenCalledTimes(2);
    expect(onValidate.mock.calls[1]![0]).toEqual(["discours-1b2c3d4e"]);
  });

  it("ne recoche pas tout seul un document revenu en attente", () => {
    // SEQ-12 autorise `awaiting_validation → analysis_running → awaiting_validation` :
    // corriger la TDM pendant la revue relance P7 et P8 et remet le document en attente
    // (SEQ-06). Un slug coché avant ce détour ne doit pas réapparaître coché à son
    // retour : ses alertes ont pu changer depuis qu'on les a consultées, et SEQ-10
    // demande une validation « après consultation de leurs alertes ».
    const { container, rerender, onValidate } = renderBatchReview();
    fireEvent.click(control(container, '[data-batch-select="muqaddima-0a1b2c3d"]'));

    const leaving = batch([
      { ...DOCUMENTS[0]!, state: "analysis_running" },
      DOCUMENTS[1]!,
      DOCUMENTS[2]!,
      DOCUMENTS[3]!,
    ]);
    const back = batch(DOCUMENTS);
    for (const view of [leaving, back]) {
      rerender(
        <MemoryRouter initialEntries={[`/batches/${BATCH_ID}/review`]}>
          <I18nProvider>
            <BatchReview batch={view} onValidate={onValidate} />
          </I18nProvider>
        </MemoryRouter>,
      );
    }

    expect(control(container, '[data-batch-select="muqaddima-0a1b2c3d"]').checked).toBe(false);
    expect(validateButton(container).disabled).toBe(true);
  });
});

describe("BatchReview — batch dont aucun document n'attend (UI-22, SEQ-10)", () => {
  it("le dit et n'offre pas de validation groupée", () => {
    const { container, onValidate } = renderBatchReview(
      batch([DOCUMENTS[2]!, { ...DOCUMENTS[3]!, state: "completed" }]),
    );
    expect(container.querySelector("[data-batch-awaiting-empty]")).not.toBeNull();

    const button = container.querySelector("[data-batch-validate]") as HTMLButtonElement | null;
    expect(button === null || button.disabled).toBe(true);
    if (button !== null) {
      fireEvent.click(button);
    }
    expect(onValidate).not.toHaveBeenCalled();
    // Les documents restent listés : la revue individuelle de chacun reste atteignable.
    expect(container.querySelectorAll("[data-batch-document]").length).toBe(2);
  });

  it("reste lisible pour un batch sans aucun document", () => {
    const { container } = renderBatchReview(batch([]));
    expect(container.querySelectorAll("[data-batch-document]").length).toBe(0);
    expect(container.querySelector("[data-batch-awaiting-empty]")).not.toBeNull();
  });
});
