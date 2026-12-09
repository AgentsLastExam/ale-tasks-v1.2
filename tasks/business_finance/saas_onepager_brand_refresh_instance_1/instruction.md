You are editing a SaaS one-pager on a Linux desktop.

## Variant
`base`: NorthstarOS one-pager brand refresh

## Runtime Entry Point
- Open LibreOffice Impress (LibreOffice 25.2) with `simpress`, or `soffice --impress`.
- Use the installed LibreOffice renderer for the final export. Microsoft PowerPoint is not required.

## Visible Inputs
- Source one-pager PNG: `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/input/original_onepager.png`
- Edit brief: `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/input/edit_request.txt`
- Brand guide PDF: `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/input/brand_guide.pdf`
- KPI data CSV: `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/input/metrics.csv`
- Chart data CSV: `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/input/chart_data.csv`
- Replacement assets directory: `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/input/assets`
- Task brief: `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/input/task_brief.md`
- Output contract: `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/input/output_contract.json`

## What You Must Do
1. Read the staged brief and input files.
2. Rebuild the one-pager as a meaningfully editable single-slide PPTX presentation.
3. Apply the requested NorthstarOS brand refresh while preserving the overall composition.
4. Save the editable presentation in PowerPoint (.pptx) format exactly to `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/output/edited_onepager.pptx`.
5. Export the final slide exactly to `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/output/edited_onepager.png`.

## Output Requirements
- The `.pptx` must remain meaningfully editable: all text is live text, the chart is a native chart and the pricing table a native table, and no picture or filled shape covers text, the chart or the table.
- No picture may cover more than half of the slide, and all pictures together no more than 85% of it: draw the page and card backgrounds with shapes, not with pictures.
- `edited_onepager.png` is an export of the saved `.pptx` (any size). The slide is reviewed as this machine's LibreOffice renders the `.pptx`.
- Save only the final required deliverables inside `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/output`.
- Do not modify files under `input/`.
- Preserve the KPI labels and values from `metrics.csv`; do not rename the labels.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
