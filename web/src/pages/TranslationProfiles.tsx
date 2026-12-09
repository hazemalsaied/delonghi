/**
 * Profils de traduction (UI-18) : création et modification des consignes, du glossaire,
 * du modèle et du partage.
 *
 * **Le glossaire s'importe et s'exporte en CSV.** C'est ce qui rend un glossaire de
 * centaines de termes utilisable : on l'édite dans un tableur, pas dans un formulaire
 * web. La conversion vit dans `lib/glossaryCsv.ts`, testée pour elle-même dans les deux
 * sens, pour que ce qu'on exporte se relise à l'identique.
 *
 * **Deux rappels et non un seul.** Créer un profil et en modifier un sont deux corps
 * différents (`ProfileCreate` exige `id`, `name` et `model` ; `ProfileUpdate` n'a que
 * des champs facultatifs) et deux routes différentes (`POST` et `PATCH`). Un formulaire
 * qui enverrait toujours le même corps créerait un doublon à chaque correction.
 *
 * L'écran n'envoie rien lui-même : il remonte par `onCreate`, `onUpdate` et `onDelete`.
 * `owner` n'est jamais envoyé : la route le pose depuis le jeton (ROLE-05) et ignore ce
 * que le client en dirait.
 */

import { useState } from "react";

import type { components } from "@/api/schema";
import { Button } from "@/components/ui/button";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";
import { atLeast } from "@/lib/roles";
import { GLOSSARY_CSV_HEADER, glossaryFromCsv, glossaryToCsv } from "@/lib/glossaryCsv";

type TranslationProfile = components["schemas"]["TranslationProfile"];
type Role = components["schemas"]["Role"];
type ProfileCreate = components["schemas"]["ProfileCreate"];
type ProfileUpdate = components["schemas"]["ProfileUpdate"];
type GlossaryEntry = components["schemas"]["GlossaryEntry"];

type TranslationProfilesProps = {
  profiles: TranslationProfile[];
  /** Le rôle de l'appelant, venu de `GET /me` (ROLE-11) ; `undefined` tant qu'il charge. */
  role: Role | undefined;
  /** L'identifiant de l'appelant : le droit d'écrire dépend du profil (ROLE-05). */
  currentUserId: string;
  onCreate: (profile: ProfileCreate) => void;
  onUpdate: (id: string, patch: ProfileUpdate) => void;
  onDelete: (id: string) => void;
};

/** Les colonnes éditables d'une entrée de glossaire, dans l'ordre du CSV. */
const GLOSSARY_FIELDS = ["source_term", "source_lang", "target_term", "target_lang", "note"] as const;

/** Le formulaire ouvert : un profil existant, ou un profil à créer. */
type Draft = {
  id: string;
  name: string;
  instructions: string;
  model: string;
  shared: boolean;
  glossary: GlossaryEntry[];
  /** `null` quand le formulaire crée un profil : il n'y a pas encore d'identifiant. */
  editing: string | null;
};

/** Une fabrique et non une constante : une entrée partagée entre deux lignes serait
 * modifiée deux fois par une seule saisie. */
function emptyEntry(): GlossaryEntry {
  return {
    source_term: "",
    source_lang: "",
    target_term: "",
    target_lang: "",
    note: null,
  } as GlossaryEntry;
}

function newDraft(): Draft {
  return {
    id: "",
    name: "",
    instructions: "",
    model: "",
    shared: false,
    glossary: [],
    editing: null,
  };
}

function draftOf(profile: TranslationProfile): Draft {
  return {
    id: profile.id,
    name: profile.name,
    instructions: profile.instructions ?? "",
    model: profile.model,
    shared: profile.shared ?? false,
    glossary: [...(profile.glossary ?? [])],
    editing: profile.id,
  };
}

/**
 * Le lien d'export : une URL `data:` plutôt qu'un `blob:`.
 *
 * `URL.createObjectURL` n'existe pas dans jsdom, et un blob ne serait pas relisible
 * depuis un test : avec une URL `data:`, le contenu exporté reste vérifiable, ce qui est
 * tout l'intérêt d'un test d'export.
 */
function csvHref(entries: GlossaryEntry[]): string {
  return `data:text/csv;charset=utf-8,${encodeURIComponent(glossaryToCsv(entries))}`;
}

export function TranslationProfiles({
  profiles,
  role,
  currentUserId,
  onCreate,
  onUpdate,
  onDelete,
}: TranslationProfilesProps) {
  const t = useT();
  /**
   * Qui peut écrire **ce** profil (ROLE-05, UI-18).
   *
   * `GET /translation-profiles` rend aussi les profils `shared` des autres utilisateurs :
   * ils servent à traduire, donc ils restent visibles. Mais `_writable_or_error` répond
   * 403 sur un profil partagé dont l'appelant n'est pas `admin` — offrir « Modifier » et
   * « Supprimer » sur chacun, comme avant ce ticket, était un piège à clics.
   *
   * Un profil que l'on possède reste entièrement modifiable : la restriction ne doit pas
   * priver quelqu'un de ses propres profils.
   *
   * Cette garde n'est pas une garde de sécurité : le rôle vient d'une réponse mise en
   * cache, et c'est le serveur qui décide. Le bandeau d'échec reste affiché s'il refuse.
   */
  const canWrite = (profile: TranslationProfile): boolean =>
    atLeast(role, "oneshot") &&
    (profile.owner === currentUserId || atLeast(role, "admin"));
  // Créer ou modifier un profil `shared` est réservé à l'`admin` (ROLE-05) : la case
  // reste visible pour que chacun voie ce qu'est un profil partagé, mais inerte.
  const canShare = atLeast(role, "admin");
  const [draft, setDraft] = useState<Draft | null>(null);

  const fieldLabels: Record<(typeof GLOSSARY_FIELDS)[number], string> = {
    source_term: t("profiles.glossary.sourceTerm"),
    source_lang: t("profiles.glossary.sourceLang"),
    target_term: t("profiles.glossary.targetTerm"),
    target_lang: t("profiles.glossary.targetLang"),
    note: t("profiles.glossary.note"),
  };

  const save = () => {
    if (draft === null) {
      return;
    }
    if (draft.editing === null) {
      // `ProfileCreate` exige les trois : un corps incomplet serait refusé (422).
      if (draft.id.trim() === "" || draft.name.trim() === "" || draft.model.trim() === "") {
        return;
      }
      onCreate({
        id: draft.id.trim(),
        name: draft.name.trim(),
        model: draft.model.trim(),
        shared: draft.shared,
        instructions: draft.instructions,
        glossary: draft.glossary,
      });
      return;
    }
    onUpdate(draft.editing, {
      name: draft.name,
      model: draft.model,
      shared: draft.shared,
      instructions: draft.instructions,
      glossary: draft.glossary,
    });
  };

  const importCsv = (file: File | null) => {
    if (file === null || draft === null) {
      return;
    }
    // `FileReader` plutôt que `File.text()` : cette dernière n'existe pas dans toutes
    // les implémentations (jsdom, navigateurs anciens), et un import silencieusement
    // sans effet serait pire qu'un import refusé.
    const reader = new FileReader();
    reader.onload = () => {
      const csv = typeof reader.result === "string" ? reader.result : "";
      setDraft((previous) =>
        previous === null ? previous : { ...previous, glossary: glossaryFromCsv(csv) },
      );
    };
    reader.readAsText(file);
  };

  const setEntry = (index: number, field: (typeof GLOSSARY_FIELDS)[number], value: string) =>
    setDraft((previous) =>
      previous === null
        ? previous
        : {
            ...previous,
            glossary: previous.glossary.map((entry, position) =>
              position === index
                ? ({ ...entry, [field]: field === "note" && value === "" ? null : value } as GlossaryEntry)
                : entry,
            ),
          },
    );

  return (
    <section className="space-y-8 p-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <Text as="h1" className="text-lg font-semibold">
          {t("profiles.title")}
        </Text>
        {/* `POST /translation-profiles` exige le rôle `oneshot` : un `tester` ou un
            `viewer` ne crée rien, et le lui proposer serait un clic refusé. */}
        {atLeast(role, "oneshot") ? (
          <Button data-profile-new onClick={() => setDraft(newDraft())}>
            {t("profiles.new")}
          </Button>
        ) : null}
      </header>

      {profiles.length === 0 ? (
        <Text className="text-sm text-muted-foreground">{t("profiles.empty")}</Text>
      ) : (
        <ul className="space-y-2">
          {profiles.map((profile) => (
            <li
              key={profile.id}
              data-profile={profile.id}
              className="flex flex-wrap items-center gap-3 rounded-md border border-border p-3"
            >
              <Text className="text-sm font-medium">{profile.name}</Text>
              <Text className="text-xs text-muted-foreground">{profile.model}</Text>
              {profile.shared === true ? (
                <Text className="text-xs text-muted-foreground">{t("profiles.sharedFlag")}</Text>
              ) : null}
              {canWrite(profile) ? (
                <>
                  <Button
                    data-profile-edit
                    variant="outline"
                    onClick={() => setDraft(draftOf(profile))}
                  >
                    {t("profiles.edit")}
                  </Button>
                  <Button
                    data-profile-delete
                    variant="outline"
                    onClick={() => onDelete(profile.id)}
                  >
                    {t("profiles.delete")}
                  </Button>
                </>
              ) : null}
            </li>
          ))}
        </ul>
      )}

      {draft === null ? null : (
        <section className="space-y-4 rounded-md border border-border p-4">
          <Text as="h2" className="text-sm font-semibold">
            {draft.editing === null ? t("profiles.createTitle") : t("profiles.editTitle")}
          </Text>

          <div className="grid gap-3 sm:grid-cols-2">
            <label className="flex flex-col gap-1 text-xs">
              <span className="text-muted-foreground">{t("profiles.fields.id")}</span>
              <input
                data-profile-field="id"
                value={draft.id}
                // L'identifiant d'un profil existant est son adresse : le changer
                // créerait un autre profil au lieu de modifier celui-ci.
                disabled={draft.editing !== null}
                onChange={(event) => setDraft({ ...draft, id: event.target.value })}
                className="rounded-md border border-border bg-background px-2 py-1 text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs">
              <span className="text-muted-foreground">{t("profiles.fields.name")}</span>
              <input
                data-profile-field="name"
                dir="auto"
                value={draft.name}
                onChange={(event) => setDraft({ ...draft, name: event.target.value })}
                className="rounded-md border border-border bg-background px-2 py-1 text-sm"
              />
            </label>
            <label className="flex flex-col gap-1 text-xs">
              <span className="text-muted-foreground">{t("profiles.fields.model")}</span>
              <input
                data-profile-field="model"
                value={draft.model}
                onChange={(event) => setDraft({ ...draft, model: event.target.value })}
                className="rounded-md border border-border bg-background px-2 py-1 text-sm"
              />
            </label>
            <label className="flex items-center gap-2 text-xs">
              <input
                data-profile-field="shared"
                type="checkbox"
                checked={draft.shared}
                disabled={!canShare}
                onChange={(event) => {
                  // La règle est ici, et non dans l'attribut `disabled` : un partage
                  // demandé par un non-`admin` serait refusé (403).
                  if (canShare) {
                    setDraft({ ...draft, shared: event.target.checked });
                  }
                }}
              />
              <span className="text-muted-foreground">{t("profiles.fields.shared")}</span>
            </label>
          </div>

          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">{t("profiles.fields.instructions")}</span>
            <textarea
              data-profile-field="instructions"
              dir="auto"
              rows={3}
              value={draft.instructions}
              onChange={(event) => setDraft({ ...draft, instructions: event.target.value })}
              className="rounded-md border border-border bg-background px-2 py-1 text-sm"
            />
          </label>

          <section className="space-y-3">
            <div className="flex flex-wrap items-center gap-3">
              <Text as="h3" className="text-xs font-semibold">
                {t("profiles.glossary.title")}
              </Text>
              <Button data-glossary-add variant="outline" onClick={() => setDraft({ ...draft, glossary: [...draft.glossary, emptyEntry()] })}>
                {t("profiles.glossary.add")}
              </Button>
              <label className="text-xs text-muted-foreground">
                <span>{t("profiles.glossary.import")}</span>
                <input
                  data-glossary-import
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(event) => importCsv(event.target.files?.[0] ?? null)}
                  className="ml-2 text-xs"
                />
              </label>
              <a
                data-glossary-export
                href={csvHref(draft.glossary)}
                download={`${draft.id === "" ? "glossaire" : draft.id}.csv`}
                className="text-xs underline"
              >
                {t("profiles.glossary.export")}
              </a>
            </div>

            {draft.glossary.length === 0 ? (
              <Text className="text-xs text-muted-foreground">
                {t("profiles.glossary.empty")}
              </Text>
            ) : (
              <ul className="space-y-2">
                {draft.glossary.map((entry, index) => (
                  <li
                    // La clé est la position, et non le terme : une clé qui change à
                    // chaque frappe ferait remplacer la ligne par React, et la saisie
                    // suivante porterait sur un champ détaché du document.
                    key={index}
                    data-glossary-row={index}
                    className="flex flex-wrap gap-2"
                  >
                    <Text className="w-full text-xs text-muted-foreground">
                      {`${entry.source_term} → ${entry.target_term}`}
                    </Text>
                    {GLOSSARY_FIELDS.map((field) => (
                      <label key={field} className="flex flex-col gap-1 text-xs">
                        <span className="text-muted-foreground">{fieldLabels[field]}</span>
                        <input
                          data-glossary-field={field}
                          dir="auto"
                          value={entry[field] ?? ""}
                          onChange={(event) => setEntry(index, field, event.target.value)}
                          className="w-32 rounded-md border border-border bg-background px-2 py-1 text-sm"
                        />
                      </label>
                    ))}
                  </li>
                ))}
              </ul>
            )}
            <Text className="text-xs text-muted-foreground">
              {`${t("profiles.glossary.format")} ${GLOSSARY_CSV_HEADER.join(", ")}`}
            </Text>
          </section>

          <Button data-profile-save onClick={save}>
            {t("profiles.save")}
          </Button>
        </section>
      )}
    </section>
  );
}
