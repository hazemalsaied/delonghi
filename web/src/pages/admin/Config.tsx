/**
 * Configuration par défaut et presets livrés (UI-21, DATA-13, CFG-03, CFG-05).
 *
 * **Le panel vient du JSON Schema.** CFG-03 l'exige, et cet écran réutilise donc le même
 * `ConfigForm` que le dépôt (UI-19) : une liste de champs recopiée ici serait muette sur
 * toute option ajoutée au modèle, et deux formulaires divergeraient dès la première.
 *
 * **Ce qui est édité est un fragment, pas la configuration.** `AdminDefaults` se fusionne
 * au-dessus de la référence et **sous** le preset d'un job (DATA-13) : envoyer la
 * configuration entière en ferait un calque opaque, et choisir un preset ne servirait
 * plus à rien. Seul ce que l'`admin` a modifié part.
 *
 * **Enregistrer sans rien modifier n'est pas offert.** `PUT /admin/config` **remplace** le
 * fragment : un `PUT` portant `{}` effacerait les réglages de la plateforme, et un clic
 * sans intention suffirait. Le fragment enregistré n'est d'ailleurs pas relisible —
 * `GET /admin/config` rend la configuration *résolue*, pas le fragment —, donc la
 * sauvegarde remplace ce qui n'est pas resaisi. L'avertissement le dit avant le bouton ;
 * rendre le fragment relisible demande un champ de plus sur `ConfigView` (relevé de
 * clôture de T-050).
 *
 * **Les presets ne s'éditent pas.** Ce sont des fichiers livrés avec l'image (CFG-05), et
 * `ConfigBody` interdit tout champ en plus de `config` : un formulaire de preset
 * promettrait une écriture que l'API refuse. Ils sont affichés tels que l'API les sert.
 *
 * **Un refus ne fait pas perdre la saisie.** Un fragment invalide répond 400
 * `INVALID_CONFIG` sans rien persister : l'édition est la seule copie de ce que l'`admin`
 * voulait écrire.
 */

import { useState } from "react";

import { ConfigForm } from "@/components/config-form/ConfigForm";
import { Text } from "@/components/Text";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";

type JsonSchema = Parameters<typeof ConfigForm>[0]["schema"];

type ConfigProps = {
  /** La configuration **résolue** que l'API sert (référence < `AdminDefaults`, DATA-13). */
  config: Record<string, unknown>;
  /** Les presets livrés, tels que l'API les liste (CFG-05). */
  presets: string[];
  configSchema: JsonSchema;
  /** Le refus du serveur, affiché sans perdre l'édition. */
  error: Error | null;
  onSave: (fragment: Record<string, unknown>) => void;
};

export function Config({ config, presets, configSchema, error, onSave }: ConfigProps) {
  const t = useT();
  const [fragment, setFragment] = useState<Record<string, unknown> | null>(null);

  return (
    <section className="space-y-6 p-4">
      <Text as="h1" className="text-lg font-semibold">
        {t("admin.defaults.title")}
      </Text>

      <div data-admin-presets className="space-y-2">
        <Text as="h2" className="text-sm font-semibold">
          {t("admin.defaults.presets")}
        </Text>
        <Text className="text-xs text-muted-foreground">{t("admin.defaults.presetsHint")}</Text>
        {presets.length === 0 ? (
          <div data-admin-presets-empty>
            <Text className="text-xs text-muted-foreground">
              {t("admin.defaults.noPresets")}
            </Text>
          </div>
        ) : (
          <ul className="flex flex-wrap gap-2 text-xs">
            {presets.map((name) => (
              <li key={name} data-admin-preset={name} className="rounded bg-muted px-2 py-1">
                {name}
              </li>
            ))}
          </ul>
        )}
      </div>

      <div className="space-y-2">
        <Text as="h2" className="text-sm font-semibold">
          {t("admin.defaults.fragment")}
        </Text>
        <Text className="text-xs text-muted-foreground">{t("admin.defaults.fragmentHint")}</Text>
        {/* Construit depuis le schéma, jamais depuis une liste écrite ici (CFG-03). */}
        <ConfigForm schema={configSchema} onChange={setFragment} />
      </div>

      <div data-admin-config-warning role="note">
        <Text className="text-xs text-amber-700 dark:text-amber-400">
          {t("admin.defaults.replaceWarning")}
        </Text>
      </div>

      {error === null ? null : (
        <div data-admin-config-error role="alert">
          <Text className="text-sm text-destructive">
            {`${t("admin.defaults.refused")} ${error.message}`}
          </Text>
        </div>
      )}

      <Button
        data-admin-config-save
        // Rien de modifié, rien à écrire : un fragment vide effacerait les réglages.
        disabled={fragment === null}
        onClick={() => {
          if (fragment !== null) {
            onSave(fragment);
          }
        }}
      >
        {t("admin.defaults.save")}
      </Button>

      <div data-admin-config-effective className="space-y-2">
        <Text as="h2" className="text-sm font-semibold">
          {t("admin.defaults.effective")}
        </Text>
        {/* La configuration en vigueur, telle quelle : ses clés viennent du modèle, pas
            d'une liste écrite ici (CFG-03). Sans elle, l'`admin` règle à l'aveugle, la
            valeur effective d'une option venant de la fusion (DATA-13). */}
        <pre className="overflow-auto rounded-md bg-muted p-2 text-xs">
          {JSON.stringify(config, null, 2)}
        </pre>
      </div>
    </section>
  );
}
