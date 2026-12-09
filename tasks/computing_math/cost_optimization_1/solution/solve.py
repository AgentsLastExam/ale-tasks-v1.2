"""Reference solution: derive the findings from the three inputs and write both deliverables.

Run with the task's wrapper (software/python_cost_optimization.sh), so it uses the environment's
pandas; the three dashboard-only findings are confirmed in the image with Pillow and Tesseract.
"""

import csv
import json
import re
import subprocess
import tempfile
from pathlib import Path

import pandas as pd
from PIL import Image

BASE = Path("/media/user/data/agenthle/computing_math/cost_optimization_1/base")
INPUT, OUTPUT = BASE / "input", BASE / "output"

# resource_usage.csv: the 14 RDS and S3 rows have 17 fields under an 18-column header. The cell
# they omit is the empty avg_memory_pct before monthly_cost_usd; with it restored, every cost
# lines up with the pricing table (db-prod-main 2100 = db.r5.2xlarge-multiaz).
with open(INPUT / "resource_usage.csv", newline="") as handle:
    header, *rows = list(csv.reader(handle))
fixed = [row[:8] + [""] + row[8:] if len(row) == len(header) - 1 else row for row in rows]
assert all(len(row) == len(header) for row in fixed)
usage = pd.DataFrame(fixed, columns=header)
for column in ["vcpus", "avg_cpu_pct", "avg_memory_pct", "monthly_cost_usd", "days_since_last_activity",
               "avg_connections", "max_connections", "storage_tb", "last_access_days", "ebs_storage_gb"]:
    usage[column] = pd.to_numeric(usage[column], errors="coerce")

pricing = pd.read_csv(INPUT / "aws_pricing_reference.csv")
ec2_types = pricing[pricing["service"] == "ec2"].copy()
ec2_types["vcpus"] = ec2_types["vcpus"].astype(int)
ec2_types["memory_gb"] = ec2_types["memory_gb"].astype(float)
ec2_types["monthly_price_usd"] = ec2_types["monthly_price_usd"].astype(float)
spec = ec2_types.set_index("instance_type")
price = {(r.service, r.instance_type): float(r.monthly_price_usd) for r in pricing.itertuples()}
EBS_PER_100GB = price[("ebs", "gp3-stopped")]
GLACIER_FLEXIBLE = price[("s3", "glacier-flexible")]
DEEP_ARCHIVE = price[("s3", "glacier-deep-archive")]

recommendations = []
current_total = 0.0


def add(row, rtype, name, current_config, action, recommended_config, reason, current, projected):
    recommendations.append({
        "resource_id": row, "resource_type": rtype, "name": name, "current_config": current_config,
        "action": action, "recommended_config": recommended_config, "reason": reason,
        "current_monthly_cost": round(current, 2), "projected_monthly_cost": round(projected, 2),
        "monthly_savings": round(current - projected, 2),
    })


for r in usage.itertuples():
    if r.resource_type == "ec2":
        if r.state == "Stopped":
            ebs = r.ebs_storage_gb / 100 * EBS_PER_100GB
            current_total += ebs
            if r.days_since_last_activity >= 30:  # rule 2
                add(r.resource_id, "ec2", r.name, f"{r.instance_type}, stopped {r.days_since_last_activity:.0f} days, "
                    f"{r.ebs_storage_gb:.0f} GB EBS", "terminate", "terminated; retained EBS volumes deleted",
                    f"Stopped for {r.days_since_last_activity:.0f} days (>= 30); the retained {r.ebs_storage_gb:.0f} GB "
                    f"of EBS costs {r.ebs_storage_gb:.0f}/100 x ${EBS_PER_100GB:.0f}.", ebs, 0.0)
            continue
        current_total += r.monthly_cost_usd
        if r.state == "Running" and r.avg_cpu_pct < 15:  # rule 1
            cur = spec.loc[r.instance_type]
            need_cpu = 2 * cur.vcpus * r.avg_cpu_pct / 100
            need_mem = 2 * cur.memory_gb * r.avg_memory_pct / 100
            ok = ec2_types[(ec2_types.vcpus >= need_cpu) & (ec2_types.memory_gb >= need_mem)
                           & (ec2_types.monthly_price_usd < r.monthly_cost_usd)]
            t3 = ok[ok.instance_type.str.startswith("t3.")]
            pool = t3 if r.avg_cpu_pct < 10 and len(t3) else ok
            best = pool.sort_values(["monthly_price_usd", "instance_type"]).iloc[0]
            why = "the cheapest t3 type" if pool is t3 else "the cheapest type (no t3 type has enough memory)" \
                if r.avg_cpu_pct < 10 else "the cheapest type"
            add(r.resource_id, "ec2", r.name, f"{r.instance_type} ({cur.vcpus} vCPU, {cur.memory_gb:g} GB)", "downsize",
                f"{best.instance_type} ({best.vcpus} vCPU, {best.memory_gb:g} GB)",
                f"Average CPU {r.avg_cpu_pct:g}% and memory {r.avg_memory_pct:g}% need at least {need_cpu:.2f} vCPU and "
                f"{need_mem:.2f} GB with 2x headroom; {best.instance_type} is {why} that provides it.",
                r.monthly_cost_usd, best.monthly_price_usd)
    elif r.resource_type == "rds":
        current_total += r.monthly_cost_usd
        if r.avg_connections == 0 and r.days_since_last_activity >= 30:  # rule 3
            add(r.resource_id, "rds", r.name, f"{r.instance_type} {r.deployment}", "terminate", "terminated after a final snapshot",
                f"No connections and idle for {r.days_since_last_activity:.0f} days.", r.monthly_cost_usd, 0.0)
        elif r.deployment == "Multi-AZ" and re.search(r"staging|dev|test", r.name):  # rule 4
            add(r.resource_id, "rds", r.name, f"{r.instance_type} Multi-AZ", "change-deployment",
                f"{r.instance_type} Single-AZ", "Non-production database on Multi-AZ; Single-AZ halves the cost.",
                r.monthly_cost_usd, r.monthly_cost_usd / 2)
    elif r.resource_type == "s3":
        current_total += r.monthly_cost_usd
        tier = (("Glacier Deep Archive", DEEP_ARCHIVE) if r.last_access_days >= 180 else
                ("Glacier Flexible Retrieval", GLACIER_FLEXIBLE) if r.last_access_days >= 90 else None)
        if tier:  # rule 5
            add(r.resource_id, "s3", r.name, f"{r.storage_tb:g} TB S3 Standard", "change-storage-class",
                f"S3 {tier[0]}", f"Last accessed {r.last_access_days:.0f} days ago; {r.storage_tb:g} TB x "
                f"${tier[1]:g}/TB in {tier[0]}.", r.monthly_cost_usd, r.storage_tb * tier[1])

# Rule 6: the dashboard's "Additional Findings (Image-Only)" table, read off the image (rows 1-3).
DASHBOARD = [
    ("nat-gw-prod-01", "vpc", "nat-gw-prod-01", "NAT Gateway processing 8.5 TB/month, 7.3 TB of it to S3/DynamoDB",
     "add-vpc-endpoints", "Gateway VPC endpoints for S3 and DynamoDB; projected $95/mo",
     "Dashboard finding: most NAT traffic goes to S3/DynamoDB and should use VPC endpoints.", 425.0, 95.0,
     ["nat-gw-prod-01", "$425/mo", "Projected: $95/mo"]),
    ("eip-unused-3", "ec2", "eip-unused-3", "Unattached Elastic IP allocated 2025-08-12", "release",
     "released", "Dashboard finding: idle Elastic IP billed $3.65/mo.", 3.65, 0.0,
     ["eip-unused-3", "$3.65/mo", "Release (savings: $3.65/mo)"]),
    ("cw-loggroup-/aws/lambda/old-processor", "cloudwatch", "cw-loggroup-/aws/lambda/old-processor",
     "CloudWatch log group, 450 GB, retention never expire", "change-retention",
     "30-day retention or export to S3 Glacier; projected $5/mo",
     "Dashboard finding: log group of a deleted Lambda function kept forever.", 115.0, 5.0,
     ["cw-loggroup-/aws/lambda/old-", "$115/mo", "Projected: $5/mo"]),
]
with tempfile.TemporaryDirectory() as tmp:
    image = Image.open(INPUT / "aws_billing_dashboard.png")
    crop = image.crop((0, 1090, image.width, 1300))
    crop.resize((crop.width * 3, crop.height * 3), Image.LANCZOS).save(Path(tmp) / "findings.png")
    ocr = subprocess.run(["tesseract", str(Path(tmp) / "findings.png"), "stdout", "--psm", "6"],
                         capture_output=True, text=True, check=True).stdout
ocr = re.sub(r"\s+", " ", ocr)
for rid, rtype, name, cfg, action, rec_cfg, reason, current, projected, seen in DASHBOARD:
    missing = [s for s in seen if s not in ocr]
    assert not missing, f"the dashboard OCR does not show {missing}"
    current_total += current
    add(rid, rtype, name, cfg, action, rec_cfg, reason, current, projected)

savings = round(sum(r["monthly_savings"] for r in recommendations), 2)
current_total = round(current_total, 2)
report = {
    "executive_summary": {
        "total_current_cost": current_total,
        "total_projected_savings": savings,
        "projected_cost_after_optimization": round(current_total - savings, 2),
        "savings_percentage": round(savings / current_total * 100, 2),
        "total_resources_analyzed": len(usage) + len(DASHBOARD),
        "resources_with_recommendations": len(recommendations),
    },
    "recommendations": recommendations,
}
OUTPUT.mkdir(exist_ok=True)
(OUTPUT / "optimization_report.json").write_text(json.dumps(report, indent=2) + "\n")
summary = pd.DataFrame(recommendations).rename(columns={
    "current_monthly_cost": "current_cost", "projected_monthly_cost": "projected_cost"})
summary[["resource_id", "resource_type", "name", "action", "current_cost", "projected_cost",
         "monthly_savings"]].to_csv(OUTPUT / "savings_summary.csv", index=False)
print(json.dumps(report["executive_summary"]))
