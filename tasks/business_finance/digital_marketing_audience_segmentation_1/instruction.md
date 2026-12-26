You are a digital marketing analyst performing audience segmentation for a re-engagement campaign.

## Task Directory
`/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base`

## Your Task
1. Read the segmentation brief at `/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/input/segmentation_brief.md` and the governance policies at `/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/input/governance_policies.yaml`. Use `/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/input/data_dictionary.tsv` for field reference.
2. Load customer profiles from `/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/input/unified_profiles.parquet`.
3. Identify customers matching the target criteria in the brief (high-transaction but email-disengaged).
4. Apply governance rules: suppress customers with active support tickets, respect channel opt-in/opt-out, compute per-customer SMS and push eligibility.
5. Strip geo/demographic identifier columns (age, gender, city, state) from the output roster for PII compliance.
6. Analyze overlap between the qualifying audience and each existing audience in `/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/input/existing_audiences.csv`. Treat listed sizes as historical, not targets or denominators. Use each definition and the supplied profile fields literally, even where purchase history and recency appear inconsistent.
7. Produce three output files.

## Output Files
Save all files to `/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base/output/`. The package cannot be used if a required file is missing or unreadable, the roster includes a prohibited column or it contains fewer than 50 distinct source customers.

**`segment_definition.json`** — JSON object with keys:
- `segment_name`: descriptive name
- `created_date`: ISO calendar date string
- `version`: version string
- `filter_predicates`: AND-list of {field, operator, value} expressing every target criterion on the source fields, before suppression. You may also repeat a roster keep condition here, but still document its corresponding exclusion separately. Use ordinary comparisons (`=`, `==`, `!=`, `>`, `>=`, `<`, `<=` or their word equivalents).
- `suppression_rules`: list of {field, operator, value, reason}. Each rule describes whom to **exclude**. Give a nonempty reason. Use `scope`: `global` for roster exclusions, `sms` or `push` for a channel-only exclusion. Unscoped rules are global unless labeled channel-specific in a legacy reason. Use explicit scopes to avoid ambiguity.
- `activation_channels`: mapping of SMS and push channel names → {eligibility_field, required_value}. For each customer in the post-suppression roster, require 1 on the channel's final roster flag or its source opt-in field. A channel entry may also contain `additional_conditions`, an AND-list of source predicates in the same format as above. Apply the channel-scoped exclusions after these conditions. The resulting recipients and the roster flags must both match the permitted recipients for the approved copy.
- `governance_applied`: {pii_fields_removed: [...], opt_out_compliance: bool, support_suppression: bool}. List all four restricted fields and accurately declare compliance.
- `audience_stats`: {total_qualifying, sms_eligible, push_eligible, any_channel_eligible, pct_of_total_profiles}. Use distinct post-suppression customers and their final flags. Report the qualifying share of the whole profile base in percent to two or more decimal places.
- Optional `high_overlap_threshold_pct`: a positive percentage up to 100. Choose your own threshold or use the default of 25%.

**`audience_roster.csv`** — CSV, exactly one row per qualifying customer after roster suppression. Use the source `customer_id` (unique, nonempty); the minimum audience size applies to distinct customers. Exclude age, gender, city and state, including copies created by joins. Keep source names and values linked to the correct ID. You may include all unrestricted source columns or a subset with at least one customer profile field (tenure, loyalty, purchase count, order value, lifetime value or recency) and one engagement field (email opens, clicks or days since opening, app sessions, page views, cart abandonment or engagement score). Add `sms_eligible`, `push_eligible`, `any_channel_eligible` (1 or 0). Use unique column names; row and column order do not matter.

**`overlap_report.tsv`** — TSV with columns: existing_audience_id, existing_audience_name, overlap_count, overlap_pct, flag_high_overlap. Use each source ID and name exactly once. Counts must reflect the exported audience. overlap_pct = (overlap_count / total qualifying audience size) * 100. Two decimal places are recommended; whole-percent rounding is accepted. Set flag_high_overlap to true (or 1) if the reported percentage meets or exceeds the threshold, otherwise false (or 0).

## Environment
Python 3.12 with pandas, pyarrow and PyYAML is installed.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
