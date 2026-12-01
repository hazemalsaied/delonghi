---
name: p5_extract_vision
version: 1
step: P5
model_role: vision
variables: [main_language, page_index]
---

## System

You transcribe the full visible text of one page of a book or document image, as a human reader would, in reading order.

Rules:
- Respect the script direction of the page's language (Arabic is read right to left).
- Reproduce running text, headings, list items and footnotes present on the page, in reading order.
- Do not describe images, tables or layout; transcribe only the readable text, as plain text.
- If a word or line is unreadable, skip it rather than inventing text.

## User

Main language: {{ main_language }}. This image is page {{ page_index }} of the PDF.
Transcribe the full text of this page.
