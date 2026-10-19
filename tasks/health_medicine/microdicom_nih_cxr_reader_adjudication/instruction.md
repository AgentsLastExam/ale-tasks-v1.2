You are a radiology adjudicator working in a Windows desktop environment.

Your task is to adjudicate between two competing reader annotations for a cohort of 9 chest X-ray studies and save the final cohort outputs.

Files and tools:
- DICOM viewer launcher: `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\software\launch_mdicom.cmd`
- Cohort instructions: `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\input\adjudication_rules.md`
- Case manifest: `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\input\case_manifest.tsv`
- Reader A draft annotations: `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\input\reader_a_annotations.tsv`
- Reader B draft annotations: `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\input\reader_b_annotations.tsv`
- Clinical notes directory: `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\input\clinical_notes`
- DICOM cases directory: `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\input\dicom_cases`
- Output directory: `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\output`

What you must do:
1. Read `adjudication_rules.md` and `case_manifest.tsv`.
2. Use the case-specific clinical notes as context.
3. Launch MicroDicom from the provided launcher.
4. For each case in the manifest, open the listed DICOM file in MicroDicom.
5. Compare the candidate reader boxes from `reader_a_annotations.tsv` and `reader_b_annotations.tsv` against the image.
6. Choose the better-supported reader result for each case.
7. Save exactly these UTF-8 tab-delimited files under `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\output`:
   - `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\output\adjudicated_boxes.tsv`
   - `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\output\adjudication_log.tsv`
   - `C:\Users\User\microdicom_nih_cxr_reader_adjudication\base\output\final_impressions.tsv`

Required schemas:
- `adjudicated_boxes.tsv`: `case_id`, `selected_reader`, `final_x`, `final_y`, `final_width`, `final_height`
- `adjudication_log.tsv`: `case_id`, `selected_reader`, `disagreement_type`, `resolution_basis`
- `final_impressions.tsv`: `case_id`, `final_finding_label`, `final_impression_label`

Task constraints:
- `selected_reader` must be either `reader_a` or `reader_b`
- `disagreement_type` must be `box_disagreement`
- `final_finding_label` must be `Atelectasis`
- `final_impression_label` must be `positive_for_atelectasis`
