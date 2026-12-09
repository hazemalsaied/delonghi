/**
 * Écran de traduction (UI-17) : choisir un nœud, une langue cible et un profil, lancer,
 * puis lire les traductions et leurs écarts.
 *
 * **L'arbre est parcouru en entier.** Les nœuds proposés sont tous ceux de
 * `Book.structure` (P7), à tous les niveaux : un nœud profond — une section d'un
 * chapitre — se traduit comme un autre, et n'offrir que la racine et ses enfants
 * directs rendrait une partie du document intraduisible depuis l'interface.
 *
 * **Les écarts sont affichés avec les traductions.** `Translation.issues` dit ce que la
 * traduction n'a pas respecté (terme du glossaire non employé, forme originale absente,
 * P11-06). Une traduction présentée sans ses écarts serait prise pour relue ; c'est
 * précisément l'inverse de ce que l'exigence demande. Et parce qu'une traduction est
 * produite par un modèle, chacune porte le repère de contenu généré (UI-05).
 *
 * L'écran ne lance rien lui-même : traduire est l'étape P11, qui ne peut pas s'exécuter
 * dans le cycle d'une requête (ARCH-06). Il remonte la demande par `onTranslate` ; la
 * couche de données appelle `POST /books/{slug}/translations`, qui planifie l'étape.
 */

import { useState } from "react";

import type { components } from "@/api/schema";
import { GeneratedBadge } from "@/components/GeneratedBadge";
import { Button } from "@/components/ui/button";
import { Text } from "@/components/Text";
import { useT } from "@/i18n";
import { atLeast } from "@/lib/roles";

type BookModel = components["schemas"]["Book"];
type Role = components["schemas"]["Role"];
type Node = components["schemas"]["Node"];
type Translation = components["schemas"]["Translation"];
type TranslationProfile = components["schemas"]["TranslationProfile"];
type TranslationRequest = components["schemas"]["TranslationRequest"];

type TranslationsProps = {
  book: BookModel;
  profiles: TranslationProfile[];
  translations: Translation[];
  /** Le rôle de l'appelant, venu de `GET /me` (ROLE-11) ; `undefined` tant qu'il charge. */
  role: Role | undefined;
  /** L'identifiant de l'appelant, pour savoir s'il possède le document (ROLE-13). */
  currentUserId: string;
  onTranslate: (request: TranslationRequest) => void;
};

/** Les langues supportées (NFR-ML-01). */
const TARGET_LANGUAGES = ["fra", "eng", "ara"] as const;

/** L'arbre à plat, en profondeur d'abord : un nœud, puis ses descendants. */
function flattenNodes(node: Node | null | undefined, depth = 0): { node: Node; depth: number }[] {
  if (node === null || node === undefined) {
    return [];
  }
  return [
    { node, depth },
    ...(node.children ?? []).flatMap((child) => flattenNodes(child, depth + 1)),
  ];
}

export function Translations({
  book,
  profiles,
  translations,
  role,
  currentUserId,
  onTranslate,
}: TranslationsProps) {
  const t = useT();
  // `POST /books/{slug}/translations` exige le rôle `oneshot` — lancer une traduction
  // dépense des appels de modèle (ROLE-10) — et le document de l'appelant (`owned_book`,
  // ROLE-13) ; un `admin` passe outre. Les traductions déjà produites restent affichées :
  // c'est le lancement qui est réservé, pas la lecture.
  const canTranslate =
    atLeast(role, "oneshot") && (book.owner_id === currentUserId || atLeast(role, "admin"));
  const nodes = flattenNodes(book.structure);

  const [nodeId, setNodeId] = useState("");
  const [targetLang, setTargetLang] = useState("");
  const [profileId, setProfileId] = useState("");

  // Indexé par une chaîne libre : `Translation.target_lang` est un code de langue
  // quelconque, pas forcément une des trois langues de l'interface.
  const languageLabels: Record<string, string> = {
    fra: t("translations.languages.fra"),
    eng: t("translations.languages.eng"),
    ara: t("translations.languages.ara"),
  };

  const launch = () => {
    // Sans nœud ni langue cible, le corps serait refusé : ne rien envoyer.
    if (nodeId === "" || targetLang === "") {
      return;
    }
    onTranslate({
      node_id: nodeId,
      target_lang: targetLang,
      // `profile_id` est facultatif : à défaut, le serveur applique le profil par défaut.
      profile_id: profileId === "" ? null : profileId,
    });
  };

  const titleOf = (id: string) => nodes.find((item) => item.node.id === id)?.node.title ?? id;

  return (
    <section className="space-y-8 p-4">
      <header className="space-y-1">
        <Text as="h1" className="text-lg font-semibold">
          {t("translations.title")}
        </Text>
        <Text className="text-xs text-muted-foreground">{book.slug}</Text>
      </header>

      <section className="space-y-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("translations.launch")}
        </Text>
        <div className="flex flex-wrap items-end gap-3">
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">{t("translations.node")}</span>
            <select
              data-translation-node
              dir="auto"
              value={nodeId}
              onChange={(event) => setNodeId(event.target.value)}
              className="max-w-xs rounded-md border border-border bg-background px-2 py-1 text-sm"
            >
              <option value="">{t("translations.chooseNode")}</option>
              {nodes.map(({ node, depth }) => (
                <option key={node.id} value={node.id}>
                  {`${" ".repeat(depth * 2)}${node.title}`}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">{t("translations.targetLang")}</span>
            <select
              data-translation-lang
              value={targetLang}
              onChange={(event) => setTargetLang(event.target.value)}
              className="rounded-md border border-border bg-background px-2 py-1 text-sm"
            >
              <option value="">{t("translations.chooseLang")}</option>
              {TARGET_LANGUAGES.map((code) => (
                <option key={code} value={code}>
                  {languageLabels[code]}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">{t("translations.profile")}</span>
            <select
              data-translation-profile
              value={profileId}
              onChange={(event) => setProfileId(event.target.value)}
              className="rounded-md border border-border bg-background px-2 py-1 text-sm"
            >
              <option value="">{t("translations.defaultProfile")}</option>
              {profiles.map((profile) => (
                <option key={profile.id} value={profile.id}>
                  {profile.name}
                </option>
              ))}
            </select>
          </label>

          {canTranslate ? (
            <Button data-translation-submit onClick={launch}>
              {t("translations.submit")}
            </Button>
          ) : null}
        </div>
      </section>

      <section className="space-y-3">
        <Text as="h2" className="text-sm font-semibold">
          {t("translations.existing")}
        </Text>
        {translations.length === 0 ? (
          <div data-empty>
            <Text className="text-sm text-muted-foreground">{t("translations.empty")}</Text>
          </div>
        ) : (
          <ul className="space-y-4">
            {translations.map((translation) => (
              <li
                key={translation.id}
                data-translation={translation.id}
                className="space-y-2 rounded-md border border-border p-3"
              >
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                  <Text>{titleOf(translation.target_id)}</Text>
                  <span>{languageLabels[translation.target_lang] ?? translation.target_lang}</span>
                  <span>{translation.profile_id}</span>
                  <GeneratedBadge />
                </div>
                <Text className="text-sm">{translation.text}</Text>
                {(translation.issues ?? []).length === 0 ? null : (
                  <ul className="space-y-1">
                    {(translation.issues ?? []).map((issue) => (
                      <li
                        key={`${issue.code}-${issue.detail}`}
                        data-translation-issue={issue.code}
                        className="text-xs text-amber-700 dark:text-amber-400"
                      >
                        <Text>{`${issue.code} — ${issue.detail}`}</Text>
                      </li>
                    ))}
                  </ul>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </section>
  );
}
