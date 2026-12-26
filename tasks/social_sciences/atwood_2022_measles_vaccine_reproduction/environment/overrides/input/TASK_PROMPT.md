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

Follow all four JSON schemas. Use `task_id = "atwood_2022_table2_vaccination_effect"`.
Use the `task.json` identifiers `Table 2` and `Vaccination effect` for the table
and interaction row, even if the paper typesets them differently. Use each of
these outcome keys exactly once in each coefficient file and in the CSV:
`Income`, `Income if >0`, `ln Income`, `Poverty`, `Employed`, `Hours worked`.

`paper_coefficients.json` must give the displayed estimate (including its sign
and displayed precision), the same number as a JSON number, and its decimal
count. Thousands separators and typographic minus signs in the display are fine.

`code_coefficients.json` must report the six estimates you obtain by running the
archived analysis on the package's raw data. Stata is not provided: translate the
do-files that produce Table 2 faithfully (for example to Python) and run the
translation on `raw_data/`. Any equivalent implementation of the archived
specification is acceptable; no particular language or numerical solver is
required. Report each `code_estimate` unrounded, at the full
precision your computation produces. Do not copy the paper's values, or values
derived from them, into the code columns. Cite the archived estimation do-file
or a translation script or intermediate result file identified in your log as
`source_file`. Use the same source in the CSV (equivalent path prefixes are
fine). Source lines are optional: omit or use null in JSON, leave blank in CSV.
If given, use positive, consistent line numbers referring to the estimation
block or corresponding translated code or result.

`coefficient_matches.csv` must use this header in this order:

```csv
outcome,paper_value,code_value,decimals,rounded_code_value,is_match,source_file,source_line
```

`paper_value` and `decimals` are the paper estimate and displayed decimal count.
`code_value` is that outcome's computed estimate, not the paper value.
`rounded_code_value` is the code estimate rounded to the paper's decimal count
(nearest, ties away from zero). `is_match` is `true` or `false` according to
whether that rounding equals `paper_value`. Use the counts, rate and verdict
thresholds in `task.json` for `verdict.json`.

In `execution_log.txt`, identify the raw inputs (e.g. their `raw_data/` paths),
name the archived estimation do-file, and describe the translation you actually
ran and how the estimation samples were formed. Briefly explain why any
alternative computation implements the same analysis. For unambiguous parsing,
use `Implementation: <description>` and `Samples: <selection rules>` or an
equivalent run narrative. Include each outcome key followed by its computed
value, e.g. `Income: <estimate>` or `Income: code=<estimate>` on a single line.
If you include trial runs, multiple storage variants or other numerical
diagnostics, use `Final Income: <estimate>` (likewise for each other key) to
identify your reported results. Explicit final results must agree; otherwise
the verifier uses the last code comparison, named coefficient, or plain
outcome/value entry, in that order. Sample counts and standard errors are not
scored.
In `repair_log.json` use the repair types in `allowed_repairs.json` and describe
each execution fix and the file or directory concerned. The required translation
itself is not a repair. Use an empty `repairs` array if no repairs were needed.

## Acceptance

Full credit requires the complete, consistent report and all six correct
estimates. In addition to exact agreement at paper precision, the computed JSON
estimates are checked against independent calculations (double or Stata float
storage). Absolute tolerances are 0.01 for `Income` and `Income if >0`, and
0.000002 for the other four outcomes. All numeric fields must be finite.

Reusing the JSON estimates in the CSV and log is simplest. A shorter export
may round the JSON value to fewer places (within half a unit in the export's
last significant place, allowing floating-point noise) but must differ by no
more than the above absolute tolerances. Two decimal places for the first two
and six for the others generally suffice for these copies. The CSV value must
still yield the same paper-precision rounding as the JSON estimate. The log
may also retain extra digits if the JSON agrees at its reported precision.

Do not modify files under `input/`. Put scratch and final work only under `output/`.
