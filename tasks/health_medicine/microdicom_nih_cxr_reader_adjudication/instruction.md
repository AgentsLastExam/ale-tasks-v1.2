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
3. Review each case's DICOM image. You may use MicroDicom via the provided launcher or review the DICOM pixels directly with the available offline tools, including overlays.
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
- Include each manifest case exactly once in each file.
- `selected_reader` must be either `reader_a` or `reader_b`. Record the same choice in the boxes and log files.
- `disagreement_type` must be `box_disagreement`
- For each `resolution_basis`, name the image comparison that supported your choice (e.g., `visual comparison`) or give a brief observation. You may reuse a label where applicable, but enter it on each row. Blanks, placeholders, references such as `see above`, and restatements of the case ID, choice, disagreement or fixed finding/impression labels are not a basis.
- `final_finding_label` must be `Atelectasis`
- `final_impression_label` must be `positive_for_atelectasis`

Scoring: Each file is worth one third and must pass for the entire cohort. Boxes require the reference reader and a positive-size box with IoU at least 0.50 for every case. The log is checked independently for the reference readers, disagreement types and populated bases, not for exact rationale wording. Impressions count only if the boxes file passes. One wrong reader recorded in both files therefore yields zero even if the other 11 cases match. For a complete, readable box table, the number and fraction of joint reader/box matches are reported separately, with no effect on credit. Viewer use is not scored.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
