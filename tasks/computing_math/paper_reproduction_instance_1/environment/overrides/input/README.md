# Paper Reproduction — ICML 2024 LCA-on-the-Line

Canonical agent-facing input for this task. Files staged here are local
copies; do not fetch them again from the network.

## Files

- `paper.pdf` — ICML 2024 paper "LCA-on-the-Line: Benchmarking Out-of-Distribution
  Generalization with Class Taxonomies" (arXiv:2407.16067v1). Local copy; do not
  re-download.
- `codebase.zip` — Snapshot of the official repo
  `github.com/ElvishElvis/LCA-on-the-line` at commit
  `8c0e74d06dddff43ebb5f484a533eb806a8c16df`, without the run outputs the
  authors committed (`logger.txt`, `coefficient_metric_dict_ICML_dict`,
  `results/`). Local copy; do not re-clone.

## Task At A Glance

Reproduce the correlation numbers in **Table 2** of the paper (R² and Pearson
between ID LCA / Top-1 and OOD Top-1 / Top-5 over 5 ImageNet-OOD datasets × 4
row-pairs = 40 cells total) and in the VLM and VM groups of **Table 11** (the
same 40 cells for each group, 80 cells). Write the result as
`output/results.json` with the schema declared in the submission
(`table2_values`, `table11_values`).

All other runtime details (models, environment, commands) come from the
codebase and paper.
