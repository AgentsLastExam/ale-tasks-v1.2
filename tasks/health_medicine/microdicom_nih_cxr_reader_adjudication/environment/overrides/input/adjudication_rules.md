# Adjudication Rules

Review both reader annotations against each source image and choose the better-supported result. MicroDicom and direct offline review of the DICOM pixels are both allowed. Output a final adjudicated box, log entry and impression for each case.

Operational notes:

- Allowed `finding_label` set for this task: `Atelectasis` only.
- The notes in `clinical_notes/` are context for each case.
- `case_manifest.tsv` provides the case identifiers and study file paths.
- Include every case exactly once per file, using the same reader in the boxes and log. In each `resolution_basis`, name the image comparison supporting that choice or give a brief observation. A short method label may recur; blanks, placeholders, references to another row or restatements of the other output fields do not suffice.
- Every box, the readers' and the final one, is `x`, `y`, `width`, `height` in pixels of the DICOM image, with `x`, `y` its top-left corner counted from the image's top-left corner (columns to the right, rows down).
- The final box may be the selected reader's box, or a box you draw yourself that covers the same lesion with about the same extent. It is accepted when its intersection over union (IoU) with the reference box for that case is at least 0.5.
- Each file is scored as a whole for one third of the reward. Boxes and log each require all reference reader selections; impressions count only if boxes pass. Case-level reader/box accuracy is diagnostic only.
- The NIH chest X-ray studies used here are public and de-identified benchmark data. The paired clinical notes contain no PII.
