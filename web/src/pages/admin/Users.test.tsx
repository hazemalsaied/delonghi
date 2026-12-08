// Exigences visées : UI-21 (volet « utilisateurs, rôles et quotas »), ROLE-05, ROLE-10,
// ROLE-14 — l'`admin` attribue les rôles, règle les quotas et désactive un compte.
//
// Les données viennent de `GET /admin/users` (`User{id, email, display_name, role,
// quotas, disabled, created_at}`) et les écritures de `PATCH /admin/users/{user_id}`
// (`UserUpdate{role, quotas, disabled}`). L'écran les reçoit en props et remonte ses
// modifications par rappel : aucune requête ici (QA-06, UI-03).
//
// **Le `PATCH` est partiel, et doit le rester.** La route applique
// `body.model_dump(exclude_unset=True)` : un corps qui porterait tous les champs
// écraserait les quotas d'un utilisateur dont on ne change que le rôle, et remettrait
// `disabled` à sa valeur affichée — périmée si un autre `admin` vient de le désactiver.
//
// **Un `admin` ne se retire pas son propre rôle.** Rien côté serveur ne l'en empêche, et
// il n'existe aucune route pour se le redonner : le dernier administrateur se verrouillerait
// hors de l'administration, pour lui et pour tout le monde.
//
// Traçabilité : `tests/unit/web/test_admin.py`.

import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { Users } from "@/pages/admin/Users";

type User = components["schemas"]["User"];

const ADMIN_ID = "user-admin";

const USERS = [
  {
    schema_version: "1.0.0",
    id: ADMIN_ID,
    email: "admin@example.test",
    display_name: "Hazem",
    role: "admin",
    quotas: { pages_per_month: null, cost_per_month_usd: null, pending_requests: null },
    disabled: false,
    created_at: "2026-10-01T08:00:00Z",
  },
  {
    schema_version: "1.0.0",
    id: "user-1",
    email: "ibn@example.test",
    display_name: "عبد الرحمن",
    role: "tester",
    quotas: { pages_per_month: 500, cost_per_month_usd: 12.5, pending_requests: 3 },
    disabled: false,
    created_at: "2026-11-01T08:00:00Z",
  },
  {
    schema_version: "1.0.0",
    id: "user-2",
    email: "off@example.test",
    display_name: "Compte suspendu",
    role: "oneshot",
    quotas: { pages_per_month: null, cost_per_month_usd: null, pending_requests: null },
    disabled: true,
    created_at: "2026-11-02T08:00:00Z",
  },
] as unknown as User[];

function renderUsers(users: User[] = USERS) {
  const onUpdate = vi.fn();
  const result = render(
    <I18nProvider>
      <Users users={users} currentUserId={ADMIN_ID} onUpdate={onUpdate} />
    </I18nProvider>,
  );
  return { ...result, onUpdate };
}

function node(container: HTMLElement, selector: string): HTMLElement {
  const found = container.querySelector(selector);
  expect(found, `missing element: ${selector}`).not.toBeNull();
  return found as HTMLElement;
}

function row(container: HTMLElement, id: string): HTMLElement {
  return node(container, `[data-user="${id}"]`);
}

function control(container: HTMLElement, id: string, selector: string): HTMLInputElement {
  return node(row(container, id), selector) as HTMLInputElement;
}

/** Le dernier corps remonté, et les seules clés qu'il porte. */
function patch(onUpdate: ReturnType<typeof vi.fn>): Record<string, unknown> {
  expect(onUpdate, "the screen must report its change").toHaveBeenCalled();
  const calls = onUpdate.mock.calls;
  return calls[calls.length - 1]![1] as Record<string, unknown>;
}

describe("Users — la liste des comptes (UI-21, ROLE-05)", () => {
  it("liste chaque utilisateur avec son identité", () => {
    const { container } = renderUsers();
    const rows = [...container.querySelectorAll("[data-user]")];
    expect(rows.map((item) => item.getAttribute("data-user"))).toEqual([
      ADMIN_ID,
      "user-1",
      "user-2",
    ]);
    expect(control(container, "user-1", "[data-user-name]").textContent).toContain("عبد الرحمن");
    expect(control(container, "user-1", "[data-user-email]").textContent).toContain(
      "ibn@example.test",
    );
  });

  it("affiche le rôle en clair, jamais la valeur brute", () => {
    // ROLE-10 : les rôles sont cumulatifs. `oneshot` est un terme d'implémentation, et
    // c'est pourtant la valeur que l'`admin` attribue.
    const { container } = renderUsers();
    const label = (control(container, "user-2", "[data-user-role]").textContent ?? "").trim();
    expect(label).not.toBe("");
    expect(label).not.toBe("oneshot");
  });

  it("distingue un compte désactivé", () => {
    const { container } = renderUsers();
    expect(control(container, "user-2", "[data-user-disabled]").checked).toBe(true);
    expect(control(container, "user-1", "[data-user-disabled]").checked).toBe(false);
  });

  it("affiche les trois quotas de ROLE-14, et leur absence de limite", () => {
    const { container } = renderUsers();
    expect(control(container, "user-1", '[data-user-quota="pages_per_month"]').value).toBe("500");
    expect(control(container, "user-1", '[data-user-quota="cost_per_month_usd"]').value).toBe(
      "12.5",
    );
    expect(control(container, "user-1", '[data-user-quota="pending_requests"]').value).toBe("3");
    // `None` veut dire « aucune limite » : afficher `0` dirait le contraire exact.
    expect(control(container, ADMIN_ID, '[data-user-quota="pages_per_month"]').value).toBe("");
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderUsers();
    expect(container.textContent ?? "").not.toMatch(/\badmin\.[a-zA-Z.]+/);
  });
});

describe("Users — un `PATCH` qui ne porte que le champ modifié (UI-21, ROLE-05)", () => {
  it("n'envoie que le rôle quand seul le rôle change", () => {
    // Envoyer tout le formulaire écraserait les quotas de cet utilisateur : la route
    // applique `exclude_unset=True`, donc ce que le client omet reste intact.
    const { container, onUpdate } = renderUsers();
    fireEvent.change(control(container, "user-1", "[data-user-role-select]"), {
      target: { value: "batch" },
    });
    expect(onUpdate).toHaveBeenCalledWith("user-1", { role: "batch" });
    expect(Object.keys(patch(onUpdate))).toEqual(["role"]);
  });

  it("n'envoie que les quotas quand seul un quota change", () => {
    const { container, onUpdate } = renderUsers();
    fireEvent.change(control(container, "user-1", '[data-user-quota="pages_per_month"]'), {
      target: { value: "800" },
    });
    fireEvent.click(control(container, "user-1", "[data-user-save-quotas]"));
    expect(Object.keys(patch(onUpdate))).toEqual(["quotas"]);
    // `Quotas` est un objet entier côté API : les trois champs partent ensemble, les
    // valeurs non touchées inchangées.
    expect(patch(onUpdate).quotas).toEqual({
      pages_per_month: 800,
      cost_per_month_usd: 12.5,
      pending_requests: 3,
    });
  });

  it("envoie une absence de limite comme `null`, et non comme zéro", () => {
    // `Quotas` documente « `None` means no limit » : un quota vidé puis envoyé à `0`
    // bloquerait l'utilisateur au lieu de le libérer.
    const { container, onUpdate } = renderUsers();
    fireEvent.change(control(container, "user-1", '[data-user-quota="pages_per_month"]'), {
      target: { value: "" },
    });
    fireEvent.click(control(container, "user-1", "[data-user-save-quotas]"));
    expect((patch(onUpdate).quotas as Record<string, unknown>).pages_per_month).toBeNull();
  });

  it("n'envoie que `disabled` quand on désactive un compte", () => {
    const { container, onUpdate } = renderUsers();
    fireEvent.click(control(container, "user-1", "[data-user-disabled]"));
    expect(onUpdate).toHaveBeenCalledWith("user-1", { disabled: true });
    expect(Object.keys(patch(onUpdate))).toEqual(["disabled"]);
  });

  it("réactive un compte désactivé", () => {
    const { container, onUpdate } = renderUsers();
    fireEvent.click(control(container, "user-2", "[data-user-disabled]"));
    expect(onUpdate).toHaveBeenCalledWith("user-2", { disabled: false });
  });

  it("ne remonte rien quand le rôle choisi est celui qu'il a déjà", () => {
    const { container, onUpdate } = renderUsers();
    fireEvent.change(control(container, "user-1", "[data-user-role-select]"), {
      target: { value: "tester" },
    });
    expect(onUpdate).not.toHaveBeenCalled();
  });

  it("propose les cinq rôles de ROLE-10, nommés", () => {
    const { container } = renderUsers();
    const options = [
      ...control(container, "user-1", "[data-user-role-select]").querySelectorAll("option"),
    ];
    expect(options.map((option) => option.getAttribute("value"))).toEqual([
      "viewer",
      "tester",
      "oneshot",
      "batch",
      "admin",
    ]);
    for (const option of options) {
      const text = (option.textContent ?? "").trim();
      expect(text).not.toBe("");
      expect(text).not.toBe(option.getAttribute("value"));
    }
  });
});

describe("Users — l'admin ne se retire pas son propre rôle (UI-21, ROLE-05)", () => {
  it("rend le changement de rôle indisponible sur sa propre ligne", () => {
    // Aucune route ne permet de se redonner le rôle `admin` : se le retirer verrouillerait
    // l'administration pour tout le monde.
    const { container, onUpdate } = renderUsers();
    const select = control(container, ADMIN_ID, "[data-user-role-select]");
    expect(select.disabled).toBe(true);
    fireEvent.change(select, { target: { value: "tester" } });
    expect(onUpdate).not.toHaveBeenCalled();
  });

  it("rend sa propre désactivation indisponible", () => {
    const { container, onUpdate } = renderUsers();
    const toggle = control(container, ADMIN_ID, "[data-user-disabled]");
    expect(toggle.disabled).toBe(true);
    fireEvent.click(toggle);
    expect(onUpdate).not.toHaveBeenCalled();
  });

  it("laisse l'admin modifier le rôle des autres comptes", () => {
    const { container } = renderUsers();
    expect(control(container, "user-1", "[data-user-role-select]").disabled).toBe(false);
  });
});
