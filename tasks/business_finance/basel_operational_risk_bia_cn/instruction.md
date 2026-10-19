You are working on a Linux VM as an operational-risk analyst.

## Task Directory
`/home/user/basel_operational_risk_bia_cn/base`

## Visible Inputs
- Task prompt: `/home/user/basel_operational_risk_bia_cn/base/input/TASK_PROMPT.md`
- Raw Chinese loss events: `/home/user/basel_operational_risk_bia_cn/base/input/operational_risk_events.xlsx`
- Basel loss event categories: `/home/user/basel_operational_risk_bia_cn/base/input/loss_event_categories.xlsx`
- Basel business line mapping: `/home/user/basel_operational_risk_bia_cn/base/input/business_line_mapping.xlsx`
- BIA capital parameters: `/home/user/basel_operational_risk_bia_cn/base/input/capital_calculation_params.xlsx`
- Output schemas/examples: `/home/user/basel_operational_risk_bia_cn/base/input/output_schemas`

## Your Task
Classify each of the 60 loss events into one Basel loss event category code
(`EL1` through `EL7`) and one Basel business line code (`BL1` through `BL8`).
Then calculate operational-risk regulatory capital under the Basel Basic
Indicator Approach.

Write all final files under `/home/user/basel_operational_risk_bia_cn/base/output`:
- `classified_events.csv`
- `capital_calculation.json`
- `execution_log.txt`

Follow the file contracts in `/home/user/basel_operational_risk_bia_cn/base/input/TASK_PROMPT.md` and the schemas under
`/home/user/basel_operational_risk_bia_cn/base/input/output_schemas`. Do not modify files under `/home/user/basel_operational_risk_bia_cn/base/input`.
