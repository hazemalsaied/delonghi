// Exigences visées : UI-21 (volet « configuration par défaut et presets »), DATA-13,
// CFG-03, CFG-05 — l'`admin` règle la configuration par défaut de la plateforme et voit
// les presets livrés.
//
// Les données viennent de `GET /admin/config` (`ConfigView{config, presets}`) : `config`
// est la configuration **résolue** (référence < `AdminDefaults` < …, DATA-13) et `presets`
// la liste des fichiers de `config/presets/`. L'écriture est `PUT /admin/config`, dont le
// corps ne porte que `{config}` : le **fragment** de l'`admin`, pas la configuration
// entière.
//
// **Les presets ne s'éditent pas.** CFG-05 en fait des fichiers livrés avec l'image, et
// `ConfigBody` est `extra="forbid"` : un corps qui tenterait de les redéfinir serait
// refusé. L'écran les montre donc en lecture seule — offrir un formulaire pour une donnée
// que l'API refuse d'écrire est un piège.
//
// **Le panel vient du JSON Schema** (CFG-03) : `ConfigForm` ne connaît aucun nom
// d'option, et cet écran non plus. Le schéma de ce test n'emploie aucun nom de
// `PipelineConfig`, ce qui le prouve.
//
// **Un refus ne doit pas effacer la saisie.** `PUT /admin/config` valide le fragment
// fusionné et répond 400 `INVALID_CONFIG` sans rien persister : si l'écran perdait
// l'édition, il faudrait tout ressaisir sans savoir ce qui était faux.
//
// Traçabilité : `tests/unit/web/test_admin.py`.

import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/i18n";
import { Config } from "@/pages/admin/Config";

/** De la même forme que le schéma publié ; aucun de ces noms n'existe dans
 * `PipelineConfig` (CFG-03). */
const SCHEMA = {
  type: "object",
  properties: {
    flux_capacitor: { type: "integer", default: 42, title: "Condensateur" },
    shade: { type: "string", enum: ["warm", "cold"], default: "warm", title: "Teinte" },
  },
};

const PRESETS = ["arabic_scanned", "fast", "quality"];

/** La configuration résolue que `GET /admin/config` renvoie. */
const RESOLVED = { flux_capacitor: 42, shade: "warm" };

function renderConfig(options: { error?: Error | null; presets?: string[] } = {}) {
  const onSave = vi.fn();
  const result = render(
    <I18nProvider>
      <Config
        config={RESOLVED}
        presets={options.presets ?? PRESETS}
        configSchema={SCHEMA as never}
        error={options.error ?? null}
        onSave={onSave}
      />
    </I18nProvider>,
  );
  return { ...result, onSave };
}

function node(container: HTMLElement, selector: string): HTMLElement {
  const found = container.querySelector(selector);
  expect(found, `missing element: ${selector}`).not.toBeNull();
  return found as HTMLElement;
}

function input(container: HTMLElement, path: string): HTMLInputElement {
  return node(container, `[data-config-input="${path}"]`) as HTMLInputElement;
}

function saveButton(container: HTMLElement): HTMLButtonElement {
  return node(container, "[data-admin-config-save]") as HTMLButtonElement;
}

describe("Config — les presets livrés, en lecture seule (UI-21, CFG-05)", () => {
  it("liste les presets servis par l'API", () => {
    const { container } = renderConfig();
    const items = [...container.querySelectorAll("[data-admin-preset]")];
    expect(items.map((item) => item.getAttribute("data-admin-preset"))).toEqual(PRESETS);
  });

  it("n'offre ni édition, ni création, ni suppression d'un preset", () => {
    // CFG-05 : ce sont des fichiers, pas un état éditable. `ConfigBody` interdit tout
    // champ en plus de `config`, donc un formulaire de preset promettrait une écriture
    // que l'API refuse.
    const { container } = renderConfig();
    const section = node(container, "[data-admin-presets]");
    expect(section.querySelectorAll("input").length).toBe(0);
    expect(section.querySelectorAll("textarea").length).toBe(0);
    expect(section.querySelectorAll("select").length).toBe(0);
    expect(section.querySelectorAll("button").length).toBe(0);
  });

  it("le dit quand aucun preset n'est servi", () => {
    // `GET /admin/config` répond 500 `PRESETS_UNAVAILABLE` si le répertoire manque ; une
    // liste vide reste possible, et ne doit pas se confondre avec un écran cassé.
    const { container } = renderConfig({ presets: [] });
    expect(container.querySelectorAll("[data-admin-preset]").length).toBe(0);
    expect(container.querySelector("[data-admin-presets-empty]")).not.toBeNull();
  });
});

describe("Config — le fragment par défaut, édité depuis le schéma (UI-21, CFG-03, DATA-13)", () => {
  it("rend un champ par option du schéma, sans en nommer aucune", () => {
    const { container } = renderConfig();
    const paths = [...container.querySelectorAll("[data-config-field]")].map((field) =>
      field.getAttribute("data-config-field"),
    );
    expect(paths).toEqual(Object.keys(SCHEMA.properties));
  });

  it("n'envoie que ce que l'admin a modifié", () => {
    // DATA-13 : `AdminDefaults` est un sur-ensemble **partiel** de `PipelineConfig`,
    // fusionné au-dessus de la référence et **sous** le preset. Envoyer la configuration
    // entière ferait du fragment un calque opaque, et le preset d'un job ne servirait
    // plus à rien.
    const { container, onSave } = renderConfig();
    fireEvent.change(input(container, "flux_capacitor"), { target: { value: "99" } });
    fireEvent.click(saveButton(container));
    expect(onSave).toHaveBeenCalledTimes(1);
    expect(onSave).toHaveBeenCalledWith({ flux_capacitor: 99 });
  });

  it("n'offre pas d'enregistrer avant toute modification", () => {
    // Un `PUT` portant `{}` remplacerait `AdminDefaults` par un fragment vide : un clic
    // sans intention effacerait les réglages de la plateforme.
    const { container, onSave } = renderConfig();
    const button = saveButton(container);
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onSave).not.toHaveBeenCalled();
  });

  it("avertit que l'enregistrement remplace les réglages en place", () => {
    // `PUT /admin/config` remplace le fragment, et aucune route ne rend le fragment
    // enregistré : ce qui n'est pas resaisi est effacé. L'avertissement est la seule
    // atténuation de cet effacement silencieux, donc il ne doit pas pouvoir disparaître
    // sans qu'un test tombe (T-062 porte le correctif de fond).
    const { container } = renderConfig();
    const warning = node(container, "[data-admin-config-warning]");
    expect((warning.textContent ?? "").trim()).not.toBe("");
  });

  it("montre la configuration résolue que l'API sert", () => {
    // La valeur effective d'une option n'est pas celle du fragment : elle vient de la
    // fusion (DATA-13). Sans elle, l'`admin` règle à l'aveugle.
    const { container } = renderConfig();
    expect(node(container, "[data-admin-config-effective]").textContent).toContain("42");
  });
});

describe("Config — un refus du serveur (UI-21, API-05)", () => {
  it("affiche le code d'erreur du refus", () => {
    const { container } = renderConfig({ error: new Error("INVALID_CONFIG") });
    expect(node(container, "[data-admin-config-error]").textContent).toContain("INVALID_CONFIG");
  });

  it("n'affiche aucune erreur quand rien n'a été refusé", () => {
    const { container } = renderConfig();
    expect(container.querySelector("[data-admin-config-error]")).toBeNull();
  });

  it("conserve la saisie quand le serveur refuse le fragment", () => {
    // Rien n'est persisté par un `PUT` refusé : l'édition est la seule copie de ce que
    // l'`admin` voulait écrire, et la perdre obligerait à tout ressaisir sans savoir ce
    // qui était faux.
    const { container, rerender } = renderConfig();
    fireEvent.change(input(container, "flux_capacitor"), { target: { value: "99" } });
    rerender(
      <I18nProvider>
        <Config
          config={RESOLVED}
          presets={PRESETS}
          configSchema={SCHEMA as never}
          error={new Error("INVALID_CONFIG")}
          onSave={vi.fn()}
        />
      </I18nProvider>,
    );
    expect(input(container, "flux_capacitor").value).toBe("99");
    expect(node(container, "[data-admin-config-error]").textContent).toContain("INVALID_CONFIG");
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderConfig({ error: new Error("INVALID_CONFIG") });
    expect(container.textContent ?? "").not.toMatch(/\badmin\.[a-zA-Z.]+/);
  });
});
