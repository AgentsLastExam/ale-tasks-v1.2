# Task Brief

Review four Chinese regulatory filings about the same share-transfer transaction and write an English inconsistency audit.

Deliver exactly one file:

- `output/audit_report.md`

Report requirements:

1. Write in English.
2. Identify every material inconsistency you can support from the documents. Errors in key defined terms, names and figures count as inconsistencies too, including errors within a single filing.
3. For each finding, include:
   - a short English title;
   - a brief explanation of the conflict;
   - the original Chinese text that proves the issue;
   - a location marker with document name and page number.
4. Do not invent issues that the documents do not support.

Available staged materials:

- `input/source_documents/` contains the PDFs.
- `input/extracted_text/` contains page-labeled UTF-8 text extracted from the PDFs for easier search.
- `input/document_manifest.json` maps the canonical filenames to the original Chinese filenames.
- `software/python` runs the machine's Python 3 interpreter if scripting is helpful.

Suggested output structure:

```markdown
# Share Transfer Disclosure Consistency Review

## Finding 1: <title>
- Documents: ...
- Why it is inconsistent: ...
- Evidence:
  - `Document X, Page Y`: `<Chinese text>`
  - `Document Z, Page W`: `<Chinese text>`
```
