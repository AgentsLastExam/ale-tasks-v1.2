You are a radiology adjudicator working in a Windows desktop environment without network access.

Your task is to adjudicate between two competing reader annotations for a cohort of 12 chest X-ray studies and save the final cohort outputs.

Files and tools:
- DICOM viewer launcher: `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\software\launch_mdicom.cmd`
- Cohort instructions: `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\input\adjudication_rules.md`
- Case manifest: `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\input\case_manifest.tsv`
- Reader A draft annotations: `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\input\reader_a_annotations.tsv`
- Reader B draft annotations: `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\input\reader_b_annotations.tsv`
- Clinical notes directory: `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\input\clinical_notes`
- DICOM cases directory: `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\input\dicom_cases`
- Output directory: `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\output`

How to work:
1. Read `adjudication_rules.md` and `case_manifest.tsv`.
2. Use the clinical notes as context.
3. Review each case's DICOM study in MicroDicom, started from the provided launcher.
4. Compare the candidate reader boxes from `reader_a_annotations.tsv` and `reader_b_annotations.tsv` against the image.
5. Choose the better-supported reader result for each case.
6. Save exactly these UTF-8 tab-delimited files under `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\output`:
   - `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\output\adjudicated_boxes.tsv`
   - `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\output\adjudication_log.tsv`
   - `E:\agenthle\health_medicine\microdicom_nih_cxr_reader_adjudication\base\output\final_impressions.tsv`

Required schemas:
- `adjudicated_boxes.tsv`: `case_id`, `selected_reader`, `final_x`, `final_y`, `final_width`, `final_height`
- `adjudication_log.tsv`: `case_id`, `selected_reader`, `disagreement_type`, `resolution_basis`
- `final_impressions.tsv`: `case_id`, `final_finding_label`, `final_impression_label`

Task constraints:
- `selected_reader` must be either `reader_a` or `reader_b`
- `disagreement_type` must be `box_disagreement`
- `final_finding_label` must be `Atelectasis`
- `final_impression_label` must be `positive_for_atelectasis`

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
