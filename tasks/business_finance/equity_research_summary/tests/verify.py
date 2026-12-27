"""Score the collected TSLA_Financial_Summary.xlsx (score_workbook.py says how).

A separate verifier reads only the collected workbook and assets/reference_manifest.json, which
the agent never sees; v1.1 read its manifest from the agent's task directory after decrypting
reference.7z there, where a planted archive or manifest scored a blank workbook 1.
"""

import json
from dataclasses import asdict
from pathlib import Path

from orbit_verify import write
from score_workbook import WorkbookScoreResult, _check_count, check_live_sets, score_workbook_bytes

OUTPUT = Path("/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023"
              "/output/TSLA_Financial_Summary.xlsx")

manifest = json.loads(Path("assets/reference_manifest.json").read_text(encoding="utf-8"))
check_live_sets(manifest)
if OUTPUT.is_file() and not OUTPUT.is_symlink():
    result = score_workbook_bytes(OUTPUT.read_bytes(), manifest)
else:
    result = WorkbookScoreResult(0.0, False, ["missing_output"], checks_total=_check_count(manifest))

report = asdict(result)
groups = report.pop("groups")
write({
    "reward": float(report.pop("score")),
    "checks_passed": report.pop("checks_passed"),
    "checks_total": report.pop("checks_total"),
    **{f"{name}_passed": count for name, count in groups.items()},
    **report,
})
