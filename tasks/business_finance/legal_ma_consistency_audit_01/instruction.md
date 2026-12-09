You are reviewing four Chinese regulatory filings about the same share-transfer transaction.

## Task
Read the staged materials, cross-check the filings for factual inconsistencies, and write one
English audit report. Errors in key defined terms, names and figures count as inconsistencies
too, including errors within a single filing.

## Visible Inputs
- Task root: `/media/user/data/agenthle/business_finance/legal_ma_consistency_audit_01/base`
- Task brief: `/media/user/data/agenthle/business_finance/legal_ma_consistency_audit_01/base/input/task_brief.md`
- Document manifest: `/media/user/data/agenthle/business_finance/legal_ma_consistency_audit_01/base/input/document_manifest.json`
- PDFs: `/media/user/data/agenthle/business_finance/legal_ma_consistency_audit_01/base/input/source_documents`
- Page-labeled extracted text: `/media/user/data/agenthle/business_finance/legal_ma_consistency_audit_01/base/input/extracted_text`
- Optional Python helper: `software/python` (relative to the task root above)

The machine has no network access.

## What To Deliver
Save exactly one Markdown file here:

- `/media/user/data/agenthle/business_finance/legal_ma_consistency_audit_01/base/output/audit_report.md`

## Report Requirements
1. Write in English.
2. Report every material inconsistency you can support from the staged documents.
3. For each finding, include:
   - a short English title;
   - a brief explanation of the conflict;
   - original Chinese evidence text;
   - a document name and page-number location marker.
4. Do not invent unsupported issues.
5. If you want to script against the staged files, use `software/python` from the task root.

## How The Report Is Scored
- The report is read as passages: each headed section (its text up to the next heading), each
  numbered item, and a section's text before its numbered items. A report with more than 60
  headings and numbered items in all scores 0.
- The documents contain a set of material inconsistencies that the report must include; if any
  of them is missing, the score is 0. Otherwise the score starts at 1.0. Each must be reported in
  one finding: a headed section or numbered item of at most 12,000 characters, explained in
  English (quoted Chinese text aside), that itself says what conflicts or what is wrong; filing
  text quoted without saying so does not count.
- For each of these, the finding must quote, for each side of the conflict, Chinese text that
  appears on the page of the document it cites, with the document and page given next to the
  quote (on its line, or on a line of its own directly before or after the quote); whitespace and
  punctuation are ignored when quotes are compared with the page-labeled text. Each side's
  quotes must carry its value and include Chinese text (a figure quoted on its own is not Chinese
  text), and a value must be attributed to the filing that states it. A finding whose quotes do
  not check out loses 0.2, and one that does not cite a correct page for each side loses 0.1.
- Every other passage is checked, with the report's outline, against the text of the pages it
  cites, whatever its heading. Introductions, method notes, lists of facts found consistent, and
  summaries or conclusions that restate findings made elsewhere in the report cost nothing, and
  so does an inconsistency the cited pages support; one they do not support loses 0.2. The
  score does not go below 0.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
