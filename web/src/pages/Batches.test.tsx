// Exigences visées : UI-22 (seconde moitié), SEQ-13, SEQ-10 — la liste des batchs de
// l'utilisateur, qui rend un `batch_id` **découvrable** : sans elle, l'identifiant d'un
// lot n'existe que dans la réponse de `POST /batches` (UI-19), perdue dès que l'écran de
// lancement est quitté, et la revue groupée est inatteignable.
//
// Les données viennent de `GET /batches` (SEQ-13) :
// `BatchSummary{batch_id, documents, awaiting_validation, created_at}`. L'écran les reçoit
// en props : aucune requête ici (QA-06, UI-03).
//
// Le décompte `awaiting_validation` est ce qui donne son intérêt à l'écran : SEQ-10 fait
// attendre chaque document individuellement, donc sans lui il faudrait ouvrir chaque
// batch pour trouver celui qui attend quelque chose.
//
// Traçabilité : `tests/unit/web/test_batch_review.py`.

import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Batches } from "@/pages/Batches";

type BatchSummary = components["schemas"]["BatchSummary"];

const BATCHES = [
  {
    batch_id: "9f2c1a7b4d6e",
    documents: 4,
    awaiting_validation: 2,
    created_at: "2026-03-01T09:01:00Z",
  },
  {
    batch_id: "3a4b5c6d7e8f",
    documents: 2,
    awaiting_validation: 0,
    created_at: "2026-02-01T09:01:00Z",
  },
] as unknown as BatchSummary[];

function renderBatches(batches: BatchSummary[] = BATCHES) {
  return render(
    <MemoryRouter initialEntries={["/batches"]}>
      <I18nProvider>
        <Batches batches={batches} />
      </I18nProvider>
    </MemoryRouter>,
  );
}

describe("Batches — liste des batchs (UI-22, SEQ-13)", () => {
  it("liste chaque batch et ouvre sa revue groupée", () => {
    const { container } = renderBatches();
    const rows = [...container.querySelectorAll("[data-batch]")];
    expect(rows.map((row) => row.getAttribute("data-batch"))).toEqual([
      "9f2c1a7b4d6e",
      "3a4b5c6d7e8f",
    ]);
    const link = container.querySelector('[data-batch="9f2c1a7b4d6e"] a');
    expect(link?.getAttribute("href")).toBe("/batches/9f2c1a7b4d6e/review");
  });

  it("affiche le nombre de documents et combien attendent leur validation", () => {
    const { container } = renderBatches();
    const row = container.querySelector('[data-batch="9f2c1a7b4d6e"]');
    expect(row?.querySelector("[data-batch-documents]")?.textContent).toContain("4");
    expect(row?.querySelector("[data-batch-awaiting]")?.textContent).toContain("2");
  });

  it("distingue un batch qui n'attend plus rien", () => {
    // SEQ-10 : chaque document attend sa validation individuellement. Un lot dont plus
    // rien n'attend n'appelle aucune action, et c'est ce que l'écran doit faire voir.
    const { container } = renderBatches();
    const row = container.querySelector('[data-batch="3a4b5c6d7e8f"]');
    expect(row?.querySelector("[data-batch-awaiting]")?.textContent).toContain("0");
  });

  it("le dit quand l'utilisateur n'a lancé aucun batch", () => {
    const { container } = renderBatches([]);
    expect(container.querySelectorAll("[data-batch]").length).toBe(0);
    expect(container.querySelector("[data-batches-empty]")).not.toBeNull();
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderBatches();
    expect(container.textContent ?? "").not.toMatch(/\bbatch(es)?\.[a-zA-Z.]+/);
  });
});
