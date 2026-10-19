You are working on a Linux VM to complete a MARC remediation and FOLIO overlay starter project.

## Task Directory
`/home/user/marc_remediation_folio_overlay/base`

## Visible Inputs
- Full prompt: `/home/user/marc_remediation_folio_overlay/base/input/TASK_PROMPT.md`
- Harness summary: `/home/user/marc_remediation_folio_overlay/base/input/task_spec.md`
- Editable starter project: `/home/user/marc_remediation_folio_overlay/base/input/starter_project`
- Visible public case: `/home/user/marc_remediation_folio_overlay/base/input/starter_project/input/public_case`
- Software note: `/home/user/marc_remediation_folio_overlay/base/software/README.txt`
- Python 3.12 entry point: `/home/user/marc_remediation_folio_overlay/base/software/python3.12`

## Your Task
1. Copy `/home/user/marc_remediation_folio_overlay/base/input/starter_project` to `/home/user/marc_remediation_folio_overlay/base/output/submission`.
2. Implement `scripts/remediate_catalog.py` in the copied project while preserving this CLI:
   `python scripts/remediate_catalog.py --case-dir <case_dir> --output-dir <output_dir>`
3. Use the case files and policy rules to remediate MARC records, choose FOLIO overlay actions, and emit all required output artifacts.
   Follow `OUTPUT_CONTRACT.md` in the copied project for the exact output schema.
   Follow each case's `cataloging_policy.md` for RDA carrier-evidence precedence and vocabulary-source subfields.
4. Run the CLI on the visible public case before finishing:
   `/home/user/marc_remediation_folio_overlay/base/software/python3.12 scripts/remediate_catalog.py --case-dir input/public_case --output-dir outputs/public_case`

## Final Deliverable
Leave the completed project at:

`/home/user/marc_remediation_folio_overlay/base/output/submission`

Do not modify files under `/home/user/marc_remediation_folio_overlay/base/input`. Write final work only under `/home/user/marc_remediation_folio_overlay/base/output`.
