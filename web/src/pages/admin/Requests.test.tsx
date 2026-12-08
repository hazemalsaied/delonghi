// Exigences visées : UI-21 (volet « demandes »), ROLE-05, NFR-32 — la file des demandes
// d'ingestion d'un `tester`, qu'un `admin` approuve ou refuse.
//
// Les données viennent de `GET /requests`, qui rend **toutes** les demandes à un `admin`
// (ROLE-13) : `IngestionRequest{id, user_id, upload_uri, rights_declaration, status,
// admin_comment, job_id, config}`. L'écran les reçoit en props et remonte ses décisions
// par rappel : aucune requête ici (QA-06, UI-03).
//
// **Approuver n'est pas un simple « oui ».** `POST /requests/{id}/approve` crée le
// document et son job avec la configuration que l'`admin` fixe
// (`ApproveBody{config, preset, llm_schedule, review_gate}`) : le `tester` n'a jamais eu
// la main dessus. Le panel de configuration est donc celui d'UI-19, construit depuis le
// JSON Schema (CFG-03), et le preset vient de la liste servie par l'API (CFG-05).
//
// **Refuser exige un motif.** `RejectBody.reason` est obligatoire : un envoi sans motif
// serait refusé par l'API (422), et le motif est la seule explication que le demandeur
// recevra (`IngestionRequest.admin_comment`). L'action reste donc indisponible tant que
// le champ est vide, plutôt que de promettre un clic que le serveur rejettera.
//
// Traçabilité : `tests/unit/web/test_admin.py`.

import { fireEvent, render } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Requests } from "@/pages/admin/Requests";

type IngestionRequest = components["schemas"]["IngestionRequest"];
type User = components["schemas"]["User"];

/** Un schéma minimal, de la même forme que le schéma publié : aucun nom de
 * `PipelineConfig` n'est nécessaire ici, c'est tout l'intérêt de CFG-03. */
const SCHEMA = {
  type: "object",
  properties: {
    flux_capacitor: { type: "integer", default: 42, title: "Condensateur" },
  },
};

const PRESETS = ["arabic_scanned", "fast", "quality"];

const PENDING = {
  schema_version: "1.0.0",
  id: "req-pending",
  user_id: "user-1",
  upload_uri: "uploads/user-1/7f3a/مقدمة ابن خلدون.pdf",
  rights_declaration: {
    text: "Ouvrage du domaine public, édition de 1858.",
    declared_at: "2026-12-01T09:00:00Z",
  },
  status: "pending",
  admin_comment: null,
  job_id: null,
  config: {},
} as unknown as IngestionRequest;

const APPROVED = {
  ...PENDING,
  id: "req-approved",
  user_id: "user-2",
  status: "approved",
  job_id: "job-1",
} as unknown as IngestionRequest;

const REJECTED = {
  ...PENDING,
  id: "req-rejected",
  user_id: "user-2",
  status: "rejected",
  admin_comment: "Droits non établis.",
} as unknown as IngestionRequest;

const USERS = [
  {
    schema_version: "1.0.0",
    id: "user-1",
    email: "ibn@example.test",
    display_name: "عبد الرحمن",
    role: "tester",
    quotas: {},
    disabled: false,
    created_at: "2026-11-01T08:00:00Z",
  },
] as unknown as User[];

function renderRequests(requests: IngestionRequest[] = [PENDING, APPROVED, REJECTED]) {
  const onApprove = vi.fn();
  const onReject = vi.fn();
  const result = render(
    <MemoryRouter initialEntries={["/admin/requests"]}>
      <I18nProvider>
        <Requests
          requests={requests}
          users={USERS}
          presets={PRESETS}
          configSchema={SCHEMA as never}
          onApprove={onApprove}
          onReject={onReject}
        />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onApprove, onReject };
}

function node(container: HTMLElement, selector: string): HTMLElement {
  const found = container.querySelector(selector);
  expect(found, `missing element: ${selector}`).not.toBeNull();
  return found as HTMLElement;
}

function row(container: HTMLElement, id: string): HTMLElement {
  return node(container, `[data-request="${id}"]`);
}

function control(container: HTMLElement, id: string, selector: string): HTMLInputElement {
  return node(row(container, id), selector) as HTMLInputElement;
}

describe("Requests — la file des demandes (UI-21, ROLE-05, NFR-32)", () => {
  it("liste chaque demande reçue", () => {
    const { container } = renderRequests();
    const rows = [...container.querySelectorAll("[data-request]")];
    expect(rows.map((item) => item.getAttribute("data-request"))).toEqual([
      "req-pending",
      "req-approved",
      "req-rejected",
    ]);
  });

  it("montre le demandeur, le document, la déclaration de droits et le statut", () => {
    // NFR-32 : la déclaration de droits est la raison d'être de la validation. Approuver
    // sans l'avoir sous les yeux ferait de ROLE-05 une formalité.
    const { container } = renderRequests([PENDING]);
    expect(control(container, "req-pending", "[data-request-requester]").textContent).toContain(
      "عبد الرحمن",
    );
    expect(control(container, "req-pending", "[data-request-document]").textContent).toContain(
      "مقدمة ابن خلدون.pdf",
    );
    expect(control(container, "req-pending", "[data-request-rights]").textContent).toContain(
      "Ouvrage du domaine public",
    );
    expect(control(container, "req-pending", "[data-request-status]").textContent?.trim()).not.toBe(
      "",
    );
  });

  it("nomme le demandeur par son identifiant quand l'utilisateur est inconnu", () => {
    // `GET /requests` ne porte que `user_id` : un demandeur absent de `GET /admin/users`
    // ne doit pas faire disparaître la ligne, ni la rendre anonyme.
    const { container } = renderRequests([APPROVED]);
    expect(control(container, "req-approved", "[data-request-requester]").textContent).toContain(
      "user-2",
    );
  });

  it("affiche le statut en clair, jamais la valeur brute", () => {
    const { container } = renderRequests();
    for (const [id, status] of [
      ["req-pending", "pending"],
      ["req-approved", "approved"],
      ["req-rejected", "rejected"],
    ]) {
      const label = (control(container, id!, "[data-request-status]").textContent ?? "").trim();
      expect(label, `missing label for ${status}`).not.toBe("");
      expect(label).not.toBe(status);
    }
  });

  it("affiche le motif d'un refus déjà prononcé", () => {
    const { container } = renderRequests([REJECTED]);
    expect(control(container, "req-rejected", "[data-request-comment]").textContent).toContain(
      "Droits non établis.",
    );
  });

  it("le dit quand aucune demande n'attend de décision", () => {
    const { container } = renderRequests([]);
    expect(container.querySelectorAll("[data-request]").length).toBe(0);
    expect(container.querySelector("[data-requests-empty]")).not.toBeNull();
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderRequests();
    expect(container.textContent ?? "").not.toMatch(/\badmin\.[a-zA-Z.]+/);
  });
});

describe("Requests — approbation avec sa configuration (UI-21, ROLE-05, CFG-03)", () => {
  it("remonte l'approbation avec le preset choisi", () => {
    const { container, onApprove } = renderRequests([PENDING]);
    fireEvent.change(control(container, "req-pending", "[data-request-preset]"), {
      target: { value: "quality" },
    });
    fireEvent.click(control(container, "req-pending", "[data-request-approve]"));
    expect(onApprove).toHaveBeenCalledTimes(1);
    expect(onApprove).toHaveBeenCalledWith(
      "req-pending",
      expect.objectContaining({ preset: "quality" }),
    );
  });

  it("remonte la configuration saisie dans le panel construit depuis le schéma", () => {
    // CFG-03 : le panel vient du JSON Schema. C'est l'`admin` qui fixe la configuration
    // du job créé (le `tester` n'en a jamais eu la main) : une approbation qui perdrait la
    // saisie lancerait l'ingestion sur des réglages que personne n'a choisis.
    const { container, onApprove } = renderRequests([PENDING]);
    fireEvent.change(control(container, "req-pending", '[data-config-input="flux_capacitor"]'), {
      target: { value: "99" },
    });
    fireEvent.click(control(container, "req-pending", "[data-request-approve]"));
    expect(onApprove).toHaveBeenCalledWith(
      "req-pending",
      expect.objectContaining({ config: { flux_capacitor: 99 } }),
    );
  });

  it("propose les presets servis par l'API, et aucun autre", () => {
    const { container } = renderRequests([PENDING]);
    const options = [
      ...control(container, "req-pending", "[data-request-preset]").querySelectorAll("option"),
    ].map((option) => option.getAttribute("value") ?? "");
    // Une entrée vide est permise : ne choisir aucun preset est un choix valable
    // (`ApproveBody.preset` est facultatif).
    expect(options.filter((value) => value !== "").sort()).toEqual(PRESETS);
  });

  it("approuve sans preset ni surcharge quand l'admin ne touche à rien", () => {
    const { container, onApprove } = renderRequests([PENDING]);
    fireEvent.click(control(container, "req-pending", "[data-request-approve]"));
    const body = onApprove.mock.calls[0]![1] as Record<string, unknown>;
    expect(body.config).toEqual({});
    expect(body.preset ?? null).toBeNull();
  });
});

describe("Requests — refus motivé (UI-21, ROLE-05)", () => {
  it("laisse le refus indisponible tant qu'aucun motif n'est saisi", () => {
    // `RejectBody.reason` est obligatoire : un envoi vide serait refusé (422). Et le motif
    // est la seule explication que le demandeur recevra (`admin_comment`).
    const { container, onReject } = renderRequests([PENDING]);
    const button = control(container, "req-pending", "[data-request-reject]");
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onReject).not.toHaveBeenCalled();
  });

  it("refuse un motif fait d'espaces seulement", () => {
    const { container, onReject } = renderRequests([PENDING]);
    fireEvent.change(control(container, "req-pending", "[data-request-reason]"), {
      target: { value: "   " },
    });
    const button = control(container, "req-pending", "[data-request-reject]");
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onReject).not.toHaveBeenCalled();
  });

  it("remonte le refus avec son motif", () => {
    const { container, onReject } = renderRequests([PENDING]);
    fireEvent.change(control(container, "req-pending", "[data-request-reason]"), {
      target: { value: "Droits non établis." },
    });
    const button = control(container, "req-pending", "[data-request-reject]");
    expect(button.disabled).toBe(false);
    fireEvent.click(button);
    expect(onReject).toHaveBeenCalledTimes(1);
    expect(onReject).toHaveBeenCalledWith("req-pending", "Droits non établis.");
  });
});

describe("Requests — une demande déjà traitée (UI-21)", () => {
  it("n'offre plus d'approuver ni de refuser une demande approuvée", () => {
    // Approuver deux fois créerait un second document et un second job pour le même
    // dépôt : la route ne vérifie pas le statut, c'est donc à l'écran de ne pas le
    // proposer.
    const { container, onApprove, onReject } = renderRequests([APPROVED]);
    const line = row(container, "req-approved");
    expect(line.querySelector("[data-request-approve]")).toBeNull();
    expect(line.querySelector("[data-request-reject]")).toBeNull();
    expect(onApprove).not.toHaveBeenCalled();
    expect(onReject).not.toHaveBeenCalled();
  });

  it("n'offre plus d'approuver ni de refuser une demande refusée", () => {
    const { container } = renderRequests([REJECTED]);
    const line = row(container, "req-rejected");
    expect(line.querySelector("[data-request-approve]")).toBeNull();
    expect(line.querySelector("[data-request-reject]")).toBeNull();
  });

  it("n'offre le panel de configuration que pour une demande en attente", () => {
    const { container } = renderRequests([PENDING, APPROVED]);
    expect(row(container, "req-pending").querySelector("[data-request-preset]")).not.toBeNull();
    expect(row(container, "req-approved").querySelector("[data-request-preset]")).toBeNull();
  });

  it("mène au job créé par l'approbation", () => {
    // `IngestionRequest.job_id` est le seul endroit où l'identifiant du job apparaît après
    // l'approbation : sans ce lien, le suivi d'UI-20 est inatteignable.
    const { container } = renderRequests([APPROVED]);
    const link = row(container, "req-approved").querySelector("a");
    expect(link?.getAttribute("href")).toBe("/jobs/job-1");
  });
});
