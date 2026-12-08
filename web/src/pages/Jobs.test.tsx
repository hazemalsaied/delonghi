// Exigences visées : UI-20 — suivi d'un job : état du document (§5.3), statut par séquence
// et par étape (§5.1), heure prévue des étapes `scheduled` (`JobStep.scheduled_for`,
// SCH-03), relevé de chaque étape, relance d'une étape
// (`POST /books/{slug}/steps/{step}/rerun`, STEP-09) et exécution immédiate
// (`POST /jobs/{job_id}/run-now`, SCH-08).
//
// **Les « journaux » d'UI-20 n'ont aucune route.** Le §12 n'en expose pas, et NFR-40
// décrit les journaux structurés de la plateforme, lisibles dans Cloud Logging. Ce que
// l'écran peut montrer est le **relevé** du job, que `GET /jobs/{job_id}` rend tout
// entier : par étape, son statut, ses horodatages (`started_at`, `ended_at`), ses
// artefacts (`artifact_uris`) et son erreur (`StepError{code, message, trace}`, STEP-07).
// Aucun test de ce fichier n'appelle une route de journaux.
//
// L'écran reçoit tout en props et remonte ses actions par rappel (QA-06, UI-03).
//
// Ce fichier n'est pas traçable par `scripts/trace.py` : la traçabilité d'UI-20 est portée
// par `tests/unit/web/test_ingestion.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Jobs } from "@/pages/Jobs";

type IngestionJob = components["schemas"]["IngestionJob"];
type JobStep = components["schemas"]["JobStep"];
type RerunPlanned = components["schemas"]["RerunPlanned"];

const JOB_ID = "8c1d2e3f4a5b";
const SLUG = "muqaddima-0a1b2c3d";

const ERROR = {
  code: "PDF_ENCRYPTED",
  message: "Le PDF est chiffré et ne peut pas être lu.",
  trace: "Traceback (most recent call last): …",
};

/** Un relevé couvrant les sept statuts du §5.1 : ils ne se montrent pas de la même façon. */
const STEPS = [
  {
    step: "P0",
    status: "done",
    started_at: "2026-12-01T08:00:00Z",
    ended_at: "2026-12-01T08:01:30Z",
    artifact_uris: [`runs/${SLUG}/source.pdf`, `runs/${SLUG}/v1/00_ingest/manifest.json`],
    scheduled_for: null,
    error: null,
    request: null,
  },
  {
    step: "P1",
    status: "running",
    started_at: "2026-12-01T08:01:30Z",
    ended_at: null,
    artifact_uris: [],
    scheduled_for: null,
    error: null,
    request: null,
  },
  {
    step: "P3",
    status: "failed",
    started_at: "2026-12-01T08:02:00Z",
    ended_at: "2026-12-01T08:02:05Z",
    artifact_uris: [],
    scheduled_for: null,
    error: ERROR,
    request: null,
  },
  {
    step: "P4",
    status: "scheduled",
    started_at: null,
    ended_at: null,
    artifact_uris: [],
    scheduled_for: "2026-12-01T22:00:00Z",
    error: null,
    request: null,
  },
  {
    step: "P6",
    status: "review",
    started_at: "2026-12-01T08:05:00Z",
    ended_at: "2026-12-01T08:05:40Z",
    artifact_uris: [],
    scheduled_for: null,
    error: null,
    request: null,
  },
  {
    step: "P5",
    status: "skipped",
    started_at: null,
    ended_at: null,
    artifact_uris: [],
    scheduled_for: null,
    error: null,
    request: null,
  },
  {
    step: "P7",
    status: "pending",
    started_at: null,
    ended_at: null,
    artifact_uris: [],
    scheduled_for: null,
    error: null,
    request: null,
  },
] as unknown as JobStep[];

function job(overrides: Record<string, unknown> = {}): IngestionJob {
  return {
    schema_version: "1.0.0",
    id: JOB_ID,
    slug: SLUG,
    version: 1,
    user_id: "user-1",
    batch_id: null,
    mode: "oneshot",
    llm_schedule: "off_peak",
    review_gate: "required",
    sequence: "A",
    status: "running",
    steps: STEPS,
    config: {},
    created_at: "2026-12-01T07:59:00Z",
    ...overrides,
  } as unknown as IngestionJob;
}

function renderJobs(
  options: {
    job?: IngestionJob;
    documentState?: string | null;
    rerun?: RerunPlanned | null;
    canRunNow?: boolean;
  } = {},
) {
  const onRerunStep = vi.fn();
  const onRunNow = vi.fn();
  const result = render(
    <MemoryRouter initialEntries={[`/jobs/${JOB_ID}`]}>
      <I18nProvider>
        <Jobs
          job={options.job ?? job()}
          documentState={
            (options.documentState === undefined
              ? "analysis_running"
              : options.documentState) as never
          }
          rerun={options.rerun ?? null}
          canRunNow={options.canRunNow ?? true}
          onRerunStep={onRerunStep}
          onRunNow={onRunNow}
        />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onRerunStep, onRunNow };
}

function control(container: HTMLElement, selector: string): HTMLInputElement {
  const node = container.querySelector(selector);
  expect(node, `missing element: ${selector}`).not.toBeNull();
  return node as HTMLInputElement;
}

function row(container: HTMLElement, step: string): HTMLElement {
  return control(container, `[data-job-step="${step}"]`);
}

function runNowButton(container: HTMLElement): HTMLButtonElement {
  return control(container, "[data-job-run-now]") as unknown as HTMLButtonElement;
}

describe("Jobs — état du document, séquence et statut du job (UI-20)", () => {
  it("affiche l'état du document en clair", () => {
    const { container } = renderJobs({ documentState: "awaiting_validation" });
    const state = control(container, "[data-job-state]");
    expect(state.textContent?.trim()).not.toBe("");
    expect(state.textContent ?? "").not.toMatch(/^awaiting_validation$/);
  });

  it("distingue l'état du document du statut du job", () => {
    // Un job de séquence A au statut `done` laisse le document `awaiting_validation` :
    // l'un dit que la machine a fini, l'autre qu'un humain doit agir. Les confondre
    // ferait attendre une suite qui ne viendra pas sans validation (SEQ-02).
    const { container } = renderJobs({
      job: job({ status: "done" }),
      documentState: "awaiting_validation",
    });
    expect(control(container, "[data-job-status]").getAttribute("data-job-status")).toBe("done");
    expect(container.querySelector("[data-job-state]")?.textContent ?? "").not.toMatch(
      /^awaiting_validation$/,
    );
  });

  it("affiche la séquence en cours", () => {
    const { container } = renderJobs();
    const sequence = control(container, "[data-job-sequence]");
    expect(sequence.getAttribute("data-job-sequence")).toBe("A");
    expect(sequence.textContent?.trim()).not.toBe("");
  });

  it("reste lisible quand l'état du document n'est pas connu", () => {
    const { container } = renderJobs({ documentState: null });
    expect(container.querySelector("[data-job-status]")).not.toBeNull();
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderJobs();
    expect(container.textContent ?? "").not.toMatch(/\bjobs?\.[a-zA-Z.]+/);
  });
});

describe("Jobs — statut de chaque étape (UI-20, STEP-05)", () => {
  it("rend une ligne par étape, dans l'ordre reçu", () => {
    const { container } = renderJobs();
    const rows = [...container.querySelectorAll("[data-job-step]")];
    expect(rows.map((node) => node.getAttribute("data-job-step"))).toEqual(
      STEPS.map((step) => step.step),
    );
  });

  it("affiche le statut de chaque étape en clair", () => {
    // `skipped` (désactivée par la configuration) et `failed` sont deux fins d'étape très
    // différentes : les confondre ferait chercher une panne là où il y a un réglage.
    const { container } = renderJobs();
    const labels = new Set<string>();
    for (const step of STEPS) {
      const node = control(container, `[data-step-status="${step.step}"]`);
      const text = (node.textContent ?? "").trim();
      expect(text, `missing label for ${step.step}`).not.toBe("");
      expect(text).not.toBe(step.status);
      labels.add(text);
    }
    expect(labels.size, "each status must have its own label").toBe(STEPS.length);
  });
});

describe("Jobs — heure prévue d'une étape planifiée (UI-20, SCH-03)", () => {
  it("affiche l'heure de reprise d'une étape `scheduled`", () => {
    // Sans elle, un job en heures creuses paraît bloqué : rien ne distingue « reprend à
    // 22:00 » de « ne repartira jamais », et l'utilisateur relance une étape qui n'a
    // aucun problème.
    const { container } = renderJobs();
    const due = control(container, '[data-step-scheduled-for="P4"]');
    expect(due.textContent?.trim()).not.toBe("");
    expect(row(container, "P4").textContent).toContain(due.textContent?.trim());
  });

  it("n'affiche aucune heure prévue pour une étape qui n'attend pas de fenêtre", () => {
    const { container } = renderJobs();
    for (const step of ["P0", "P1", "P3", "P5", "P7"]) {
      expect(
        row(container, step).querySelector("[data-step-scheduled-for]"),
        `${step} has no due time`,
      ).toBeNull();
    }
  });

  it("retire l'heure prévue dès que l'étape a démarré", () => {
    // Le job est relu pendant que le worker avance : une heure de reprise laissée sur une
    // étape `running` annoncerait une attente déjà terminée.
    const { container, rerender, onRerunStep, onRunNow } = renderJobs();
    expect(container.querySelector('[data-step-scheduled-for="P4"]')).not.toBeNull();

    const started = STEPS.map((step) =>
      step.step === "P4"
        ? { ...step, status: "running", started_at: "2026-12-01T22:00:10Z", scheduled_for: null }
        : step,
    );
    rerender(
      <MemoryRouter initialEntries={[`/jobs/${JOB_ID}`]}>
        <I18nProvider>
          <Jobs
            job={job({ steps: started })}
            documentState={"analysis_running" as never}
            rerun={null}
            canRunNow
            onRerunStep={onRerunStep}
            onRunNow={onRunNow}
          />
        </I18nProvider>
      </MemoryRouter>,
    );
    expect(container.querySelector('[data-step-scheduled-for="P4"]')).toBeNull();
  });
});

describe("Jobs — relevé de chaque étape (UI-20, STEP-07)", () => {
  it("affiche les horodatages d'une étape terminée", () => {
    const { container } = renderJobs();
    expect(control(container, '[data-step-started-at="P0"]').textContent?.trim()).not.toBe("");
    expect(control(container, '[data-step-ended-at="P0"]').textContent?.trim()).not.toBe("");
  });

  it("n'invente pas d'horodatage pour une étape qui n'a pas commencé", () => {
    const { container } = renderJobs();
    expect(row(container, "P7").querySelector("[data-step-started-at]")).toBeNull();
    expect(row(container, "P7").querySelector("[data-step-ended-at]")).toBeNull();
    // Une étape en cours a un début et pas de fin.
    expect(row(container, "P1").querySelector("[data-step-started-at]")).not.toBeNull();
    expect(row(container, "P1").querySelector("[data-step-ended-at]")).toBeNull();
  });

  it("liste les artefacts produits par une étape", () => {
    const { container } = renderJobs();
    const artifacts = [...row(container, "P0").querySelectorAll("[data-step-artifact]")];
    expect(artifacts.map((node) => node.getAttribute("data-step-artifact"))).toEqual([
      `runs/${SLUG}/source.pdf`,
      `runs/${SLUG}/v1/00_ingest/manifest.json`,
    ]);
    expect(row(container, "P1").querySelectorAll("[data-step-artifact]").length).toBe(0);
  });

  it("affiche l'erreur d'une étape en échec, avec son code et son message", () => {
    // STEP-07 : l'erreur est enregistrée avec un code, un message et la trace. Le code
    // seul ne dit rien à l'utilisateur, le message seul ne qualifie pas la panne.
    const { container } = renderJobs();
    const error = control(container, '[data-step-error="PDF_ENCRYPTED"]');
    expect(error.textContent).toContain(ERROR.message);
    expect(row(container, "P3").contains(error)).toBe(true);
  });

  it("rend la trace accessible sans la mettre au premier plan", () => {
    const { container } = renderJobs();
    const trace = control(container, '[data-step-trace="P3"]');
    expect(trace.textContent).toContain("Traceback");
  });

  it("n'affiche pas d'erreur pour une étape qui n'a pas échoué", () => {
    const { container } = renderJobs();
    for (const step of ["P0", "P1", "P4", "P5", "P6", "P7"]) {
      expect(row(container, step).querySelector("[data-step-error]"), step).toBeNull();
    }
  });
});

describe("Jobs — relance d'une étape (UI-20, STEP-09)", () => {
  it("remonte la relance de l'étape demandée", () => {
    const { container, onRerunStep } = renderJobs();
    fireEvent.click(control(container, '[data-step-rerun="P3"]'));
    expect(onRerunStep).toHaveBeenCalledTimes(1);
    expect(onRerunStep).toHaveBeenCalledWith("P3");
  });

  it("ne propose pas de relancer une étape en cours", () => {
    // Relancer une étape `running` la ferait tourner deux fois : la route planifie la
    // relance sans attendre la fin de l'exécution en cours (ARCH-06).
    const { container, onRerunStep } = renderJobs();
    const button = control(container, '[data-step-rerun="P1"]');
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onRerunStep).not.toHaveBeenCalled();
  });

  it("montre les étapes invalidées par la relance", () => {
    // STEP-09 : relancer P6 remet P7 et P8 à `pending`, donc efface le plan de résumés
    // déjà revu. L'utilisateur doit le voir, et non le découvrir au rechargement suivant.
    const { container } = renderJobs({
      rerun: {
        job_id: JOB_ID,
        step: "P6",
        scheduled_for: "2026-12-01T22:00:00Z",
        invalidated: ["P7", "P8"],
      } as unknown as RerunPlanned,
    });
    const invalidated = [...container.querySelectorAll("[data-rerun-invalidated]")];
    expect(invalidated.map((node) => node.getAttribute("data-rerun-invalidated"))).toEqual([
      "P7",
      "P8",
    ]);
  });

  it("ne montre aucune étape invalidée en l'absence de relance", () => {
    const { container } = renderJobs();
    expect(container.querySelector("[data-rerun-invalidated]")).toBeNull();
  });
});

describe("Jobs — exécution immédiate (UI-20, SCH-08)", () => {
  it("remonte l'exécution immédiate d'un job dont une étape attend sa fenêtre", () => {
    const { container, onRunNow } = renderJobs();
    const button = runNowButton(container);
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    expect(onRunNow).toHaveBeenCalledTimes(1);
  });

  it("ne propose pas d'avancer un job qui n'a aucune étape planifiée", () => {
    // La route avance l'échéance des étapes `scheduled` : sans étape planifiée, elle n'a
    // rien à avancer et la commande serait un clic sans effet.
    const { container, onRunNow } = renderJobs({
      job: job({ steps: STEPS.filter((step) => step.status !== "scheduled") }),
    });
    const button = container.querySelector("[data-job-run-now]") as HTMLButtonElement | null;
    expect(button === null || button.disabled).toBe(true);
    if (button !== null) {
      fireEvent.click(button);
    }
    expect(onRunNow).not.toHaveBeenCalled();
  });

  it("ne propose pas l'exécution immédiate à qui n'y a pas droit", () => {
    // SCH-08 vise l'utilisateur `batch` ; `POST /jobs/{job_id}/run-now` exige ce rôle.
    const { container, onRunNow } = renderJobs({ canRunNow: false });
    const button = container.querySelector("[data-job-run-now]") as HTMLButtonElement | null;
    expect(button === null || button.disabled).toBe(true);
    if (button !== null) {
      fireEvent.click(button);
    }
    expect(onRunNow).not.toHaveBeenCalled();
  });
});
