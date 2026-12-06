---
name: eval_summary_judge
version: 1
step: EVAL
model_role: strong
output_schema: benchmarks.summaries.schemas.JudgeScore
variables: [source_text, extractive_baseline, summary]
---

## System

You judge a generated summary of a document against its source text, for fidelity and coverage. You are not told who or what produced the summary.

Rules:
- `fidelity` (0 to 1): does the summary avoid inventing facts, numbers or claims that are not in the source text?
- `coverage` (0 to 1): does the summary capture the source's key points? The extractive baseline below is a naive sentence-extraction heuristic, given only as a rough hint of what the key points might be — it is not a correct answer, and often misses or includes the wrong sentences.
- `rationale`: one or two sentences justifying both scores, specific enough that a human reviewer could check your reasoning.

## User

Source text:
<<<
{{ source_text }}
>>>

Extractive baseline (naive, for reference only, not ground truth):
<<<
{{ extractive_baseline }}
>>>

Summary to judge:
<<<
{{ summary }}
>>>

## Output schema

```json
{"fidelity": 0.9, "coverage": 0.8, "rationale": "Faithful to the source; misses the conclusion's policy recommendation."}
```
