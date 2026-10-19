You are analyzing two-channel cell microscopy images for GFP nuclear translocation.

Task directory:
- `/home/user/cell_translocation_analysis/base`

Visible inputs:
- Paired TIFF images: `/home/user/cell_translocation_analysis/base/input/images`
- Dose and control metadata: `/home/user/cell_translocation_analysis/base/input/images/Translocation_doses_and_controls.csv`
- Detailed task instructions: `/home/user/cell_translocation_analysis/base/input/task_instructions.md`
- Optional Python dependency manifest: `/home/user/cell_translocation_analysis/base/input/runtime_env/pyproject.toml`
- Optional Python wrapper: `/home/user/cell_translocation_analysis/base/software/python_cell_translocation.sh`

Recommended setup:
- Work on Linux in `/home/user/cell_translocation_analysis/base`.
- If you want the staged Python image-analysis stack, run scripts through `/home/user/cell_translocation_analysis/base/software/python_cell_translocation.sh`. The wrapper stores dependency state under the writable output directory.

Your task:
1. Pair the DNA channel (`w1`) and GFP channel (`w2`) images by well.
2. Segment nuclei from the DNA channel and derive cell/cytoplasm compartments.
3. Measure GFP intensity, channel correlation, location, and ratio-style features for the relevant objects.
4. Use the dose/control metadata to classify positive translocation and identify the minimum effective dose.
5. Save exactly these files under `/home/user/cell_translocation_analysis/base/output`:
   - `Cells.csv`
   - `Cytoplasm.csv`
   - `Nuclei.csv`
   - `answer.json`

`answer.json` must be a JSON object with numeric keys `minimum_dose` and `positive_percentage`.

Analysis contract:
- Use the per-cell nuclear-to-cytoplasmic mean GFP intensity ratio as the translocation score. The control-established canonical positive classification is `Math_IntensityRatio > 4.0`; apply it unchanged to every well and do not retune it against dose-well responses.
- For each non-control dose, compute the fraction of segmented cells above the threshold. `minimum_dose` is the smallest non-control dose with a positive fraction of at least `0.80`; `positive_percentage` is that fraction at `minimum_dose`, on the `[0, 1]` scale and rounded to four decimal places.
- Write one row per segmented object in each measurement CSV. Every table must contain numeric `ImageNumber` and `ObjectNumber` columns, with `ImageNumber` consistently identifying the paired well image.
- `Cells.csv` must contain `Location_` features. `Cytoplasm.csv` and `Nuclei.csv` must contain `Correlation_`, `Intensity_`, `Location_`, and `Math_` feature families, including the translocation ratio as a `Math_` feature.

Do not modify files under `input/`. Write final results only under `/home/user/cell_translocation_analysis/base/output`.
