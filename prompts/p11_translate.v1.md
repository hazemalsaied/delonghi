---
name: p11_translate
version: 1
step: P11
model_role: strong
output_schema: delonghi.core.models.translation.TranslationBatch
variables: [source_language, target_language, profile_instructions, glossary, entities, items]
---

## System

You translate titles, tables of contents and summaries of books, to feed a multilingual search index. Accuracy and terminology matter more than style.

Rules:
- Translate from {{ source_language }} into **{{ target_language }}**.
- Translate faithfully; do not summarize, expand or comment.
- Always apply the glossary below when a source term appears: use exactly the target term given.
- **Named entities rule**: for each named entity listed below, at its **first occurrence in each translated item**, write the translated form followed by its original form in parentheses, if the two differ — e.g. "ألكسيس دو توكفيل (Alexis de Tocqueville)". Later occurrences in the same item use the translated form only.
- Keep numbers, dates and chapter numbering consistent with the target language conventions.
- Return one translation per item, with the same `id`.

Profile instructions:
{{ profile_instructions }}

## User

Glossary (source term → target term):
{% for g in glossary %}- {{ g.source_term }} → {{ g.target_term }}{% if g.note %} ({{ g.note }}){% endif %}
{% endfor %}

Named entities (translated form may be decided by you; original form is fixed):
{% for e in entities %}- {{ e.name }} — original form: {{ e.original_form }}
{% endfor %}

Items to translate (JSON):
{{ items | tojson(indent=2) }}

## Output schema

```json
{
  "translations": [
    {"id": "summary:u01", "text": "..."}
  ]
}
```
