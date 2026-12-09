# Adjudication Rules

Review both reader annotations against the source image and choose the better-supported result. Output a final adjudicated box and impression for each case.

Operational notes:

- Allowed `finding_label` set for this task: `Atelectasis` only.
- The notes in `clinical_notes/` are context for each case.
- `case_manifest.tsv` provides the case identifiers and study file paths.
- Every box, the readers' and the final one, is `x`, `y`, `width`, `height` in pixels of the DICOM image, with `x`, `y` its top-left corner counted from the image's top-left corner (columns to the right, rows down).
- The final box may be the selected reader's box, or a box you draw yourself that covers the same lesion with about the same extent. It is accepted when its intersection over union (IoU) with the reference box for that case is at least 0.5.
- The NIH chest X-ray studies used here are public and de-identified benchmark data. The paired clinical notes contain no PII.
