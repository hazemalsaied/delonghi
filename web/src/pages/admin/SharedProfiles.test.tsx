// Exigences visées : UI-21 (volet « profils partagés »), ROLE-05, P11-04 — les profils de
// traduction partagés, que seul un `admin` peut créer et modifier.
//
// Les données viennent de `GET /translation-profiles`
// (`TranslationProfile{id, name, owner, model, instructions, glossary, shared}`), les
// écritures de `POST /translation-profiles` et
// `PATCH /translation-profiles/{profile_id}`. L'écran les reçoit en props et remonte ses
// écritures par rappel : aucune requête ici (QA-06, UI-03).
//
// **Pourquoi un volet d'administration alors qu'UI-18 existe déjà.** ROLE-05 réserve à
// l'`admin` la gestion des profils **partagés** : un `tester` voit un profil `shared`
// mais le `PATCH` lui est refusé (403). Les deux écrans ne portent donc pas la même
// promesse, et c'est ici — et seulement ici — que modifier un profil partagé est offert.
//
// **`owner` n'est jamais envoyé** : la route le pose depuis le jeton et ignore ce que le
// client en dirait.
//
// Traçabilité : `tests/unit/web/test_admin.py`.

import { fireEvent, render } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { SharedProfiles } from "@/pages/admin/SharedProfiles";

type TranslationProfile = components["schemas"]["TranslationProfile"];

const PROFILES = [
  {
    schema_version: "1.0.0",
    id: "maison",
    name: "Style maison",
    owner: "user-admin",
    model: "gpt-x",
    instructions: "Registre soutenu.",
    glossary: [],
    shared: true,
  },
  {
    schema_version: "1.0.0",
    id: "perso",
    name: "ملاحظاتي",
    owner: "user-1",
    model: "gpt-x",
    instructions: "",
    glossary: [],
    shared: false,
  },
] as unknown as TranslationProfile[];

function renderProfiles(profiles: TranslationProfile[] = PROFILES) {
  const onCreate = vi.fn();
  const onUpdate = vi.fn();
  const result = render(
    <I18nProvider>
      <SharedProfiles profiles={profiles} onCreate={onCreate} onUpdate={onUpdate} />
    </I18nProvider>,
  );
  return { ...result, onCreate, onUpdate };
}

function node(container: HTMLElement, selector: string): HTMLElement {
  const found = container.querySelector(selector);
  expect(found, `missing element: ${selector}`).not.toBeNull();
  return found as HTMLElement;
}

function row(container: HTMLElement, id: string): HTMLElement {
  return node(container, `[data-admin-profile="${id}"]`);
}

function field(container: HTMLElement, name: string): HTMLInputElement {
  return node(container, `[data-admin-profile-field="${name}"]`) as HTMLInputElement;
}

describe("SharedProfiles — partagés et personnels distingués (UI-21, ROLE-05)", () => {
  it("liste les profils en marquant ceux qui sont partagés", () => {
    // Un profil partagé engage tout le monde : le confondre avec un profil personnel
    // ferait modifier pour tous ce qu'on croyait changer pour soi.
    const { container } = renderProfiles();
    expect(row(container, "maison").getAttribute("data-admin-profile-shared")).toBe("true");
    expect(row(container, "perso").getAttribute("data-admin-profile-shared")).toBe("false");
  });

  it("montre le nom, le modèle et le propriétaire de chaque profil", () => {
    const { container } = renderProfiles();
    const line = row(container, "perso");
    expect(line.textContent).toContain("ملاحظاتي");
    expect(line.textContent).toContain("gpt-x");
    expect(line.textContent).toContain("user-1");
  });

  it("le dit quand aucun profil n'existe", () => {
    const { container } = renderProfiles([]);
    expect(container.querySelectorAll("[data-admin-profile]").length).toBe(0);
    expect(container.querySelector("[data-admin-profiles-empty]")).not.toBeNull();
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderProfiles();
    expect(container.textContent ?? "").not.toMatch(/\badmin\.[a-zA-Z.]+/);
  });
});

describe("SharedProfiles — création d'un profil partagé (UI-21, ROLE-05, P11-04)", () => {
  it("remonte la création avec `shared` vrai", () => {
    const { container, onCreate } = renderProfiles();
    fireEvent.click(node(container, "[data-admin-profile-new]"));
    fireEvent.change(field(container, "id"), { target: { value: "revue" } });
    fireEvent.change(field(container, "name"), { target: { value: "Revue scientifique" } });
    fireEvent.change(field(container, "model"), { target: { value: "gpt-x" } });
    fireEvent.click(node(container, "[data-admin-profile-save]"));
    expect(onCreate).toHaveBeenCalledTimes(1);
    expect(onCreate).toHaveBeenCalledWith(
      expect.objectContaining({
        id: "revue",
        name: "Revue scientifique",
        model: "gpt-x",
        shared: true,
      }),
    );
  });

  it("n'envoie jamais `owner` : la route le pose depuis le jeton", () => {
    const { container, onCreate } = renderProfiles();
    fireEvent.click(node(container, "[data-admin-profile-new]"));
    fireEvent.change(field(container, "id"), { target: { value: "revue" } });
    fireEvent.change(field(container, "name"), { target: { value: "Revue" } });
    fireEvent.change(field(container, "model"), { target: { value: "gpt-x" } });
    fireEvent.click(node(container, "[data-admin-profile-save]"));
    const body = onCreate.mock.calls[0]![0] as Record<string, unknown>;
    expect(body.owner).toBeUndefined();
  });

  it("laisse la création indisponible tant que les champs exigés manquent", () => {
    // `ProfileCreate` exige `id`, `name` et `model` : un corps incomplet serait refusé
    // (422).
    const { container, onCreate } = renderProfiles();
    fireEvent.click(node(container, "[data-admin-profile-new]"));
    fireEvent.change(field(container, "id"), { target: { value: "revue" } });
    const button = node(container, "[data-admin-profile-save]") as HTMLButtonElement;
    expect(button.disabled).toBe(true);
    fireEvent.click(button);
    expect(onCreate).not.toHaveBeenCalled();
  });
});

describe("SharedProfiles — modification d'un profil partagé (UI-21, ROLE-05)", () => {
  it("remonte la modification du profil partagé choisi", () => {
    const { container, onUpdate, onCreate } = renderProfiles();
    fireEvent.click(node(container, '[data-admin-profile="maison"] [data-admin-profile-edit]'));
    fireEvent.change(field(container, "name"), { target: { value: "Style maison 2027" } });
    fireEvent.click(node(container, "[data-admin-profile-save]"));
    expect(onUpdate).toHaveBeenCalledTimes(1);
    expect(onUpdate).toHaveBeenCalledWith(
      "maison",
      expect.objectContaining({ name: "Style maison 2027" }),
    );
    // Modifier n'est pas créer : `POST` ferait un doublon au lieu d'une correction.
    expect(onCreate).not.toHaveBeenCalled();
  });

  it("ne laisse pas changer l'identifiant d'un profil existant", () => {
    // L'identifiant est l'adresse du profil : le changer créerait un autre profil au lieu
    // de modifier celui-ci.
    const { container } = renderProfiles();
    fireEvent.click(node(container, '[data-admin-profile="maison"] [data-admin-profile-edit]'));
    expect(field(container, "id").disabled).toBe(true);
  });

  it("permet de retirer le partage d'un profil", () => {
    // Un profil partagé par erreur doit pouvoir redevenir personnel : seul un `admin` le
    // peut, donc seul cet écran l'offre.
    const { container, onUpdate } = renderProfiles();
    fireEvent.click(node(container, '[data-admin-profile="maison"] [data-admin-profile-edit]'));
    fireEvent.click(field(container, "shared"));
    fireEvent.click(node(container, "[data-admin-profile-save]"));
    expect(onUpdate).toHaveBeenCalledWith("maison", expect.objectContaining({ shared: false }));
  });
});
