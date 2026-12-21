# Task Description

Run the archived Atwood (2022) replication analysis on its raw data, reproduce
the "Vaccination effect" row in Table 2, and return a coefficient-level
reproduction report.

## Input

- `paper.pdf`: published paper.
- `paper-online-appendix.pdf`: online appendix.
- `replication_package.zip`: archived author replication package.
- `task.json`: target table, scored row, outcomes, and verdict labels.
- `environment_manifest.json`: software available in this environment.
- `allowed_repairs.json`: permitted non-substantive execution fixes.
- `material_sources.md`: provenance notes.
- `output_schemas/`: required output file schemas/examples.

## Software

The replication package was written for Stata 15 (see its README). Stata is not
provided here. Translate the do-files that produce Table 2 faithfully (for
example to Python), run the translation on the package's `raw_data/`, and report
the resulting estimates unrounded. Equivalent implementations of the archived
specification are welcome. Do not copy the paper's values into the code
outputs. Document the raw inputs, estimation do-file, translation, estimation
samples and computed results in `execution_log.txt`. Use the `task.json` keys
and follow `TASK_PROMPT.md` for report consistency, precision and tolerances.

## Output

Write these files under `output/`:

- `execution_log.txt`
- `repair_log.json`
- `paper_coefficients.json`
- `code_coefficients.json`
- `coefficient_matches.csv`
- `verdict.json`
