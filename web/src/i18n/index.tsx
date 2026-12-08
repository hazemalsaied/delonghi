/**
 * Internationalisation (UI-04) : l'interface est en français, mais aucun libellé n'est
 * écrit dans un composant — tout passe par un fichier de traduction.
 *
 * Une clé absente est rendue **telle quelle** plutôt que remplacée par du vide : un
 * libellé manquant se voit alors à l'écran (« auth.signIn ») au lieu de disparaître
 * silencieusement, et le rendu ne plante jamais.
 *
 * Ajouter une langue consiste à déposer un `<locale>.json` à côté de `fr.json` et à
 * l'inscrire dans `MESSAGES` ; rien d'autre dans le code n'a à changer.
 */

import { createContext, useContext, useMemo, type ReactNode } from "react";

import fr from "./fr.json";

export const DEFAULT_LOCALE = "fr";

/** Libellés d'une langue, aplatis en notation pointée (`generated.badge`). */
type Messages = Record<string, string>;

function flatten(value: unknown, prefix = ""): Messages {
  const flat: Messages = {};
  if (value === null || typeof value !== "object") {
    return flat;
  }
  for (const [key, child] of Object.entries(value as Record<string, unknown>)) {
    const path = prefix === "" ? key : `${prefix}.${key}`;
    if (child !== null && typeof child === "object") {
      Object.assign(flat, flatten(child, path));
    } else {
      flat[path] = String(child);
    }
  }
  return flat;
}

const MESSAGES: Record<string, Messages> = { fr: flatten(fr) };

export type Translate = (key: string) => string;

function translator(locale: string): Translate {
  const messages = MESSAGES[locale] ?? MESSAGES[DEFAULT_LOCALE] ?? {};
  return (key) => messages[key] ?? key;
}

const I18nContext = createContext<Translate>(translator(DEFAULT_LOCALE));

export function I18nProvider(props: { children: ReactNode; locale?: string }) {
  const { children, locale = DEFAULT_LOCALE } = props;
  const t = useMemo(() => translator(locale), [locale]);
  return <I18nContext.Provider value={t}>{children}</I18nContext.Provider>;
}

/** Le traducteur de la langue active. */
export function useT(): Translate {
  return useContext(I18nContext);
}
