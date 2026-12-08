/**
 * Profils de traduction partagés (UI-21, ROLE-05, P11-04).
 *
 * **Pourquoi ce volet existe alors qu'UI-18 montre déjà les profils.** ROLE-05 réserve à
 * l'`admin` la gestion des profils **partagés** : un `tester` voit un profil `shared`
 * mais le `PATCH` lui est refusé (403). C'est donc ici — et seulement ici — que modifier
 * un profil partagé est offert, et offrir ce bouton ailleurs serait promettre une
 * écriture que l'API refuse.
 *
 * **Partagé ou personnel se lit sur chaque ligne.** Un profil partagé engage tous les
 * utilisateurs : le confondre avec un profil personnel ferait modifier pour tous ce qu'on
 * croyait changer pour soi.
 *
 * **`owner` n'est jamais envoyé** : la route le pose depuis le jeton et ignore ce que le
 * client en dirait. **L'identifiant d'un profil existant ne change pas** non plus : c'est
 * son adresse, et le modifier créerait un autre profil au lieu de corriger celui-ci.
 *
 * Le glossaire n'est pas édité ici : UI-18 le fait, avec son import et son export CSV.
 * Deux éditeurs pour un même objet finiraient par ne pas dire la même chose.
 */

import { useState } from "react";

import type { components } from "@/api/schema";
import { Text } from "@/components/Text";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";

type TranslationProfile = components["schemas"]["TranslationProfile"];
type ProfileCreate = components["schemas"]["ProfileCreate"];
type ProfileUpdate = components["schemas"]["ProfileUpdate"];

type SharedProfilesProps = {
  profiles: TranslationProfile[];
  onCreate: (profile: ProfileCreate) => void;
  onUpdate: (id: string, patch: ProfileUpdate) => void;
};

type Draft = {
  /** L'identifiant du profil modifié, `null` pour une création. */
  editing: string | null;
  id: string;
  name: string;
  model: string;
  instructions: string;
  shared: boolean;
};

const NEW_DRAFT: Draft = {
  editing: null,
  id: "",
  name: "",
  model: "",
  instructions: "",
  // Le partage est la raison d'être de ce volet : un profil créé ici est partagé, sinon
  // il n'appartiendrait qu'à l'`admin` (ROLE-05).
  shared: true,
};

export function SharedProfiles({ profiles, onCreate, onUpdate }: SharedProfilesProps) {
  const t = useT();
  const [draft, setDraft] = useState<Draft | null>(null);

  const edit = (profile: TranslationProfile) =>
    setDraft({
      editing: profile.id,
      id: profile.id,
      name: profile.name,
      model: profile.model,
      instructions: profile.instructions ?? "",
      shared: profile.shared === true,
    });

  const save = (current: Draft) => {
    if (current.editing === null) {
      onCreate({
        id: current.id.trim(),
        name: current.name.trim(),
        model: current.model.trim(),
        instructions: current.instructions,
        shared: current.shared,
        glossary: [],
      });
    } else {
      onUpdate(current.editing, {
        name: current.name.trim(),
        model: current.model.trim(),
        instructions: current.instructions,
        shared: current.shared,
      });
    }
    setDraft(null);
  };

  const ready =
    draft !== null &&
    draft.id.trim() !== "" &&
    draft.name.trim() !== "" &&
    draft.model.trim() !== "";

  return (
    <section className="space-y-6 p-4">
      <Text as="h1" className="text-lg font-semibold">
        {t("admin.profiles.title")}
      </Text>

      {profiles.length === 0 ? (
        <div data-admin-profiles-empty>
          <Text className="text-sm text-muted-foreground">{t("admin.profiles.empty")}</Text>
        </div>
      ) : (
        <ul className="space-y-2">
          {profiles.map((profile) => (
            <li
              key={profile.id}
              data-admin-profile={profile.id}
              data-admin-profile-shared={profile.shared === true ? "true" : "false"}
              className="flex flex-wrap items-center gap-3 rounded-md border border-border p-3"
            >
              {/* Le nom d'un profil peut être en arabe (NFR-ML-04). */}
              <Text className="text-sm font-medium">{profile.name}</Text>
              <span className="text-xs text-muted-foreground">{profile.model}</span>
              <span className="text-xs text-muted-foreground">{profile.owner}</span>
              <span className="text-xs">
                {profile.shared === true
                  ? t("admin.profiles.isShared")
                  : t("admin.profiles.isPersonal")}
              </span>
              <Button data-admin-profile-edit variant="outline" onClick={() => edit(profile)}>
                {t("admin.profiles.edit")}
              </Button>
            </li>
          ))}
        </ul>
      )}

      <Button data-admin-profile-new onClick={() => setDraft(NEW_DRAFT)}>
        {t("admin.profiles.create")}
      </Button>

      {draft === null ? null : (
        <div data-admin-profile-form className="space-y-3 rounded-md border border-border p-3">
          <div className="flex flex-wrap items-end gap-3 text-xs">
            <label className="flex flex-col gap-1">
              <span className="text-muted-foreground">{t("admin.profiles.identifier")}</span>
              <input
                data-admin-profile-field="id"
                value={draft.id}
                // L'identifiant d'un profil existant est son adresse : le changer
                // créerait un autre profil au lieu de modifier celui-ci.
                disabled={draft.editing !== null}
                onChange={(event) => setDraft({ ...draft, id: event.target.value })}
                className="w-40 rounded-md border border-border bg-background px-2 py-1"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-muted-foreground">{t("admin.profiles.name")}</span>
              <input
                data-admin-profile-field="name"
                dir="auto"
                value={draft.name}
                onChange={(event) => setDraft({ ...draft, name: event.target.value })}
                className="w-48 rounded-md border border-border bg-background px-2 py-1"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="text-muted-foreground">{t("admin.profiles.model")}</span>
              <input
                data-admin-profile-field="model"
                value={draft.model}
                onChange={(event) => setDraft({ ...draft, model: event.target.value })}
                className="w-48 rounded-md border border-border bg-background px-2 py-1"
              />
            </label>
            <label className="flex items-center gap-2">
              <input
                data-admin-profile-field="shared"
                type="checkbox"
                checked={draft.shared}
                onChange={() => setDraft({ ...draft, shared: !draft.shared })}
              />
              <span className="text-muted-foreground">{t("admin.profiles.shared")}</span>
            </label>
          </div>

          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">{t("admin.profiles.instructions")}</span>
            <textarea
              data-admin-profile-field="instructions"
              dir="auto"
              rows={2}
              value={draft.instructions}
              onChange={(event) => setDraft({ ...draft, instructions: event.target.value })}
              className="rounded-md border border-border bg-background px-2 py-1"
            />
          </label>

          <Button
            data-admin-profile-save
            // `ProfileCreate` exige `id`, `name` et `model` : un corps incomplet serait
            // refusé (422).
            disabled={!ready}
            onClick={() => {
              if (ready) {
                save(draft);
              }
            }}
          >
            {t("admin.profiles.save")}
          </Button>
        </div>
      )}
    </section>
  );
}
