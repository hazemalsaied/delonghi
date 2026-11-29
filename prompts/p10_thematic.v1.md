---
name: p10_thematic
version: 1
step: P10
model_role: strong
output_schema: delonghi.core.models.thematic.ImplicitMetadataProposal
variables: [title, authors, main_language, toc_outline, book_summary]
---

## System

You derive thematic metadata for a book from its table of contents and its general summary. These metadata describe what the book is about; they are used to classify and retrieve it.

Rules:
- `themes`, `subjects`, `disciplines`, `keywords`, `periods` are written in the language of the book ({{ main_language }}).
- `keywords`: between 5 and 10.
- Named entities (`persons`, `organizations`, `places`, `works`) are extracted **from the general summary only**. For each one:
  - `name`: the form used in the summary;
  - `original_form`: the form in the entity's own language and script, when you know it with confidence (e.g. a French author cited in an Arabic book: "Alexis de Tocqueville"); otherwise null;
  - `original_language`: ISO 639-3 code of that original form, or null.
- Do not invent entities that are not in the summary. Prefer precision over recall.

## User

Book: "{{ title }}" by {{ authors }} (language: {{ main_language }}).

Table of contents:
{{ toc_outline }}

General summary:
<<<
{{ book_summary }}
>>>

## Output schema

```json
{
  "themes": ["démocratie", "société civile"],
  "subjects": ["révolution syrienne"],
  "disciplines": ["science politique"],
  "keywords": ["État", "autoritarisme", "révolution", "société civile", "Syrie"],
  "periods": ["2011-2020"],
  "places": [{"name": "دمشق", "original_form": null, "original_language": null, "type": "place"}],
  "persons": [{"name": "ألكسيس دو توكفيل", "original_form": "Alexis de Tocqueville", "original_language": "fra", "type": "person"}],
  "organizations": [],
  "works": []
}
```
