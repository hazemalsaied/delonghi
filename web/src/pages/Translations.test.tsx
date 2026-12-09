// Exigence visée : UI-17 — écran de traduction : sélection d'un nœud de la structure
// (`Book.structure`), d'une langue cible et d'un profil, puis lancement
// (`POST /books/{slug}/translations`, corps `TranslationRequest`) ; affichage des
// traductions (`GET /books/{slug}/translations?lang=`) et de leurs écarts
// (`Translation.issues`, P11-06). Les traductions sont du contenu généré, donc
// visuellement identifiées (UI-05).
// L'écran reçoit tout en props et remonte le lancement par `onTranslate` : aucune
// requête ici (QA-06).
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-17 est
// assurée par `tests/unit/web/test_document_screens.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Translations } from "@/pages/Translations";

type BookModel = components["schemas"]["Book"];
type Translation = components["schemas"]["Translation"];
type TranslationProfile = components["schemas"]["TranslationProfile"];
type TranslationRequest = components["schemas"]["TranslationRequest"];
type Role = components["schemas"]["Role"];

const SLUG = "muqaddima-0a1b2c3d";

function node(id: string, title: string, children: unknown[] = []) {
  return {
    id,
    kind: "chapter",
    title,
    level: id.split("/").length - 1,
    page_start: 1,
    page_end: 10,
    char_start: 0,
    char_end: 100,
    tokens_own: 500,
    tokens_total: 900,
    summarizable: true,
    children,
  };
}

const BOOK = {
  schema_version: "1.0.0",
  slug: SLUG,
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
  metadata_explicit: {},
  metadata_implicit: {},
  toc: [],
  page_offsets: [],
  structure: node(`${SLUG}`, "المقدمة", [
    node(`${SLUG}/n01`, "الباب الأول", [node(`${SLUG}/n01/n01`, "في طبيعة العمران")]),
    node(`${SLUG}/n02`, "الباب الثاني"),
  ]),
  summaries: [],
  translations: [],
  chunk_count: 0,
} as unknown as BookModel;

const PROFILES = [
  { id: "academic", name: "Académique", owner: "user-1", model: "deepseek-v4.1", shared: false },
  { id: "plain", name: "Grand public", owner: "user-2", model: "deepseek-v4.1", shared: true },
] as unknown as TranslationProfile[];

const TRANSLATIONS = [
  {
    id: "t-1",
    target_type: "summary",
    target_id: `${SLUG}/n01`,
    source_lang: "ara",
    target_lang: "fra",
    text: "De la nature de la civilisation humaine.",
    profile_id: "academic",
    generated_by: { provider: "vertex", model: "deepseek-v4.1", prompt_version: "1.0.0" },
    issues: [
      { code: "glossary_miss", detail: "« عمران » traduit sans le terme du glossaire" },
      { code: "original_form_missing", detail: "Forme originale absente" },
    ],
  },
  {
    id: "t-2",
    target_type: "title",
    target_id: `${SLUG}/n02`,
    source_lang: "ara",
    target_lang: "fra",
    text: "Le deuxième livre",
    profile_id: "academic",
    generated_by: { provider: "vertex", model: "deepseek-v4.1", prompt_version: "1.0.0" },
    issues: [],
  },
] as unknown as Translation[];

// Le rôle et l'identité de l'appelant viennent de `GET /me` (ROLE-11) et sont posés en
// props par `routes.tsx`. Par défaut ici : un `admin` propriétaire du document ; les
// restrictions sont vérifiées en passant un autre appelant.
function renderTranslations(
  translations: Translation[] = TRANSLATIONS,
  caller: { role?: Role; currentUserId?: string } = {},
  book: BookModel = BOOK,
) {
  const onTranslate = vi.fn();
  const result = render(
    <MemoryRouter initialEntries={[`/books/${SLUG}/translations`]}>
      <I18nProvider>
        <Translations
          book={book}
          profiles={PROFILES}
          translations={translations}
          role={caller.role ?? "admin"}
          currentUserId={caller.currentUserId ?? "user-1"}
          onTranslate={onTranslate}
        />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onTranslate };
}

function control(container: HTMLElement, selector: string): HTMLSelectElement {
  const node = container.querySelector(selector);
  expect(node, `missing control: ${selector}`).not.toBeNull();
  return node as HTMLSelectElement;
}

describe("Translations — lancement d'une traduction (UI-17)", () => {
  it("propose tous les nœuds de la structure, à tous les niveaux", () => {
    const { container } = renderTranslations();
    const options = [...control(container, "[data-translation-node]").querySelectorAll("option")]
      .map((option) => option.value)
      .filter((value) => value !== "");
    // L'arbre est parcouru en entier : un nœud profond est traduisible comme un autre.
    expect(new Set(options)).toEqual(
      new Set([SLUG, `${SLUG}/n01`, `${SLUG}/n01/n01`, `${SLUG}/n02`]),
    );
  });

  it("propose les langues supportées comme langue cible", () => {
    const { container } = renderTranslations();
    const langs = [...control(container, "[data-translation-lang]").querySelectorAll("option")]
      .map((option) => option.value)
      .filter((value) => value !== "");
    // NFR-ML-01 : `fra`, `eng`, `ara`.
    expect(new Set(langs)).toEqual(new Set(["fra", "eng", "ara"]));
  });

  it("propose les profils de traduction disponibles", () => {
    const { container } = renderTranslations();
    const ids = [...control(container, "[data-translation-profile]").querySelectorAll("option")]
      .map((option) => option.value)
      .filter((value) => value !== "");
    expect(new Set(ids)).toEqual(new Set(["academic", "plain"]));
  });

  it("lance la traduction du nœud choisi, dans la langue et le profil choisis", () => {
    const { container, onTranslate } = renderTranslations();
    fireEvent.change(control(container, "[data-translation-node]"), {
      target: { value: `${SLUG}/n01/n01` },
    });
    fireEvent.change(control(container, "[data-translation-lang]"), { target: { value: "fra" } });
    fireEvent.change(control(container, "[data-translation-profile]"), {
      target: { value: "plain" },
    });
    fireEvent.click(control(container, "[data-translation-submit]"));

    expect(onTranslate).toHaveBeenCalledTimes(1);
    const request = onTranslate.mock.calls[0]![0] as TranslationRequest;
    expect(request).toEqual({
      node_id: `${SLUG}/n01/n01`,
      target_lang: "fra",
      profile_id: "plain",
    });
  });

  it("ne lance rien sans nœud ni langue cible", () => {
    const { container, onTranslate } = renderTranslations();
    fireEvent.click(control(container, "[data-translation-submit]"));
    expect(onTranslate).not.toHaveBeenCalled();
  });
});

describe("Translations — affichage des traductions et des écarts (UI-17)", () => {
  it("affiche chaque traduction avec son texte", () => {
    const { container } = renderTranslations();
    const items = [...container.querySelectorAll("[data-translation]")].map((item) =>
      item.getAttribute("data-translation"),
    );
    expect(new Set(items)).toEqual(new Set(["t-1", "t-2"]));
    expect(container.textContent).toContain("De la nature de la civilisation humaine.");
  });

  it("affiche les écarts d'une traduction, avec leur code et leur détail", () => {
    const { container } = renderTranslations();
    const first = container.querySelector('[data-translation="t-1"]');
    const issues = [...(first?.querySelectorAll("[data-translation-issue]") ?? [])];
    expect(issues.map((issue) => issue.getAttribute("data-translation-issue"))).toEqual([
      "glossary_miss",
      "original_form_missing",
    ]);
    expect(first?.textContent).toContain("glossaire");
  });

  it("n'invente pas d'écart pour une traduction conforme", () => {
    const { container } = renderTranslations();
    const second = container.querySelector('[data-translation="t-2"]');
    expect(second?.querySelectorAll("[data-translation-issue]").length).toBe(0);
  });

  it("identifie chaque traduction comme contenu généré", () => {
    // UI-05 : une traduction est produite par un modèle et n'a pas été relue.
    const { container } = renderTranslations();
    for (const id of ["t-1", "t-2"]) {
      const item = container.querySelector(`[data-translation="${id}"]`);
      expect(item?.querySelector("[data-generated]"), `missing badge on ${id}`).not.toBeNull();
    }
  });

  it("affiche un message traduit quand le document n'a aucune traduction", () => {
    const { container } = renderTranslations([]);
    expect(container.querySelector("[data-empty]")).not.toBeNull();
    expect(container.textContent ?? "").not.toMatch(/\btranslations\.[a-zA-Z.]+/);
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderTranslations();
    expect(container.textContent ?? "").not.toMatch(/\btranslations\.[a-zA-Z.]+/);
  });
});

// T-059 — lancer une traduction dépense des appels de modèle (P11).
//
// Ce que l'API refuse réellement, lu dans `routes/translations.py` :
// `POST /books/{slug}/translations` exige `require_role(Role.ONESHOT)` puis
// `owned_book` — le propriétaire, ou un `admin` (ROLE-13). La **lecture** des
// traductions n'exige que `tester` : l'écran reste donc consultable sans être lançable.
describe("Translations — lancement conditionné au rôle et au propriétaire (ROLE-10, ROLE-13)", () => {
  const FOREIGN = { ...BOOK, owner_id: "user-2" } as unknown as BookModel;

  function submit(container: HTMLElement): Element | null {
    return container.querySelector("[data-translation-submit]");
  }

  it("offre le lancement au propriétaire ayant le rôle minimum de la route", () => {
    // `oneshot` est exactement le minimum de la route : il doit suffire.
    const { container } = renderTranslations(TRANSLATIONS, {
      role: "oneshot",
      currentUserId: "user-1",
    });
    expect(submit(container)).not.toBeNull();
  });

  it("n'offre pas le lancement à un tester, sous le minimum de la route", () => {
    // Un `tester` lit les traductions (`GET` exige `tester`) mais n'en commande pas :
    // une traduction dépense des appels de modèle.
    const { container } = renderTranslations(TRANSLATIONS, {
      role: "tester",
      currentUserId: "user-1",
    });
    expect(submit(container)).toBeNull();
  });

  it("n'offre pas le lancement sur le document d'un autre utilisateur", () => {
    const { container } = renderTranslations(
      TRANSLATIONS,
      { role: "oneshot", currentUserId: "user-1" },
      FOREIGN,
    );
    expect(submit(container)).toBeNull();
  });

  it("garde le lancement pour un admin sur le document d'un autre utilisateur", () => {
    const { container } = renderTranslations(
      TRANSLATIONS,
      { role: "admin", currentUserId: "user-1" },
      FOREIGN,
    );
    expect(submit(container)).not.toBeNull();
  });

  it("affiche les traductions existantes même sans droit de lancement", () => {
    const { container } = renderTranslations(TRANSLATIONS, {
      role: "tester",
      currentUserId: "user-1",
    });
    expect(container.querySelectorAll("[data-translation]").length).toBe(TRANSLATIONS.length);
  });
});
