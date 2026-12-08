// Exigences visées : UI-19, CFG-03 — le panel de configuration est **construit à partir
// du JSON Schema** (`schemas/v1/config.schema.json`, livré avec l'image sous
// `web/config.schema.json`). « Ne pas dupliquer les options dans le code » : ajouter une
// propriété au schéma doit l'ajouter au formulaire **sans toucher au code**.
//
// C'est ce que ces tests fixent, et c'est pourquoi le schéma de la plupart d'entre eux
// est écrit à la main, avec des noms que le code ne peut pas connaître (`flux_capacitor`,
// `gamma.shade`) : un formulaire qui connaîtrait ses champs les raterait tous. Un dernier
// test monte le **vrai** schéma publié, pour vérifier que l'imbrication réelle
// (`properties.steps` → `$ref` → `$defs/StepsConfig` → `$ref` → `$defs/ChunkConfig`) est
// bien parcourue.
//
// Le corps produit est un objet de **surcharges partiel** : seules les valeurs modifiées.
// `POST /jobs` fusionne référence < `AdminDefaults` < preset < requête (DATA-13) ;
// renvoyer tout le formulaire, défauts compris, écraserait le preset que l'utilisateur
// vient de choisir — le preset ne servirait plus à rien.
//
// Le composant ne parle pas à l'API : il reçoit un schéma et remonte les surcharges par
// rappel (QA-06, UI-03).
//
// Ce fichier n'est pas traçable par `scripts/trace.py` : la traçabilité d'UI-19 et de
// CFG-03 est portée par `tests/unit/web/test_ingestion.py`.

import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ConfigForm } from "@/components/config-form/ConfigForm";
import { I18nProvider } from "@/i18n";

import publishedSchema from "../../../config.schema.json";

/**
 * Schéma de test, de la même forme que le schéma publié : des feuilles typées, des
 * `$ref` vers `$defs`, des `anyOf` avec `null`, des énumérations et des tableaux.
 * Aucun de ces noms n'existe dans `PipelineConfig`.
 */
const SCHEMA = {
  $defs: {
    KnobsConfig: {
      type: "object",
      properties: {
        depth: {
          type: "integer",
          default: 7,
          title: "Profondeur",
          description: "Nombre de niveaux explorés.",
        },
        gamma: { $ref: "#/$defs/GammaConfig", default: { shade: "warm" } },
      },
    },
    GammaConfig: {
      type: "object",
      properties: {
        shade: { type: "string", enum: ["warm", "cold"], default: "warm", title: "Teinte" },
      },
    },
  },
  type: "object",
  properties: {
    threshold: {
      type: "number",
      default: 0.75,
      title: "Seuil",
      description: "Entre 0 et 1.",
    },
    enabled: { type: "boolean", default: true, title: "Activé" },
    engine: { type: "string", enum: ["alpha", "beta"], default: "beta", title: "Moteur" },
    label: { type: "string", default: "sans titre", title: "Libellé" },
    retries: { anyOf: [{ type: "integer" }, { type: "null" }], default: null, title: "Reprises" },
    tags: {
      type: "array",
      items: { enum: ["red", "green", "blue"], type: "string" },
      default: ["red", "green"],
      title: "Étiquettes",
    },
    untitled_knob: { type: "integer", default: 3 },
    knobs: { $ref: "#/$defs/KnobsConfig", default: { depth: 7, gamma: { shade: "warm" } } },
  },
};

type JsonSchema = typeof SCHEMA;

function renderForm(schema: unknown = SCHEMA) {
  const onChange = vi.fn();
  const result = render(
    <I18nProvider>
      <ConfigForm schema={schema as JsonSchema} onChange={onChange} />
    </I18nProvider>,
  );
  return { ...result, onChange };
}

/** Le même formulaire, ouvert sur des surcharges déjà enregistrées (T-062). */
function renderFormWithInitial(initial: Record<string, unknown>, schema: unknown = SCHEMA) {
  const onChange = vi.fn();
  const result = render(
    <I18nProvider>
      <ConfigForm schema={schema as JsonSchema} initial={initial} onChange={onChange} />
    </I18nProvider>,
  );
  return { ...result, onChange };
}

function field(container: HTMLElement, path: string): HTMLElement {
  const node = container.querySelector(`[data-config-field="${path}"]`);
  expect(node, `missing field: ${path}`).not.toBeNull();
  return node as HTMLElement;
}

function input(container: HTMLElement, path: string): HTMLInputElement {
  const node = container.querySelector(`[data-config-input="${path}"]`);
  expect(node, `missing control: ${path}`).not.toBeNull();
  return node as HTMLInputElement;
}

/** Les dernières surcharges remontées par le formulaire. */
function overrides(onChange: ReturnType<typeof vi.fn>): Record<string, unknown> {
  expect(onChange, "the form must report its overrides").toHaveBeenCalled();
  const calls = onChange.mock.calls;
  return calls[calls.length - 1]![0] as Record<string, unknown>;
}

describe("ConfigForm — un champ par propriété du schéma (UI-19, CFG-03)", () => {
  it("rend chaque propriété de premier niveau, quel que soit son nom", () => {
    const { container } = renderForm();
    const paths = [...container.querySelectorAll("[data-config-field]")].map((node) =>
      node.getAttribute("data-config-field"),
    );
    for (const path of ["threshold", "enabled", "engine", "label", "retries", "tags"]) {
      expect(paths, `missing field: ${path}`).toContain(path);
    }
  });

  it("choisit le contrôle d'après le type de la propriété", () => {
    const { container } = renderForm();
    expect(input(container, "threshold").getAttribute("data-config-control")).toBe("number");
    expect(input(container, "enabled").getAttribute("data-config-control")).toBe("boolean");
    expect(input(container, "engine").getAttribute("data-config-control")).toBe("enum");
    expect(input(container, "label").getAttribute("data-config-control")).toBe("string");
    expect(input(container, "tags").getAttribute("data-config-control")).toBe("array");
  });

  it("affiche la valeur par défaut du schéma", () => {
    const { container } = renderForm();
    expect(input(container, "threshold").value).toBe("0.75");
    expect(input(container, "enabled").checked).toBe(true);
    expect(input(container, "engine").value).toBe("beta");
    expect(input(container, "label").value).toBe("sans titre");
    expect(input(container, "knobs.depth").value).toBe("7");
    expect(input(container, "knobs.gamma.shade").value).toBe("warm");
  });

  it("tire le libellé de `title` et l'explication de `description`", () => {
    const { container } = renderForm();
    const label = container.querySelector('[data-config-label="threshold"]');
    expect(label?.textContent).toContain("Seuil");
    const description = container.querySelector('[data-config-description="threshold"]');
    expect(description?.textContent).toContain("Entre 0 et 1.");
  });

  it("retombe sur le nom de la propriété quand le schéma n'a pas de `title`", () => {
    // Un champ sans libellé serait un champ muet : l'utilisateur ne saurait pas ce qu'il
    // règle. Le nom technique est une information pauvre, mais c'en est une.
    const { container } = renderForm();
    const label = container.querySelector('[data-config-label="untitled_knob"]');
    expect(label?.textContent?.trim()).not.toBe("");
  });

  it("ne montre pas d'explication là où le schéma n'en donne pas", () => {
    const { container } = renderForm();
    expect(container.querySelector('[data-config-description="enabled"]')).toBeNull();
  });

  it("traite un `anyOf` avec `null` comme le type qu'il autorise", () => {
    // `{"anyOf": [{"type": "integer"}, {"type": "null"}]}` est la forme que Pydantic
    // produit pour un entier facultatif (`delete_sources_after_days`). Sans ce cas, le
    // champ serait rendu comme une chaîne et enverrait "12" au lieu de 12.
    const { container } = renderForm();
    expect(input(container, "retries").getAttribute("data-config-control")).toBe("number");
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderForm();
    expect(container.textContent ?? "").not.toMatch(/\bconfig(Form)?\.[a-zA-Z.]+/);
  });
});

describe("ConfigForm — imbrication et `$ref` (UI-19, CFG-03)", () => {
  it("descend dans les sous-objets atteints par `$ref`", () => {
    const { container } = renderForm();
    expect(field(container, "knobs.depth")).not.toBeNull();
    // Deux niveaux : `knobs` → `$defs/KnobsConfig` → `gamma` → `$defs/GammaConfig`.
    expect(field(container, "knobs.gamma.shade")).not.toBeNull();
  });

  it("regroupe les champs d'un sous-objet sous son propre groupe", () => {
    const { container } = renderForm();
    const group = container.querySelector('[data-config-group="knobs"]');
    expect(group, "missing group: knobs").not.toBeNull();
    expect(group?.querySelector('[data-config-field="knobs.depth"]')).not.toBeNull();
    expect(group?.querySelector('[data-config-group="knobs.gamma"]')).not.toBeNull();
  });

  it("monte le schéma réellement publié et atteint ses options imbriquées", () => {
    // Le test décisif de CFG-03 : le vrai `config.schema.json`, avec son imbrication
    // (`properties.steps` → `$defs/StepsConfig` → `$defs/ChunkConfig`). S'arrêter au
    // premier niveau n'afficherait que neuf champs sur une centaine.
    const { container } = renderForm(publishedSchema);
    for (const path of [
      "steps.chunk.max_tokens",
      "steps.toc.verify.min_verified_ratio",
      "steps.extract.ocr.mode",
      "models.light.model",
      "limits.max_upload_mb",
    ]) {
      expect(
        container.querySelector(`[data-config-field="${path}"]`),
        `missing published option: ${path}`,
      ).not.toBeNull();
    }
  });
});

describe("ConfigForm — une propriété ajoutée au schéma, sans toucher au code (CFG-03)", () => {
  it("rend un champ dont le code ne peut rien savoir", () => {
    // `flux_capacitor` n'existe dans aucun modèle : il ne peut donc apparaître que si le
    // formulaire est piloté par le schéma. C'est l'exigence même de CFG-03.
    const extended = {
      ...SCHEMA,
      properties: {
        ...SCHEMA.properties,
        flux_capacitor: {
          type: "integer",
          default: 42,
          title: "Condensateur",
          description: "Ajouté au schéma, pas au code.",
        },
      },
    };
    const { container, onChange } = renderForm(extended);
    const control = input(container, "flux_capacitor");
    expect(control.getAttribute("data-config-control")).toBe("number");
    expect(control.value).toBe("42");
    expect(
      container.querySelector('[data-config-label="flux_capacitor"]')?.textContent,
    ).toContain("Condensateur");

    fireEvent.change(control, { target: { value: "99" } });
    expect(overrides(onChange)).toEqual({ flux_capacitor: 99 });
  });

  it("rend aussi un champ imbriqué ajouté dans un `$defs`", () => {
    const extended = {
      ...SCHEMA,
      $defs: {
        ...SCHEMA.$defs,
        GammaConfig: {
          type: "object",
          properties: {
            ...SCHEMA.$defs.GammaConfig.properties,
            spin: { type: "boolean", default: false, title: "Rotation" },
          },
        },
      },
    };
    const { container } = renderForm(extended);
    expect(field(container, "knobs.gamma.spin")).not.toBeNull();
    expect(input(container, "knobs.gamma.spin").getAttribute("data-config-control")).toBe(
      "boolean",
    );
  });

  it("suit un schéma remplacé en cours de route", () => {
    // Le schéma arrive en prop : il peut changer (chargement, version). Un formulaire
    // qui aurait figé ses champs au premier rendu ne verrait jamais le nouveau.
    const { container, rerender, onChange } = renderForm();
    expect(container.querySelector('[data-config-field="flux_capacitor"]')).toBeNull();

    rerender(
      <I18nProvider>
        <ConfigForm
          schema={
            {
              ...SCHEMA,
              properties: {
                ...SCHEMA.properties,
                flux_capacitor: { type: "integer", default: 42, title: "Condensateur" },
              },
            } as unknown as JsonSchema
          }
          onChange={onChange}
        />
      </I18nProvider>,
    );
    expect(container.querySelector('[data-config-field="flux_capacitor"]')).not.toBeNull();
  });
});

describe("ConfigForm — valeurs sentinelles et tableaux libres (UI-19, CFG-03)", () => {
  it("affiche une valeur `const` du schéma, et la laisse ressaisir", () => {
    // `{"anyOf": [{"type": "integer"}, {"const": "auto"}]}` est la forme réelle de
    // `steps.cover.page` et de `steps.preanalysis.head_pages`, dont le défaut est
    // `"auto"`. Rendu en champ numérique, ce défaut s'affichait vide et `auto` devenait
    // inatteignable alors que c'est la valeur normale.
    const { container, onChange } = renderForm({
      type: "object",
      properties: {
        page: { anyOf: [{ type: "integer" }, { const: "auto" }], default: "auto", title: "Page" },
      },
    });
    const control = input(container, "page");
    expect(control.value).toBe("auto");

    fireEvent.change(control, { target: { value: "3" } });
    // Numérique quand la saisie en a la forme : l'une des branches est un entier.
    expect(overrides(onChange)).toEqual({ page: 3 });
    fireEvent.change(control, { target: { value: "auto" } });
    expect(overrides(onChange)).toEqual({ page: "auto" });
  });

  it("ajoute une valeur `const` aux options d'une énumération", () => {
    // `scheduling.llm_schedule` vaut `now`, `off_peak` ou `auto` : sans la sentinelle, le
    // `<select>` affichait une valeur absente de ses options.
    const { container } = renderForm({
      type: "object",
      properties: {
        llm_schedule: {
          anyOf: [{ type: "string", enum: ["now", "off_peak"] }, { const: "auto" }],
          default: "auto",
          title: "Planification",
        },
      },
    });
    const options = [...input(container, "llm_schedule").querySelectorAll("option")];
    expect(options.map((option) => option.getAttribute("value"))).toEqual([
      "now",
      "off_peak",
      "auto",
    ]);
    expect(input(container, "llm_schedule").value).toBe("auto");
  });

  it("rend éditable un tableau sans énumération", () => {
    // `retries.backoff_seconds` et `ocr.force_vision_pages` sont des tableaux d'entiers :
    // sans ce cas, l'option s'affichait avec son libellé et aucun contrôle — une option
    // publiée que le panel montrait sans permettre de la régler.
    const { container, onChange } = renderForm({
      type: "object",
      properties: {
        backoff_seconds: {
          type: "array",
          items: { type: "integer" },
          default: [1, 5, 20],
          title: "Attentes",
        },
      },
    });
    const control = input(container, "backoff_seconds");
    expect(control.value).toBe("1, 5, 20");

    fireEvent.change(control, { target: { value: "2, 10" } });
    expect(overrides(onChange)).toEqual({ backoff_seconds: [2, 10] });
    fireEvent.change(control, { target: { value: "" } });
    expect(overrides(onChange)).toEqual({});
  });
});

describe("ConfigForm — surcharges partielles (UI-19, CFG-03, DATA-13)", () => {
  it("ne remonte rien tant que rien n'a été modifié", () => {
    const { onChange } = renderForm();
    // Au premier rendu il n'y a aucune surcharge : si le formulaire annonce quelque
    // chose, ce doit être l'objet vide.
    for (const call of onChange.mock.calls) {
      expect(call[0]).toEqual({});
    }
  });

  it("ne remonte que la valeur touchée, à sa place dans l'arbre", () => {
    const { container, onChange } = renderForm();
    fireEvent.change(input(container, "knobs.depth"), { target: { value: "9" } });
    // Et non `{knobs: {depth: 9, gamma: {shade: "warm"}}}` : les valeurs non touchées
    // viennent du preset et de la configuration par défaut de l'`admin` (DATA-13).
    expect(overrides(onChange)).toEqual({ knobs: { depth: 9 } });
  });

  it("accumule plusieurs modifications sans oublier les précédentes", () => {
    const { container, onChange } = renderForm();
    fireEvent.change(input(container, "threshold"), { target: { value: "0.5" } });
    fireEvent.click(input(container, "enabled"));
    fireEvent.change(input(container, "engine"), { target: { value: "alpha" } });
    fireEvent.change(input(container, "knobs.gamma.shade"), { target: { value: "cold" } });

    expect(overrides(onChange)).toEqual({
      threshold: 0.5,
      enabled: false,
      engine: "alpha",
      knobs: { gamma: { shade: "cold" } },
    });
  });

  it("remonte un nombre comme un nombre, pas comme une chaîne", () => {
    // `PipelineConfig` est validé par Pydantic : `{"steps": {"chunk": {"max_tokens":
    // "512"}}}` serait refusé par `POST /jobs`, et le dépôt échouerait après le
    // téléversement — au pire moment.
    const { container, onChange } = renderForm();
    fireEvent.change(input(container, "threshold"), { target: { value: "0.5" } });
    expect(typeof (overrides(onChange) as { threshold: unknown }).threshold).toBe("number");
    fireEvent.click(input(container, "enabled"));
    expect(typeof (overrides(onChange) as { enabled: unknown }).enabled).toBe("boolean");
  });

  it("propose exactement les valeurs de l'énumération", () => {
    const { container } = renderForm();
    const options = [...input(container, "engine").querySelectorAll("option")];
    expect(options.map((option) => option.getAttribute("value"))).toEqual(["alpha", "beta"]);
  });

  it("remonte un tableau comme un tableau", () => {
    const { container, onChange } = renderForm();
    const green = container.querySelector('[data-config-option="tags:green"]');
    expect(green, "missing option: tags:green").not.toBeNull();
    expect((green as HTMLInputElement).checked).toBe(true);
    expect(
      (container.querySelector('[data-config-option="tags:blue"]') as HTMLInputElement).checked,
    ).toBe(false);

    fireEvent.click(green as HTMLInputElement);
    expect(overrides(onChange)).toEqual({ tags: ["red"] });
  });

  it("laisse vide un champ sans valeur par défaut et ne l'envoie pas", () => {
    const { container, onChange } = renderForm({
      type: "object",
      properties: { mandatory_knob: { type: "integer", title: "Sans défaut" } },
    });
    expect(input(container, "mandatory_knob").value).toBe("");
    for (const call of onChange.mock.calls) {
      expect(call[0]).toEqual({});
    }
  });

  it("retire la surcharge d'un champ vidé plutôt que d'envoyer zéro", () => {
    // `Number("")` vaut 0. Vider `steps.chunk.max_tokens`, dont le schéma porte
    // `exclusiveMinimum: 0`, enverrait donc une valeur que Pydantic refuse — et le refus
    // arriverait **après** le téléversement du PDF, au pire moment. Un champ vidé veut
    // dire « je n'y touche pas ».
    const { container, onChange } = renderForm();
    fireEvent.change(input(container, "threshold"), { target: { value: "0.5" } });
    expect(overrides(onChange)).toEqual({ threshold: 0.5 });

    fireEvent.change(input(container, "threshold"), { target: { value: "" } });
    expect(overrides(onChange)).toEqual({});
  });

  it("retire aussi les niveaux devenus vides", () => {
    const { container, onChange } = renderForm();
    fireEvent.change(input(container, "knobs.depth"), { target: { value: "9" } });
    expect(overrides(onChange)).toEqual({ knobs: { depth: 9 } });

    fireEvent.change(input(container, "knobs.depth"), { target: { value: "" } });
    // Et non `{knobs: {}}` : un objet vide dans le corps n'est pas la même chose
    // qu'une absence, et il traverserait la fusion (DATA-13).
    expect(overrides(onChange)).toEqual({});
  });

  it("reste lisible pour un schéma sans aucune propriété", () => {
    const { container } = renderForm({ type: "object", properties: {} });
    expect(container.querySelectorAll("[data-config-field]").length).toBe(0);
    expect(container.querySelector("[data-config-empty]")).not.toBeNull();
  });
});

describe("ConfigForm — surcharges déjà enregistrées (UI-19, UI-21, DATA-13)", () => {
  // `initial` est la prop facultative qu'ajoute T-062 : les surcharges affichées à
  // l'ouverture. Le volet d'administration y passe le fragment `AdminDefaults` servi par
  // `GET /admin/config`, pour que l'`admin` relise ses réglages au lieu de les effacer en
  // ne les resaisissant pas.

  it("ouvre chaque champ sur la valeur fournie, et les autres sur le défaut du schéma", () => {
    const { container } = renderFormWithInitial({ threshold: 0.5, knobs: { depth: 9 } });
    expect(input(container, "threshold").value).toBe("0.5");
    expect(input(container, "knobs.depth").value).toBe("9");
    // Non fournies : elles restent au défaut du schéma, et ne deviennent pas des
    // surcharges par le seul fait d'être affichées.
    expect(input(container, "engine").value).toBe("beta");
    expect(input(container, "knobs.gamma.shade").value).toBe("warm");
  });

  it("n'annonce jamais un fragment vide alors que des surcharges sont fournies", () => {
    // Annoncer `{}` à l'ouverture ferait d'un enregistrement sans modification un
    // remplacement du fragment par un fragment vide : l'effacement silencieux que T-062
    // ferme. Le formulaire peut n'annoncer **rien** tant que l'utilisateur n'a rien
    // touché (le parent garde alors le fragment qu'il a passé) ; ce qu'il ne peut pas,
    // c'est annoncer moins que ce qu'il affiche.
    const initial = { threshold: 0.5, knobs: { depth: 9 } };
    const { onChange } = renderFormWithInitial(initial);
    for (const call of onChange.mock.calls) {
      expect(call[0]).toEqual(initial);
    }
  });

  it("fusionne la modification sans perdre les surcharges non touchées", () => {
    const { container, onChange } = renderFormWithInitial({ threshold: 0.5, knobs: { depth: 9 } });
    fireEvent.change(input(container, "engine"), { target: { value: "alpha" } });
    expect(overrides(onChange)).toEqual({ threshold: 0.5, engine: "alpha", knobs: { depth: 9 } });
  });

  it("retire la surcharge d'un champ fourni puis vidé", () => {
    // Un réglage par défaut doit pouvoir être retiré : vider le champ supprime la
    // surcharge, et les niveaux devenus vides disparaissent avec elle (DATA-13).
    const { container, onChange } = renderFormWithInitial({ threshold: 0.5, knobs: { depth: 9 } });
    fireEvent.change(input(container, "threshold"), { target: { value: "" } });
    expect(overrides(onChange)).toEqual({ knobs: { depth: 9 } });

    fireEvent.change(input(container, "knobs.depth"), { target: { value: "" } });
    expect(overrides(onChange)).toEqual({});
  });

  it("ne change rien pour l'écran de dépôt, qui ne fournit aucune valeur initiale", () => {
    // UI-19 : `POST /jobs` fusionne référence < `AdminDefaults` < preset < requête. Sans
    // `initial`, le formulaire ne remonte que ce que l'utilisateur modifie — renvoyer
    // davantage écraserait le preset qu'il vient de choisir.
    const { container, onChange } = renderForm();
    for (const call of onChange.mock.calls) {
      expect(call[0]).toEqual({});
    }
    fireEvent.change(input(container, "knobs.depth"), { target: { value: "9" } });
    expect(overrides(onChange)).toEqual({ knobs: { depth: 9 } });
  });
});
