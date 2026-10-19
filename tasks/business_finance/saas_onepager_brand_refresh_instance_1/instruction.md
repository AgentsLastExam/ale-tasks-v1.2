You are editing a SaaS one-pager on a Windows VM.

## Variant
`base`: NorthstarOS one-pager brand refresh

## Runtime Entry Point
- Open LibreOffice Impress from: `C:\Program Files\LibreOffice\program\simpress.exe`.
- Use the installed LibreOffice renderer for the final export. Microsoft PowerPoint is not required.

## Visible Inputs
- Source one-pager PNG: `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\input\original_onepager.png`
- Edit brief: `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\input\edit_request.txt`
- Brand guide PDF: `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\input\brand_guide.pdf`
- KPI data CSV: `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\input\metrics.csv`
- Chart data CSV: `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\input\chart_data.csv`
- Replacement assets directory: `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\input\assets`
- Task brief: `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\input\task_brief.md`
- Output contract: `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\input\output_contract.json`

## What You Must Do
1. Read the staged brief and input files.
2. Rebuild the one-pager as a meaningfully editable single-slide PPTX presentation.
3. Apply the requested NorthstarOS brand refresh while preserving the overall composition.
4. Save the editable presentation in PowerPoint (.pptx) format exactly to `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\output\edited_onepager.pptx`.
5. Export the final slide exactly to `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\output\edited_onepager.png`.

## Output Requirements
- The `.pptx` must remain meaningfully editable.
- Save only the final required deliverables inside `C:\Users\User\saas_onepager_brand_refresh_instance_1\base\output`.
- Do not modify files under `input/`.
- Preserve the KPI labels and values from `metrics.csv`; do not rename the labels.
