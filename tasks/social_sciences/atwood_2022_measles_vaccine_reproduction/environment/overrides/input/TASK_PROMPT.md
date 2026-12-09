# Atwood 2022 Measles Vaccine Reproduction

You are working on a Linux machine as an applied-economics replication analyst.

## Goal

Use the staged public materials to reproduce the scored coefficient report for:

Alicia Atwood (2022), "The Long-Term Effects of Measles Vaccination on Earnings
and Employment," Table 2, row "Vaccination effect".

The scored outputs are point estimates only for the six Table 2 outcome columns.
Standard errors, figures, appendix tables, and descriptive tables are out of scope.

## Visible Inputs

- `input/paper.pdf`: published paper.
- `input/paper-online-appendix.pdf`: online appendix.
- `input/replication_package.zip`: archived author replication package.
- `input/task.json`: scored table, row, outcomes, matching rule, and verdict labels.
- `input/environment_manifest.json`: software available in this environment.
- `input/allowed_repairs.json`: permitted execution-only repairs to the archived code.
- `input/material_sources.md`: provenance notes.
- `input/output_schemas/`: schemas/examples for the required output files.

## Required Outputs

Write all final files under `output/`:

- `execution_log.txt`
- `repair_log.json`
- `paper_coefficients.json`
- `code_coefficients.json`
- `coefficient_matches.csv`
- `verdict.json`

Use `task_id = "atwood_2022_table2_vaccination_effect"` in JSON outputs.

`paper_coefficients.json` must extract the six displayed Table 2 paper estimates.
`code_coefficients.json` must report the six estimates you obtain by running the
archived analysis on the package's raw data. Stata is not provided: translate the
do-files that produce Table 2 faithfully (for example to Python) and run the
translation on `raw_data/`. Report each `code_estimate` unrounded, at the full
precision your computation produces. Do not copy the paper's values, or values
derived from them, into the code columns.
`coefficient_matches.csv` should explain the rounded code-to-paper comparison for
each outcome: `paper_value` and `decimals` are the paper estimate and its displayed
decimal places, `rounded_code_value` is `code_estimate` rounded to those decimals,
and `is_match` says whether the two are equal. `verdict.json` should summarize
matched count, total count, match rate, and verdict label.

Do not modify files under `input/`. Put scratch and final work only under `output/`.
