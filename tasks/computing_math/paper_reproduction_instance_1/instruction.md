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
  consume those cached artifacts, but `main.py` reads from the authors'
  private paths, which you must adapt.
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
2. Unpack the codebase and run (or adapt) its correlation pipeline. The
   shipped `ICML_dict_result_metric_dict` is sufficient to regenerate all 40
   Table 2 correlation cells and the 80 cells of Table 11's VLM and VM groups
   without downloading the OOD validation images themselves.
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
  Example: `Top1_Top1_ImgNv2_R2 = 0.962`, `LCA_Top1_ObjN_PEA = 0.956`.
- `table11_values` holds the 2 groups x 40 = 80 cells of Table 11's VLM and
  VM groups (its ALL group is Table 2). Each key is the group, `VLM` or `VM`,
  followed by `_` and a key of the Table 2 form, for example
  `VM_LCA_Top1_ObjN_PEA`.
- The example shows the paper's printed values; keep at least 4 decimals in
  every cell rather than rounding to the paper's 3.

## Rules

- Write only under `/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base/output/`.
- Do not modify anything under `/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base/input/`.
- `results.json` must be valid UTF-8 JSON.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
