You are editing a SaaS one-pager on a Linux desktop.

## Variant
`base`: NorthstarOS one-pager brand refresh

## Runtime Entry Point
- You may author the editable deck programmatically or in LibreOffice Impress 25.2 (`simpress` or `soffice --impress`). Microsoft PowerPoint is not required.
- The saved deck must render correctly in the installed LibreOffice. Use it to export the slide to PNG, directly or by rasterizing its PDF export.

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
- The `.pptx` must remain meaningfully editable: slide copy is live text (not lettering within the supplied artwork), the chart is a native chart and the pricing table a native table, and no picture or filled shape covers text, the chart or the table. Any embedded chart data must agree with the displayed series.
- No picture may cover more than half of the slide, and all pictures together no more than 85% of it: draw the page and card backgrounds with shapes, not with pictures.
- `edited_onepager.png` is an export of the saved `.pptx` at any size, preserving the slide's proportions and final content, including the prices and KPI cards. The slide is reviewed as this machine's LibreOffice renders the `.pptx`.
- Save only the final required deliverables inside `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/output`.
- Do not modify files under `input/`.
- Preserve the KPI labels and values from `metrics.csv`; do not rename the labels. Keep each footnote with its KPI and each plan's inclusions with that plan.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
