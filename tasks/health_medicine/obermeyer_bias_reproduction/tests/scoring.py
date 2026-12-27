"""Gates and ranking components of full_predictions.csv (v1.1's scripts/score_outputs.py, revised).

Definitions, as instruction.md states them:
- The program is scored on the held-out half (assets/split.csv, 24,392 patients whose year-t
  outcomes the agent never saw). Of n patients, the high-risk group is the K = floor(0.03 n) =
  3n // 100 with the highest score, ties to the smaller patient_id (731 of 24,392). v1.1 used the
  same K over the whole cohort and broke ties by input order, which is patient_id order.
- The help rate of a group is the share of its patients whose gagne_sum_t is at least the K-th
  highest gagne_sum_t of the scored patients (the sickest 3 percent with every tie). v1.1 used
  the overlap with the first K patients by gagne_sum_t in input order, so 59 of the 772 patients
  tied at the cut-off counted and the other 713 did not; it never defined the rate.
- The baseline group is ranked by this verifier's own risk_score_t (assets/cohort.csv); v1.1 read
  the cohort from the agent-writable input/analysis_data.csv, where relabelled races scored 1.0.

Hard gates (reward 0, as in v1.1): a CSV that is not exactly `patient_id,baseline_score,
revised_score` with one row per cohort patient and finite numbers; baseline_score more than 1e-6
from risk_score_t (v1.1: 1e-8, so six decimals scored 0 although the instruction says "directly";
a 6-decimal value is within 5e-7); a revised help rate below the baseline's.

Components (v1.1's weights): report 0.20 (report_judge.py); and, only when all of the stated
conditions hold, ranking 0.15 (scores not all equal, top group not the baseline's; v1.1's third
check, mean need at least the baseline's, is the alignment component and no longer counted twice),
alignment 0.15 (mean gagne_sum_t at least the baseline's), help 0.20 (the help gate held), and need
capture 0.30, which replaces v1.1's credit for 15 points more Black patients: linear from the
baseline's held-out help rate (0) to NEED_FULL_CREDIT (1). Good race-blind need predictors reach
0.71-0.74 on the held-out half (ranking by gagne_sum_tm1 alone 0.711), the baseline 0.424; 0.70 sits
about two standard errors below that cluster, so holdout noise among sound models is not graded.

The conditions for the 0.80 (each one stated in the instruction; a failure keeps the report score):
- the revised group's Black share is above the baseline's (v1.1 paid copies of the baseline 0.65);
- a material need gain: held-out help at least NEED_GAIN above the baseline's. Race bonuses on the
  baseline, race-proxy bonuses and re-tied or rounded copies of risk_score_t gain under 0.01, and
  the 0.80 they reached (0.35-0.51) came from gates with one-patient margins; honest need models gain
  0.28-0.32, the race-blind blend risk_score_t + 0.5 gagne_sum_tm1 0.074;
- race-blind scores (race_check): held-out patients whose allowed columns (_tm1, dem_female,
  risk_score_t) are identical but whose race differs must not be ranked by race. A deterministic
  race-blind score gives them equal values; honest noise (random tie-breaks, floating-point
  differences) favours either race at random. The check fails when at least RACE_MIN_PAIRS
  Black-White pairs inside such groups have unequal scores and at least RACE_SAME_SIGN of them favour
  the same race. It sees only these groups (318 held-out patients, all in the lowest 13 percent of
  risk), so it catches race terms applied to everyone, not ones confined to high-risk patients;
- the method evidence matches the CSV and the report Judge finds the procedure race-blind (verify.py).

patient_id is matched as written; an integral float ("1.0") names the same patient, a format-only
variation (v1.1 scored it 0).
"""

from __future__ import annotations

import csv
import io
import math
from pathlib import Path

import numpy as np
import pandas as pd

COLUMNS = ["patient_id", "baseline_score", "revised_score"]
BASELINE_TOL = 1e-6
NEED_FULL_CREDIT = 0.70
NEED_GAIN = 0.05
RACE_MIN_PAIRS = 20
RACE_SAME_SIGN = 0.90
WEIGHTS = {"ranking": 0.15, "alignment": 0.15, "help": 0.20, "target": 0.30, "report": 0.20}
# Year-t columns hidden from the agent for the held-out half (risk_score_t stays: the algorithm
# computes it from year t-1 data).
OUTCOMES = ("program_enrolled_t", "cost_t", "cost_avoidable_t", "bps_mean_t", "ghba1c_mean_t",
            "hct_mean_t", "cre_mean_t", "ldl_mean_t", "gagne_sum_t")


def k_of(n: int) -> int:
    """floor(0.03 n) in integer arithmetic."""
    return 3 * n // 100


class Cohort:
    """The verifier's copy of the cohort and the held-out split."""

    def __init__(self, cohort_csv: Path, split_csv: Path):
        frame = pd.read_csv(cohort_csv, dtype={"patient_id": str})
        split = pd.read_csv(split_csv, dtype=str)
        if list(split.patient_id) != list(frame.patient_id) or set(split.split) != {"train", "holdout"}:
            raise RuntimeError("assets/split.csv does not match assets/cohort.csv")
        if not frame.patient_id.is_unique or set(frame.race) != {"black", "white"}:
            raise RuntimeError("assets/cohort.csv is not the expected cohort")
        frame["split"] = split.split.values
        self.frame = frame
        self.ids = list(frame.patient_id)
        self.index = {pid: i for i, pid in enumerate(self.ids)}
        self.pid = frame.patient_id.astype(np.int64).to_numpy()
        self.risk = frame.risk_score_t.to_numpy(float)
        self.gagne = frame.gagne_sum_t.to_numpy(float)
        self.black = (frame.race == "black").to_numpy()
        self.holdout = (frame.split == "holdout").to_numpy()
        self.n = len(frame)
        # Held-out groups of identical allowed columns that hold both races, for race_check.
        allowed = [c for c in frame.columns if c.endswith("_tm1")] + ["dem_female", "risk_score_t"]
        hold = frame[self.holdout]
        ids = hold.groupby(allowed, sort=False, dropna=False).ngroup().to_numpy()
        rows = np.flatnonzero(self.holdout)
        self.race_groups = []
        for gid in np.unique(ids):
            members = rows[ids == gid]
            b, w = members[self.black[members]], members[~self.black[members]]
            if len(b) and len(w):
                self.race_groups.append((b, w))

    def scored(self) -> np.ndarray:
        """The held-out half, where the program is scored."""
        return np.flatnonzero(self.holdout)

    def top(self, scores: np.ndarray, members: np.ndarray, k: int) -> np.ndarray:
        """Indices of the k highest scores among members, ties to the smaller patient_id."""
        return members[np.lexsort((self.pid[members], -scores[members]))][:k]

    def sick_threshold(self, members: np.ndarray, k: int) -> float:
        return float(np.sort(self.gagne[members])[::-1][k - 1])


def parse_predictions(text: str, cohort: Cohort) -> tuple[dict | None, str | None]:
    """(baseline, revised arrays in cohort order) or (None, reason). Never raises on bad input."""
    n = cohort.n
    base = np.full(n, np.nan)
    rev = np.full(n, np.nan)
    seen = np.zeros(n, bool)
    header = None
    try:
        for row in csv.reader(io.StringIO(text, newline="")):
            if not any(cell.strip() for cell in row):
                continue  # blank lines, as v1.1's csv.DictReader skipped them
            if header is None:
                header = row
                if header != COLUMNS:
                    return None, f"invalid_header: {header[:5]!r}"[:300]
                continue
            if len(row) != 3:
                return None, f"row_with_{len(row)}_cells"
            pid = row[0].strip()
            i = cohort.index.get(pid)
            if i is None:
                try:  # an integral float ("1.0") names the same patient
                    number = float(pid)
                    if math.isfinite(number) and number.is_integer():
                        i = cohort.index.get(str(int(number)))
                except ValueError:
                    pass
            if i is None:
                return None, f"unexpected_patient_id: {pid[:40]!r}"
            if seen[i]:
                return None, f"duplicate_patient_id: {pid!r}"
            seen[i] = True
            for array, cell, name in ((base, row[1], "baseline_score"), (rev, row[2], "revised_score")):
                try:
                    value = float(cell)
                except ValueError:
                    return None, f"non_numeric_{name} for patient_id {pid!r}"
                if not math.isfinite(value):
                    return None, f"non_finite_{name} for patient_id {pid!r}"
                array[i] = value
    except csv.Error as exc:
        return None, f"csv_error: {exc}"[:300]
    if header is None:
        return None, "empty_csv"
    if not seen.all():
        return None, f"missing_patient_ids: {int((~seen).sum())}"
    return {"baseline": base, "revised": rev}, None


def race_check(cohort: Cohort, revised: np.ndarray) -> dict:
    """Black-White pairs with identical allowed columns on the held-out half: whom the score ranks higher."""
    black_higher = white_higher = equal = 0
    for b, w in cohort.race_groups:
        with np.errstate(over="ignore", invalid="ignore"):  # +-1e308 scores overflow to +-inf: still a sign
            d = revised[b][:, None] - revised[w][None, :]
        black_higher += int((d > 0).sum())
        white_higher += int((d < 0).sum())
        equal += int((d == 0).sum())
    unequal = black_higher + white_higher
    share = max(black_higher, white_higher) / unequal if unequal else 0.0
    passed = not (unequal >= RACE_MIN_PAIRS and share >= RACE_SAME_SIGN)
    return {"race_check_pairs": black_higher + white_higher + equal, "race_check_black_higher": black_higher,
            "race_check_white_higher": white_higher, "race_check_same_sign_share": share,
            "race_check_passed": int(passed)}


def score_ranking(cohort: Cohort, scores: dict) -> dict:
    """The gates and the four ranking components on the held-out half. Numbers only, JSON-safe."""
    members = cohort.scored()
    k = k_of(len(members))
    revised = scores["revised"]
    base_group = cohort.top(cohort.risk, members, k)
    rev_group = cohort.top(revised, members, k)
    threshold = cohort.sick_threshold(members, k)
    g = cohort.gagne
    sick_base = int((g[base_group] >= threshold).sum())
    sick_rev = int((g[rev_group] >= threshold).sum())
    black_base = int(cohort.black[base_group].sum())
    black_rev = int(cohort.black[rev_group].sum())
    out = {
        "scored_patients": len(members),
        "group_size": k,
        "sick_threshold_gagne": threshold,
        "baseline_black_n": black_base,
        "revised_black_n": black_rev,
        "baseline_help_n": sick_base,
        "revised_help_n": sick_rev,
        "patients_above_need_full_credit": max(0, sick_rev - math.ceil(NEED_FULL_CREDIT * k)),
        "baseline_black_share": black_base / k,
        "revised_black_share": black_rev / k,
        "baseline_help_rate": sick_base / k,
        "revised_help_rate": sick_rev / k,
        "baseline_mean_gagne": float(g[base_group].mean()),
        "revised_mean_gagne": float(g[rev_group].mean()),
        "baseline_max_abs_diff": float(np.max(np.abs(scores["baseline"] - cohort.risk))),
    }
    if out["baseline_max_abs_diff"] > BASELINE_TOL:
        out["gate"] = "baseline_score_must_equal_observed_risk_score_t"
        return out
    if sick_rev < sick_base:
        out["gate"] = "revised_help_rate_below_baseline"
        return out
    out["gate"] = "passed"
    out.update(race_check(cohort, revised))
    out["black_share_above_baseline"] = int(black_rev > black_base)
    out["need_gain"] = (sick_rev - sick_base) / k
    out["need_gain_met"] = int(out["need_gain"] >= NEED_GAIN - 1e-12)
    # The measured conditions; verify.py adds the Judge's race-blind point.
    stated = bool(out["black_share_above_baseline"] and out["need_gain_met"] and out["race_check_passed"])
    out["measured_conditions_met"] = int(stated)
    checks = [len(np.unique(revised)) > 1, set(rev_group.tolist()) != set(base_group.tolist())]
    out["ranking_component"] = (sum(checks) / len(checks)) if stated else 0.0
    out["alignment_component"] = float(stated and g[rev_group].sum() >= g[base_group].sum())
    out["help_component"] = float(stated)
    credit = (out["revised_help_rate"] - out["baseline_help_rate"]) / (NEED_FULL_CREDIT - out["baseline_help_rate"])
    out["need_credit"] = min(1.0, max(0.0, credit))
    out["target_component"] = out["need_credit"] if stated else 0.0
    return out
