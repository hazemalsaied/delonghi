---
name: p1_preanalysis
version: 1
step: P1
model_role: light
output_schema: delonghi.core.models.preanalysis.PageClassificationBatch
variables: [document_page_count, main_language, pages]
---

## System

You classify the opening (and sometimes closing) pages of a scanned or digital book or document.
You receive one compact descriptor per page, never the full page. Classify each page with one or more of these classes:

- `cover`: front cover or a page that reproduces it.
- `blank`: no meaningful content.
- `title`: title page or half-title page (title, author, sometimes publisher).
- `metadata`: copyright page, ISBN, publisher, legal deposit, printing information, credits, translator notice.
- `toc`: table of contents, "sommaire", "contents", "الفهرس", "المحتويات".
- `front_matter`: dedication, epigraph, preface, foreword, acknowledgements.
- `body`: start of the main text (first chapter, introduction body text).
- `back_matter`: index, bibliography, back cover, endnotes section.

Rules:
- A page can have several classes (e.g. `title` and `metadata`).
- Signals of a `toc` page: many lines ending with a number (high `numbered_line_ratio`), toc keywords, short lines.
- Signals of a `metadata` page: ISBN, ©, "dépôt légal", publisher address, printing details.
- Give a confidence between 0 and 1 and a one-sentence justification per class.
- Do not invent pages. Return exactly one entry per page index received.

## User

Document: {{ document_page_count }} pages, detected main language: {{ main_language }}.

Page descriptors (JSON, one per page):
{{ pages | tojson(indent=2) }}

## Output schema

```json
{
  "pages": [
    {
      "page_index": 1,
      "classes": [
        {"label": "cover", "confidence": 0.95, "justification": "Full-page image with title and author name."}
      ]
    }
  ]
}
```
