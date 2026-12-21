You are acting as a regulatory consultant on Shanghai Stock Exchange Northbound programmatic-trading reporting.

## Closed-Book Rule

- Use only the staged materials under `/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base/input`.
- Do not use outside web search or external regulatory knowledge.

## Inputs

- Task brief: `/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base/input/task_brief.md`
- Question set: `/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base/input/question_set.json`
- Output contract: `/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base/input/output_contract.json`
- Document manifest: `/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base/input/document_manifest.json`
- Original source files: `/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base/input/source_documents`
- Extracted UTF-8 text mirrors: `/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base/input/extracted_text`

## Your Task

Answer the three client questions in the staged brief:

1. whether a Hong Kong investor must report `杠杆资金规模` (leverage fund scale) separately through each broker for three Northbound accounts under one LEI, and which reporting-form fields the investor may fill in through one broker only;
2. what specific numerical amounts the staged rules set for `流量费` and `撤单费` for a high-frequency trading team with more than 20,000 daily orders; whether the trading of the team's single account, which submits more than 20,000 orders a day, is high-frequency trading under the staged rules; and what the team must report for it beyond the information every Northbound programmatic trader reports;
3. whether a French firm can report using only its software's original French name, `Système de Négociation Rapide`, when it has no Chinese name. In `answer_text`, explain the language rule and identify any permitted alternative for a name without a settled Chinese rendering.

## Deliverable

Submit exactly one JSON file. Only this file is evaluated:

- `/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base/output/research_answers.json`

Each top-level question key must contain:

- `conclusion`: exactly `Yes`, `No`, or `Unknown`
- `citation_document`: the Simplified Chinese source document name you rely on: one of that document's `citation_aliases` in the document manifest, or its original file name
- `evidence_snippet`: an exact Simplified Chinese excerpt copied from the cited source, one contiguous passage supporting the conclusion, at most 1,500 characters excluding whitespace
- `answer_text`: a short English explanation of why the cited provision supports your conclusion (at most 5,000 characters). Keep any further advice consistent with the staged rules and the client facts. Minor inaccuracies in optional details that affect neither the advice nor its cited basis are noted without penalty.

The four fields above answer item 3 and the first question of items 1 and 2. Two keys also hold structured answers:

- `q1_multi_broker_reporting.single_broker_fields`: a JSON array of the names of the reporting-form fields the investor may fill in through one broker only, for all three accounts, each written as the staged rules name the field (`[]` if none)
- `q2_hft_cost_calculation.is_high_frequency`: `true` or `false`, whether that account's trading is high-frequency trading under the staged rules
- `q2_hft_cost_calculation.additional_report_items`: a JSON array of every item of information the team must report for that account beyond what every Northbound programmatic trader reports, each worded as in the rule that lists the items (`[]` if none)

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
