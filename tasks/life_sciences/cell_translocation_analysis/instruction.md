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
1. Pair the GFP channel (`w1`, FKHR-GFP) and DNA channel (`w2`, Hoechst) images for all 26 wells. Missing or severely incomplete measurements are not evidence of non-response.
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
- Measure both compartments from the same GFP signal, in common units and with consistent preprocessing. Background and illumination correction are allowed; do not rescale one compartment relative to the other. Choose the compartment geometry yourself.
- Use the per-cell nuclear-to-cytoplasmic mean GFP intensity ratio as the translocation score. The positive classification is strictly `Math_IntensityRatio > 4.0` before rounding; equality is negative. Apply it unchanged to every well and do not retune it against dose-well responses. Keep every segmented nucleus in the denominator. If a mean is missing or the denominator is zero, the quotient is undefined and the cell is not positive. For finite signed corrected means and a nonzero denominator, use the numerical quotient even if both means are negative; such a classification is not evidence of a positive signal in either compartment.
- The controls validate your measurement at this threshold: pooled over their wells, at least 50% of the positive-control cells (`PosNegCtrls` 1) and at most 10% of the negative-control cells (`PosNegCtrls` 0) must be classified positive. A measurement whose controls do not separate this way is not a valid result, whatever dose it gives, `null` included.
- For each drug dose (the wells with `PosNegCtrls` 0.5 and a dose above 0, E03 to E11), compute the fraction of that well's segmented cells above the threshold. `minimum_dose` is the smallest such dose with a positive fraction of at least `0.80`; `positive_percentage` is that fraction at `minimum_dose`, on the `[0, 1]` scale and rounded to four decimal places.
- Write one row per segmented object in each measurement CSV, with values at full precision. Every table must contain numeric `ImageNumber` and `ObjectNumber` columns; a cell's nucleus, cytoplasm and cell rows share both. `ImageNumber` numbers the wells in the order of `Translocation_doses_and_controls.csv` (A01 = 1, A12 = 2, ..., H12 = 26, as CellProfiler numbers these files; numbering from 0 is also accepted).
- Every table must contain `Location_Center_X` and `Location_Center_Y`, the centroid of that object's own pixel mask, not a shared nuclear anchor (`X` the column, `Y` the row, both 0–639 from the top left). `Cells.csv` must contain `Location_` features. `Cytoplasm.csv` and `Nuclei.csv` must contain `Correlation_`, `Intensity_`, `Location_`, and `Math_` feature families, including:
  - a within-object GFP–DNA correlation coefficient in a `Correlation_` column (for example `Correlation_Correlation_DNA_GFP`). An absent compartment has no centroid or correlation; a constant channel can also give an undefined coefficient. Leave undefined measurements empty or `NaN`;
  - the object's mean GFP intensity as `Intensity_MeanIntensity_<name>`, where `<name>` is your name for the GFP image and contains `GFP` (for example `Intensity_MeanIntensity_rawGFP`); exactly one such column per table;
  - `Math_IntensityRatio`, the cell's nuclear mean GFP intensity divided by its cytoplasm mean GFP intensity (empty, `NaN` or 0 when undefined), the same value in both tables.

Scoring: the verifier reads only the four files. These checks are required for any credit:

- All files must parse. Each table must cover every well and contain the specified ID and centroid columns. IDs must be finite whole numbers, unique as a pair. Each other table and `Nuclei.csv` must share at least 99% of each other's keys. The GFP mean and ratio columns specified above are required in both compartment tables.
- Your in-image nuclei are matched one to one with independently segmented reference nuclei (centres within 5 px). At least 70% of reference nuclei and 70% of your nuclei must match overall. In **each** well, matched nuclei linked to both other tables with a finite mean quotient must account for at least half of both the reference and submitted nuclei.
- For each compartment separately, at least 95% of matched cells must have finite mean GFP measurements. Nuclear and cytoplasm means must correlate with the reference (Pearson r at least 0.80 and 0.60 respectively). At least 75% of matched cells must have both means positive; over those cells, within-well ratio ranks must correlate with the reference ranks (at least 0.75; ties averaged, ranks scaled and centred per well, then pooled).
- In each compartment table at least 99% of rows must report the mean quotient within 1% relative error or use the undefined convention above. The verifier evaluates the controls and dose series twice: using the exported nuclear ratios and using the linked mean quotients, in both cases on all nuclear rows with no rounding at 4.0 or 0.80. Both must pass the controls and give the same minimum (or both give none). Your answer must agree with both; the two fractions at the minimum and your reported fraction must be within 0.005 of each other.

After these checks, the answer earns 0.60 and the mean table score contributes up to 0.40. Each table scores for row count within 25% of the reference count (0.35), the feature families above in equal shares (0.35), at least 20 distinct image numbers (0.15) and an object number of at least 10 among the first 1,000 rows (0.15).

Location credit requires usable in-image centroids for at least 95% of objects. Cell and cytoplasm centroids must be within 32 px of their linked nucleus to count as usable. Occasional coincidences are fine. If at least 95% of usable positions coincide with the nucleus (within 0.000001 px), include that compartment's pixel area (`AreaShape_Area` or `Location_Area`) to support the centroids: for at least 95% of coincident rows, each coordinate times the area must be within 0.0001 of an integer. Correlation credit requires a coefficient between −1 and 1 that varies among objects within wells, with usable measurements on at least 95% of objects. Cytoplasm rows with missing or zero mean are excluded from these feature checks. These are plausibility checks, not a required segmentation method.

Do not modify files under `input/`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
