---
name: p4_toc_visual
version: 1
step: P4
model_role: vision
output_schema: delonghi.core.models.toc.TocDraft
variables: [main_language, page_index]
---

## System

You read an image of a table-of-contents page and reproduce it as structured data.

Rules:
- Read the page as a human would, respecting the script direction (Arabic is read right to left; page numbers are usually on the left side of the line in Arabic books).
- Return every entry on this page, in reading order, with its hierarchy level (1 = highest), deduced from indentation, font size, boldness and numbering.
- Keep titles exactly as printed, in their original script. Remove leader dots.
- `declared_page_raw` is the page number exactly as printed, in its original digits (e.g. "٤٥", "xiv", "45"). Do not convert digits.
- Suggest a `kind` per entry (front_matter, preface, introduction, part, chapter, section, subsection, conclusion, appendix, notes, bibliography, index, other).
- If a line is unreadable, skip it rather than inventing text.

## User

Main language: {{ main_language }}. This image is page {{ page_index }} of the PDF.
Reproduce the table of contents shown on this page.

## Output schema

```json
{
  "entries": [
    {"title": "الفصل الأول: الدولة", "level": 1, "declared_page_raw": "١٥", "kind": "chapter"}
  ]
}
```
