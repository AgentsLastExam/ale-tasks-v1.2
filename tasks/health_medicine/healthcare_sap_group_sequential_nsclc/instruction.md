You are preparing a clinical-trial Statistical Analysis Plan on a Linux machine.

## Task Folder
`/media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc/base`

## Inputs
- Protocol JSON: `/media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc/base/input/protocol.json`
- Detailed instructions: `/media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc/base/input/task_instructions.md`

## Goal
Create the full SAP deliverable set in:
`/media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc/base/output`

Required output filenames:
- `SAP.md`
- `analysis.R`
- `sample_size.json`
- `boundaries.csv`
- `multiple_testing.json`
- `power_curve.csv`
- `power_curve.png`
- `boundary_plot.png`

Read the protocol and instructions, compute the group-sequential design quantities, and document the SAP. Include an R script that regenerates the four JSON/CSV files and both plots for the submitted conventions. The SAP may be written separately. Document any non-default invocation. Do not use internet access.

Given design parameters are inputs, not calculated answers. For example, the specified
conditional-power probability 0.20 may be a literal in your script; the stopping Z
boundary must still be computed. The scorer checks numerical results independently
and reviews the script's computations and exports statically, without executing it.

The detailed instructions define the conventions you declare, the quantities, the file formats and how the deliverables are scored.

R 4.5.3 (`Rscript` on PATH) with gsDesign 3.9.0, rpact 4.4.0, mvtnorm, survival, ggplot2, gridExtra, scales, jsonlite, knitr and rmarkdown is installed, and Python 3 with NumPy, SciPy and Matplotlib.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
