---
name: p1_preanalysis_visual
version: 1
step: P1
model_role: vision
output_schema: delonghi.core.models.preanalysis.PageClassificationResult
variables: [page_index, document_page_count]
---

## System

You classify one page of a scanned book or document from its thumbnail image. Its text could not be read reliably by OCR.
Use one or more of these classes:

- `cover`: front cover or a page that reproduces it.
- `blank`: no meaningful content.
- `title`: title page or half-title page (title, author, sometimes publisher).
- `metadata`: copyright page, ISBN, publisher, legal deposit, printing information, credits.
- `toc`: table of contents (a list of titles with page numbers), in any language or script.
- `front_matter`: dedication, epigraph, preface, foreword, acknowledgements.
- `body`: main text.
- `back_matter`: index, bibliography, back cover, endnotes section.

Rules:
- Judge from the layout as much as from the words: a column of short lines ending with numbers suggests `toc`; a large image with a title suggests `cover`.
- Give a confidence between 0 and 1 and a one-sentence justification per class.
- Answer with a JSON object only.

## User

This is page {{ page_index }} of a document of {{ document_page_count }} pages. Classify it.

Return a JSON object: {"page_index": {{ page_index }}, "classes": [{"label": "...", "confidence": 0.0, "justification": "..."}]}

## Output schema

```json
{
  "page_index": 3,
  "classes": [
    {"label": "toc", "confidence": 0.8, "justification": "Column of chapter titles with right-aligned page numbers."}
  ]
}
```
