# NorthstarOS One-Pager Brand Refresh

Rebuild the staged one-pager as a meaningfully editable single-slide PowerPoint and apply the requested NorthstarOS rebrand updates.

## Runtime

Use LibreOffice Impress (`simpress`, LibreOffice 25.2) to edit the presentation and the installed LibreOffice renderer to export it. Save in PowerPoint (.pptx) format and export a matching PNG. Microsoft PowerPoint is not required.

## Inputs

- `input/original_onepager.png`
- `input/edit_request.txt`
- `input/brand_guide.pdf`
- `input/metrics.csv`
- `input/chart_data.csv`
- `input/assets/`
- `input/output_contract.json`

## What You Must Deliver

1. Recreate the one-pager as an editable PowerPoint slide.
2. Preserve the overall vertical layout and unchanged content unless the edit brief says otherwise.
3. Apply the brand, asset, chart, KPI, testimonial, pricing, and CTA changes from the staged inputs.
4. Save the editable PowerPoint exactly to `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/output/edited_onepager.pptx`.
5. Export a rendered PNG exactly to `/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base/output/edited_onepager.png`.

## Rules

- Keep the output to a single-slide one-pager.
- The `.pptx` must remain meaningfully editable; do not submit only a single full-slide raster.
- Keep final deliverables at the output-directory root.
- Do not modify files under `input/`.
