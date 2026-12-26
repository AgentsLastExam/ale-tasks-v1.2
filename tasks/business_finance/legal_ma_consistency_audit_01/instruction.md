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
Deliver exactly one UTF-8 Markdown file (at most 200,000 bytes). Only this file is collected:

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
- The score measures recall of a fixed benchmark set, quality of proof, and unsupported
  allegations. It does not certify that the audit is exhaustive. Still report all material
  inconsistencies you can substantiate. Each benchmark finding is worth an equal share of
  1.0. Missing a finding forfeits only its share. Full credit requires all benchmark findings
  with correct proof and locations and no unsupported allegations.
- Report each conflict in one headed section or numbered item of at most 12,000 characters,
  explaining in English what conflicts or what is wrong. Quoted filing text alone earns no
  credit. Concise corrections and tables within a passage are fine. Each benchmark finding
  counts once, using its best documented occurrence.
- For each side of a conflict, quote Chinese text from the cited page. Give the document
  name and page number on the same line as the quote or on a citation line immediately
  before or after it. Use physical PDF page numbers, e.g. `Announcement, p. 3`.
  List pages individually or use short ranges.
  Only the endpoints count for ranges covering more than four pages. Ordinary spacing and
  punctuation differences are ignored. Preserve meaningful form marks or explicitly state
  the selection alongside the quoted label; consult the PDF when extraction obscures layout.
  Each side's quotes must carry its value and include Chinese text (not just a figure).
  The explanation and quotations must refer to the right filing, party, transaction and row.
  A finding with deficient proof loses 0.2. Failing to cite a correct page for each side
  loses 0.1. These deductions can combine but cannot exceed that finding's share.
- Each distinct further allegation is checked against its cited sources, including those in
  tables, summaries, long sections, and passages that also report required findings. Repetitions
  count once. Introductions, method notes and facts found consistent are not allegations.
  Each unsupported additional allegation costs 0.2 from the total, even on a partial report.
  Supported additional allegations earn no bonus and cost nothing. Include original Chinese
  proof for additional findings too. A quotation defect alone incurs no deduction if the cited
  pages substantiate the allegation. A correct quotation does not excuse a false allegation.
  The score cannot fall below 0.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
