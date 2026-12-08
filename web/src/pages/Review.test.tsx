// Exigence visée : UI-22 (document seul) — revue et validation d'un document à l'état
// `awaiting_validation` : alertes de qualité (`Book.validation.alerts`,
// `QualityAlert{code, message}`), type de document modifiable (`book` / `article`,
// `PATCH /books/{slug}/document-kind`), métadonnées, TDM (par les composants d'UI-14),
// plan de résumés (par ceux d'UI-16), pages à faible confiance **avec leur image**
// (rendue par `PdfPane` depuis le PDF source), et action « Valider et lancer la
// génération » (`POST /books/{slug}/validate`, corps `{changed}`, SEQ-05).
//
// La seconde moitié d'UI-22 — liste des documents en attente d'un batch, sélection
// multiple et validation groupée (SEQ-10) — est reportée à T-060 : aucune route du §12
// ne permet de lister les documents d'un batch. Aucun test de ce fichier n'y touche.
//
// L'écran reçoit tout **en props** et remonte ses écritures par rappel : aucune requête
// ici (QA-06). `pdfjs-dist` est bouchonné, jsdom n'ayant ni canvas ni moteur de rendu.
//
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-22 est
// assurée par `tests/unit/web/test_review_screens.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Review } from "@/pages/Review";

vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: { workerSrc: "" },
  getDocument: () => ({
    promise: Promise.resolve({
      numPages: 560,
      getPage: () =>
        Promise.resolve({
          getViewport: () => ({ width: 100, height: 140, scale: 1 }),
          render: () => ({ promise: Promise.resolve() }),
        }),
    }),
  }),
}));

type BookModel = components["schemas"]["Book"];
type SummaryPlan = components["schemas"]["SummaryPlan"];
type TocView = components["schemas"]["TocView"];

const SLUG = "muqaddima-0a1b2c3d";
const PDF_URL = `https://signed.example/runs/${SLUG}/source.pdf?sig=x`;

const TOC = {
  entries: [
    {
      id: "t1",
      title: "مقدمة",
      level: 1,
      declared_page_raw: "3",
      declared_page_system: "arabic",
      declared_page_value: 3,
      pdf_page: 12,
      status: "verified",
      match_score: 100,
      matched_text: "مقدمة",
      source: "generated",
    },
    {
      id: "t2",
      title: "الباب الأول",
      level: 1,
      declared_page_raw: "25",
      declared_page_system: "arabic",
      declared_page_value: 25,
      pdf_page: 40,
      status: "fuzzy",
      match_score: 71,
      matched_text: "الباب الاول",
      source: "generated",
    },
  ],
  page_images: [
    {
      path: `runs/${SLUG}/v1/04_toc/pages/p0005.png`,
      signed_url: "https://signed.example/04_toc/p0005.png?sig=a",
    },
  ],
} as unknown as TocView;

const PLAN = {
  strategy: "chapters",
  rationale: "Un résumé par chapitre.",
  units: [
    {
      id: "u1",
      kind: "node",
      title: "Préface",
      nodes: ["n1"],
      tokens: 1_200,
      rationale: "Nœud isolé.",
      parent_unit: null,
      char_start: null,
      char_end: null,
    },
  ],
  levels: ["unit", "book"],
  corrected: false,
  source: "generated",
} as unknown as SummaryPlan;

const ALERTS = [
  { code: "LOW_VERIFIED_RATIO", message: "Trop peu d'entrées vérifiées : 0,42." },
  { code: "PLAN_CORRECTED", message: "Le plan proposé violait un invariant." },
];

function book(overrides: Record<string, unknown> = {}): BookModel {
  return {
    schema_version: "1.0.0",
    slug: SLUG,
    sha256: "0".repeat(64),
    original_filename: "muqaddima.pdf",
    owner_id: "user-1",
    is_demo: false,
    rights_level: "public_domain",
    current_version: 1,
    state: "awaiting_validation",
    document_kind: "book",
    main_language: "ara",
    languages: ["ara"],
    page_count: 560,
    metadata_explicit: {
      title: {
        value: "المقدمة",
        source: "page:1",
        confidence: 0.82,
        updated_at: "2026-01-01T00:00:00Z",
      },
      authors: {
        value: ["Ibn Khaldoun"],
        source: "external:openlibrary",
        confidence: 0.61,
        updated_at: "2026-01-01T00:00:00Z",
      },
    },
    metadata_implicit: {},
    toc: TOC.entries,
    page_offsets: [],
    summaries: [],
    translations: [],
    chunk_count: 0,
    validation: { validated_by: null, validated_at: null, changed: [], alerts: ALERTS },
    ...overrides,
  } as unknown as BookModel;
}

function renderReview(
  options: {
    book?: BookModel;
    plan?: SummaryPlan | null;
    lowConfidencePages?: number[];
    pdfUrl?: string;
  } = {},
) {
  const onSaveToc = vi.fn();
  const onSavePlan = vi.fn();
  const onChangeKind = vi.fn();
  const onValidate = vi.fn();
  const result = render(
    <MemoryRouter initialEntries={[`/books/${SLUG}/review`]}>
      <I18nProvider>
        <Review
          book={options.book ?? book()}
          toc={TOC}
          plan={options.plan === undefined ? PLAN : options.plan}
          lowConfidencePages={options.lowConfidencePages ?? [37, 412]}
          pdfUrl={"pdfUrl" in options ? options.pdfUrl : PDF_URL}
          onSaveToc={onSaveToc}
          onSavePlan={onSavePlan}
          onChangeKind={onChangeKind}
          onValidate={onValidate}
        />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onSaveToc, onSavePlan, onChangeKind, onValidate };
}

function control(container: HTMLElement, selector: string): HTMLInputElement {
  const node = container.querySelector(selector);
  expect(node, `missing control: ${selector}`).not.toBeNull();
  return node as HTMLInputElement;
}

function validated(onValidate: ReturnType<typeof vi.fn>): string[] {
  expect(onValidate, "the validation control must call onValidate once").toHaveBeenCalledTimes(1);
  return onValidate.mock.calls[0]![0] as string[];
}

describe("Review — alertes de qualité (UI-22, SEQ-09)", () => {
  it("affiche chaque alerte avec son code et son message", () => {
    const { container } = renderReview();
    for (const alert of ALERTS) {
      const node = container.querySelector(`[data-alert="${alert.code}"]`);
      expect(node, `missing alert: ${alert.code}`).not.toBeNull();
      // Le message explique l'alerte ; le code seul ne dit rien à l'humain qui valide.
      expect(node?.textContent).toContain(alert.message);
    }
    expect(container.querySelectorAll("[data-alert]").length).toBe(2);
  });

  it("le dit explicitement quand aucune alerte n'a été levée", () => {
    // Une zone d'alertes vide se confond avec un écran incomplet : il faut dire
    // qu'aucune alerte n'a été levée, pas simplement ne rien afficher.
    const { container } = renderReview({
      book: book({ validation: { validated_by: null, validated_at: null, changed: [], alerts: [] } }),
    });
    expect(container.querySelectorAll("[data-alert]").length).toBe(0);
    expect(container.querySelector("[data-alerts-empty]")).not.toBeNull();
  });
});

describe("Review — type de document et métadonnées (UI-22, P3-10)", () => {
  it("affiche le type actuel et le rend modifiable", () => {
    const { container, onChangeKind } = renderReview();
    const select = control(container, "[data-document-kind]");
    expect(select.value).toBe("book");

    fireEvent.change(select, { target: { value: "article" } });
    // Le changement part tout de suite : il relance P4 à P8 et le document reste en
    // revue, donc rien n'attend la validation finale.
    expect(onChangeKind).toHaveBeenCalledWith("article");
  });

  it("propose les deux seuls types de document", () => {
    const { container } = renderReview();
    const options = [...control(container, "[data-document-kind]").querySelectorAll("option")];
    expect(options.map((option) => option.getAttribute("value"))).toEqual(["book", "article"]);
    // Les libellés viennent de `fr.json` : pas la valeur brute de l'énumération.
    expect(options[1]!.textContent ?? "").not.toMatch(/^article$/);
  });

  it("affiche les métadonnées du document", () => {
    // SEQ-03 : pour un article, la validation ne porte que sur le plan et les
    // métadonnées. Elles doivent donc être visibles ici, et non seulement sur la fiche.
    const { container } = renderReview();
    const metadata = container.querySelector("[data-review-metadata]");
    expect(metadata, "missing the metadata of the document").not.toBeNull();
    expect(metadata?.textContent).toContain("المقدمة");
    expect(metadata?.textContent).toContain("Ibn Khaldoun");
  });
});

describe("Review — TDM et plan montés depuis leurs composants (UI-22, UI-14, UI-16)", () => {
  it("monte l'éditeur de TDM avec les entrées et les images reçues", () => {
    const { container } = renderReview();
    const entries = [...container.querySelectorAll("[data-toc-entry]")];
    expect(entries.map((entry) => entry.getAttribute("data-toc-entry"))).toEqual(["t1", "t2"]);
    expect(container.querySelectorAll("[data-toc-images] img").length).toBe(1);
  });

  it("monte l'éditeur de plan avec les unités reçues", () => {
    const { container } = renderReview();
    expect(container.querySelector('[data-plan-unit="u1"]')).not.toBeNull();
  });

  it("remonte une correction de la TDM sans attendre la validation", () => {
    // SEQ-06 : la correction relance P7 et P8 immédiatement et laisse le document en
    // revue. L'attendre jusqu'à la validation finale ferait valider un plan construit
    // sur l'ancienne table.
    const { container, onSaveToc } = renderReview();
    fireEvent.change(control(container, '[data-toc-title="t2"]'), { target: { value: "Livre I" } });
    fireEvent.click(control(container, "[data-toc-save]"));

    expect(onSaveToc).toHaveBeenCalledTimes(1);
    const entries = onSaveToc.mock.calls[0]![0] as { id: string; title: string }[];
    expect(entries.map((entry) => entry.title)).toEqual(["مقدمة", "Livre I"]);
  });

  it("remonte une révision du plan", () => {
    const { container, onSavePlan } = renderReview();
    fireEvent.change(control(container, '[data-plan-title="u1"]'), { target: { value: "Avant-propos" } });
    fireEvent.click(control(container, "[data-plan-save]"));
    expect(onSavePlan).toHaveBeenCalledTimes(1);
  });

  it("n'affiche pas de TDM pour un article", () => {
    // SEQ-03 : P6 est au statut `skipped` pour un article et il n'y a aucune TDM
    // vérifiée. Un éditeur vide ferait valider un objet qui n'existe pas.
    const { container } = renderReview({
      book: book({ document_kind: "article", toc: [] }),
    });
    expect(container.querySelector("[data-toc-entry]")).toBeNull();
    expect(container.querySelector('[data-plan-unit="u1"]')).not.toBeNull();
  });

  it("reste lisible pour un document sans plan de résumés", () => {
    const { container } = renderReview({ plan: null });
    expect(container.querySelector("[data-plan-unit]")).toBeNull();
    expect(container.querySelector("[data-plan-missing]")).not.toBeNull();
  });
});

describe("Review — pages à faible confiance (UI-22, P5-08)", () => {
  it("affiche chaque page signalée avec son image, rendue depuis le PDF source", () => {
    const { container } = renderReview();
    const pages = [...container.querySelectorAll("[data-low-confidence-page]")];
    expect(pages.map((page) => page.getAttribute("data-low-confidence-page"))).toEqual([
      "37",
      "412",
    ]);
    // L'image est dessinée par `PdfPane` : aucune étape ne rend l'image d'une page
    // quelconque, donc chercher un fichier pré-calculé pour la page 412 n'afficherait
    // rien.
    for (const page of ["37", "412"]) {
      expect(
        container.querySelector(
          `[data-low-confidence-page="${page}"] [data-pdf-page="${page}"]`,
        ),
        `page ${page} must be rendered by PdfPane`,
      ).not.toBeNull();
    }
  });

  it("le dit quand aucune page n'est douteuse", () => {
    const { container } = renderReview({ lowConfidencePages: [] });
    expect(container.querySelectorAll("[data-low-confidence-page]").length).toBe(0);
    expect(container.querySelector("[data-low-confidence-empty]")).not.toBeNull();
  });
});

describe("Review — validation et lancement de la génération (UI-22, SEQ-05)", () => {
  it("valide sans rien déclarer quand la revue n'a rien changé", () => {
    const { container, onValidate } = renderReview();
    fireEvent.click(control(container, "[data-review-validate]"));
    expect(validated(onValidate)).toEqual([]);
  });

  it("déclare les éléments modifiés pendant la revue, sans doublon", () => {
    // SEQ-05 : la validation enregistre la liste des éléments modifiés. Le vocabulaire
    // est celui du noyau (`toc`, `summary_plan`, `document_kind`), que la route fusionne
    // avec ce que les corrections ont déjà inscrit.
    const { container, onValidate } = renderReview();
    fireEvent.change(control(container, '[data-toc-title="t2"]'), { target: { value: "Livre I" } });
    fireEvent.click(control(container, "[data-toc-save]"));
    fireEvent.click(control(container, "[data-toc-save]"));
    fireEvent.change(control(container, "[data-document-kind]"), { target: { value: "article" } });
    fireEvent.click(control(container, "[data-review-validate]"));

    const changed = validated(onValidate);
    expect(new Set(changed)).toEqual(new Set(["toc", "document_kind"]));
    expect(changed.length).toBe(2);
  });

  it("déclare le plan quand c'est lui qui a été révisé", () => {
    const { container, onValidate } = renderReview();
    fireEvent.change(control(container, '[data-plan-title="u1"]'), { target: { value: "Avant-propos" } });
    fireEvent.click(control(container, "[data-plan-save]"));
    fireEvent.click(control(container, "[data-review-validate]"));
    expect(validated(onValidate)).toEqual(["summary_plan"]);
  });

  it("ne propose pas de valider un document qui n'est pas en attente de validation", () => {
    // UI-22, SEQ-02 : l'écran est celui d'un document `awaiting_validation`. Dans tout
    // autre état la route répond `INVALID_STATE_TRANSITION` : proposer le bouton, c'est
    // promettre une action que l'API refusera.
    const { container, onValidate } = renderReview({ book: book({ state: "completed" }) });
    const button = control(container, "[data-review-validate]");
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onValidate).not.toHaveBeenCalled();
    expect(container.querySelector("[data-review-not-pending]")).not.toBeNull();
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderReview();
    expect(container.textContent ?? "").not.toMatch(/\breview\.[a-zA-Z.]+/);
  });
});
