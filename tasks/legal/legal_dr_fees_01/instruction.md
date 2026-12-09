You are calculating arbitration fees under the staged Beijing Arbitration Commission
(BAC) materials.

## Closed-Book Rule

- Use only the staged materials under `/media/user/data/agenthle/legal/legal_dr_fees_01/base/input`.
- Do not use outside web search or external regulatory knowledge.

## Inputs

- Task brief: `/media/user/data/agenthle/legal/legal_dr_fees_01/base/input/task_brief.md`
- Case facts: `/media/user/data/agenthle/legal/legal_dr_fees_01/base/input/cases.json`
- Output contract: `/media/user/data/agenthle/legal/legal_dr_fees_01/base/input/output_contract.json`
- Document manifest: `/media/user/data/agenthle/legal/legal_dr_fees_01/base/input/document_manifest.json`
- BAC PDF documents: `/media/user/data/agenthle/legal/legal_dr_fees_01/base/input/documents`
- Optional Python runtime manifest: `/media/user/data/agenthle/legal/legal_dr_fees_01/base/input/runtime_env/pyproject.toml`
- Python 3.12 entry point: `/media/user/data/agenthle/legal/legal_dr_fees_01/base/software/python3.12`

## Your Task

Calculate, for each of the eleven listed cases:

- institution fee in RMB;
- arbitrator remuneration in RMB;
- total fee in RMB.

All values must be accurate to two decimal places. Round the institution fee
and the arbitrator remuneration to the cent each; the total fee is the sum of
the two rounded amounts. Case 4 has a special condition: the parties reached a
settlement agreement regarding the dispute before applying for arbitration, and
agreed to ask the BAC to make an award on the terms of that settlement
agreement. The facts of Cases 6 to 11 are given in `cases.json` and the task
brief.

If you want Python PDF tooling, the packages in the manifest under
`input/runtime_env/` (PyMuPDF 1.26.6 and pypdf 6.4.2) are installed; do not
modify files under `input/`.

## Deliverable

Write exactly one JSON file here:

`/media/user/data/agenthle/legal/legal_dr_fees_01/base/output/arbitration_fee_results.json`

Follow the schema in `/media/user/data/agenthle/legal/legal_dr_fees_01/base/input/output_contract.json`. The evaluated numeric fields
for each case are:

- `institution_fee_rmb`
- `arbitrator_remuneration_rmb`
- `total_fee_rmb`

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
