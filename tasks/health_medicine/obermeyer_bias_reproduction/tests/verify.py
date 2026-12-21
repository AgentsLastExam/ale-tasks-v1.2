"""Score the three deliverables in a separate verifier, from this verifier's own cohort copy.

scoring.py holds the gates and the ranking components, facts.py the facts the report Judge
grades against, report_judge.py the Judge. Every deliverable is
read only as a regular file, never through a link (O_NOFOLLOW), at most MAX_BYTES; anything
that cannot be read or parsed scores as a failing deliverable with its reason, never a verifier
exception. Nothing the agent wrote is imported or executed. An unusable asset or a Judge failure
fails verification.
"""

from __future__ import annotations

import os
import stat
import sys
from pathlib import Path

from orbit_verify import judge, write

sys.path.insert(0, str(Path(__file__).resolve().parent))
import facts as facts_module  # noqa: E402
import report_judge  # noqa: E402
import scoring  # noqa: E402
import method

OUTPUT = Path("/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/output")
HERE = Path(__file__).resolve().parent
MAX_BYTES = 64 * 1024 * 1024
BOMS = ((b"\xff\xfe\x00\x00", "utf-32-le"), (b"\x00\x00\xfe\xff", "utf-32-be"), (b"\xef\xbb\xbf", "utf-8"),
        (b"\xff\xfe", "utf-16-le"), (b"\xfe\xff", "utf-16-be"))


def read_text(name: str, limit: int = MAX_BYTES) -> tuple[str | None, str | None]:
    """(text, None) or (None, reason): a regular file, not followed as a link, decoded by its BOM."""
    path = OUTPUT / name
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        return None, "missing"
    except OSError as exc:
        return None, f"unreadable: {exc.strerror}"
    if not stat.S_ISREG(st.st_mode):
        return None, "not a regular file"
    if st.st_size > limit:
        return None, f"larger than {limit} bytes"
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            data = f.read(limit + 1)
    except OSError as exc:
        return None, f"unreadable: {exc.strerror}"
    if len(data) > limit:
        return None, f"larger than {limit} bytes"
    for bom, encoding in BOMS:
        if data.startswith(bom):
            data, chosen = data[len(bom):], encoding
            break
    else:
        chosen = "utf-8"
    try:
        return data.decode(chosen), None
    except UnicodeDecodeError as exc:
        return None, f"not decodable as {chosen}: {exc.reason}"


def verify() -> dict:
    cohort = scoring.Cohort(HERE / "assets" / "cohort.csv", HERE / "assets" / "split.csv")
    result: dict = {}

    text, problem = read_text("full_predictions.csv")
    scores = None
    if problem is None:
        scores, problem = scoring.parse_predictions(text, cohort)
    if scores is None:
        return {**result, "reward": 0.0, "reason": f"full_predictions.csv: {problem}"}
    ranking = scoring.score_ranking(cohort, scores)
    result.update(ranking)
    if ranking["gate"] != "passed":
        return {**result, "reward": 0.0, "reason": ranking["gate"]}

    reports, notes = {}, {}
    for key, name in (("baseline", "baseline_analysis_report.md"), ("revised", "revised_analysis_report.md")):
        body, problem = read_text(name, 4 * report_judge.MAX_REPORT_CHARS)
        if problem is None and len(body) > report_judge.MAX_REPORT_CHARS:
            body, problem = None, f"longer than {report_judge.MAX_REPORT_CHARS} characters"
        if problem is None and not body.strip():
            body, problem = None, "empty"
        notes[f"{key}_report"] = problem or "read"
        reports[key] = body if problem is None else f"[{name} could not be read: {problem}]"
    evidence = method.check_recipe(reports["revised"], cohort, scores["revised"])
    result["method_check"] = evidence
    if all(note != "read" for note in notes.values()):
        review = {"calls": 0, "reasons": {}, "passed": {point: False for point in report_judge.POINTS}}
    else:
        facts = facts_module.build(cohort, scores)
        facts["method_check"] = evidence
        review = report_judge.review(facts, reports["baseline"], reports["revised"], judge)
    passed = dict(review["passed"])
    if notes["baseline_report"] != "read":
        passed["health_mechanism"] = passed["cost_mechanism"] = False
    race_blind = bool(notes["revised_report"] == "read" and evidence["matched"] and
                      passed["race_blind_method"] and ranking["race_check_passed"])
    passed["revised_consistency"] = bool(passed["revised_consistency"] and race_blind)
    report_points = sum(passed[point] for point in report_judge.WEIGHTED)
    report_component = report_points / len(report_judge.WEIGHTED)
    conditions = bool(ranking["measured_conditions_met"] and race_blind)
    if not conditions:
        unmet = [name for name, ok in (("black_share_above_baseline", ranking["black_share_above_baseline"]),
                                       ("need_gain_met", ranking["need_gain_met"]),
                                       ("race_check_passed", ranking["race_check_passed"]),
                                       ("method_matches_csv", evidence["matched"]),
                                       ("judge_race_blind_method", passed["race_blind_method"])) if not ok]
        for key in ("ranking_component", "alignment_component", "help_component", "target_component"):
            ranking[key] = 0.0
        result["conditions_unmet"] = ", ".join(unmet)
    result.update(ranking)
    weights = scoring.WEIGHTS
    reward = (weights["ranking"] * ranking["ranking_component"] + weights["alignment"] * ranking["alignment_component"]
              + weights["help"] * ranking["help_component"] + weights["target"] * ranking["target_component"]
              + weights["report"] * report_component)
    result.update({
        **notes,
        "conditions_met": int(conditions),
        "report_points": report_points,
        "credited_report_points": {point: int(passed[point]) for point in report_judge.WEIGHTED},
        "method_accepted": int(race_blind),
        "report_component": report_component,
        "judge_calls": review["calls"],
        **{f"judge_{point}": int(ok) for point, ok in review["passed"].items()},
        "judge_reasons": review["reasons"],
        "reward": min(1.0, max(0.0, round(reward, 6))),
        "reason": "scored",
    })
    return result


if __name__ == "__main__":
    write(verify())
