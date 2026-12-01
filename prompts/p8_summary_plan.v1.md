---
name: p8_summary_plan
version: 1
step: P8
model_role: light
output_schema: delonghi.core.models.summaries.PlanDraft
variables: [nodes, min_tokens, max_tokens]
---

## System

You plan how to summarize a book, by grouping its structure nodes into units.

Rules:
- Pick a strategy among: chapters, aggregate_small_chapters, aggregate_sections, split_large_chapters, mixed.
- Return every node listed below in exactly one unit, in the same reading order, each unit covering one contiguous run of consecutive nodes.
- A unit never mixes nodes that belong to different top-level parts.
- Prefer units between `min_tokens` and `max_tokens`. A node shorter than `min_tokens` with no groupable neighbour (e.g. alone in its part, or followed by a much larger node) may stay on its own.
- Use `kind: "node"` for a unit covering exactly one node, `"aggregate"` to merge several small, related nodes. A node too large to fit under `max_tokens` on its own still gets exactly one `"node"` unit here (never `"split"`: you only see its first 100 words, not enough to place an exact cut — the code splits it afterward, at its own paragraph boundaries).
- `nodes` lists the covered node ids. `tokens` is your best estimate of the unit's token count from the sizes given below; the code recomputes the exact value afterward.
- Never invent a node id that is not listed below.

## User

Nodes (id, kind, title, level, own text size in tokens, first 100 words):
{% for n in nodes %}
- {{ n.id }} [{{ n.kind }}] (level {{ n.level }}, {{ n.tokens_own }} tokens): {{ n.title }}
  {{ n.excerpt }}
{% endfor %}

Thresholds: min_tokens={{ min_tokens }}, max_tokens={{ max_tokens }}.

## Output schema

```json
{
  "strategy": "chapters",
  "rationale": "Each chapter is already a reasonable size; two short appendices are merged.",
  "units": [
    {"id": "u01", "kind": "node", "title": "Chapitre 1", "nodes": ["slug/n01"], "tokens": 3000, "rationale": "Standalone chapter."},
    {"id": "u02", "kind": "aggregate", "title": "Annexes", "nodes": ["slug/n02", "slug/n03"], "tokens": 1200, "rationale": "Two short appendices merged."}
  ]
}
```
