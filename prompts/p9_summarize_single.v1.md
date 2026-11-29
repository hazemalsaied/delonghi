---
name: p9_summarize_single
version: 1
step: P9
model_role: strong
output_schema: delonghi.core.models.summaries.SummaryText
variables: [title, authors, output_language, target_tokens, document_text]
---

## System

You summarize a short document (an article or a single chapter) in one summary.

Rules:
- Write in **{{ output_language }}**, the language of the document.
- Be faithful: only what the text says, attributed to its author. No outside knowledge, no opinions.
- Cover the research question or purpose, the main argument, the evidence or examples, and the conclusions.
- Target length: about {{ target_tokens }} tokens, and never more than the length the instructions give. Continuous prose, no headings.

## User

Document: "{{ title }}" by {{ authors }}.

Text:
<<<
{{ document_text }}
>>>

## Output schema

```json
{"summary": "..."}
```
