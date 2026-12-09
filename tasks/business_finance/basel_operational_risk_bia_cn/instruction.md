You are working on a Linux machine as an operational-risk analyst.

## Task Directory
`/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base`

## Visible Inputs
- Task prompt: `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input/TASK_PROMPT.md`
- Raw Chinese loss events: `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input/operational_risk_events.xlsx`
- Basel loss event categories: `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input/loss_event_categories.xlsx`
- Basel business line mapping: `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input/business_line_mapping.xlsx`
- Business-line allocation rules: `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input/business_line_policy.md`
- BIA capital parameters, gross-income definition and income statements: `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input/capital_calculation_params.xlsx`
- Output schemas/examples: `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input/output_schemas`

## Your Task
Classify each of the 60 loss events into one Basel loss event category code
(`EL1` through `EL7`) and one Basel business line code (`BL1` through `BL8`).
Assign business lines with the definitions in the mapping workbook, applied by the
allocation rules. Then calculate operational-risk regulatory capital under the Basel Basic
Indicator Approach, deriving each year's gross income from the income statements with the
definition in the parameters workbook.

Write all final files under `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/output`:
- `classified_events.csv`
- `capital_calculation.json`
- `execution_log.txt`

Follow the file contracts in `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input/TASK_PROMPT.md` and the schemas under
`/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input/output_schemas`. Do not modify files under `/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base/input`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.