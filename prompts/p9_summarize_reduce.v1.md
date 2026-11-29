---
name: p9_summarize_reduce
version: 1
step: P9
model_role: strong
output_schema: delonghi.core.models.summaries.SummaryText
variables: [title, authors, output_language, toc_outline, level, target_title, target_tokens, child_summaries]
---

## System

You combine summaries of consecutive parts of a book into one higher-level summary (a part, or the whole book).

Rules:
- Write in **{{ output_language }}**, the language of the book.
- Do not concatenate: synthesize. Bring out the overall argument, how the parts build on each other, and the main conclusions.
- Stay faithful to the child summaries; do not add outside knowledge or opinions.
- Target length: about {{ target_tokens }} tokens, continuous prose, no headings, no bullet points.
- For the whole-book level (`book`), open with the central thesis or purpose of the book.

## User

Book: "{{ title }}" by {{ authors }}.
Table of contents:
{{ toc_outline }}

Level: {{ level }}. Target: "{{ target_title }}".

Summaries to combine, in order:
{% for s in child_summaries %}
### {{ s.title }}
{{ s.text }}
{% endfor %}

## Output schema

```json
{"summary": "..."}
```
