// Exigence visée : UI-23 — dans le lecteur (UI-12), affichage par page des notes de bas
// de page, images, tableaux (rendu structuré) et figures, avec leurs légendes.
// Les éléments sont reçus **en props** (une ligne de `pages.jsonl`, champ `elements`) :
// aucune requête n'est faite ici, donc aucun appel réseau dans un test (QA-06).
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-23 est
// assurée par `tests/unit/web/test_reader.py`.

import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PageElements } from "@/components/reader/PageElements";
import { I18nProvider } from "@/i18n";
import type { components } from "@/api/artifacts";

// Union discriminée par `kind`, telle que les modèles Pydantic l'exportent. Chaque
// fixture est typée par son membre précis : accéder à la légende d'un élément dont on
// ne sait pas s'il en a une n'aurait pas de sens.
type FootnoteElement = components["schemas"]["FootnoteElement"];
type ImageElement = components["schemas"]["ImageElement"];
type TableElement = components["schemas"]["TableElement"];
type Element = FootnoteElement | ImageElement | TableElement;

const FOOTNOTE: FootnoteElement = {
  block_id: null,
  kind: "footnote",
  id: "fn-1",
  page: 12,
  call: "3",
  text: "Ibn Khaldoun, Muqaddima, الفصل الأول.",
};

const IMAGE: ImageElement = {
  kind: "image",
  id: "img-1",
  page: 12,
  rank: 1,
  path: "05_extract/images/p0012_1.png",
  caption: "Portrait de l'auteur, gravure de 1842.",
  bbox: { left: 0.1, top: 0.2, right: 0.9, bottom: 0.6 },
  width: 1200,
  height: 800,
};

const FIGURE: ImageElement = {
  kind: "figure",
  id: "fig-1",
  page: 12,
  rank: 2,
  path: "05_extract/images/p0012_2.png",
  caption: "Figure 4 — schéma des sept climats.",
  bbox: { left: 0.1, top: 0.6, right: 0.9, bottom: 0.95 },
  width: 900,
  height: 600,
};

const TABLE: TableElement = {
  schema_version: "1.0.0",
  kind: "table",
  id: "tbl-1",
  page: 12,
  rank: 1,
  caption: "Tableau 1 — population des provinces.",
  rows: 2,
  cols: 2,
  cells: [
    { row: 0, col: 0, row_span: 1, col_span: 2, text: "Provinces" },
    { row: 1, col: 0, row_span: 1, col_span: 1, text: "Ifriqiya" },
    { row: 1, col: 1, row_span: 1, col_span: 1, text: "4 200" },
  ],
  json_path: "05_extract/tables/p0012_1.json",
  markdown_path: "05_extract/tables/p0012_1.md",
  html_path: "05_extract/tables/p0012_1.html",
  image_path: "05_extract/tables/p0012_1.png",
};

function renderElements(elements: Element[], urlFor?: (path: string) => string | undefined) {
  return render(
    <I18nProvider>
      <PageElements elements={elements} urlFor={urlFor} />
    </I18nProvider>,
  );
}

describe("PageElements", () => {
  it("affiche l'appel et le texte d'une note de bas de page", () => {
    renderElements([FOOTNOTE]);
    expect(screen.getByText(/Muqaddima/)).toBeInTheDocument();
    // L'appel de note est ce qui permet de la relier au texte de la page : il est
    // affiché, et pas seulement présent dans les données.
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  it("affiche la légende d'une image", () => {
    renderElements([IMAGE]);
    expect(screen.getByText(IMAGE.caption ?? "")).toBeInTheDocument();
  });

  it("affiche l'image quand son URL signée est résolue", () => {
    // `ImageElement.path` est un chemin de stockage : sans résolveur, il n'y a pas
    // d'URL à afficher, et c'est la couche de données qui en fournit une (NFR-20).
    const { container } = renderElements([IMAGE], (path) => `https://signed.test/${path}`);
    const image = container.querySelector("img");
    expect(image?.getAttribute("src")).toBe(`https://signed.test/${IMAGE.path}`);
    // La légende sert aussi de texte alternatif : elle décrit l'image mieux que « Image ».
    expect(image?.getAttribute("alt")).toBe(IMAGE.caption);
  });

  it("n'affiche aucune image quand aucune URL n'est résolue, mais garde la légende", () => {
    const { container } = renderElements([IMAGE]);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.getByText(IMAGE.caption ?? "")).toBeInTheDocument();
  });

  it("affiche la légende d'une figure", () => {
    renderElements([FIGURE]);
    expect(screen.getByText(FIGURE.caption ?? "")).toBeInTheDocument();
  });

  it("rend un tableau de façon structurée, avec ses cellules", () => {
    const { container } = renderElements([TABLE]);
    const table = container.querySelector("table");
    expect(table).not.toBeNull();

    const cells = table?.querySelectorAll("td, th") ?? [];
    expect(cells.length).toBe(3);
    expect(screen.getByText("Ifriqiya")).toBeInTheDocument();
    expect(screen.getByText("4 200")).toBeInTheDocument();
    expect(screen.getByText(TABLE.caption ?? "")).toBeInTheDocument();

    // Une cellule fusionnée reste fusionnée : c'est la structure, pas la mise en forme.
    const merged = screen.getByText("Provinces");
    expect(merged.getAttribute("colspan")).toBe("2");
  });

  it("affiche les quatre genres d'éléments d'une même page", () => {
    const { container } = renderElements([FOOTNOTE, IMAGE, TABLE, FIGURE]);
    for (const kind of ["footnote", "image", "table", "figure"]) {
      expect(container.querySelector(`[data-element="${kind}"]`)).not.toBeNull();
    }
  });

  it("ne rend rien de visible pour une page sans élément", () => {
    const { container } = renderElements([]);
    expect(container.querySelector("[data-element]")).toBeNull();
  });
});
