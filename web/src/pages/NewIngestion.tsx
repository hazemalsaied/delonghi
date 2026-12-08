/**
 * Écran de dépôt (UI-19) : téléversement simple ou multiple, preset, panel de
 * configuration généré depuis le JSON Schema, mode de planification, déclaration de
 * droits.
 *
 * **Le rôle décide de la destination, et l'écran le dit avant le clic.** Trois chemins
 * très différents partagent ce formulaire : un `tester` soumet une **demande** qu'un
 * `admin` validera (`POST /requests`, ROLE-02), un `oneshot` lance un job, et plusieurs
 * fichiers forment un lot (`POST /batches`, ROLE-04). Offrir un bouton de lancement à un
 * `tester` promettrait une action que l'API refuse (API-03) ; mieux vaut l'annoncer que
 * de laisser essayer.
 *
 * **Un seul document reste un job One Shot, même pour un rôle `batch`.** Les rôles sont
 * cumulatifs (ROLE-10), et un lot d'un document créerait un `batch_id` inutile qui
 * ferait passer le document par la revue groupée pour rien.
 *
 * **La déclaration de droits n'est pas horodatée ici.** NFR-32 l'exige horodatée, mais
 * c'est le serveur qui pose l'horodatage : une date venue du navigateur serait celle
 * d'une horloge réglable et ne prouverait rien. L'écran n'envoie que le texte.
 *
 * **Ni preset ni configuration pour un `tester`** : `RequestBody` ne porte que
 * `{upload_uri, rights_declaration}`, et c'est l'`admin` qui fixe la configuration à
 * l'approbation. Afficher le panel ici montrerait des réglages qui ne partiraient nulle
 * part.
 */

import { useState } from "react";

import type { components } from "@/api/schema";
import { ConfigForm } from "@/components/config-form/ConfigForm";
import { Text } from "@/components/Text";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";
import { atLeast } from "@/lib/roles";

type Role = components["schemas"]["Role"];
type LlmSchedule = components["schemas"]["LlmSchedule"];

/** Le schéma de configuration, tel que `web/config.schema.json` le porte. */
type JsonSchema = Parameters<typeof ConfigForm>[0]["schema"];

export type IngestionSubmission = {
  kind: "request" | "job" | "batch";
  files: File[];
  preset: string | null;
  config: Record<string, unknown>;
  llmSchedule: LlmSchedule | null;
  /** Le texte de la déclaration de droits (NFR-32), `null` hors d'une demande. */
  rightsDeclaration: string | null;
};

type NewIngestionProps = {
  role: Role;
  presets: string[];
  configSchema: JsonSchema;
  onSubmit: (submission: IngestionSubmission) => void;
};

export function NewIngestion({ role, presets, configSchema, onSubmit }: NewIngestionProps) {
  const t = useT();
  const [files, setFiles] = useState<File[]>([]);
  const [preset, setPreset] = useState("");
  const [config, setConfig] = useState<Record<string, unknown>>({});
  const [schedule, setSchedule] = useState<LlmSchedule | null>(null);
  const [rights, setRights] = useState("");

  const scheduleLabels: Record<string, string> = {
    "now": t("ingestion.schedule.now"),
    "off_peak": t("ingestion.schedule.offPeak"),
  };

  // §3.2 : un `viewer` ne dépose rien. On le dit, plutôt que d'offrir un formulaire dont
  // chaque envoi serait refusé.
  if (!atLeast(role, "tester")) {
    return (
      <section className="space-y-3 p-4">
        <Text as="h1" className="text-lg font-semibold">
          {t("ingestion.title")}
        </Text>
        <div data-ingestion-forbidden>
          <Text className="text-sm text-muted-foreground">{t("ingestion.forbidden")}</Text>
        </div>
      </section>
    );
  }

  const canLaunch = atLeast(role, "oneshot");
  const canBatch = atLeast(role, "batch");
  const kind: IngestionSubmission["kind"] = !canLaunch
    ? "request"
    : files.length > 1
      ? "batch"
      : "job";

  /**
   * Le défaut **affiché**, et non le défaut envoyé.
   *
   * SCH-07 est déjà résolu par le noyau (`core.config.resolve_llm_schedule`, appelé par
   * `POST /jobs`) : heures creuses en Batch, tout de suite en One Shot. L'écran le montre
   * pour que l'utilisateur sache ce qui l'attend, mais n'envoie **que son choix
   * explicite** — envoyer systématiquement cette valeur écraserait un preset (CFG-05) ou
   * un `AdminDefaults` (DATA-13) fixant `scheduling.llm_schedule`, puisque la requête a
   * la précédence la plus forte. Ce serait détourner cette précédence pour une valeur que
   * personne n'a demandée, et dupliquer SCH-07 en TypeScript par-dessus.
   */
  const shownSchedule: LlmSchedule =
    schedule ?? ((files.length > 1 ? "off_peak" : "now") as LlmSchedule);

  const needsRights = !canLaunch;
  const ready = files.length > 0 && (!needsRights || rights.trim() !== "");

  const submit = () => {
    if (!ready) {
      return;
    }
    onSubmit({
      kind,
      files,
      preset: preset === "" ? null : preset,
      config,
      // `null` sans choix explicite : c'est le serveur qui résout SCH-07.
      llmSchedule: canLaunch ? schedule : null,
      rightsDeclaration: needsRights ? rights.trim() : null,
    });
  };

  return (
    <section className="space-y-6 p-4">
      <header className="space-y-1">
        <Text as="h1" className="text-lg font-semibold">
          {t("ingestion.title")}
        </Text>
        <span data-ingestion-mode={kind} className="text-xs text-muted-foreground">
          {kind === "request"
            ? t("ingestion.modes.request")
            : kind === "batch"
              ? t("ingestion.modes.batch")
              : t("ingestion.modes.job")}
        </span>
      </header>

      <label className="flex flex-col gap-1 text-xs">
        <span className="text-muted-foreground">{t("ingestion.files")}</span>
        <input
          data-ingestion-files
          type="file"
          accept="application/pdf"
          // `POST /requests` ne porte qu'un `upload_uri` et `POST /batches` exige le rôle
          // `batch` : laisser choisir cinq fichiers à un `oneshot` serait promettre un lot
          // que l'API refuserait.
          multiple={canBatch}
          onChange={(event) => setFiles([...(event.target.files ?? [])])}
          className="text-sm"
        />
      </label>

      {files.length === 0 ? null : (
        <ul className="space-y-1 text-xs">
          {files.map((file) => (
            <li key={file.name} data-ingestion-file={file.name}>
              <Text>{file.name}</Text>
            </li>
          ))}
        </ul>
      )}

      {needsRights ? (
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted-foreground">{t("ingestion.rights")}</span>
          <textarea
            data-ingestion-rights
            dir="auto"
            rows={3}
            value={rights}
            onChange={(event) => setRights(event.target.value)}
            className="rounded-md border border-border bg-background px-2 py-1 text-sm"
          />
          <span className="text-muted-foreground">{t("ingestion.rightsHint")}</span>
        </label>
      ) : (
        <>
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">{t("ingestion.preset")}</span>
            <select
              data-ingestion-preset
              value={preset}
              onChange={(event) => setPreset(event.target.value)}
              className="w-56 rounded-md border border-border bg-background px-2 py-1 text-sm"
            >
              {/* Aucun preset est un choix légitime : `JobRequest.preset` est facultatif. */}
              <option value="">{t("ingestion.noPreset")}</option>
              {presets.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          </label>

          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted-foreground">{t("ingestion.schedule.label")}</span>
            <select
              data-ingestion-schedule
              value={shownSchedule}
              onChange={(event) => setSchedule(event.target.value as LlmSchedule)}
              className="w-56 rounded-md border border-border bg-background px-2 py-1 text-sm"
            >
              <option value="now">{scheduleLabels.now}</option>
              <option value="off_peak">{scheduleLabels.off_peak}</option>
            </select>
          </label>

          <div data-ingestion-config className="space-y-2">
            <Text as="h2" className="text-sm font-semibold">
              {t("ingestion.config")}
            </Text>
            {/* Construit depuis le schéma, jamais depuis une liste écrite ici (CFG-03). */}
            <ConfigForm schema={configSchema} onChange={setConfig} />
          </div>
        </>
      )}

      <Button data-ingestion-submit disabled={!ready} onClick={submit}>
        {t("ingestion.submit")}
      </Button>
    </section>
  );
}
