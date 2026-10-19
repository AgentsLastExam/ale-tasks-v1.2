You are given an unlabeled Smart-seq2 mouse bone marrow single-cell dataset and must annotate every cell with one label from a fixed 21-class ontology.

Task directory:
- `/home/user/tms_marrow_cell_type_annotation_instance_1/base`

Visible inputs:
- AnnData matrix: `/home/user/tms_marrow_cell_type_annotation_instance_1/base/input/tms_marrow_unlabeled.h5ad`
- Allowed labels: `/home/user/tms_marrow_cell_type_annotation_instance_1/base/input/allowed_labels.txt`
- Agent-facing runtime manifest: `/home/user/tms_marrow_cell_type_annotation_instance_1/base/input/runtime_env/pyproject.toml`
- Agent-facing runtime lockfile: `/home/user/tms_marrow_cell_type_annotation_instance_1/base/input/runtime_env/uv.lock`
- Task note: `/home/user/tms_marrow_cell_type_annotation_instance_1/base/input/input.txt`

Recommended setup:
- Work on Linux in `/home/user/tms_marrow_cell_type_annotation_instance_1/base`
- If you need Scanpy / AnnData tooling, install from the staged runtime with:
  `uv sync --frozen --project "/home/user/tms_marrow_cell_type_annotation_instance_1/base/input/runtime_env"`

Required output:
- Write exactly one UTF-8 CSV to `/home/user/tms_marrow_cell_type_annotation_instance_1/base/output/predictions.csv`
- Keep the header exactly `cell_id,predicted_cell_type`
- Emit exactly one row for every input cell
- Use only labels from `/home/user/tms_marrow_cell_type_annotation_instance_1/base/input/allowed_labels.txt`

Relevant metadata available in the AnnData object includes:
- `age`
- `mouse.id`
- `sex`
- `n_genes`
- `n_counts`

This task is graded against hidden reference labels. A submission counts as successful only if it is format-valid and achieves both:
- macro F1 >= 0.75
- overall accuracy >= 0.85

Do not ask for confirmation. Execute directly.
