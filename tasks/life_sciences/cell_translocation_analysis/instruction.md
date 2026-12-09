You are analyzing two-channel cell microscopy images for GFP nuclear translocation on a Linux machine with no network access.

Task directory:
- `/media/user/data/agenthle/life_sciences/cell_translocation_analysis/base`

Visible inputs:
- Paired TIFF images: `/media/user/data/agenthle/life_sciences/cell_translocation_analysis/base/input/images`
- Dose and control metadata: `/media/user/data/agenthle/life_sciences/cell_translocation_analysis/base/input/images/Translocation_doses_and_controls.csv`
- Detailed task instructions: `/media/user/data/agenthle/life_sciences/cell_translocation_analysis/base/input/task_instructions.md`

Software:
- `python` (Python 3.12) has NumPy, SciPy, pandas, scikit-image, tifffile, Pillow, imageio, networkx and Matplotlib.
- CellProfiler 4.2.8 runs headless with its own Python and Java: `cellprofiler -c -r -p <pipeline.cppipe> -i <input dir> -o <output dir>` (`/opt/cellprofiler-4.2.8/bin/cellprofiler`); its Python, `/opt/cellprofiler-4.2.8/bin/python`, imports `cellprofiler` and `cellprofiler_core`. No pipeline is provided.

Your task:
1. Pair the GFP channel (`w1`, FKHR-GFP) and DNA channel (`w2`, Hoechst) images by well.
2. Segment nuclei from the DNA channel and derive cell/cytoplasm compartments.
3. Measure GFP intensity, channel correlation, location, and ratio-style features for the relevant objects.
4. Use the dose/control metadata to classify positive translocation and identify the minimum effective dose.
5. Save these files under `/media/user/data/agenthle/life_sciences/cell_translocation_analysis/base/output`:
   - `Cells.csv`
   - `Cytoplasm.csv`
   - `Nuclei.csv`
   - `answer.json`

`answer.json` must be a JSON object with numeric keys `minimum_dose` and `positive_percentage`; when no dose qualifies, both are `null`.

Analysis contract:
- Use the per-cell nuclear-to-cytoplasmic mean GFP intensity ratio as the translocation score. The positive classification is `Math_IntensityRatio > 4.0`; apply it unchanged to every well and do not retune it against dose-well responses.
- The controls validate your measurement at this threshold: pooled over their wells, at least 50% of the positive-control cells (`PosNegCtrls` 1) and at most 10% of the negative-control cells (`PosNegCtrls` 0) must be classified positive. A measurement whose controls do not separate this way is not a valid result, whatever dose it gives, `null` included.
- For each drug dose (the wells with `PosNegCtrls` 0.5 and a dose above 0, E03 to E11), compute the fraction of that well's segmented cells above the threshold. `minimum_dose` is the smallest such dose with a positive fraction of at least `0.80`; `positive_percentage` is that fraction at `minimum_dose`, on the `[0, 1]` scale and rounded to four decimal places.
- Write one row per segmented object in each measurement CSV, with values at full precision. Every table must contain numeric `ImageNumber` and `ObjectNumber` columns; a cell's nucleus, cytoplasm and cell rows share both. `ImageNumber` numbers the wells in the order of `Translocation_doses_and_controls.csv` (A01 = 1, A12 = 2, ..., H12 = 26, as CellProfiler numbers these files; numbering from 0 is also accepted).
- Every table must contain `Location_Center_X` and `Location_Center_Y`, the object's centre in pixels of the 640x640 image (`X` the column, `Y` the row, counted from the top-left pixel). `Cells.csv` must contain `Location_` features. `Cytoplasm.csv` and `Nuclei.csv` must contain `Correlation_`, `Intensity_`, `Location_`, and `Math_` feature families, including:
  - the object's mean GFP intensity as `Intensity_MeanIntensity_<name>`, where `<name>` is your name for the GFP image and contains `GFP` (for example `Intensity_MeanIntensity_rawGFP`); exactly one such column per table;
  - `Math_IntensityRatio`, the cell's nuclear mean GFP intensity divided by its cytoplasm mean GFP intensity (empty, `NaN` or 0 for a cell without cytoplasm), the same value in both tables.

Scoring: the verifier reads only the four files. It matches your nuclei one to one with independently segmented reference nuclei (centres within 5 px): at least 70% of the reference nuclei must be matched and at least 70% of your nuclei must match. Over the matched cells, your nuclear and cytoplasm mean GFP intensities must correlate with the reference measurements (Pearson r at least 0.80 and 0.60; any intensity scale works). At least 75% of the matched cells must have positive nuclear and cytoplasm means, and over those cells the order of your nuclear-to-cytoplasm ratios within each well must follow the reference cells' (Spearman rank correlation at least 0.75, with ranks taken per well, ties averaged, and pooled over all wells). In at least 99% of the rows, `Math_IntensityRatio` must equal your nuclear mean divided by your cytoplasm mean within 1%. The verifier then recomputes the fractions from `Nuclei.csv` as written: the controls must pass the check above, `minimum_dose` must equal the dose the fractions give and `positive_percentage` the fraction within 0.005. Failing any of these scores 0. Otherwise the answer earns 0.60 and the table structure the remaining 0.40: for each table, a row count within 25% of the number of reference nuclei (0.35), the feature families above (0.35), at least 20 distinct `ImageNumber` values (0.15) and an `ObjectNumber` of at least 10 among the first 1,000 rows (0.15).

Do not modify files under `input/`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
