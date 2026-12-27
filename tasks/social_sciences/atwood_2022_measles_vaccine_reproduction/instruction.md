You are working on a Linux machine as an applied-economics replication analyst.

## Task Directory
`/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base`

## Visible Inputs
- Task prompt: `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/TASK_PROMPT.md`
- Published paper: `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/paper.pdf`
- Online appendix: `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/paper-online-appendix.pdf`
- Archived replication package: `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/replication_package.zip`
- Task metadata: `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/task.json`
- Environment manifest: `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/environment_manifest.json`
- Allowed repairs: `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/allowed_repairs.json`
- Output schemas/examples: `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/output_schemas`

## Your Task
Use the staged public materials to reproduce the coefficient report for Alicia
Atwood (2022), Table 2, row "Vaccination effect". Stata is unavailable: run a
faithful translation on the archived raw data. Equivalent implementations
are welcome; no particular solver is required. Report unrounded estimates,
document the run and use the exact outcome keys in `input/task.json`.
Full credit requires all six estimates and a consistent six-file report.
See `input/TASK_PROMPT.md` for the CSV header, run record and numerical tolerances.

Write all final files under `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/output`:
- `execution_log.txt`
- `repair_log.json`
- `paper_coefficients.json`
- `code_coefficients.json`
- `coefficient_matches.csv`
- `verdict.json`

Follow the file contracts in `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/TASK_PROMPT.md` and the schemas under
`/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input/output_schemas`. Do not modify files under `/media/user/data/agenthle/social_sciences/atwood_2022_measles_vaccine_reproduction/base/input`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
