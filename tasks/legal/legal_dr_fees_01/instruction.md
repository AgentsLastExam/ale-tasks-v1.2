You are calculating arbitration fees under the staged Beijing Arbitration Commission
(BAC) materials.

## Closed-Book Rule

- Use only the staged materials under `/home/user/legal_dr_fees_01/base/input`.
- Do not use outside web search or external regulatory knowledge.

## Inputs

- Task brief: `/home/user/legal_dr_fees_01/base/input/task_brief.md`
- Case facts: `/home/user/legal_dr_fees_01/base/input/cases.json`
- Output contract: `/home/user/legal_dr_fees_01/base/input/output_contract.json`
- Document manifest: `/home/user/legal_dr_fees_01/base/input/document_manifest.json`
- BAC PDF documents: `/home/user/legal_dr_fees_01/base/input/documents`
- Optional Python runtime manifest: `/home/user/legal_dr_fees_01/base/input/runtime_env/pyproject.toml`
- Python 3.12 entry point: `/home/user/legal_dr_fees_01/base/software/python3.12`

## Your Task

Calculate, for each of the five listed cases:

- institution fee in RMB;
- arbitrator remuneration in RMB;
- total fee in RMB.

All values must be accurate to two decimal places. Case 4 has a special
condition: the parties reached a settlement agreement regarding the dispute
before applying for arbitration.

If you want Python PDF tooling, install/use the package manifest under
`input/runtime_env/`; do not modify files under `input/`.

## Deliverable

Write exactly one JSON file here:

`/home/user/legal_dr_fees_01/base/output/arbitration_fee_results.json`

Follow the schema in `/home/user/legal_dr_fees_01/base/input/output_contract.json`. The evaluated numeric fields
for each case are:

- `institution_fee_rmb`
- `arbitrator_remuneration_rmb`
- `total_fee_rmb`
