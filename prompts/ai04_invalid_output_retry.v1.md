---
name: ai04_invalid_output_retry
version: 1
step: AI-04
model_role: null
output_schema: null
variables: [errors]
---

## System

## User

Your previous answer is not valid JSON for the expected output schema.

Validation errors:
{{ errors }}

Return only the corrected JSON object, with no other text.
