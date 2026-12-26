"""Independent implementation, run live: SQLite over the profiles, with the definitions as written.

No pandas: pyarrow reads the parquet into an in-memory SQLite table, the target uses the brief's
own SQL-style condition, the suppression is the YAML's suppress_condition string, and every
existing audience is counted by running its definition from existing_audiences.csv verbatim as a
WHERE clause. Its outputs differ in form from the reference solution's: the brief's "=" operator,
rows in descending customer_id order, CRLF line endings from the csv module, and the email
opt-out exclusion written into the push channel's entry.
"""

import csv
import json
import re
import sqlite3
from pathlib import Path

import pyarrow.parquet as pq
import yaml

BASE = Path("/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base")
INPUT, OUTPUT = BASE / "input", BASE / "output"
PII = {"age", "gender", "city", "state"}

table = pq.read_table(INPUT / "unified_profiles.parquet")
columns = table.column_names
db = sqlite3.connect(":memory:")
db.execute(f"CREATE TABLE p ({', '.join(columns)})")
db.executemany(f"INSERT INTO p VALUES ({', '.join('?' * len(columns))})", zip(*table.to_pydict().values()))

brief = (INPUT / "segmentation_brief.md").read_text()
email_clause = re.search(r"\((email_opens_30d = 0 AND last_email_open_days_ago > 30)\)", brief).group(1)
assert "3 or more purchases in the last 90 days" in brief
target_sql = f"purchase_count_90d >= 3 AND {email_clause}"
policies = yaml.safe_load((INPUT / "governance_policies.yaml").read_text())["policies"]
suppress_sql = next(p["suppress_condition"] for p in policies if "suppress_condition" in p)

db.execute(f"CREATE TABLE seg AS SELECT * FROM p WHERE ({target_sql}) AND NOT ({suppress_sql})")
db.execute("ALTER TABLE seg ADD COLUMN sms_eligible INTEGER")
db.execute("ALTER TABLE seg ADD COLUMN push_eligible INTEGER")
db.execute("ALTER TABLE seg ADD COLUMN any_channel_eligible INTEGER")
db.execute("UPDATE seg SET sms_eligible = (sms_opt_in = 1), push_eligible = (push_opt_in = 1 AND email_opt_out = 0)")
db.execute("UPDATE seg SET any_channel_eligible = (sms_eligible = 1 OR push_eligible = 1)")


def one(sql):
    return db.execute(sql).fetchone()[0]


n = one("SELECT COUNT(*) FROM seg")
total = one("SELECT COUNT(*) FROM p")
keep = [c for c in columns if c not in PII] + ["sms_eligible", "push_eligible", "any_channel_eligible"]
OUTPUT.mkdir(parents=True, exist_ok=True)
with open(OUTPUT / "audience_roster.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(keep)
    w.writerows(db.execute(f"SELECT {', '.join(keep)} FROM seg ORDER BY customer_id DESC"))

with open(INPUT / "existing_audiences.csv", newline="") as f:
    audiences = list(csv.DictReader(f))
with open(OUTPUT / "overlap_report.tsv", "w", newline="") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["existing_audience_id", "existing_audience_name", "overlap_count", "overlap_pct", "flag_high_overlap"])
    counts = []
    for a in audiences:
        c = one(f"SELECT COUNT(*) FROM seg WHERE {a['definition']}")
        counts.append(c)
        pct = round(100 * c / n, 2)
        w.writerow([a["audience_id"], a["name"], c, pct, pct >= 10])

definition = {
    "segment_name": "Email-dark frequent buyers, SMS/push win-back",
    "created_date": "2026-11-21",
    "version": "v1",
    "high_overlap_threshold_pct": 10,
    "filter_predicates": [
        {"field": "purchase_count_90d", "operator": ">=", "value": 3},
        {"field": "email_opens_30d", "operator": "=", "value": 0},
        {"field": "last_email_open_days_ago", "operator": ">", "value": 30},
    ],
    "suppression_rules": [
        {"field": "support_tickets_90d", "operator": ">", "value": 0, "reason": "Suppression List policy"},
    ],
    "activation_channels": {
        "sms": {"eligibility_field": "sms_opt_in", "required_value": 1},
        "push": {"eligibility_field": "push_opt_in", "required_value": 1,
                 "additional_conditions": [{"field": "email_opt_out", "operator": "=", "value": 0}]},
    },
    "governance_applied": {"pii_fields_removed": sorted(PII), "opt_out_compliance": True, "support_suppression": True},
    "audience_stats": {
        "total_qualifying": n,
        "sms_eligible": one("SELECT SUM(sms_eligible) FROM seg"),
        "push_eligible": one("SELECT SUM(push_eligible) FROM seg"),
        "any_channel_eligible": one("SELECT SUM(any_channel_eligible) FROM seg"),
        "pct_of_total_profiles": round(100 * n / total, 2),
    },
}
(OUTPUT / "segment_definition.json").write_text(json.dumps(definition, indent=2))
print(json.dumps(definition["audience_stats"]), counts)
