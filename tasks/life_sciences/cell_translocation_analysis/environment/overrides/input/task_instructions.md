# Cell Translocation Dose-Response Analysis

Build a CellProfiler-style image-analysis workflow for the staged two-channel BBBC013 microscopy images.

## Inputs
- `images/`: paired 16-bit TIFF images, one pair per well. Channel `w1` is the FKHR-GFP protein signal and channel `w2` is the DNA/nuclear stain (Hoechst).
- `images/Translocation_doses_and_controls.csv`: well-to-dose metadata. `PosNegCtrls` is 0 for negative controls, 1 for positive controls and 0.5 for the dose series.

## Required outputs
Write these files under the task `output/` directory:

1. `Cells.csv`
2. `Cytoplasm.csv`
3. `Nuclei.csv`
4. `answer.json`

`answer.json` must contain:

```json
{"minimum_dose": <number or null>, "positive_percentage": <number between 0 and 1, or null>}
```

## Analysis requirements
- Pair `w1` (GFP) and `w2` (DNA) images for all 26 wells. Missing or severely incomplete wells are not non-responses.
- Segment nuclei from DNA, then derive cell/cytoplasm compartments.
- Report each object's own pixel centroid, not a shared nuclear position. Measure within-object GFP–DNA correlation coefficients and GFP means for nuclei and cytoplasm. Use the same GFP units and preprocessing for both compartments; background and illumination correction are allowed.
- Classify a cell as positive when its nuclear-to-cytoplasmic mean GFP ratio, `Math_IntensityRatio`, is strictly above 4.0 before rounding; use this threshold unchanged for every well. Keep all nuclei in the denominator. A missing mean or zero cytoplasm mean gives an undefined ratio (empty, `NaN` or 0) and is not positive. Otherwise use the signed numerical quotient even if both corrected means are negative.
- Check the controls at this threshold: pooled over their wells, at least 50% of the positive-control cells and at most 10% of the negative-control cells must be classified positive. A measurement that fails this check is not a valid result, whatever dose it gives.
- Aggregate by dose and identify the minimum effective drug dose: the smallest dose (wells E03 to E11) at which at least 80% of the well's cells are positive. Report the fraction at that dose to four decimals, or two nulls if none qualifies. The controls, minimum and fraction must be supported by both the nuclear ratios and the linked means.
- Do not modify files under `input/`.

The task prompt gives the required columns, the `ImageNumber` order and how the result is scored.
