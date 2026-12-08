// Exigence visée : UI-12 — lecteur : PDF original et contenu extrait côte à côte,
// synchronisés par page ; panneau latéral avec TDM, structure, plan de résumés,
// résumés, métadonnées, traductions et chunks. Les éléments de page (UI-23) sont
// couverts par `components/reader/PageElements.test.tsx`.
// Le document, les pages extraites et l'URL du PDF sont reçus **en props** : aucune
// requête ici (QA-06). `pdfjs-dist` est bouchonné : jsdom n'a ni canvas ni moteur de
// rendu PDF, et un vrai rendu n'apprendrait rien sur la synchronisation.
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-12 est
// assurée par `tests/unit/web/test_reader.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { components } from "@/api/artifacts";
import type { components as apiComponents } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Reader } from "@/pages/Reader";

// Le rendu PDF n'a pas lieu dans jsdom : seul compte le numéro de page demandé.
vi.mock("pdfjs-dist", () => ({
  GlobalWorkerOptions: { workerSrc: "" },
  getDocument: () => ({
    promise: Promise.resolve({
      numPages: 3,
      getPage: () =>
        Promise.resolve({
          getViewport: () => ({ width: 100, height: 140, scale: 1 }),
          render: () => ({ promise: Promise.resolve() }),
        }),
    }),
  }),
}));

type Book = apiComponents["schemas"]["Book"];
type PageText = components["schemas"]["PageText"];

const PAGES: PageText[] = [
  {
    index: 1,
    text: "Page une : de la nature de la civilisation.",
    engine: "text_layer",
    confidence: 0.98,
    elements: [],
  },
  {
    index: 2,
    text: "الصفحة الثانية: في طبيعة العمران.",
    engine: "text_layer",
    confidence: 0.97,
    elements: [],
  },
  {
    index: 3,
    text: "Page trois : des dynasties et des royaumes.",
    engine: "tesseract",
    confidence: 0.81,
    elements: [],
  },
] as unknown as PageText[];

const BOOK = {
  schema_version: "1.0.0",
  slug: "muqaddima-0a1b2c3d",
  sha256: "0".repeat(64),
  original_filename: "muqaddima.pdf",
  owner_id: "user-1",
  is_demo: false,
  rights_level: "public_domain",
  current_version: 1,
  state: "completed",
  main_language: "ara",
  languages: ["ara", "fra"],
  page_count: 3,
  metadata_explicit: {
    title: { value: "المقدمة", source: "page:1", updated_at: "2026-01-01T00:00:00Z" },
  },
  metadata_implicit: { themes: [] },
  toc: [
    // Champs du modèle `TocEntry` : `id` et `pdf_page`, pas `page` ni `printed_page`.
    {
      id: "toc-1",
      title: "Le premier livre",
      level: 1,
      declared_page_raw: "1",
      pdf_page: 1,
      status: "verified",
      source: "extracted",
    },
    {
      id: "toc-2",
      title: "الباب الثالث",
      level: 1,
      declared_page_raw: "3",
      pdf_page: 3,
      status: "verified",
      source: "extracted",
    },
  ],
  page_offsets: [],
  structure: { id: "root", title: "المقدمة", level: 0, page_start: 1, page_end: 3, children: [] },
  summary_plan: { units: [] },
  summaries: [],
  translations: [],
  chunk_count: 0,
  chunks_uri: "runs/muqaddima-0a1b2c3d/v1/12_chunks/chunks.jsonl",
} as unknown as Book;

// Les sept entrées du panneau latéral exigées par UI-12.
const TABS = [
  "toc",
  "structure",
  "summary-plan",
  "summaries",
  "metadata",
  "translations",
  "chunks",
] as const;

function renderReader() {
  return render(
    <MemoryRouter initialEntries={[`/books/${BOOK.slug}`]}>
      <I18nProvider>
        <Reader book={BOOK} pages={PAGES} pdfUrl="https://signed.example/source.pdf" chunks={[]} />
      </I18nProvider>
    </MemoryRouter>,
  );
}

function panes(container: HTMLElement) {
  const pdf = container.querySelector("[data-pdf-page]");
  const text = container.querySelector("[data-text-page]");
  expect(pdf, "missing PDF pane (data-pdf-page)").not.toBeNull();
  expect(text, "missing text pane (data-text-page)").not.toBeNull();
  return {
    pdf: pdf as HTMLElement,
    text: text as HTMLElement,
    pdfPage: pdf?.getAttribute("data-pdf-page"),
    textPage: text?.getAttribute("data-text-page"),
  };
}

describe("Reader", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("affiche les deux panneaux côte à côte, sur la même page", () => {
    const { container } = renderReader();
    const { pdfPage, textPage, text } = panes(container);
    expect(pdfPage).toBe("1");
    expect(textPage).toBe("1");
    expect(text.textContent).toContain("de la nature de la civilisation");
  });

  it("synchronise les deux panneaux quand on change de page", () => {
    const { container } = renderReader();
    const next = container.querySelector("[data-page-next]");
    expect(next, "missing next-page control (data-page-next)").not.toBeNull();

    fireEvent.click(next as HTMLElement);
    const after = panes(container);
    // Les deux panneaux suivent : c'est la synchronisation par page de UI-12.
    expect(after.pdfPage).toBe("2");
    expect(after.textPage).toBe("2");
    expect(after.text.textContent).toContain("الصفحة الثانية");
    expect(after.text.textContent).not.toContain("de la nature de la civilisation");
  });

  it("revient en arrière sans désynchroniser les panneaux", () => {
    const { container } = renderReader();
    fireEvent.click(container.querySelector("[data-page-next]") as HTMLElement);
    const previous = container.querySelector("[data-page-prev]");
    expect(previous, "missing previous-page control (data-page-prev)").not.toBeNull();

    fireEvent.click(previous as HTMLElement);
    const after = panes(container);
    expect(after.pdfPage).toBe("1");
    expect(after.textPage).toBe(after.pdfPage);
  });

  it("ne sort pas des bornes du document", () => {
    const { container } = renderReader();
    const previous = container.querySelector("[data-page-prev]") as HTMLElement;
    fireEvent.click(previous);
    // Déjà à la première page : les deux panneaux restent sur la page 1.
    const first = panes(container);
    expect(first.pdfPage).toBe("1");
    expect(first.textPage).toBe("1");

    const next = container.querySelector("[data-page-next]") as HTMLElement;
    for (let i = 0; i < 5; i += 1) {
      fireEvent.click(next);
    }
    const last = panes(container);
    expect(last.pdfPage).toBe("3");
    expect(last.textPage).toBe("3");
  });

  it.each(TABS)("rend atteignable l'onglet %s du panneau latéral", (tab) => {
    const { container } = renderReader();
    const trigger = container.querySelector(`[data-tab="${tab}"]`);
    expect(trigger, `missing side-panel tab: ${tab}`).not.toBeNull();

    fireEvent.click(trigger as HTMLElement);
    expect(container.querySelector(`[data-panel="${tab}"]`)).not.toBeNull();
  });

  it("expose les sept entrées du panneau latéral, et pas moins", () => {
    const { container } = renderReader();
    const tabs = [...container.querySelectorAll("[data-tab]")].map((node) =>
      node.getAttribute("data-tab"),
    );
    expect(new Set(tabs)).toEqual(new Set(TABS));
  });

  it("affiche les entrées de la table des matières", () => {
    const { container } = renderReader();
    fireEvent.click(container.querySelector('[data-tab="toc"]') as HTMLElement);
    // L'onglet ne fait pas qu'exister : il montre bien les entrées du document.
    expect(container.textContent).toContain("Le premier livre");
    expect(container.textContent).toContain("الباب الثالث");
  });

  it("amène les deux panneaux sur la page d'une entrée de la table des matières", () => {
    const { container } = renderReader();
    fireEvent.click(container.querySelector('[data-tab="toc"]') as HTMLElement);

    const entries = [...container.querySelectorAll('[data-panel="toc"] button')];
    const third = entries.find((node) => node.textContent?.includes("الباب الثالث"));
    expect(third, "missing the second toc entry").not.toBeUndefined();

    fireEvent.click(third as HTMLElement);
    const after = panes(container);
    // C'est tout l'intérêt de la TDM dans le lecteur : elle déplace les deux panneaux.
    expect(after.pdfPage).toBe("3");
    expect(after.textPage).toBe("3");
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderReader();
    expect(container.textContent ?? "").not.toMatch(/\breader\.[a-zA-Z.]+/);
  });
});
