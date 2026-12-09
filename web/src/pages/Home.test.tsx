// Exigences visées : UI-10 — accueil public : présentation du projet, schéma du
// pipeline, accès aux documents de démonstration, liens vers le dépôt GitHub et vers le
// CV. Libellés en français par l'i18n (UI-04). UI-03 et NFR-03 : l'écran reçoit tout en
// props — le catalogue vient des JSON statiques de `scripts/build_demo.py` —, il n'appelle
// donc ni `fetch` ni le client généré, ce qui rend ce test possible sans réseau (QA-06).
//
// Deux inconnues sont assumées : OPEN-03 n'a pas tranché quels documents seront publiés
// (aucun test ne présuppose un nombre de démonstrations, et le cas du catalogue vide est
// couvert), et les deux URL de la vitrine ne sont pas connues (les deux cas, fournie et
// absente, sont couverts).
//
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité d'UI-10, UI-03 et
// NFR-03 est assurée par `tests/unit/web/test_home.py`.

import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Home } from "@/pages/Home";

type Book = components["schemas"]["Book"];

const EXTRACTED = { source: "page:1", updated_at: "2026-01-01T00:00:00Z" } as const;

/** Un document de démonstration minimal : seuls les champs lus par l'accueil varient. */
function makeDemo(overrides: Record<string, unknown>): Book {
  return {
    schema_version: "1.0.0",
    slug: "un-livre-0a1b2c3d",
    sha256: "0".repeat(64),
    original_filename: "un-livre.pdf",
    owner_id: "user-1",
    is_demo: true,
    rights_level: "public_domain",
    current_version: 1,
    state: "completed",
    languages: ["fra"],
    main_language: "fra",
    page_count: 120,
    cover: null,
    metadata_explicit: { title: { value: "Un livre", ...EXTRACTED } },
    metadata_implicit: { themes: [] },
    toc: [],
    page_offsets: [],
    summaries: [],
    translations: [],
    chunk_count: 0,
    ...overrides,
  } as unknown as Book;
}

const MUQADDIMA = makeDemo({
  slug: "muqaddima-0a1b2c3d",
  main_language: "ara",
  languages: ["ara"],
  metadata_explicit: { title: { value: "المقدمة", ...EXTRACTED } },
});

const LEVIATHAN = makeDemo({
  slug: "leviathan-1b2c3d4e",
  main_language: "eng",
  languages: ["eng"],
  metadata_explicit: { title: { value: "Leviathan", ...EXTRACTED } },
});

type HomeProps = {
  demos?: Book[];
  repoUrl?: string;
  cvUrl?: string;
};

function renderHome({ demos = [], repoUrl = "", cvUrl = "" }: HomeProps = {}) {
  // Un `MemoryRouter` suffit : les démonstrations sont atteintes par un lien de route, et
  // un `<Link>` hors routeur ne peut pas se rendre.
  return render(
    <MemoryRouter>
      <I18nProvider>
        <Home demos={demos} repoUrl={repoUrl} cvUrl={cvUrl} />
      </I18nProvider>
    </MemoryRouter>,
  );
}

/** Le texte d'un élément, nettoyé — pour vérifier qu'il n'est pas vide ni une clé brute. */
function textOf(element: Element | null | undefined): string {
  return (element?.textContent ?? "").trim();
}

/** Une clé d'i18n affichée telle quelle (`home.links.cv`) plutôt que son libellé. */
const RAW_KEY = /^[a-z]+(\.[a-zA-Z]+)+$/;

function href(element: Element | null | undefined): string | null {
  if (element === null || element === undefined) {
    return null;
  }
  return element.tagName === "A"
    ? element.getAttribute("href")
    : (element.querySelector("a")?.getAttribute("href") ?? null);
}

describe("Home", () => {
  it("présente le projet", () => {
    const { container } = renderHome();
    const intro = container.querySelector("[data-home-intro]");
    expect(intro, "présentation du projet manquante").not.toBeNull();
    expect(textOf(intro)).not.toBe("");
    expect(textOf(intro)).not.toMatch(RAW_KEY);
  });

  it("montre un schéma du pipeline qui nomme ses étapes", () => {
    const { container } = renderHome();
    const diagram = container.querySelector("[data-pipeline]");
    expect(diagram, "schéma du pipeline manquant").not.toBeNull();

    // Le rendu n'est pas imposé : un SVG en ligne ou une liste d'étapes conviennent tous
    // deux. Ce qui est exigé est que le schéma **nomme** les étapes du pipeline.
    const steps = [...(diagram?.querySelectorAll("[data-pipeline-step]") ?? [])];
    expect(steps.length).toBeGreaterThanOrEqual(14);
    for (const step of steps) {
      expect(textOf(step), step.getAttribute("data-pipeline-step") ?? "").not.toBe("");
      expect(textOf(step)).not.toMatch(RAW_KEY);
    }
    // Quelques étapes nommément, pour que le test échoue si les marqueurs changent de
    // vocabulaire : la liste complète est vérifiée par `tests/unit/web/test_home.py`,
    // qui la lit dans le registre des étapes du noyau.
    for (const name of ["ingest", "cover", "toc_verify", "translate", "export"]) {
      expect(
        diagram?.querySelector(`[data-pipeline-step="${name}"]`),
        `étape ${name} absente du schéma`,
      ).not.toBeNull();
    }
  });

  it("donne accès à chaque document de démonstration publié", () => {
    const { container } = renderHome({ demos: [MUQADDIMA, LEVIATHAN] });

    const entries = [...container.querySelectorAll("[data-demo]")];
    expect(entries.length).toBe(2);
    expect(entries.map((entry) => entry.getAttribute("data-demo"))).toEqual([
      MUQADDIMA.slug,
      LEVIATHAN.slug,
    ]);
    // Chaque entrée mène à une URL qui porte le slug de sa démonstration ; le préfixe de
    // cette URL n'est pas imposé ici.
    for (const entry of entries) {
      expect(href(entry), entry.getAttribute("data-demo") ?? "").toContain(
        entry.getAttribute("data-demo") ?? "",
      );
    }
    // Le titre du document, et non son nom de fichier, est ce que le visiteur lit.
    expect(container.textContent).toContain("Leviathan");
    // Rien n'annonce un catalogue vide quand il ne l'est pas.
    expect(container.querySelector("[data-demo-empty]")).toBeNull();
  });

  it("annonce l'absence de démonstration sans ressembler à un écran cassé", () => {
    // OPEN-03 n'a pas tranché quels documents seront publiés : le catalogue exporté est
    // vide aujourd'hui, et c'est l'état par défaut de la vitrine.
    const { container } = renderHome({ demos: [] });

    expect(container.querySelectorAll("[data-demo]").length).toBe(0);
    const empty = container.querySelector("[data-demo-empty]");
    expect(empty, "message de catalogue vide manquant").not.toBeNull();
    expect(textOf(empty)).not.toBe("");
    expect(textOf(empty)).not.toMatch(RAW_KEY);

    // La page reste une page : la présentation et le schéma du pipeline sont là, et le
    // visiteur ne voit pas un écran blanc.
    expect(container.querySelector("[data-home-intro]")).not.toBeNull();
    expect(container.querySelector("[data-pipeline]")).not.toBeNull();
  });

  it("offre les deux liens de la vitrine quand leurs URL sont fournies", () => {
    const { container } = renderHome({
      repoUrl: "https://example.test/depot",
      cvUrl: "https://example.test/cv.pdf",
    });

    const repo = container.querySelector('[data-site-link="repo"]');
    const cv = container.querySelector('[data-site-link="cv"]');
    expect(repo, "lien vers le dépôt manquant").not.toBeNull();
    expect(cv, "lien vers le CV manquant").not.toBeNull();
    expect(href(repo)).toBe("https://example.test/depot");
    expect(href(cv)).toBe("https://example.test/cv.pdf");
    for (const link of [repo, cv]) {
      expect(textOf(link)).not.toBe("");
      expect(textOf(link)).not.toMatch(RAW_KEY);
    }
  });

  it("masque un lien dont l'URL n'est pas connue, plutôt que d'offrir un lien mort", () => {
    // Les deux adresses ne sont pas encore fournies : `web/src/site.ts` les exporte vides.
    const { container } = renderHome({ repoUrl: "", cvUrl: "" });
    expect(container.querySelector('[data-site-link="repo"]')).toBeNull();
    expect(container.querySelector('[data-site-link="cv"]')).toBeNull();
  });

  it("masque chaque lien indépendamment de l'autre", () => {
    const { container } = renderHome({ repoUrl: "https://example.test/depot", cvUrl: "" });
    expect(container.querySelector('[data-site-link="repo"]')).not.toBeNull();
    expect(container.querySelector('[data-site-link="cv"]')).toBeNull();
  });

  it("n'affiche aucun libellé en clé d'i18n brute", () => {
    const { container } = renderHome({ demos: [MUQADDIMA] });
    expect(container.textContent ?? "").not.toMatch(/\bhome\.[a-zA-Z.]+/);
  });
});
