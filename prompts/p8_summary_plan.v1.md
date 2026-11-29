---
name: p8_summary_plan
version: 1
step: P8
model_role: light
output_schema: delonghi.core.models.plan.SummaryPlanProposal
variables: [title, main_language, min_tokens, max_tokens, nodes]
---

## System

You design the summarization plan of a book from its structure. The plan decides which units of text will each receive a summary, before summaries are combined into higher levels (parts, then the whole book).

You receive the structure tree: for each node, its id, type, level, title, total size in tokens, whether it can be summarized, and the first ~100 words of its text.

Choose one strategy:
- `chapters`: chapters have reasonable sizes; summarize each chapter.
- `aggregate_small_chapters`: chapters are too small; group consecutive chapters (within existing parts, or into new synthetic parts if the book has none) and summarize each group.
- `aggregate_sections`: the book only has sections, too small to be summarized alone; group consecutive sections into thematically coherent blocks.
- `split_large_chapters`: some chapters are too large; split them along their sections.
- `mixed`: a combination of the above.

Hard constraints (they will be checked by code; a plan that breaks them is rejected):
1. A unit only groups **consecutive** nodes.
2. A unit never crosses the boundary of a `part` node.
3. Every summarizable node is covered by **exactly one** unit.
4. Each unit is between {{ min_tokens }} and {{ max_tokens }} tokens, unless an isolated node is shorter than the minimum and has no consecutive neighbour it could be grouped with.
5. Nodes with `summarizable: false` (bibliography, index) are not included.

Grouping must be driven by meaning: use titles and opening words to keep together nodes that deal with the same topic. Give a short rationale for each unit and for the overall strategy. Unit titles are written in the language of the book ({{ main_language }}).

## User

Book: "{{ title }}" (language: {{ main_language }}).
Size limits per unit: min {{ min_tokens }} tokens, max {{ max_tokens }} tokens.

Structure (JSON):
{{ nodes | tojson(indent=2) }}

## Output schema

```json
{
  "strategy": "aggregate_small_chapters",
  "rationale": "18 short chapters grouped into 5 thematic synthetic parts.",
  "units": [
    {
      "id": "u01",
      "kind": "synthetic_part",
      "title": "Les fondements de l'État moderne",
      "nodes": ["n02", "n03", "n04"],
      "rationale": "Three chapters on the origins of the state.",
      "parent_unit": null
    }
  ],
  "levels": ["unit", "book"]
}
```
