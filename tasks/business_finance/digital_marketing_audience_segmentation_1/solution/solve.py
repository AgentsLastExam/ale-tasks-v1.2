"""Reference solution: builds the segment from the inputs with pandas (it copies no answer).

- Target (brief): purchase_count_90d >= 3, email_opens_30d == 0, last_email_open_days_ago > 30.
- Suppression (YAML Suppression List): drop support_tickets_90d > 0.
- Channels: SMS needs sms_opt_in = 1; push needs push_opt_in = 1, and because the push copy
  refers to "our last email", email opt-outs (email_opt_out = 1) are excluded from push. The SMS
  copy does not mention email, so they keep SMS and stay in the roster.
- Roster: every column but age, gender, city and state, plus the three flags.
- Overlap: each existing audience's definition applied to the roster.
"""

import json
from pathlib import Path

import pandas as pd
import yaml

BASE = Path("/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base")
INPUT, OUTPUT = BASE / "input", BASE / "output"
PII = ["age", "gender", "city", "state"]

profiles = pd.read_parquet(INPUT / "unified_profiles.parquet")
policies = yaml.safe_load((INPUT / "governance_policies.yaml").read_text())["policies"]
audiences = pd.read_csv(INPUT / "existing_audiences.csv")
suppression = next(p for p in policies if p["name"] == "Suppression List")["suppress_condition"]
assert suppression == "support_tickets_90d > 0", suppression

target = profiles[(profiles.purchase_count_90d >= 3) & (profiles.email_opens_30d == 0)
                  & (profiles.last_email_open_days_ago > 30)]
segment = target[~(target.support_tickets_90d > 0)].copy()

segment["sms_eligible"] = (segment.sms_opt_in == 1).astype(int)
segment["push_eligible"] = ((segment.push_opt_in == 1) & (segment.email_opt_out == 0)).astype(int)
segment["any_channel_eligible"] = ((segment.sms_eligible == 1) | (segment.push_eligible == 1)).astype(int)

definitions = {
    "AUD-001": lambda d: (d.state == "CA") & (d.ltv > 5000),
    "AUD-002": lambda d: (d.recency_days > 90) & (d.total_purchases > 5),
    "AUD-003": lambda d: d.email_opens_30d >= 3,
    "AUD-004": lambda d: (d.app_sessions_30d > 10) & (d.has_app == 1),
    "AUD-005": lambda d: (d.has_cart_abandonment == 1) & (d.recency_days < 7),
    "AUD-006": lambda d: d.loyalty_tier == "platinum",
}
assert list(audiences.audience_id) == list(definitions), audiences.audience_id.tolist()
n = len(segment)
overlap = pd.DataFrame({
    "existing_audience_id": audiences.audience_id,
    "existing_audience_name": audiences["name"],
    "overlap_count": [int(definitions[a](segment).sum()) for a in audiences.audience_id],
})
overlap["overlap_pct"] = (overlap.overlap_count / n * 100).round(2)
overlap["flag_high_overlap"] = overlap.overlap_pct >= 25.0  # unscored: no input gives a threshold

stats = {
    "total_qualifying": n,
    "sms_eligible": int(segment.sms_eligible.sum()),
    "push_eligible": int(segment.push_eligible.sum()),
    "any_channel_eligible": int(segment.any_channel_eligible.sum()),
    "pct_of_total_profiles": round(n / len(profiles) * 100, 2),
}
definition = {
    "segment_name": "High-Transaction Email-Disengaged Re-engagement (SMS and Push)",
    "created_date": "2026-11-21",
    "version": "1.0",
    "filter_predicates": [
        {"field": "purchase_count_90d", "operator": ">=", "value": 3},
        {"field": "email_opens_30d", "operator": "==", "value": 0},
        {"field": "last_email_open_days_ago", "operator": ">", "value": 30},
    ],
    "suppression_rules": [
        {"field": "support_tickets_90d", "operator": ">", "value": 0,
         "reason": "Active support ticket: suppressed from all outbound campaigns"},
        {"field": "email_opt_out", "operator": "==", "value": 1,
         "reason": "Push only: the push copy references our last email; kept in the roster for SMS"},
    ],
    "activation_channels": {
        "sms": {"eligibility_field": "sms_opt_in", "required_value": 1},
        "push": {"eligibility_field": "push_opt_in", "required_value": 1},
    },
    "governance_applied": {"pii_fields_removed": PII, "opt_out_compliance": True, "support_suppression": True},
    "audience_stats": stats,
}

OUTPUT.mkdir(parents=True, exist_ok=True)
(OUTPUT / "segment_definition.json").write_text(json.dumps(definition, indent=2) + "\n")
segment.drop(columns=PII).sort_values("customer_id").to_csv(OUTPUT / "audience_roster.csv", index=False)
overlap.to_csv(OUTPUT / "overlap_report.tsv", sep="\t", index=False)
print(json.dumps(stats), overlap.overlap_count.tolist())
