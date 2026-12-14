// Exigence visée : UI-13 — fiche du document : métadonnées explicites et implicites
// **éditables**, avec leur provenance (`Field.source`) et leur confiance
// (`Field.confidence`) ; registre de consommation en tableau **et** en graphique, par
// étape (`UsageSummary.by_step`) et par modèle (`UsageSummary.by_model`).
// L'édition remonte par un rappel (`onSaveMetadata`) qui porte le corps de
// `PATCH /books/{slug}/metadata` : des **valeurs nues** (`MetadataPatch`), la
// provenance `manual` étant posée par l'API et jamais envoyée par le client.
// Le document et le registre sont reçus **en props** : aucune requête ici (QA-06), ce
// qui prépare les écrans servis par des JSON statiques (UI-03, NFR-03).
// Le graphique est du SVG en ligne : aucune bibliothèque de graphiques n'est déclarée
// dans `web/package.json` ni prévue par la spécification. Il est donc vérifié par ses
// données (une barre par étape et par modèle, avec sa valeur), pas par sa géométrie.
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-13 est
// assurée par `tests/unit/web/test_document_screens.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Book } from "@/pages/Book";

type BookModel = components["schemas"]["Book"];
type MetadataPatch = components["schemas"]["MetadataPatch"];
type UsageSummary = components["schemas"]["UsageSummary"];
type Role = components["schemas"]["Role"];

const GENERATED = {
  provider: "vertex",
  model: "deepseek-v4.1-flash",
  prompt_version: "1.0.0",
} as const;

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
    year: {
      value: 1377,
      source: "manual",
      confidence: null,
      updated_at: "2026-01-02T00:00:00Z",
    },
  },
  metadata_implicit: {
    themes: [{ name: "histoire", source: "generated", generated_by: GENERATED }],
    places: [{ name: "Tunis", source: "generated", generated_by: GENERATED }],
  },
  toc: [],
  page_offsets: [],
  summaries: [],
  translations: [],
  chunk_count: 0,
} as unknown as BookModel;

// Deux étapes et deux modèles : un registre à une seule ligne ne dirait pas si la
// ventilation est réelle ou si le total est affiché deux fois.
const USAGE = {
  total: {
    calls: 7,
    input_tokens: 10_000,
    cached_input_tokens: 0,
    output_tokens: 2_000,
    pages: 12,
    cost_usd: 0.42,
  },
  by_step: {
    p3_metadata: {
      calls: 2,
      input_tokens: 2_000,
      cached_input_tokens: 0,
      output_tokens: 400,
      pages: 12,
      cost_usd: 0.1,
    },
    p9_summarize: {
      calls: 5,
      input_tokens: 8_000,
      cached_input_tokens: 0,
      output_tokens: 1_600,
      pages: 0,
      cost_usd: 0.32,
    },
  },
  by_model: {
    "deepseek-v4.1-flash": {
      calls: 5,
      input_tokens: 8_000,
      cached_input_tokens: 0,
      output_tokens: 1_600,
      pages: 0,
      cost_usd: 0.32,
    },
    "qwen3-vl-plus": {
      calls: 2,
      input_tokens: 2_000,
      cached_input_tokens: 0,
      output_tokens: 400,
      pages: 12,
      cost_usd: 0.1,
    },
  },
} as unknown as UsageSummary;

// Le rôle et l'identité de l'appelant viennent de `GET /me` (ROLE-11) et sont posés en
// props par `routes.tsx`. Par défaut ici : un `admin` propriétaire du document, qui a
// donc tous les droits ; les restrictions sont vérifiées en passant un autre appelant.
function renderBook(
  onSaveMetadata = vi.fn(),
  caller: { role?: Role; currentUserId?: string } = {},
  book: BookModel = BOOK,
  latestJobId: string | null = null,
) {
  const result = render(
    <MemoryRouter initialEntries={[`/books/${book.slug}/document`]}>
      <I18nProvider>
        <Book
          book={book}
          usage={USAGE}
          role={caller.role ?? "admin"}
          currentUserId={caller.currentUserId ?? "user-1"}
          latestJobId={latestJobId}
          onSaveMetadata={onSaveMetadata}
        />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onSaveMetadata };
}

/** L'unique appel à `onSaveMetadata`, c'est-à-dire le corps du PATCH. */
function savedPatch(onSaveMetadata: ReturnType<typeof vi.fn>): MetadataPatch {
  expect(onSaveMetadata, "the save control must call onSaveMetadata once").toHaveBeenCalledTimes(1);
  return onSaveMetadata.mock.calls[0]![0] as MetadataPatch;
}

function input(container: HTMLElement, selector: string): HTMLInputElement {
  const node = container.querySelector(selector);
  expect(node, `missing control: ${selector}`).not.toBeNull();
  return node as HTMLInputElement;
}

function save(container: HTMLElement): void {
  fireEvent.click(input(container, "[data-metadata-save]"));
}

describe("Book — métadonnées (UI-13)", () => {
  it("affiche chaque métadonnée explicite avec sa provenance et sa confiance", () => {
    const { container } = renderBook();
    const title = container.querySelector('[data-metadata-field="title"]');
    expect(title, "missing explicit field: title").not.toBeNull();
    expect(title).toHaveAttribute("data-source", "page:1");
    expect(title).toHaveAttribute("data-confidence", "0.82");

    const authors = container.querySelector('[data-metadata-field="authors"]');
    expect(authors).toHaveAttribute("data-source", "external:openlibrary");
    expect(authors).toHaveAttribute("data-confidence", "0.61");
  });

  it("affiche aussi un champ sans confiance, sans inventer de valeur", () => {
    // `confidence` est facultatif : une valeur saisie à la main n'en a pas. Afficher
    // « 0 » ou « 1 » laisserait croire à une mesure.
    const { container } = renderBook();
    const year = container.querySelector('[data-metadata-field="year"]');
    expect(year, "missing explicit field: year").not.toBeNull();
    expect(year).toHaveAttribute("data-source", "manual");
    expect(year?.getAttribute("data-confidence") ?? "").toBe("");
  });

  it("rend les métadonnées explicites éditables et envoie des valeurs nues", () => {
    const { container, onSaveMetadata } = renderBook();
    const field = input(container, '[data-metadata-input="title"]');
    expect(field.value).toBe("المقدمة");

    fireEvent.change(field, { target: { value: "Les Prolégomènes" } });
    save(container);

    const patch = savedPatch(onSaveMetadata);
    expect(patch.explicit?.title).toBe("Les Prolégomènes");
    // **Seul** le champ modifié est envoyé. Réenvoyer les autres y poserait la
    // provenance `manual`, et les rendrait du même coup inatteignables par une prochaine
    // passe automatique : c'est l'inverse de ce que GEN-15 protège.
    expect(Object.keys(patch.explicit ?? {})).toEqual(["title"]);
    expect(patch.implicit).toBeUndefined();
    // La provenance est l'affaire de la route, jamais du client : le corps ne porte
    // ni `source`, ni `manual`, ni horodatage.
    const body = JSON.stringify(patch);
    expect(body).not.toContain("manual");
    expect(body).not.toContain("source");
    expect(body).not.toContain("updated_at");
  });

  it("rend les métadonnées implicites éditables, par catégorie", () => {
    const { container, onSaveMetadata } = renderBook();
    const themes = input(container, '[data-implicit-input="themes"]');
    expect(themes.value).toContain("histoire");

    // Les termes d'une catégorie se saisissent séparés par des virgules.
    fireEvent.change(themes, { target: { value: "histoire, économie" } });
    save(container);

    const patch = savedPatch(onSaveMetadata);
    expect(patch.implicit?.themes).toEqual(["histoire", "économie"]);
    // Réciproquement : une catégorie non touchée est absente du corps, ce qui la laisse
    // telle quelle (P10-05), et aucun champ explicite n'est réenvoyé.
    expect(Object.keys(patch.implicit ?? {})).toEqual(["themes"]);
    expect(patch.explicit).toBeUndefined();
  });

  it("vide une catégorie implicite sur une liste vide, sans la supprimer du corps", () => {
    // P10-05 : une catégorie absente du corps est laissée telle quelle, une liste vide
    // la vide. Les deux doivent donc rester distinguables depuis l'écran.
    const { container, onSaveMetadata } = renderBook();
    fireEvent.change(input(container, '[data-implicit-input="places"]'), {
      target: { value: "" },
    });
    save(container);

    const patch = savedPatch(onSaveMetadata);
    expect(patch.implicit?.places).toEqual([]);
  });

  it("identifie les métadonnées implicites comme contenu généré", () => {
    // UI-05 : un thème déduit par un modèle n'est pas une donnée du document.
    const { container } = renderBook();
    const themes = container.querySelector('[data-implicit-field="themes"]');
    expect(themes?.querySelector("[data-generated]"), "generated themes need a badge").not.toBeNull();
  });
});

describe("Book — registre de consommation (UI-13)", () => {
  it("affiche la consommation par étape dans un tableau", () => {
    const { container } = renderBook();
    const table = container.querySelector('[data-usage-table="by_step"]');
    expect(table, "missing usage table by step").not.toBeNull();
    expect(table?.tagName.toLowerCase()).toBe("table");

    const steps = [...container.querySelectorAll("[data-usage-step]")].map((row) =>
      row.getAttribute("data-usage-step"),
    );
    expect(new Set(steps)).toEqual(new Set(["p3_metadata", "p9_summarize"]));
    expect(table?.textContent).toContain("0.32");
  });

  it("affiche la consommation par modèle dans un tableau", () => {
    const { container } = renderBook();
    const table = container.querySelector('[data-usage-table="by_model"]');
    expect(table, "missing usage table by model").not.toBeNull();
    expect(table?.tagName.toLowerCase()).toBe("table");

    const models = [...container.querySelectorAll("[data-usage-model]")].map((row) =>
      row.getAttribute("data-usage-model"),
    );
    expect(new Set(models)).toEqual(new Set(["deepseek-v4.1-flash", "qwen3-vl-plus"]));
  });

  it("affiche un graphique par étape, une barre par étape, avec sa valeur", () => {
    const { container } = renderBook();
    const chart = container.querySelector('[data-usage-chart="by_step"]');
    expect(chart, "missing usage chart by step").not.toBeNull();
    // Le graphique est du SVG en ligne : aucune bibliothèque de graphiques n'est
    // déclarée dans web/package.json.
    expect(chart?.tagName.toLowerCase()).toBe("svg");

    const bars = [...(chart?.querySelectorAll("[data-usage-bar]") ?? [])];
    const values = new Map(
      bars.map((bar) => [bar.getAttribute("data-usage-bar"), bar.getAttribute("data-value")]),
    );
    expect([...values.keys()].sort()).toEqual(["p3_metadata", "p9_summarize"]);
    // La barre porte la donnée qu'elle représente : sans elle, la hauteur seule n'est
    // pas vérifiable (et la géométrie n'est pas ce que l'exigence demande).
    expect(Number(values.get("p9_summarize"))).toBeCloseTo(0.32, 6);
    expect(Number(values.get("p3_metadata"))).toBeCloseTo(0.1, 6);
  });

  it("affiche un graphique par modèle, une barre par modèle", () => {
    const { container } = renderBook();
    const chart = container.querySelector('[data-usage-chart="by_model"]');
    expect(chart, "missing usage chart by model").not.toBeNull();
    expect(chart?.tagName.toLowerCase()).toBe("svg");

    const bars = [...(chart?.querySelectorAll("[data-usage-bar]") ?? [])].map((bar) =>
      bar.getAttribute("data-usage-bar"),
    );
    expect(new Set(bars)).toEqual(new Set(["deepseek-v4.1-flash", "qwen3-vl-plus"]));
  });

  it("reste lisible quand le registre est vide", () => {
    // Un document dont aucune étape n'a appelé de modèle : ni tableau à inventer, ni
    // division par zéro dans le graphique.
    const empty = { total: USAGE.total, by_step: {}, by_model: {} } as unknown as UsageSummary;
    const { container } = render(
      <MemoryRouter>
        <I18nProvider>
          <Book
          book={BOOK}
          usage={empty}
          role="admin"
          currentUserId="user-1"
          latestJobId={null}
          onSaveMetadata={vi.fn()}
        />
        </I18nProvider>
      </MemoryRouter>,
    );
    expect(container.querySelectorAll("[data-usage-bar]").length).toBe(0);
    expect(container.querySelector("[data-usage-empty]")).not.toBeNull();
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderBook();
    expect(container.textContent ?? "").not.toMatch(/\bbook\.[a-zA-Z.]+/);
  });
});

// T-059 — l'édition des métadonnées est conditionnée au rôle et au propriétaire.
//
// Ce que l'API refuse réellement, lu dans `routes/metadata.py` :
// `PATCH /books/{slug}/metadata` exige `require_role(Role.TESTER)` puis `owned_book`,
// qui n'accepte que le propriétaire du document ou un `admin` (ROLE-13). La fiche reste
// lisible pour un document de démonstration : c'est l'écriture, et elle seule, qui est
// réservée.
describe("Book — édition conditionnée au rôle et au propriétaire (ROLE-10, ROLE-13)", () => {
  const FOREIGN = { ...BOOK, owner_id: "user-2" } as unknown as BookModel;

  function saveControl(container: HTMLElement): Element | null {
    return container.querySelector("[data-metadata-save]");
  }

  it("offre l'édition au propriétaire ayant le rôle minimum de la route", () => {
    // `tester` est exactement le minimum de `PATCH /books/{slug}/metadata` : il doit
    // suffire, sans quoi l'écran serait plus strict que l'API.
    const { container } = renderBook(vi.fn(), { role: "tester", currentUserId: "user-1" });
    expect(saveControl(container)).not.toBeNull();
  });

  it("n'offre pas l'édition sous le rôle minimum de la route", () => {
    const { container } = renderBook(vi.fn(), { role: "viewer", currentUserId: "user-1" });
    expect(saveControl(container)).toBeNull();
  });

  it("n'offre pas l'édition sur le document d'un autre utilisateur", () => {
    // `owned_book` répondrait 404 : l'action n'existe pas pour cet appelant.
    const { container } = renderBook(vi.fn(), { role: "tester", currentUserId: "user-1" }, FOREIGN);
    expect(saveControl(container)).toBeNull();
  });

  it("garde l'édition pour un admin sur le document d'un autre utilisateur", () => {
    const { container } = renderBook(vi.fn(), { role: "admin", currentUserId: "user-1" }, FOREIGN);
    expect(saveControl(container)).not.toBeNull();
  });

  it("affiche les métadonnées même quand l'édition n'est pas offerte", () => {
    // La lecture n'est pas conditionnée : un document de démonstration se consulte.
    const { container } = renderBook(vi.fn(), { role: "tester", currentUserId: "user-1" }, FOREIGN);
    expect(container.querySelector('[data-metadata-field="title"]')).not.toBeNull();
    // Les valeurs sont dans des champs de saisie : on les lit donc par leur `value`.
    expect(input(container, '[data-metadata-input="authors"]').value).toContain("Ibn Khaldoun");
  });
});

describe("Book — lien vers le suivi du job (UI-20, SEQ-16)", () => {
  function jobLink(container: HTMLElement): HTMLAnchorElement | null {
    return [...container.querySelectorAll("a")].find((a) => a.getAttribute("href")?.startsWith("/jobs/")) ?? null;
  }

  it("mène au suivi du job le plus récent quand `routes.tsx` l'a trouvé", () => {
    const { container } = renderBook(vi.fn(), {}, BOOK, "job-42");
    const link = jobLink(container);
    expect(link, "missing link to the job tracking screen").not.toBeNull();
    expect(link?.getAttribute("href")).toBe("/jobs/job-42");
  });

  it("n'affiche aucun lien tant qu'aucun job n'a été trouvé", () => {
    // SEQ-16 n'est pas bloquant pour la fiche (rôle insuffisant, lecture en erreur) :
    // `routes.tsx` passe alors `null`, et la fiche se lit sans ce lien plutôt que de
    // refuser l'écran entier.
    const { container } = renderBook(vi.fn(), {}, BOOK, null);
    expect(jobLink(container)).toBeNull();
  });
});
