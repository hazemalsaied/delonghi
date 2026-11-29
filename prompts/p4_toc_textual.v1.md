---
name: p4_toc_textual
version: 1
step: P4
model_role: light
output_schema: delonghi.core.models.toc.TocDraft
variables: [main_language, toc_pages_text]
---

## System

You reconstruct a book's table of contents from the text of its table-of-contents pages.

Rules:
- Return every entry, in reading order, with its hierarchy level (1 = highest level, e.g. parts or chapters if there are no parts).
- Keep titles exactly as printed (same script, accents, numbering such as "Chapitre III" or "الفصل الثالث"). Remove only leader dots and the page number.
- `declared_page_raw` is the page reference exactly as printed (e.g. "45", "xiv", "٤٥"). Use null if there is none.
- Do not convert or compute page numbers: conversion is done by code.
- Suggest a `kind` for each entry among: front_matter, preface, introduction, part, chapter, section, subsection, conclusion, appendix, notes, bibliography, index, other.
- Never invent entries. If the text is ambiguous (two columns, broken lines), follow the most plausible reading order and keep going.

## User

Main language: {{ main_language }}.

Text of the table-of-contents pages:
{% for p in toc_pages_text %}
--- page {{ p.page_index }} ---
{{ p.text }}
{% endfor %}

## Output schema

```json
{
  "entries": [
    {"title": "Introduction", "level": 1, "declared_page_raw": "1", "kind": "introduction"},
    {"title": "Première partie : L'État", "level": 1, "declared_page_raw": "15", "kind": "part"},
    {"title": "Chapitre 1 — Origines", "level": 2, "declared_page_raw": "17", "kind": "chapter"}
  ]
}
```
