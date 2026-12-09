// Exigence visée : UI-18 — profils de traduction : création et modification des
// consignes, du glossaire (import et export CSV), du modèle et du partage, par le CRUD
// de `/translation-profiles` (`ProfileCreate`, `ProfileUpdate`).
// L'écran reçoit les profils en props et remonte les écritures par `onCreate`,
// `onUpdate` et `onDelete` : aucune requête ici (QA-06).
// L'export CSV passe par un lien `data:text/csv` plutôt que par
// `URL.createObjectURL`, que jsdom n'implémente pas : le contenu exporté reste ainsi
// vérifiable, ce qui est tout l'intérêt du test.
// Ce test n'est pas traçable par `scripts/trace.py` : la traçabilité de UI-18 est
// assurée par `tests/unit/web/test_document_screens.py`.

import { fireEvent, render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import type { components } from "@/api/schema";
import { I18nProvider } from "@/i18n";
import { TranslationProfiles } from "@/pages/TranslationProfiles";

type TranslationProfile = components["schemas"]["TranslationProfile"];
type ProfileCreate = components["schemas"]["ProfileCreate"];
type ProfileUpdate = components["schemas"]["ProfileUpdate"];
type Role = components["schemas"]["Role"];

const ACADEMIC = {
  schema_version: "1.0.0",
  id: "academic",
  name: "Académique",
  owner: "user-1",
  model: "deepseek-v4.1",
  instructions: "Rendre les termes techniques par leur équivalent consacré.",
  shared: false,
  glossary: [
    {
      source_term: "عمران",
      source_lang: "ara",
      target_term: "civilisation",
      target_lang: "fra",
      note: null,
    },
  ],
} as unknown as TranslationProfile;

const PLAIN = {
  schema_version: "1.0.0",
  id: "plain",
  name: "Grand public",
  owner: "user-2",
  model: "deepseek-v4.1-flash",
  instructions: "",
  shared: true,
  glossary: [],
} as unknown as TranslationProfile;

const PROFILES = [ACADEMIC, PLAIN];

// Le rôle et l'identité de l'appelant viennent de `GET /me` (ROLE-11) et sont posés en
// props par `routes.tsx`. Par défaut, ici : un `admin` propriétaire de `academic`, ce
// qui laisse tout ouvert — les restrictions sont vérifiées en passant un autre rôle.
function renderProfiles(
  profiles: TranslationProfile[] = PROFILES,
  caller: { role?: Role; currentUserId?: string } = {},
) {
  const onCreate = vi.fn();
  const onUpdate = vi.fn();
  const onDelete = vi.fn();
  const result = render(
    <MemoryRouter initialEntries={["/translation-profiles"]}>
      <I18nProvider>
        <TranslationProfiles
          profiles={profiles}
          role={caller.role ?? "admin"}
          currentUserId={caller.currentUserId ?? "user-1"}
          onCreate={onCreate}
          onUpdate={onUpdate}
          onDelete={onDelete}
        />
      </I18nProvider>
    </MemoryRouter>,
  );
  return { ...result, onCreate, onUpdate, onDelete };
}

function control(container: HTMLElement, selector: string): HTMLInputElement {
  const node = container.querySelector(selector);
  expect(node, `missing control: ${selector}`).not.toBeNull();
  return node as HTMLInputElement;
}

/** Ouvre le profil `id` dans le formulaire d'édition. */
function edit(container: HTMLElement, id: string): void {
  fireEvent.click(control(container, `[data-profile="${id}"] [data-profile-edit]`));
}

describe("TranslationProfiles — liste et création (UI-18)", () => {
  it("liste les profils disponibles", () => {
    const { container } = renderProfiles();
    const ids = [...container.querySelectorAll("[data-profile]")].map((item) =>
      item.getAttribute("data-profile"),
    );
    expect(ids).toEqual(["academic", "plain"]);
  });

  it("crée un profil avec ses consignes, son modèle et son partage", () => {
    const { container, onCreate } = renderProfiles();
    fireEvent.click(control(container, "[data-profile-new]"));

    fireEvent.change(control(container, '[data-profile-field="id"]'), {
      target: { value: "literal" },
    });
    fireEvent.change(control(container, '[data-profile-field="name"]'), {
      target: { value: "Littéral" },
    });
    fireEvent.change(control(container, '[data-profile-field="instructions"]'), {
      target: { value: "Ne pas reformuler." },
    });
    fireEvent.change(control(container, '[data-profile-field="model"]'), {
      target: { value: "deepseek-v4.1" },
    });
    fireEvent.click(control(container, '[data-profile-field="shared"]'));
    fireEvent.click(control(container, "[data-profile-save]"));

    expect(onCreate).toHaveBeenCalledTimes(1);
    const created = onCreate.mock.calls[0]![0] as ProfileCreate;
    expect(created.id).toBe("literal");
    expect(created.name).toBe("Littéral");
    expect(created.instructions).toBe("Ne pas reformuler.");
    expect(created.model).toBe("deepseek-v4.1");
    expect(created.shared).toBe(true);
    expect(created.glossary).toEqual([]);
    // `owner` est posé par l'API depuis le jeton : le client ne le décide pas.
    expect(created.owner ?? null).toBeNull();
  });

  it("ne crée pas un profil sans identifiant, sans nom ni sans modèle", () => {
    // Les trois champs sont requis par `ProfileCreate` : un corps incomplet serait
    // refusé par l'API.
    const { container, onCreate } = renderProfiles();
    fireEvent.click(control(container, "[data-profile-new]"));
    fireEvent.change(control(container, '[data-profile-field="name"]'), {
      target: { value: "Sans modèle" },
    });
    fireEvent.click(control(container, "[data-profile-save]"));
    expect(onCreate).not.toHaveBeenCalled();
  });

  it("supprime un profil", () => {
    const { container, onDelete } = renderProfiles();
    fireEvent.click(control(container, '[data-profile="plain"] [data-profile-delete]'));
    expect(onDelete).toHaveBeenCalledWith("plain");
  });
});

describe("TranslationProfiles — modification (UI-18)", () => {
  it("charge le profil choisi dans le formulaire", () => {
    const { container } = renderProfiles();
    edit(container, "academic");
    expect(control(container, '[data-profile-field="name"]').value).toBe("Académique");
    expect(control(container, '[data-profile-field="instructions"]').value).toContain("consacré");
    expect(control(container, '[data-profile-field="shared"]').checked).toBe(false);
  });

  it("modifie les consignes et le partage du profil ouvert", () => {
    const { container, onUpdate, onCreate } = renderProfiles();
    edit(container, "academic");
    fireEvent.change(control(container, '[data-profile-field="instructions"]'), {
      target: { value: "Conserver la forme originale entre parenthèses." },
    });
    fireEvent.click(control(container, '[data-profile-field="shared"]'));
    fireEvent.click(control(container, "[data-profile-save]"));

    expect(onCreate).not.toHaveBeenCalled();
    expect(onUpdate).toHaveBeenCalledTimes(1);
    const [id, patch] = onUpdate.mock.calls[0] as [string, ProfileUpdate];
    expect(id).toBe("academic");
    expect(patch.instructions).toBe("Conserver la forme originale entre parenthèses.");
    expect(patch.shared).toBe(true);
  });
});

describe("TranslationProfiles — glossaire (UI-18)", () => {
  it("affiche les entrées du glossaire du profil ouvert", () => {
    const { container } = renderProfiles();
    edit(container, "academic");
    const rows = [...container.querySelectorAll("[data-glossary-row]")];
    expect(rows.length).toBe(1);
    expect(rows[0]!.textContent).toContain("civilisation");
  });

  it("ajoute une entrée au glossaire et l'enregistre avec le profil", () => {
    const { container, onUpdate } = renderProfiles();
    edit(container, "academic");
    fireEvent.click(control(container, "[data-glossary-add]"));

    const row = container.querySelectorAll("[data-glossary-row]")[1] as HTMLElement;
    const values = {
      source_term: "عصبية",
      source_lang: "ara",
      target_term: "esprit de corps",
      target_lang: "fra",
    };
    for (const [field, value] of Object.entries(values)) {
      fireEvent.change(control(row, `[data-glossary-field="${field}"]`), { target: { value } });
    }
    fireEvent.click(control(container, "[data-profile-save]"));

    const [, patch] = onUpdate.mock.calls[0] as [string, ProfileUpdate];
    expect(patch.glossary?.length).toBe(2);
    expect(patch.glossary?.[1]).toMatchObject(values);
  });

  it("importe un glossaire depuis un fichier CSV", async () => {
    const { container } = renderProfiles();
    edit(container, "plain");
    const csv =
      "source_term,source_lang,target_term,target_lang,note\n" +
      "عصبية,ara,esprit de corps,fra,\n" +
      "مُلك,ara,royauté,fra,sens politique\n";
    const file = new File([csv], "glossaire.csv", { type: "text/csv" });

    fireEvent.change(control(container, "[data-glossary-import]"), { target: { files: [file] } });

    await waitFor(() =>
      expect(container.querySelectorAll("[data-glossary-row]").length).toBe(2),
    );
    expect(container.textContent).toContain("royauté");
  });

  it("exporte le glossaire du profil ouvert en CSV", () => {
    const { container } = renderProfiles();
    edit(container, "academic");
    const link = control(container, "[data-glossary-export]") as unknown as HTMLAnchorElement;

    expect(link.getAttribute("download") ?? "").toMatch(/\.csv$/);
    const href = link.getAttribute("href") ?? "";
    expect(href.startsWith("data:text/csv")).toBe(true);

    const [, payload] = href.split(",");
    const content = decodeURIComponent(payload ?? "");
    expect(content.split("\n")[0]).toContain("source_term");
    expect(content).toContain("عمران");
    expect(content).toContain("civilisation");
  });

  it("n'affiche aucun libellé en clé de traduction brute", () => {
    const { container } = renderProfiles();
    edit(container, "academic");
    expect(container.textContent ?? "").not.toMatch(/\bprofiles\.[a-zA-Z.]+/);
  });
});

// T-059 — actions conditionnées au rôle et au propriétaire.
//
// Ce que l'API refuse réellement, lu dans `routes/translation_profiles.py` :
// `_writable_or_error` répond 403 sur un profil `shared` dont l'appelant n'est pas
// `admin` (ROLE-05) ; créer ou partager un profil `shared` exige `admin` ; tout le CRUD
// exige au minimum `oneshot` (`require_role(Role.ONESHOT)`) ; un profil d'un autre
// utilisateur, non partagé, répond 404 — l'existence n'est pas révélée (ROLE-13), et
// `list_profiles` ne le rend donc jamais.
//
// L'écran ne fait que cesser de proposer ce que ces règles refuseraient : la décision
// reste celle du serveur, et le bandeau d'échec de T-047 reste affiché (voir
// `src/routes.test.tsx`).
describe("TranslationProfiles — rôle et propriétaire (ROLE-05, ROLE-10, ROLE-13, UI-18)", () => {
  const OWN = { role: "oneshot" as Role, currentUserId: "user-1" };

  function action(container: HTMLElement, id: string, kind: "edit" | "delete"): Element | null {
    return container.querySelector(`[data-profile="${id}"] [data-profile-${kind}]`);
  }

  it("n'offre ni modification ni suppression d'un profil partagé d'un autre utilisateur", () => {
    // ROLE-05 : `plain` est `shared` et appartient à `user-2` ; `_writable_or_error`
    // répondrait 403 à ce `oneshot`. Les deux boutons seraient des pièges à clics.
    const { container } = renderProfiles(PROFILES, OWN);
    expect(action(container, "plain", "edit")).toBeNull();
    expect(action(container, "plain", "delete")).toBeNull();
  });

  it("montre tout de même le profil partagé, qui reste lisible", () => {
    // Il est servi par `GET /translation-profiles` et utilisable pour traduire : le
    // masquer priverait l'utilisateur d'un profil auquel il a droit.
    const { container } = renderProfiles(PROFILES, OWN);
    expect(container.querySelector('[data-profile="plain"]')).not.toBeNull();
  });

  it("conserve ces deux actions pour un admin sur le même profil partagé", () => {
    const { container } = renderProfiles(PROFILES, { role: "admin", currentUserId: "user-1" });
    expect(action(container, "plain", "edit")).not.toBeNull();
    expect(action(container, "plain", "delete")).not.toBeNull();
  });

  it("laisse un profil possédé entièrement modifiable (non-régression)", () => {
    // La restriction porte sur le partage, pas sur la propriété : priver quelqu'un de
    // ses propres profils serait pire que le défaut qu'on corrige.
    const { container, onUpdate, onDelete } = renderProfiles(PROFILES, OWN);
    expect(action(container, "academic", "edit")).not.toBeNull();
    expect(action(container, "academic", "delete")).not.toBeNull();

    edit(container, "academic");
    fireEvent.change(control(container, '[data-profile-field="instructions"]'), {
      target: { value: "Ne pas reformuler." },
    });
    fireEvent.click(control(container, "[data-profile-save]"));
    const [id, patch] = onUpdate.mock.calls[0] as [string, ProfileUpdate];
    expect(id).toBe("academic");
    expect(patch.instructions).toBe("Ne pas reformuler.");

    fireEvent.click(control(container, '[data-profile="academic"] [data-profile-delete]'));
    expect(onDelete).toHaveBeenCalledWith("academic");
  });

  it("n'offre la case « partagé » qu'à un admin", () => {
    // ROLE-05 : `create_profile` et `update_profile` répondent 403 si `shared` est posé
    // par un non-`admin`. Une case cochable ferait refuser le formulaire entier.
    const { container } = renderProfiles(PROFILES, OWN);
    edit(container, "academic");
    expect(control(container, '[data-profile-field="shared"]').disabled).toBe(true);
  });

  it("rend la case « partagé » modifiable pour un admin", () => {
    const { container } = renderProfiles(PROFILES, { role: "admin", currentUserId: "user-1" });
    edit(container, "academic");
    expect(control(container, '[data-profile-field="shared"]').disabled).toBe(false);
  });

  it("n'offre pas de créer un profil partagé à un non-admin", () => {
    const { container } = renderProfiles(PROFILES, OWN);
    fireEvent.click(control(container, "[data-profile-new]"));
    expect(control(container, '[data-profile-field="shared"]').disabled).toBe(true);
  });

  it("n'offre aucune écriture sous le minimum exigé par la route", () => {
    // ROLE-10 : tout le CRUD de `/translation-profiles` exige `oneshot`. Un `tester`
    // peut voir ses profils, pas en écrire — et les rôles étant cumulatifs, c'est bien
    // « au moins `oneshot` » qui est demandé, jamais une égalité.
    const { container } = renderProfiles(PROFILES, { role: "tester", currentUserId: "user-1" });
    expect(container.querySelector("[data-profile-new]")).toBeNull();
    expect(action(container, "academic", "edit")).toBeNull();
    expect(action(container, "academic", "delete")).toBeNull();
  });
});
