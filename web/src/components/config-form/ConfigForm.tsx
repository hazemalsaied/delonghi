/**
 * Panel de configuration **construit depuis le JSON Schema** (UI-19, CFG-03).
 *
 * « Le front DOIT construire le panel de configuration à partir de ce schéma » : rien ici
 * ne connaît le nom d'une option. Ajouter un champ à `PipelineConfig`, régénérer
 * `schemas/v1/config.schema.json` et le recopier dans `web/` suffit à le voir apparaître.
 * C'est la raison d'être du composant, et la raison pour laquelle il ne contient aucune
 * liste de champs.
 *
 * **Il ne remonte que les valeurs modifiées.** `POST /jobs` fusionne référence <
 * `AdminDefaults` < preset < requête (DATA-13). Renvoyer tout le formulaire, défauts du
 * schéma compris, écraserait le preset que l'utilisateur vient de choisir : le preset ne
 * servirait plus à rien, alors que c'est l'autre moitié de l'écran.
 *
 * Les valeurs affichées viennent du schéma, les valeurs envoyées de l'utilisateur seul :
 * les deux ne se confondent pas.
 */

import { useEffect, useRef, useState } from "react";

import { Text } from "@/components/Text";
import { useT } from "@/i18n";

/** Ce que l'on lit d'un schéma : volontairement permissif, c'est une donnée externe. */
type JsonSchema = {
  type?: string;
  title?: string;
  description?: string;
  default?: unknown;
  enum?: unknown[];
  items?: JsonSchema;
  properties?: Record<string, JsonSchema>;
  anyOf?: JsonSchema[];
  const?: unknown;
  /** Posé par `unwrap` : la saisie libre accepte aussi un nombre. */
  numericBranch?: boolean;
  $ref?: string;
  $defs?: Record<string, JsonSchema>;
};

type ConfigFormProps = {
  schema: JsonSchema;
  /** L'ensemble des surcharges, à chaque modification (partiel, imbriqué). */
  onChange: (overrides: Record<string, unknown>) => void;
  /**
   * Les surcharges déjà enregistrées, affichées à l'ouverture.
   *
   * Indispensable au volet d'administration (UI-21) : `PUT /admin/config` **remplace** le
   * fragment `AdminDefaults`, donc un formulaire ouvert sur les défauts du schéma ferait
   * effacer tout réglage non resaisi. L'écran de dépôt (UI-19) n'en passe pas : ses
   * surcharges ne valent que pour le job qu'il lance, et renvoyer davantage que ce que
   * l'utilisateur a modifié écraserait le preset qu'il vient de choisir (DATA-13).
   */
  initial?: Record<string, unknown>;
};

type Control = "number" | "boolean" | "enum" | "string" | "array";

/** Suit un `$ref` interne (`#/$defs/ChunkConfig`) jusqu'au schéma qu'il désigne. */
function resolve(node: JsonSchema, root: JsonSchema): JsonSchema {
  if (node.$ref === undefined) {
    return node;
  }
  const name = node.$ref.replace("#/$defs/", "");
  const target = root.$defs?.[name];
  // Un `$ref` non résolu est laissé tel quel plutôt que de faire disparaître le champ :
  // un schéma incomplet doit donner un formulaire incomplet, pas un formulaire vide.
  return target === undefined ? node : { ...target, default: node.default ?? target.default };
}

/**
 * Le schéma utile d'une propriété facultative.
 *
 * `{"anyOf": [{"type": "integer"}, {"type": "null"}]}` est la forme que Pydantic produit
 * pour un entier facultatif. Sans ce dépliage, le champ serait rendu comme une chaîne et
 * enverrait `"12"` là où l'API attend `12`, ce qui ferait échouer le dépôt **après** le
 * téléversement.
 */
function unwrap(node: JsonSchema, root: JsonSchema): JsonSchema {
  const resolved = resolve(node, root);
  if (resolved.anyOf === undefined) {
    return resolved;
  }
  const branches = resolved.anyOf
    .map((branch) => resolve(branch, root))
    .filter((branch) => branch.type !== "null");
  const useful = branches[0];
  if (useful === undefined) {
    return resolved;
  }

  // Une branche `const` est une valeur sentinelle à côté d'un type : le schéma publié en
  // compte quatre, toutes `"auto"` (`steps.cover.page`, `steps.preanalysis.head_pages`,
  // `scheduling.llm_schedule`, `observability.environment`). Les ignorer rendait
  // `cover.page` en champ numérique affichant `auto` — donc vide à l'écran — et faisait
  // d'`auto` une valeur inatteignable alors que c'est le défaut.
  const sentinels = resolved.anyOf
    .map((branch) => resolve(branch, root))
    .flatMap((branch) => (branch.const === undefined ? [] : [branch.const]));
  if (sentinels.length === 0) {
    return { ...useful, default: resolved.default };
  }
  if (useful.enum !== undefined) {
    // Énumération plus sentinelles : une liste de choix suffit à tout exprimer.
    return { ...useful, enum: [...useful.enum, ...sentinels], default: resolved.default };
  }
  // Type libre plus sentinelles : une saisie libre, convertie en nombre quand elle en a
  // la forme et que l'une des branches est numérique.
  return {
    ...useful,
    type: "string",
    numericBranch: useful.type === "integer" || useful.type === "number",
    default: resolved.default,
  };
}

function controlOf(node: JsonSchema): Control {
  if (node.type === "array") {
    return "array";
  }
  if (node.enum !== undefined) {
    return "enum";
  }
  if (node.type === "integer" || node.type === "number") {
    return "number";
  }
  if (node.type === "boolean") {
    return "boolean";
  }
  return "string";
}

function isGroup(node: JsonSchema): boolean {
  return node.properties !== undefined && Object.keys(node.properties).length > 0;
}

/** La valeur à `path` dans un arbre de surcharges, ou `undefined`. */
function valueAt(tree: Record<string, unknown>, path: string[]): unknown {
  let current: unknown = tree;
  for (const key of path) {
    if (typeof current !== "object" || current === null) {
      return undefined;
    }
    current = (current as Record<string, unknown>)[key];
  }
  return current;
}

/** Retire la surcharge à `path`, et les niveaux devenus vides avec elle. */
function withoutValue(
  tree: Record<string, unknown>,
  path: string[],
): Record<string, unknown> {
  const [head, ...rest] = path;
  if (head === undefined || !(head in tree)) {
    return tree;
  }
  const next = { ...tree };
  if (rest.length === 0) {
    delete next[head];
    return next;
  }
  const nested = next[head];
  if (typeof nested !== "object" || nested === null) {
    return next;
  }
  const pruned = withoutValue(nested as Record<string, unknown>, rest);
  if (Object.keys(pruned).length === 0) {
    delete next[head];
  } else {
    next[head] = pruned;
  }
  return next;
}

/** Pose `value` à `path`, en ne créant que les niveaux nécessaires. */
function withValue(
  tree: Record<string, unknown>,
  path: string[],
  value: unknown,
): Record<string, unknown> {
  const [head, ...rest] = path;
  if (head === undefined) {
    return tree;
  }
  if (rest.length === 0) {
    return { ...tree, [head]: value };
  }
  const nested = tree[head];
  const child = typeof nested === "object" && nested !== null ? (nested as Record<string, unknown>) : {};
  return { ...tree, [head]: withValue(child, rest, value) };
}

export function ConfigForm({ schema, onChange, initial }: ConfigFormProps) {
  const t = useT();
  const [overrides, setOverrides] = useState<Record<string, unknown>>(initial ?? {});

  /**
   * Les surcharges initiales sont **annoncées** à l'ouverture.
   *
   * Sans cela, chaque appelant devrait amorcer son propre état avec la même valeur, et
   * celui qui l'oublierait enregistrerait un fragment vide à la place des réglages en
   * place (UI-21) : l'effacement silencieux que T-062 ferme. Le formulaire étant la
   * source de ce qu'il y a à enregistrer, c'est à lui de le dire.
   */
  const announced = useRef(false);
  useEffect(() => {
    if (!announced.current) {
      announced.current = true;
      onChange(overrides);
    }
  }, [onChange, overrides]);

  const set = (path: string[], value: unknown) => {
    const next = withValue(overrides, path, value);
    setOverrides(next);
    onChange(next);
  };

  /**
   * Vider un champ **retire** la surcharge ; il n'envoie pas une valeur par défaut.
   *
   * Sans cela, vider `steps.chunk.max_tokens` enverrait `0` — que `Number("")` produit —
   * et `exclusiveMinimum: 0` ferait refuser le dépôt par Pydantic **après** le
   * téléversement. Un champ vidé veut dire « je n'y touche pas », pas « zéro ».
   */
  const clear = (path: string[]) => {
    const next = withoutValue(overrides, path);
    setOverrides(next);
    onChange(next);
  };

  /** La valeur affichée : la surcharge si elle existe, sinon le défaut du schéma. */
  const shown = (path: string[], node: JsonSchema): unknown => {
    const edited = valueAt(overrides, path);
    return edited === undefined ? node.default : edited;
  };

  const renderLeaf = (path: string[], node: JsonSchema) => {
    const key = path.join(".");
    const control = controlOf(node);
    const value = shown(path, node);
    const common = {
      "data-config-input": key,
      "data-config-control": control,
      className: "rounded-md border border-border bg-background px-2 py-1 text-sm",
    } as const;

    return (
      <div key={key} data-config-field={key} className="space-y-1">
        <label className="flex flex-col gap-1 text-xs">
          {/* À défaut de `title`, le nom technique : un champ muet ne dit pas ce qu'il
              règle, et une information pauvre vaut mieux que rien. */}
          <span data-config-label={key} className="text-muted-foreground">
            {node.title ?? path[path.length - 1]}
          </span>

          {control === "boolean" ? (
            <input
              {...common}
              type="checkbox"
              checked={value === true}
              onChange={(event) => set(path, event.target.checked)}
            />
          ) : control === "enum" ? (
            <select
              {...common}
              value={value === null || value === undefined ? "" : String(value)}
              onChange={(event) => set(path, event.target.value)}
            >
              {(node.enum ?? []).map((option) => (
                <option key={String(option)} value={String(option)}>
                  {String(option)}
                </option>
              ))}
            </select>
          ) : control === "array" && node.items?.enum === undefined ? (
            // Un tableau libre (`retries.backoff_seconds`, `ocr.force_vision_pages`) :
            // sans ce cas, l'option s'affichait avec son libellé et **aucun** contrôle.
            <input
              {...common}
              type="text"
              dir="auto"
              value={Array.isArray(value) ? value.join(", ") : ""}
              onChange={(event) => {
                const items = event.target.value
                  .split(",")
                  .map((item) => item.trim())
                  .filter((item) => item !== "");
                if (items.length === 0) {
                  clear(path);
                  return;
                }
                const numeric = node.items?.type === "integer" || node.items?.type === "number";
                set(path, numeric ? items.map(Number) : items);
              }}
            />
          ) : control === "array" ? (
            <div {...common} role="group">
              {(node.items?.enum ?? []).map((option) => {
                const selected = Array.isArray(value) ? value.map(String) : [];
                const name = String(option);
                return (
                  <label key={name} className="mr-3 inline-flex items-center gap-1">
                    <input
                      data-config-option={`${key}:${name}`}
                      type="checkbox"
                      checked={selected.includes(name)}
                      onChange={() =>
                        set(
                          path,
                          selected.includes(name)
                            ? selected.filter((item) => item !== name)
                            : [...selected, name],
                        )
                      }
                    />
                    <span>{name}</span>
                  </label>
                );
              })}
            </div>
          ) : (
            <input
              {...common}
              type={control === "number" ? "number" : "text"}
              dir="auto"
              value={value === null || value === undefined ? "" : String(value)}
              onChange={(event) => {
                const raw = event.target.value;
                if (raw === "") {
                  clear(path);
                  return;
                }
                // Converti ici, et non à l'envoi : `PipelineConfig` est validé par
                // Pydantic, et `"512"` là où un entier est attendu ferait échouer le
                // dépôt après le téléversement.
                const looksNumeric = /^-?\d+(?:\.\d+)?$/.test(raw);
                set(
                  path,
                  control === "number" || (node.numericBranch === true && looksNumeric)
                    ? Number(raw)
                    : raw,
                );
              }}
            />
          )}
        </label>

        {/* `Text` ne transmet pas d'attribut arbitraire : l'explication porte son
            repère elle-même, et son propre `dir="auto"`. */}
        {node.description === undefined ? null : (
          <div data-config-description={key} dir="auto" className="text-xs text-muted-foreground">
            {node.description}
          </div>
        )}
      </div>
    );
  };

  const renderNode = (path: string[], node: JsonSchema, depth: number): React.ReactNode => {
    const useful = unwrap(node, schema);
    // Garde-fou de profondeur : un `$ref` cyclique ne doit pas faire boucler le rendu.
    if (!isGroup(useful) || depth > 8) {
      return renderLeaf(path, useful);
    }
    const key = path.join(".");
    return (
      <fieldset key={key} data-config-group={key} className="space-y-2 rounded-md border border-border p-3">
        <legend className="px-1 text-xs font-medium">{useful.title ?? path[path.length - 1]}</legend>
        {Object.entries(useful.properties ?? {}).map(([name, child]) =>
          renderNode([...path, name], child, depth + 1),
        )}
      </fieldset>
    );
  };

  const properties = Object.entries(schema.properties ?? {});

  return (
    <section className="space-y-3">
      {properties.length === 0 ? (
        <div data-config-empty>
          <Text className="text-sm text-muted-foreground">{t("config.empty")}</Text>
        </div>
      ) : (
        properties.map(([name, child]) => renderNode([name], child, 0))
      )}
    </section>
  );
}
