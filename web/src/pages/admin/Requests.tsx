/**
 * File des demandes d'ingestion (UI-21, ROLE-02, ROLE-05, NFR-32).
 *
 * **La déclaration de droits est la raison d'être de cet écran.** NFR-32 exige qu'une
 * demande de `tester` en porte une, horodatée par le serveur ; approuver sans l'avoir
 * sous les yeux ferait de la validation de ROLE-05 une formalité. Elle est donc affichée
 * en entier, avec sa date.
 *
 * **Approuver n'est pas un simple « oui ».** `POST /approve` crée le document et son job
 * avec la configuration que l'`admin` fixe : le `tester` n'a jamais eu la main dessus. Le
 * panel est donc celui d'UI-19, construit depuis le JSON Schema (CFG-03), et les presets
 * viennent de la liste servie par l'API (CFG-05). Chaque demande a le sien : une
 * configuration partagée entre les lignes ferait appliquer à l'une les réglages saisis
 * pour l'autre.
 *
 * **Un refus porte toujours un motif.** `RejectBody.reason` est obligatoire — un envoi
 * vide serait refusé (422) — et c'est la seule explication que le demandeur recevra
 * (`IngestionRequest.admin_comment`). Le bouton reste donc indisponible tant que le motif
 * est vide, espaces compris.
 *
 * **Une demande déjà tranchée n'offre plus rien.** La route ne vérifie pas le statut :
 * approuver deux fois créerait un second document et un second job pour le même dépôt.
 * C'est donc à l'écran de ne pas le proposer.
 *
 * **Le demandeur est nommé quand on le connaît.** `GET /requests` ne porte qu'un
 * `user_id` ; `GET /admin/users` donne les noms affichés. Un demandeur absent de cette
 * liste garde son identifiant : une ligne anonyme serait pire qu'une ligne technique.
 */

import { useState } from "react";
import { Link } from "react-router-dom";

import type { components } from "@/api/schema";
import { ConfigForm } from "@/components/config-form/ConfigForm";
import { Text } from "@/components/Text";
import { Button } from "@/components/ui/button";
import { useT } from "@/i18n";

type IngestionRequest = components["schemas"]["IngestionRequest"];
type User = components["schemas"]["User"];
type ApproveBody = components["schemas"]["ApproveBody"];
type JsonSchema = Parameters<typeof ConfigForm>[0]["schema"];

type RequestsProps = {
  requests: IngestionRequest[];
  /** Pour nommer le demandeur : `IngestionRequest` ne porte que son identifiant. */
  users: User[];
  presets: string[];
  configSchema: JsonSchema;
  onApprove: (id: string, body: ApproveBody) => void;
  onReject: (id: string, reason: string) => void;
};

/** L'horodatage de la déclaration dans le fuseau du lecteur ; la valeur brute à défaut. */
function moment(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("fr");
}

export function Requests({
  requests,
  users,
  presets,
  configSchema,
  onApprove,
  onReject,
}: RequestsProps) {
  const t = useT();
  // Un état par demande : les lignes sont indépendantes, et une saisie faite sur l'une ne
  // doit pas partir avec l'autre.
  const [chosenPresets, setChosenPresets] = useState<Record<string, string>>({});
  const [configs, setConfigs] = useState<Record<string, Record<string, unknown>>>({});
  const [reasons, setReasons] = useState<Record<string, string>>({});

  // Clés citées et écrites en clair : la garde d'UI-04 lit les appels littéraux à
  // `t("…")`, et un test statique exige un libellé par valeur de `RequestStatus`.
  const statusLabels: Record<string, string> = {
    "pending": t("admin.requests.status.pending"),
    "approved": t("admin.requests.status.approved"),
    "rejected": t("admin.requests.status.rejected"),
  };

  const nameOf = (userId: string): string =>
    users.find((user) => user.id === userId)?.display_name ?? userId;

  return (
    <section className="space-y-4 p-4">
      <Text as="h1" className="text-lg font-semibold">
        {t("admin.requests.title")}
      </Text>

      {requests.length === 0 ? (
        <div data-requests-empty>
          <Text className="text-sm text-muted-foreground">{t("admin.requests.empty")}</Text>
        </div>
      ) : (
        <ul className="space-y-3">
          {requests.map((request) => {
            const status = request.status ?? "pending";
            const pending = status === "pending";
            const reason = reasons[request.id] ?? "";
            return (
              <li
                key={request.id}
                data-request={request.id}
                className="space-y-2 rounded-md border border-border p-3"
              >
                <div className="flex flex-wrap items-center gap-3 text-sm">
                  {/* `Text` ne transmet pas d'attribut arbitraire : les repères `data-*`
                      vivent sur l'élément qui l'entoure, et le nom — qui peut être en
                      arabe — passe par `Text` (NFR-ML-04). */}
                  <span data-request-requester className="font-medium">
                    <Text as="span">{nameOf(request.user_id)}</Text>
                  </span>
                  <span data-request-status={status} className="text-xs text-muted-foreground">
                    {statusLabels[status] ?? status}
                  </span>
                  {request.job_id === null || request.job_id === undefined ? null : (
                    <Link to={`/jobs/${request.job_id}`} className="text-xs hover:underline">
                      {t("admin.requests.job")}
                    </Link>
                  )}
                </div>

                <div data-request-document>
                  <Text className="text-xs text-muted-foreground">{request.upload_uri}</Text>
                </div>

                <div data-request-rights className="rounded-md bg-muted p-2">
                  <Text className="text-xs">{request.rights_declaration.text}</Text>
                  <span className="text-xs text-muted-foreground">
                    {`${t("admin.requests.declaredAt")} ${moment(
                      request.rights_declaration.declared_at,
                    )}`}
                  </span>
                </div>

                {request.admin_comment === null || request.admin_comment === undefined ? null : (
                  <div data-request-comment>
                    <Text className="text-xs text-muted-foreground">{request.admin_comment}</Text>
                  </div>
                )}

                {!pending ? null : (
                  <div className="space-y-3 border-t border-border pt-3">
                    <label className="flex flex-col gap-1 text-xs">
                      <span className="text-muted-foreground">{t("admin.requests.preset")}</span>
                      <select
                        data-request-preset={request.id}
                        value={chosenPresets[request.id] ?? ""}
                        onChange={(event) =>
                          setChosenPresets({ ...chosenPresets, [request.id]: event.target.value })
                        }
                        className="w-56 rounded-md border border-border bg-background px-2 py-1 text-sm"
                      >
                        {/* Aucun preset est un choix légitime : `preset` est facultatif. */}
                        <option value="">{t("admin.requests.noPreset")}</option>
                        {presets.map((name) => (
                          <option key={name} value={name}>
                            {name}
                          </option>
                        ))}
                      </select>
                    </label>

                    <div className="space-y-2">
                      <Text className="text-sm font-semibold">{t("admin.requests.config")}</Text>
                      {/* Construit depuis le schéma, jamais depuis une liste écrite ici. */}
                      <ConfigForm
                        schema={configSchema}
                        onChange={(overrides) =>
                          setConfigs({ ...configs, [request.id]: overrides })
                        }
                      />
                    </div>

                    <Button
                      data-request-approve={request.id}
                      onClick={() =>
                        onApprove(request.id, {
                          config: (configs[request.id] ?? {}) as ApproveBody["config"],
                          preset:
                            (chosenPresets[request.id] ?? "") === ""
                              ? null
                              : (chosenPresets[request.id] ?? null),
                          // `null` : c'est le serveur qui résout SCH-07 et le portail de
                          // revue, comme pour un dépôt direct (UI-19).
                          llm_schedule: null,
                          review_gate: null,
                        })
                      }
                    >
                      {t("admin.requests.approve")}
                    </Button>

                    <label className="flex flex-col gap-1 text-xs">
                      <span className="text-muted-foreground">{t("admin.requests.reason")}</span>
                      <textarea
                        data-request-reason={request.id}
                        dir="auto"
                        rows={2}
                        value={reason}
                        onChange={(event) =>
                          setReasons({ ...reasons, [request.id]: event.target.value })
                        }
                        className="rounded-md border border-border bg-background px-2 py-1 text-sm"
                      />
                    </label>
                    <Button
                      data-request-reject={request.id}
                      variant="outline"
                      // Un motif fait d'espaces n'est pas un motif : l'API l'accepterait
                      // et le demandeur n'apprendrait rien.
                      disabled={reason.trim() === ""}
                      onClick={() => onReject(request.id, reason.trim())}
                    >
                      {t("admin.requests.reject")}
                    </Button>
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
