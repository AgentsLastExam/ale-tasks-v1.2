The machine has 4 CPUs, 15 GB of memory and 20 GB of disk; it has no GPU and no network. `OMP_NUM_THREADS` is 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

You are given an unlabeled Smart-seq2 mouse bone marrow single-cell dataset and must annotate every cell with one label from a fixed 21-class ontology.

Task directory:
- `/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base`

Visible inputs:
- AnnData matrix: `/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/input/tms_marrow_unlabeled.h5ad`
- Allowed labels: `/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/input/allowed_labels.txt`
- Label definitions: `/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/input/label_definitions.tsv`, one row per allowed label. Use the reference meanings given there. In particular, "BM CD8 + CD4 T cell" names a population distinct from "BM CD4 T cell"; it does not require detecting both transcripts in each cell.

Where provided, "High:" and "Low or absent:" describe expression relative to neighbouring classes, using gene symbols from the AnnData. They describe populations, not per-cell cutoffs. For cells near a developmental boundary, choose the single best-fitting reference label.

Software:
- `python` (Python 3.12) has Scanpy 1.10.4, AnnData 0.10.9, harmonypy 0.0.10, python-igraph 0.11.9, leidenalg 0.10.2, scikit-misc, scikit-learn 1.5.2, SciPy 1.14.1, NumPy 1.26.4, pandas 2.2.3, statsmodels, umap-learn, Matplotlib and seaborn installed.

Required output:
- Write exactly one UTF-8 CSV to `/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/output/predictions.csv`
- Keep the header exactly `cell_id,predicted_cell_type`
- Emit exactly one row for every input cell
- Use only labels from `/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base/input/allowed_labels.txt`

Relevant metadata available in the AnnData object includes:
- `age`
- `mouse.id`
- `sex`
- `n_genes`
- `n_counts`

This task is graded against hidden reference labels. "MPP Fraction B" and "MPP Fraction B + C" count as one class: for a cell of either, either label is correct. A submission counts as successful only if it is format-valid and achieves both, over the 20 classes this leaves:
- macro F1 >= 0.75
- overall accuracy >= 0.85

Reward is 1 for success and 0 otherwise. Macro F1 is the unweighted mean of all 20 class F1 scores, including zero for any class never predicted. Both thresholds apply before rounding. For valid tables the verifier also reports the metrics, their signed margins above or below the cutoffs, and per-class results to distinguish submissions with the same reward. The unmerged 21-label metrics are diagnostic only.

Do not ask for confirmation. Execute directly.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
