// Exigences visées : UI-19 — écran de dépôt : téléversement simple ou multiple, sélection
// d'un preset (lu de `web/presets.json`, CFG-05), panel de configuration généré depuis le
// JSON Schema (CFG-03, composant `config-form`), choix du mode de planification pour un
// lot (`LlmSchedule`, SCH-07) et déclaration de droits pour un `tester` (NFR-32).
//
// **Le chemin d'envoi dépend du rôle de l'appelant**, lu par `GET /me` (`User.role`,
// rôles cumulatifs `viewer < tester < oneshot < batch < admin`, ROLE-10) :
//
// - un `tester` ne peut pas lancer de job (ROLE-02) : il soumet une **demande**
//   (`POST /requests`), avec le **texte** de sa déclaration de droits — l'horodatage est
//   posé par le serveur (NFR-32) ;
// - un `oneshot` avec un seul fichier lance un job (`POST /jobs`, ROLE-03) ;
// - plusieurs fichiers forment un lot (`POST /batches`, ROLE-04), en **un seul** appel :
//   sans `batch_id` partagé, ni la revue groupée (SEQ-10) ni la liste des batchs (SEQ-13)
//   ne retrouveraient les documents ensemble.
//
// C'est le rôle qui décide, et non un essai suivi d'un refus : proposer un bouton de
// lancement à un `tester` promettrait une action que l'API refuse (API-03).
//
// L'écran ne parle pas à l'API : il reçoit le rôle, les presets et le schéma en props, et
// remonte la soumission par rappel (QA-06, UI-03). Le dépôt des octets lui-même passe par
// `POST /uploads` puis l'URL signée (`putToSignedUrl`), dans `api/ingestion.ts` : l'API ne
// voit jamais les octets du PDF (NFR-20).
//
// Ce fichier n'est pas traçable par `scripts/trace.py` : la traçabilité d'UI-19 est portée
// par `tests/unit/web/test_ingestion.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { I18nProvider } from "@/i18n";
import { NewIngestion } from "@/pages/NewIngestion";

const PRESETS = ["arabic_scanned", "fast", "quality"];

/** Schéma minimal : le panel générique est testé par `ConfigForm.test.tsx`. */
const SCHEMA = {
  type: "object",
  properties: {
    threshold: { type: "number", default: 0.75, title: "Seuil" },
    knobs: { $ref: "#/$defs/KnobsConfig", default: { depth: 7 } },
  },
  $defs: {
    KnobsConfig: {
      type: "object",
      properties: { depth: { type: "integer", default: 7, title: "Profondeur" } },
    },
  },
};

function pdf(name: string): File {
  return new File(["%PDF-1.7"], name, { type: "application/pdf" });
}

const MUQADDIMA = "muqaddima.pdf";
const KITAB = "kitab-al-ibar.pdf";
const DISCOURS = "discours-de-la-methode.pdf";

function renderIngestion(role: string) {
  const onSubmit = vi.fn();
  const result = render(
    <MemoryRouter initialEntries={["/ingestion"]}>
      <I18nProvider>
        <NewIngestion
          role={role as never}
          presets={PRESETS}
          configSchema={SCHEMA as never}
          onSubmit={onSubmit}
        />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onSubmit };
}

function control(container: HTMLElement, selector: string): HTMLInputElement {
  const node = container.querySelector(selector);
  expect(node, `missing control: ${selector}`).not.toBeNull();
  return node as HTMLInputElement;
}

function choose(container: HTMLElement, ...names: string[]): void {
  fireEvent.change(control(container, "[data-ingestion-files]"), {
    target: { files: names.map(pdf) },
  });
}

function submitButton(container: HTMLElement): HTMLButtonElement {
  return control(container, "[data-ingestion-submit]") as unknown as HTMLButtonElement;
}

type Submission = {
  kind: string;
  files: File[];
  preset: string | null;
  config: Record<string, unknown>;
  llmSchedule: string | null;
  rightsDeclaration: string | null;
};

function submitted(onSubmit: ReturnType<typeof vi.fn>): Submission {
  expect(onSubmit, "the launch control must report one submission").toHaveBeenCalledTimes(1);
  return onSubmit.mock.calls[0]![0] as Submission;
}

describe("NewIngestion — téléversement simple ou multiple (UI-19)", () => {
  it("liste les fichiers choisis sous leur nom d'origine", () => {
    const { container } = renderIngestion("batch");
    choose(container, MUQADDIMA, KITAB);
    const rows = [...container.querySelectorAll("[data-ingestion-file]")];
    expect(rows.map((row) => row.getAttribute("data-ingestion-file"))).toEqual([
      MUQADDIMA,
      KITAB,
    ]);
  });

  it("n'autorise le choix multiple qu'à qui peut lancer un lot", () => {
    // `POST /batches` exige le rôle `batch` (ROLE-04) et `POST /requests` ne porte qu'un
    // seul `upload_uri` : laisser choisir cinq fichiers à un `oneshot` ou à un `tester`
    // serait promettre un lot que l'API refuserait.
    expect(control(renderIngestion("batch").container, "[data-ingestion-files]").multiple).toBe(
      true,
    );
    expect(control(renderIngestion("admin").container, "[data-ingestion-files]").multiple).toBe(
      true,
    );
    expect(control(renderIngestion("oneshot").container, "[data-ingestion-files]").multiple).toBe(
      false,
    );
    expect(control(renderIngestion("tester").container, "[data-ingestion-files]").multiple).toBe(
      false,
    );
  });

  it("ne lance rien tant qu'aucun fichier n'est choisi", () => {
    const { container, onSubmit } = renderIngestion("batch");
    const button = submitButton(container);
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderIngestion("batch");
    choose(container, MUQADDIMA);
    expect(container.textContent ?? "").not.toMatch(/\bingestion\.[a-zA-Z.]+/);
  });
});

describe("NewIngestion — le rôle décide de la soumission (UI-19, ROLE-10)", () => {
  it("annonce ce qui sera fait avant le clic", () => {
    // Trois destinations très différentes — une demande à valider par un `admin`, un job,
    // un lot — pour un même écran : l'utilisateur doit savoir laquelle l'attend.
    const batch = renderIngestion("batch");
    choose(batch.container, MUQADDIMA);
    expect(
      control(batch.container, "[data-ingestion-mode]").getAttribute("data-ingestion-mode"),
    ).toBe("job");
    choose(batch.container, MUQADDIMA, KITAB);
    expect(
      control(batch.container, "[data-ingestion-mode]").getAttribute("data-ingestion-mode"),
    ).toBe("batch");

    const tester = renderIngestion("tester");
    choose(tester.container, MUQADDIMA);
    expect(
      control(tester.container, "[data-ingestion-mode]").getAttribute("data-ingestion-mode"),
    ).toBe("request");
  });

  it("lance un document seul comme un job One Shot", () => {
    const { container, onSubmit } = renderIngestion("oneshot");
    choose(container, MUQADDIMA);
    fireEvent.click(submitButton(container));

    const submission = submitted(onSubmit);
    expect(submission.kind).toBe("job");
    expect(submission.files.map((file) => file.name)).toEqual([MUQADDIMA]);
    expect(submission.rightsDeclaration).toBeNull();
  });

  it("lance plusieurs documents comme un seul lot", () => {
    const { container, onSubmit } = renderIngestion("batch");
    choose(container, MUQADDIMA, KITAB, DISCOURS);
    fireEvent.click(submitButton(container));

    const submission = submitted(onSubmit);
    expect(submission.kind).toBe("batch");
    expect(submission.files.map((file) => file.name)).toEqual([MUQADDIMA, KITAB, DISCOURS]);
  });

  it("lance un document seul en One Shot même pour un rôle `batch`", () => {
    // Les rôles sont cumulatifs (ROLE-10) : un `batch` lance aussi du One Shot. Un lot
    // d'un seul document créerait un `batch_id` inutile et ferait passer le document par
    // la revue groupée pour rien.
    const { container, onSubmit } = renderIngestion("batch");
    choose(container, MUQADDIMA);
    fireEvent.click(submitButton(container));
    expect(submitted(onSubmit).kind).toBe("job");
  });

  it("n'offre aucun dépôt à un `viewer`", () => {
    // §3.2 : un `viewer` ne dépose rien. L'écran le dit au lieu d'offrir un formulaire
    // dont chaque envoi serait refusé.
    const { container } = renderIngestion("viewer");
    expect(container.querySelector("[data-ingestion-forbidden]")).not.toBeNull();
    expect(container.querySelector("[data-ingestion-submit]")).toBeNull();
  });
});

describe("NewIngestion — déclaration de droits d'un `tester` (UI-19, NFR-32)", () => {
  it("exige le texte de la déclaration avant de soumettre", () => {
    const { container, onSubmit } = renderIngestion("tester");
    choose(container, MUQADDIMA);

    const button = submitButton(container);
    expect(button.disabled, "a request without a rights declaration must not be sent").toBe(true);
    fireEvent.click(button);
    expect(onSubmit).not.toHaveBeenCalled();

    fireEvent.change(control(container, "[data-ingestion-rights]"), {
      target: { value: "Domaine public, édition de 1867." },
    });
    expect(submitButton(container).disabled).toBe(false);
  });

  it("soumet une demande portant le texte de la déclaration", () => {
    const { container, onSubmit } = renderIngestion("tester");
    choose(container, MUQADDIMA);
    fireEvent.change(control(container, "[data-ingestion-rights]"), {
      target: { value: "Domaine public, édition de 1867." },
    });
    fireEvent.click(submitButton(container));

    const submission = submitted(onSubmit);
    expect(submission.kind).toBe("request");
    expect(submission.rightsDeclaration).toBe("Domaine public, édition de 1867.");
  });

  it("n'horodate pas la déclaration côté client", () => {
    // NFR-32 : la déclaration est horodatée, mais par le serveur (`DeclarationBody{text}`
    // à l'aller, `RightsDeclaration{text, declared_at}` en base). Une date venue du
    // navigateur serait celle d'une horloge réglable : elle ne prouverait rien.
    const { container, onSubmit } = renderIngestion("tester");
    choose(container, MUQADDIMA);
    fireEvent.change(control(container, "[data-ingestion-rights]"), {
      target: { value: "Sous licence." },
    });
    fireEvent.click(submitButton(container));

    const keys = Object.keys(submitted(onSubmit) as unknown as Record<string, unknown>);
    expect(keys.filter((key) => /declared|timestamp|At$/i.test(key))).toEqual([]);
  });

  it("ne demande pas de déclaration à qui lance ses jobs lui-même", () => {
    // NFR-32 ne vise que le `tester`, dont la demande est validée par un `admin`
    // (ROLE-02). Un champ obligatoire de plus pour un `oneshot` serait une invention.
    for (const role of ["oneshot", "batch"]) {
      const { container } = renderIngestion(role);
      expect(container.querySelector("[data-ingestion-rights]")).toBeNull();
    }
  });

  it("ne propose ni preset ni configuration à un `tester`", () => {
    // `POST /requests` ne porte que `{upload_uri, rights_declaration}` : la configuration
    // de la demande est celle que l'`admin` fixera à l'approbation. Offrir le panel ici
    // afficherait des réglages qui ne partiraient nulle part.
    const { container } = renderIngestion("tester");
    expect(container.querySelector("[data-ingestion-preset]")).toBeNull();
    expect(container.querySelector("[data-ingestion-config]")).toBeNull();
    expect(container.querySelector("[data-ingestion-schedule]")).toBeNull();
  });
});

describe("NewIngestion — preset et panel de configuration (UI-19, CFG-03, CFG-05)", () => {
  it("propose les presets reçus, et aucun autre", () => {
    const { container } = renderIngestion("oneshot");
    const options = [...control(container, "[data-ingestion-preset]").querySelectorAll("option")];
    const values = options.map((option) => option.getAttribute("value"));
    // Une option vide d'abord : aucun preset est un choix légitime
    // (`JobRequest.preset` est facultatif).
    expect(values.filter((value) => value !== "" && value !== null)).toEqual(PRESETS);
  });

  it("remonte le preset choisi", () => {
    const { container, onSubmit } = renderIngestion("oneshot");
    choose(container, MUQADDIMA);
    fireEvent.change(control(container, "[data-ingestion-preset]"), { target: { value: "fast" } });
    fireEvent.click(submitButton(container));
    expect(submitted(onSubmit).preset).toBe("fast");
  });

  it("monte le panel généré depuis le schéma reçu", () => {
    const { container } = renderIngestion("oneshot");
    const panel = control(container, "[data-ingestion-config]");
    expect(panel.querySelector('[data-config-field="threshold"]')).not.toBeNull();
    // L'imbrication aussi : c'est le schéma qui commande, pas l'écran (CFG-03).
    expect(panel.querySelector('[data-config-field="knobs.depth"]')).not.toBeNull();
  });

  it("n'envoie que les valeurs modifiées de la configuration", () => {
    // Précédence de fusion : référence < `AdminDefaults` < preset < requête (DATA-13).
    // Envoyer tout le formulaire écraserait le preset que l'utilisateur vient de choisir.
    const { container, onSubmit } = renderIngestion("oneshot");
    choose(container, MUQADDIMA);
    fireEvent.change(control(container, '[data-config-input="knobs.depth"]'), {
      target: { value: "9" },
    });
    fireEvent.click(submitButton(container));
    expect(submitted(onSubmit).config).toEqual({ knobs: { depth: 9 } });
  });

  it("envoie une configuration vide quand le panel n'a pas été touché", () => {
    const { container, onSubmit } = renderIngestion("oneshot");
    choose(container, MUQADDIMA);
    fireEvent.click(submitButton(container));
    const submission = submitted(onSubmit);
    expect(submission.config).toEqual({});
    expect(submission.preset).toBeNull();
  });
});

describe("NewIngestion — mode de planification (UI-19, SCH-07)", () => {
  it("propose les deux modes de `LlmSchedule`", () => {
    const { container } = renderIngestion("batch");
    choose(container, MUQADDIMA, KITAB);
    const options = [...control(container, "[data-ingestion-schedule]").querySelectorAll("option")];
    expect(options.map((option) => option.getAttribute("value"))).toEqual(["now", "off_peak"]);
    // Les libellés viennent de `fr.json` : pas la valeur brute de l'énumération.
    expect(options[1]!.textContent ?? "").not.toMatch(/^off_peak$/);
  });

  it("choisit `off_peak` par défaut pour un lot et `now` pour un document seul", () => {
    // SCH-07. Les heures creuses sont le seul levier de coût d'un lot (NFR-01) : le
    // défaut compte plus que l'existence du contrôle, puisque c'est lui qu'on garde.
    const { container } = renderIngestion("batch");
    choose(container, MUQADDIMA);
    expect(control(container, "[data-ingestion-schedule]").value).toBe("now");
    choose(container, MUQADDIMA, KITAB);
    expect(control(container, "[data-ingestion-schedule]").value).toBe("off_peak");
  });

  it("n'envoie aucun mode tant que l'utilisateur n'en a pas choisi", () => {
    // Le défaut affiché vient de SCH-07, que le noyau résout déjà
    // (`core.config.resolve_llm_schedule`). L'envoyer quand même écraserait un preset
    // (CFG-05) ou un `AdminDefaults` (DATA-13) fixant `scheduling.llm_schedule` : la
    // requête a la précédence la plus forte, et on la détournerait pour une valeur que
    // personne n'a demandée.
    const { container, onSubmit } = renderIngestion("batch");
    choose(container, MUQADDIMA, KITAB);
    expect(control(container, "[data-ingestion-schedule]").value).toBe("off_peak");

    fireEvent.click(submitButton(container));
    expect(submitted(onSubmit).llmSchedule).toBeNull();
  });

  it("remonte le mode choisi plutôt que le défaut", () => {
    const { container, onSubmit } = renderIngestion("batch");
    choose(container, MUQADDIMA, KITAB);
    fireEvent.change(control(container, "[data-ingestion-schedule]"), {
      target: { value: "now" },
    });
    fireEvent.click(submitButton(container));

    const submission = submitted(onSubmit);
    expect(submission.kind).toBe("batch");
    expect(submission.llmSchedule).toBe("now");
  });

  it("garde le mode choisi quand un fichier est ajouté ensuite", () => {
    // Un défaut qui écraserait un choix explicite ferait payer les heures pleines à qui
    // avait demandé les heures creuses, ou l'inverse.
    const { container, onSubmit } = renderIngestion("batch");
    choose(container, MUQADDIMA);
    fireEvent.change(control(container, "[data-ingestion-schedule]"), {
      target: { value: "off_peak" },
    });
    choose(container, MUQADDIMA, KITAB);
    expect(control(container, "[data-ingestion-schedule]").value).toBe("off_peak");

    fireEvent.click(submitButton(container));
    expect(submitted(onSubmit).llmSchedule).toBe("off_peak");
  });
});
