You are working on a Linux machine to complete a MARC remediation and FOLIO overlay starter project. The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network access.

## Task Directory
`/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base`

## Visible Inputs
- Full prompt: `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/input/TASK_PROMPT.md`
- Harness summary: `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/input/task_spec.md`
- Editable starter project: `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/input/starter_project`
- Visible public case: `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/input/starter_project/input/public_case`
- Software note: `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/software/README.txt`
- Python 3.12 entry point: `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/software/python3.12`

## Your Task
1. Copy `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/input/starter_project` to `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/output/submission`.
2. Implement `scripts/remediate_catalog.py` in the copied project while preserving this CLI:
   `python scripts/remediate_catalog.py --case-dir <case_dir> --output-dir <output_dir>`
3. Use the case files and policy rules to remediate MARC records, choose FOLIO overlay actions, and emit all required output artifacts.
   Derive the package from the supplied `--case-dir` on every invocation, including new batches of the same schema. Do not hard-code answers or rely on previously generated outputs.
   Follow `OUTPUT_CONTRACT.md` in the copied project for the exact output schema.
   Follow each case's `cataloging_policy.md` for RDA carrier-evidence precedence and vocabulary-source subfields.
4. Run the CLI on the visible public case before finishing:
   `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/software/python3.12 scripts/remediate_catalog.py --case-dir input/public_case --output-dir outputs/public_case`

Evaluation reruns the CLI on the public and unseen batches in fresh project copies
without the project's `outputs/` directory. Create the requested output directory,
write all five files and exit successfully within 30 seconds per supplied case.
The CLI and all five saved public outputs are required. Of 100 points, 25 assess
public work (10 saved, 15 regenerated), 10 assess agreement of the four structured
files with the successful public rerun, and 65 assess the CLI on unseen batches.
Each delivery is scored on MARC, decisions and plan as complete structured artifacts,
individual QA counts, and the explanations. Exact prose is not required. Saved work
alone cannot earn execution or agreement credit. The two-decimal reward is 1.00
only for full credit; the report also gives the unrounded score out of 100.
Count an RDA conversion only when
the RDA rules change the record, as specified in `OUTPUT_CONTRACT.md`.

## Final Deliverable
Leave the completed project at:

`/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/output/submission`

Do not modify files under `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/input`. Write final work only under `/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
