You are reproducing Table 2 and Table 11 of the ICML 2024 paper "LCA-on-the-Line: Benchmarking Out-of-Distribution Generalization with Class Taxonomies" (arXiv:2407.16067).

## Inputs (under `/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base/input`)

- `paper.pdf` - local copy of the paper; do not re-fetch from arXiv.
- `codebase.zip` - snapshot of the official repo
  `github.com/ElvishElvis/LCA-on-the-line` at commit 8c0e74d, without the run
  outputs the authors committed (`logger.txt`, `coefficient_metric_dict_ICML_dict`,
  `results/`). The archive ships
  precomputed per-model statistics (`ICML_dict_result_metric_dict`) that
  encode Top-1 / Top-5 / LCA-distance numbers for 75 pretrained models across
  the 6 evaluation sets used by the paper. Its `ICML_dict_agreement_dict_*.npy`
  files hold pairwise prediction agreement between models and are not needed
  for these tables. You do NOT need to re-run the full inference pipeline on raw
  images to reproduce them - the shipped `main.py` / `draw_plot.py` already
  consume those cached artifacts. If running `main.py`, adapt its references
  to the authors' private paths.
- `README.md` - short orientation note.

## Software

- `/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base/software/python` is a stable Python 3 entry point.
- The machine is CPU-only, with 4 CPUs, 15 GB of memory and 20 GB of disk, and no
  network. Running 75 pretrained models over five full OOD
  validation splits is infeasible here; the precomputed-artifact path in the
  codebase is the intended CPU route.
- The Python packages the codebase's correlation pipeline imports are installed
  in that Python (also `python` and `python3` on PATH): `torch` (CPU), `numpy`,
  `pandas`, `scipy`, `scikit-learn`, `statsmodels`, `matplotlib`, `seaborn`,
  `tqdm`, `networkx` and `ml_collections`.

## Your Task

1. Read `paper.pdf` and inspect `codebase.zip` to confirm that Table 2 and
   Table 11 are the correlation tables you are asked to reproduce.
2. Unpack the codebase and run or adapt its correlation pipeline. Equivalent
   independent implementations using the same cached statistics are welcome. The
   shipped `ICML_dict_result_metric_dict` is sufficient to regenerate all 40
   Table 2 correlation cells and the 80 cells of Table 11's VLM and VM groups
   without downloading the OOD validation images themselves. In particular,
   Top5 means the authors' cached `leaf_top5_acc` as shipped, not a new or
   corrected measurement from predictions.
3. Write `/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base/output/results.json` with the schema below.

## Output Schema

```json
{
  "table2_values": {
    "<ID>_<OOD>_<dataset>_<metric>": <float>,
    ...
  },
  "table11_values": {
    "<group>_<ID>_<OOD>_<dataset>_<metric>": <float>,
    ...
  },
  "cross_products": {
    "<ID>_<OOD>_<dataset>": <float>,
    "<group>_<ID>_<OOD>_<dataset>": <float>,
    ...
  }
}
```

- `table2_values` holds the 4 row-pairs x 5 datasets x 2 metrics = 40 cells
  of Table 2. Each key follows
  `<ID>_<OOD>_<dataset>_<metric>` where:
    - ID  in {`Top1`, `LCA`} - the in-distribution (ImageNet) indicator.
    - OOD in {`Top1`, `Top5`} - the out-of-distribution accuracy target.
    - dataset in {`ImgNv2`, `ImgNS`, `ImgNR`, `ImgNA`, `ObjN`}.
    - metric in {`R2`, `PEA`} - coefficient of determination and Pearson
      correlation. Per the paper's Table 2 caption, report the absolute value
      of Pearson.
  Example keys: `Top1_Top1_ImgNv2_R2`, `LCA_Top1_ObjN_PEA`.
- `table11_values` holds the 2 groups x 40 = 80 cells of Table 11's VLM and
  VM groups (its ALL group is Table 2). Each key is the group, `VLM` or `VM`,
  followed by `_` and a key of the Table 2 form, for example
  `VM_LCA_Top1_ObjN_PEA`.
- Report the computed cells, even when the paper's last digit differs. Keep
  at least 4 decimal places of precision; trailing zeros need not be printed.
- `cross_products` records the signed, centered cross-product sum for each
  pair of model-aligned columns used in the analysis (20 per cohort, 60
  total). Use the cell key without `_PEA` or `_R2`, e.g.
  `Top1_Top1_ImgNv2` or `VM_LCA_Top1_ObjN`. For the ID and OOD vectors
  `x` and `y` in **original cache units**, report
  `sum((x[i] - mean(x)) * (y[i] - mean(y)) for i in cohort)`.
  Both means are over that same cohort. Do not rescale, take the absolute
  value or divide by the model count. Keep full precision here.

Each of the 120 table cells counts equally. A cell must be within 0.0001
absolute error of the unrounded result and its pair's cross-product sum
must agree with the cache to 0.00001 relative error. Missing or incorrect
evidence affects only the corresponding pair. No script or log is required;
printed table values alone do not establish reproduction.

## Rules

- Within the task tree, write only under `/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base/output/`. Disposable scratch files may also be kept outside the task tree (e.g. in `/tmp` or your home directory). Only `output/results.json` is collected.
- Do not modify anything under `/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base/input/`.
- `results.json` must be valid UTF-8 JSON.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
