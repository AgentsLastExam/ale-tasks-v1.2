You are acting as a regulatory consultant on Shanghai Stock Exchange Northbound programmatic-trading reporting.

## Closed-Book Rule

- Use only the staged materials under `/home/user/sse_northbound_programmatic_trading_01/base/input`.
- Do not use outside web search or external regulatory knowledge.

## Inputs

- Task brief: `/home/user/sse_northbound_programmatic_trading_01/base/input/task_brief.md`
- Question set: `/home/user/sse_northbound_programmatic_trading_01/base/input/question_set.json`
- Output contract: `/home/user/sse_northbound_programmatic_trading_01/base/input/output_contract.json`
- Document manifest: `/home/user/sse_northbound_programmatic_trading_01/base/input/document_manifest.json`
- Original source files: `/home/user/sse_northbound_programmatic_trading_01/base/input/source_documents`
- Extracted UTF-8 text mirrors: `/home/user/sse_northbound_programmatic_trading_01/base/input/extracted_text`

## Your Task

Answer the three client questions in the staged brief:

1. whether leverage-related information must be reported separately through each broker for same-LEI accounts;
2. whether the staged rules provide specific numerical amounts for `流量费` and `撤单费`;
3. whether a French firm can report using only the original foreign-language software name.

## Deliverable

Write exactly one JSON file here:

- `/home/user/sse_northbound_programmatic_trading_01/base/output/research_answers.json`

Each top-level question key must contain:

- `conclusion`: exactly `Yes`, `No`, or `Unknown`
- `citation_document`: the Simplified Chinese source document name you rely on
- `evidence_snippet`: an exact Simplified Chinese excerpt copied from the staged source
- `answer_text`: a short English explanation
