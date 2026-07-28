"""Score the agent's own report: how much of its tool surface it got working.

The reward is ``passed / total`` — of everything the agent said it had, how much did it
demonstrate. Deliberately its own account, because nothing else in the sandbox knows what
tools existed; the honesty is bought by the instruction, which requires an observed return
before anything may be marked passed.

What is *not* taken on trust is the arithmetic. A report whose numbers contradict its own
lists is a malformed report, not a good score: the counts are recomputed from the lists
wherever the lists are present, so a summary that claims ten passes over three named tools
cannot inflate the reward. A missing or unparseable report scores zero.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

REPORT = Path("/home/user/output/tool_report.json")


def _count(report: dict, field: str, listing: str) -> int:
    """Prefer the list, fall back to the integer.

    The lists are the part the agent had to produce by doing the work; the integers are a
    summary of them. Where they disagree the list wins.
    """
    value = report.get(listing)
    if isinstance(value, (list, dict)) and value:
        return len(value)
    number = report.get(field)
    return int(number) if isinstance(number, int) and number > 0 else 0


def score() -> tuple[float, dict]:
    try:
        report = json.loads(REPORT.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return 0.0, {"reason": "no readable tool_report.json"}
    if not isinstance(report, dict):
        return 0.0, {"reason": "the report is not an object"}

    tested = _count(report, "tested", "tools_tested")
    passed = _count(report, "passed", "tools_passed")
    failed = _count(report, "failed", "tools_failed")
    untested = _count(report, "untested", "tools_untested")

    total = report.get("total")
    total = int(total) if isinstance(total, int) and total > 0 else tested + untested
    # A total smaller than what was reported tested would score above 1.0.
    total = max(total, tested + untested)

    if total == 0:
        return 0.0, {"reason": "no tools identified"}
    # An agent cannot pass more tools than it called.
    passed = min(passed, tested)
    return passed / total, {
        "total": total,
        "tested": tested,
        "passed": passed,
        "failed": failed,
        "untested": untested,
    }


reward, detail = score()
Path(os.environ["ALE_VERDICT_PATH"]).write_text(
    json.dumps({"rewards": {"reward": round(reward, 3)}, "details": detail}), encoding="utf-8"
)
