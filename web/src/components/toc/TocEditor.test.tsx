// Exigence visée : UI-14 — correction de la TDM : images des pages classées `toc`
// (champ `page_images` de `GET /books/{slug}/toc`, URL signées) **avec zoom**, affichées
// à côté de la TDM éditable (titre, niveau, numéro déclaré, page PDF). Entrées
// `shifted`, `fuzzy` et `missing` mises en évidence (`TocEntryStatus`, P6-06). Accès à
// la page PDF de chaque entrée, rendue par `PdfPane` depuis le PDF source — aucune image
// n'est pré-calculée pour une page quelconque. Action de validation qui relance les
// étapes en aval : `PUT /books/{slug}/toc` (SEQ-06).
//
// Le composant est à la fois un écran du §16.2 (`/books/:slug/toc`) et un morceau de
// l'écran de revue (UI-22) : il reçoit donc tout **en props** et remonte la correction
// par `onSave`, sans jamais parler à l'API (QA-06).
//
// `pdfjs-dist` est bouchonné : jsdom n'a ni canvas ni moteur de rendu PDF, et un vrai
// rendu n'apprendrait rien sur le numéro de page demandé.
//
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-14 est
// assurée par `tests/unit/web/test_review_screens.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { TocEditor } from "@/components/toc/TocEditor";
import { I18nProvider } from "@/i18n";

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

type TocEntry = components["schemas"]["TocEntry"];
type TocEntryInput = components["schemas"]["TocEntryInput"];
type TocPageImage = components["schemas"]["TocPageImage"];

const SLUG = "muqaddima-0a1b2c3d";
const PDF_URL = `https://signed.example/runs/${SLUG}/source.pdf?sig=x`;

// Les quatre statuts de P6-06 : `verified` est le seul qui ne demande rien à l'humain.
// Chaque entrée porte aussi les mesures de P6 (`match_score`, `matched_text`), que le
// corps envoyé ne doit pas renvoyer.
const ENTRIES: TocEntry[] = [
  {
    id: "t1",
    title: "مقدمة",
    level: 1,
    kind: "introduction",
    declared_page_raw: "٣",
    declared_page_system: "arabic_indic",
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
    kind: "part",
    declared_page_raw: "25",
    declared_page_system: "arabic",
    declared_page_value: 25,
    pdf_page: 40,
    status: "shifted",
    match_score: 98,
    matched_text: "الباب الأول",
    source: "generated",
  },
  {
    id: "t3",
    title: "الفصل الثاني",
    level: 2,
    kind: "chapter",
    declared_page_raw: "60",
    declared_page_system: "arabic",
    declared_page_value: 60,
    pdf_page: 78,
    status: "fuzzy",
    match_score: 72,
    matched_text: "الفصل الثانى",
    source: "generated",
  },
  {
    id: "t4",
    title: "Chapitre introuvable",
    level: 2,
    kind: "chapter",
    declared_page_raw: "90",
    declared_page_system: "arabic",
    declared_page_value: 90,
    // `missing` : P6 n'a trouvé aucune page pour cette entrée, il n'y a donc rien à
    // ouvrir tant qu'un humain n'a pas saisi la page.
    pdf_page: null,
    status: "missing",
    match_score: null,
    matched_text: null,
    source: "generated",
  },
] as unknown as TocEntry[];

const PAGE_IMAGES: TocPageImage[] = [
  {
    path: `runs/${SLUG}/v1/04_toc/pages/p0005.png`,
    signed_url: "https://signed.example/04_toc/p0005.png?sig=a",
  },
  {
    path: `runs/${SLUG}/v1/04_toc/pages/p0006.png`,
    signed_url: "https://signed.example/04_toc/p0006.png?sig=b",
  },
];

function renderEditor(
  options: {
    entries?: TocEntry[];
    pageImages?: TocPageImage[];
    pdfUrl?: string;
  } = {},
) {
  const onSave = vi.fn();
  const result = render(
    <MemoryRouter initialEntries={[`/books/${SLUG}/toc`]}>
      <I18nProvider>
        <TocEditor
          entries={options.entries ?? ENTRIES}
          pageImages={options.pageImages ?? PAGE_IMAGES}
          pdfUrl={"pdfUrl" in options ? options.pdfUrl : PDF_URL}
          onSave={onSave}
        />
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

/** L'unique appel à `onSave` : le corps de `PUT /books/{slug}/toc`. */
function saved(onSave: ReturnType<typeof vi.fn>): TocEntryInput[] {
  expect(onSave, "the validation control must call onSave once").toHaveBeenCalledTimes(1);
  return onSave.mock.calls[0]![0] as TocEntryInput[];
}

function save(container: HTMLElement): void {
  fireEvent.click(control(container, "[data-toc-save]"));
}

describe("TocEditor — la TDM éditable (UI-14)", () => {
  it("affiche une ligne éditable par entrée, dans l'ordre de la table", () => {
    const { container } = renderEditor();
    const rows = [...container.querySelectorAll("[data-toc-entry]")];
    expect(rows.map((row) => row.getAttribute("data-toc-entry"))).toEqual([
      "t1",
      "t2",
      "t3",
      "t4",
    ]);
  });

  it("présente les quatre champs que l'exigence nomme, avec leur valeur actuelle", () => {
    const { container } = renderEditor();
    expect(control(container, '[data-toc-title="t3"]').value).toBe("الفصل الثاني");
    expect(control(container, '[data-toc-level="t3"]').value).toBe("2");
    // Le numéro **déclaré** est celui imprimé sur la page, dans son système de
    // numérotation : « ٣ » n'est pas « 3 », et le réécrire en chiffres occidentaux
    // ferait perdre ce que P6 a lu.
    expect(control(container, '[data-toc-declared="t1"]').value).toBe("٣");
    expect(control(container, '[data-toc-pdf-page="t3"]').value).toBe("78");
  });

  it("met en évidence les entrées shifted, fuzzy et missing, et elles seules", () => {
    // P6-06 : `verified` est le seul statut qui ne demande rien. Présenter les quatre à
    // l'identique ferait valider une TDM fausse d'un seul clic.
    const { container } = renderEditor();
    const attention = new Map(
      [...container.querySelectorAll("[data-toc-entry]")].map((row) => [
        row.getAttribute("data-toc-entry"),
        row.getAttribute("data-attention"),
      ]),
    );
    expect(attention.get("t1")).toBeNull();
    expect(attention.get("t2")).not.toBeNull();
    expect(attention.get("t3")).not.toBeNull();
    expect(attention.get("t4")).not.toBeNull();
  });

  it("affiche le statut de chaque entrée, libellé et non brut", () => {
    const { container } = renderEditor();
    const row = container.querySelector('[data-toc-entry="t3"]');
    expect(row).toHaveAttribute("data-status", "fuzzy");
    const label = row?.querySelector("[data-toc-status]");
    expect(label, "each entry must show its status").not.toBeNull();
    // Le libellé vient de `fr.json` : ni la valeur de l'énumération, ni la clé.
    expect(label?.textContent ?? "").not.toMatch(/^fuzzy$/);
    expect(label?.textContent ?? "").not.toMatch(/\btoc\./);
  });

  it("identifie la TDM comme contenu généré", () => {
    // UI-05 : la table est rédigée par un modèle (P4) puis appariée par P6 ; elle n'est
    // pas une donnée relue.
    const { container } = renderEditor();
    expect(container.querySelector("[data-generated]")).not.toBeNull();
  });
});

describe("TocEditor — images des pages de TDM et zoom (UI-14)", () => {
  it("affiche chaque page rendue par son URL signée", () => {
    const { container } = renderEditor();
    const images = [...container.querySelectorAll("[data-toc-images] img")];
    expect(images.map((image) => image.getAttribute("src"))).toEqual(
      PAGE_IMAGES.map((page) => page.signed_url),
    );
  });

  it("agrandit et réduit l'image à la demande", () => {
    const { container } = renderEditor();
    const pane = control(container, "[data-toc-images]");
    const zoom = () => Number(pane.getAttribute("data-zoom"));
    const width = () =>
      (container.querySelector("[data-toc-images] img") as HTMLElement).style.width;

    const initial = zoom();
    expect(initial).toBeGreaterThan(0);
    const initialWidth = width();

    fireEvent.click(control(container, "[data-toc-zoom-in]"));
    expect(zoom()).toBeGreaterThan(initial);
    // Le zoom doit se voir : un facteur qui ne change pas la taille rendue n'est pas un
    // zoom. La largeur est pilotée par le facteur, l'image n'étant pas re-téléchargée.
    expect(width()).not.toBe(initialWidth);

    fireEvent.click(control(container, "[data-toc-zoom-out]"));
    expect(zoom()).toBeCloseTo(initial, 6);
  });

  it("ne réduit jamais le zoom jusqu'à faire disparaître l'image", () => {
    // Borne basse : une suite de réductions ne doit pas aboutir à un facteur nul ou
    // négatif, qui rendrait l'image invisible sans aucun moyen de revenir en arrière.
    const { container } = renderEditor();
    for (let click = 0; click < 12; click += 1) {
      fireEvent.click(control(container, "[data-toc-zoom-out]"));
    }
    expect(Number(control(container, "[data-toc-images]").getAttribute("data-zoom"))).toBeGreaterThan(
      0,
    );
  });

  it("reste utilisable pour un document dont aucune page de TDM n'a été rendue", () => {
    // P4 a pu prendre la voie textuelle : la route renvoie alors `page_images: []`.
    // Les entrées sont l'essentiel, et leur absence d'images ne doit pas vider l'écran.
    const { container } = renderEditor({ pageImages: [] });
    expect(container.querySelectorAll("[data-toc-entry]").length).toBe(4);
    expect(container.querySelector("[data-toc-images-empty]")).not.toBeNull();
  });
});

describe("TocEditor — accès à la page PDF d'une entrée (UI-14)", () => {
  it("ouvre la page PDF de l'entrée cliquée, puis celle d'une autre", () => {
    const { container } = renderEditor();
    fireEvent.click(control(container, '[data-toc-open="t3"]'));
    expect(container.querySelector('[data-toc-pdf] [data-pdf-page="78"]')).not.toBeNull();

    fireEvent.click(control(container, '[data-toc-open="t2"]'));
    expect(container.querySelector('[data-toc-pdf] [data-pdf-page="40"]')).not.toBeNull();
    expect(container.querySelector('[data-toc-pdf] [data-pdf-page="78"]')).toBeNull();
  });

  it("suit la page PDF corrigée à la main", () => {
    // Corriger `pdf_page` sans que la page affichée suive obligerait à enregistrer pour
    // vérifier : c'est le mouvement que l'exigence veut éviter.
    const { container } = renderEditor();
    fireEvent.change(control(container, '[data-toc-pdf-page="t4"]'), { target: { value: "95" } });
    fireEvent.click(control(container, '[data-toc-open="t4"]'));
    expect(container.querySelector('[data-toc-pdf] [data-pdf-page="95"]')).not.toBeNull();
  });

  it("n'offre pas d'ouvrir la page d'une entrée qui n'en a pas", () => {
    // `missing` : aucune page appariée. Un bouton qui ouvrirait la page 1 ferait croire
    // à un appariement.
    const { container } = renderEditor();
    expect(container.querySelector('[data-toc-open="t4"]')).toBeNull();
  });

  it("n'affiche aucun panneau PDF quand le PDF source est introuvable", () => {
    const { container } = renderEditor({ pdfUrl: undefined });
    fireEvent.click(control(container, '[data-toc-open="t3"]'));
    expect(container.querySelector("[data-pdf-page]")).toBeNull();
    expect(container.querySelector("[data-toc-no-source]")).not.toBeNull();
  });
});

describe("TocEditor — table régénérée par un rerun (UI-14, SEQ-06)", () => {
  it("suit la table rechargée, sans garder les brouillons d'avant la relance", () => {
    // Les identifiants d'entrées sont déterministes (`t{index:03d}`, P4) : après un
    // passage `article → livre`, qui relance P4 à P8, les brouillons d'avant se
    // superposeraient aux nouvelles entrées de même identifiant, et « Enregistrer »
    // écraserait la table régénérée — en la marquant `manual`, donc hors d'atteinte de
    // toute passe automatique ultérieure (GEN-15).
    const { container, rerender, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-toc-title="t1"]'), { target: { value: "Saisie" } });

    const regenerated = [
      { ...ENTRIES[0]!, title: "مقدمة (régénérée)" },
      { ...ENTRIES[1]! },
    ] as unknown as TocEntry[];
    rerender(
      <MemoryRouter initialEntries={[`/books/${SLUG}/toc`]}>
        <I18nProvider>
          <TocEditor
            entries={regenerated}
            pageImages={PAGE_IMAGES}
            pdfUrl={PDF_URL}
            onSave={onSave}
          />
        </I18nProvider>
      </MemoryRouter>,
    );

    expect(control(container, '[data-toc-title="t1"]').value).toBe("مقدمة (régénérée)");
    save(container);
    expect(saved(onSave).map((entry) => entry.title)).toEqual([
      "مقدمة (régénérée)",
      "الباب الأول",
    ]);
  });

  it("garde la saisie en cours quand le rechargement ne change rien", () => {
    const { container, rerender, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-toc-title="t1"]'), { target: { value: "Saisie" } });

    rerender(
      <MemoryRouter initialEntries={[`/books/${SLUG}/toc`]}>
        <I18nProvider>
          <TocEditor
            entries={ENTRIES.map((entry) => ({ ...entry })) as unknown as TocEntry[]}
            pageImages={PAGE_IMAGES}
            pdfUrl={PDF_URL}
            onSave={onSave}
          />
        </I18nProvider>
      </MemoryRouter>,
    );

    expect(control(container, '[data-toc-title="t1"]').value).toBe("Saisie");
  });
});

describe("TocEditor — validation de la TDM corrigée (UI-14, SEQ-06)", () => {
  it("envoie toute la table, corrections comprises, dans l'ordre", () => {
    const { container, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-toc-title="t3"]'), {
      target: { value: "الفصل الثاني: في طبيعة العمران" },
    });
    fireEvent.change(control(container, '[data-toc-pdf-page="t4"]'), { target: { value: "118" } });
    save(container);

    const entries = saved(onSave);
    // `TocReplacement` remplace la table entière : les entrées non touchées doivent donc
    // être renvoyées telles quelles, sinon la correction d'une ligne supprimerait les
    // autres.
    expect(entries.map((entry) => entry.id)).toEqual(["t1", "t2", "t3", "t4"]);
    expect(entries[2]!.title).toBe("الفصل الثاني: في طبيعة العمران");
    expect(entries[3]!.pdf_page).toBe(118);
    expect(entries[0]!.title).toBe("مقدمة");
    expect(entries[1]!.pdf_page).toBe(40);
  });

  it("envoie des nombres, non des chaînes, pour le niveau et la page PDF", () => {
    const { container, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-toc-level="t3"]'), { target: { value: "3" } });
    save(container);

    const entry = saved(onSave)[2]!;
    expect(entry.level).toBe(3);
    expect(entry.pdf_page).toBe(78);
  });

  it("n'envoie ni provenance ni mesures de P6", () => {
    // `TocEntryInput` n'accepte ni `source`, ni `match_score`, ni `matched_text` : les
    // deux dernières sont les mesures de P6, la provenance est posée par le noyau. Les
    // entrées reçues, elles, les portent : il faut donc les retirer, pas seulement ne
    // pas les inventer.
    const { container, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-toc-title="t2"]'), { target: { value: "Livre I" } });
    save(container);

    const body = JSON.stringify(saved(onSave));
    expect(body).not.toContain("match_score");
    expect(body).not.toContain("matched_text");
    expect(body).not.toContain("source");
    expect(body).not.toContain("generated");
  });

  it("conserve le système de numérotation du numéro déclaré", () => {
    const { container, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-toc-declared="t1"]'), { target: { value: "٥" } });
    save(container);

    const entry = saved(onSave)[0]!;
    expect(entry.declared_page_raw).toBe("٥");
    // Le système est relu par P6 ; le réinitialiser à `none` ferait perdre l'information
    // que la pagination imprimée est en chiffres arabes.
    expect(entry.declared_page_system).toBe("arabic_indic");
  });

  it("vide la page PDF plutôt que d'envoyer zéro", () => {
    // `pdf_page` est contraint à `>= 1` : une saisie effacée vaut « inconnue »
    // (`null`), et `0` serait refusé par la route.
    const { container, onSave } = renderEditor();
    fireEvent.change(control(container, '[data-toc-pdf-page="t2"]'), { target: { value: "" } });
    save(container);

    expect(saved(onSave)[1]!.pdf_page).toBeNull();
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderEditor();
    expect(container.textContent ?? "").not.toMatch(/\btoc\.[a-zA-Z.]+/);
  });
});
