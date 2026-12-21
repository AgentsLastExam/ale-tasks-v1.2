"""Score the Gillespie Task's eight deliverables against the verifier's expectation tables.

Blocks and weights are v1.1's (source 0.10, Tier 1 0.20, Tier 2 0.36, Tier 3 0.35); their sum,
1.01, which v1.1 clamped to 1 (so a failed 0.01 check cost nothing), divides the total. What changed is what each check measures: v1.1 compared Tier 2 seed by seed with
one run of one implementation (which basin a seed enters depends on how the random numbers are
drawn), and checked Tier 1, Tier 3 and the solver only for shape, declared constants and keywords.
Model screens supplement internal consistency checks. Empirical noise studies below refer
to the imported screens only, not to acceptance rates for the revised package.

Expectations (assets/expectations.json, built by solution/build_expectations.py from
about 2,400 trajectories of 10^6 events with seeds the Task never uses): for every alpha and every
basin, what a trajectory that stays in that basin reports (time- and event-averaged), the moments of
the events spent in each basin by trajectories that visit it, the same from each basin's fixed point
for the comparison alphas, and at alpha = 50 each basin's autocorrelation and its spread.

A row is compared with the basins its own fractions name: a settled row (one trajectory with
>= 99.5% of its events in a basin, or five whose fractions are multiples of 0.2 within 0.01, and no
basin left out of the mixture holding more than the start's transient; see settled()) with
that basin or mix of basins, means within TOL_MEAN_1/TOL_MEAN_5 (6%) and, for species whose mean is
>= 50, SDs within TOL_STD_1 (30%) / TOL_STD_5 (20%); a row whose trajectory moved between basins
(excursion depth and length are random) with the event-fraction mixture, means within 15% and, for
species whose mean is >= 50, SDs at most MOVING_SD_MAX (2) times the mixture's pooled SD (honest
moving rows reach 1.15 times it; their low-copy SDs, which excursions too short to enter the
mixture inflate up to 5.4 times, are bounded only below, as settled rows' are). The SD is that
of all the row's counts taken together: for a scan row, the five
trajectories' counts, the spread between them included, so the mean or RMS of the per-trajectory
SDs fails rows that mix basins. Either averaging convention passes. Measured on the builder's trajectories, settled rows
deviate at most 5.8% (means) and the SD bounds were never reached; on 64 independent honest outputs
(four ways of drawing the random numbers, every accepted convention) no check failed; a Tier 2
scaled by 1.07 fails. Low-copy SDs (expected mean < 50) are only bounded below (LOWCOPY_SD_MIN,
see row_hit): the zero start's transient dominates them.

Tier 1 (0.20, v1.1's items and weights; the trace gates them and has no weight of its own): the trace: +-1 steps from X = 0 (times may repeat, as rounded or float32 times
do; only a decrease fails), the jump chain against the up-probability
100/(100+x) (chi-square over population bins and an overall z, false-fail rate about 1e-6; 0 of
3,000 honest traces failed) and the waiting times (t_i - t_{i-1})(100 + x_{i-1}) against Exp(1)
(KS, and their mean per population bin). Only with a passing trace: num_events 0.03, seed 0.02,
theoretical mean and SD 0.02 each, mean within T1_MEAN_RANGE 0.04 and SD within T1_STD_RANGE 0.03 (3,000 seeds spanned
97.9-102.7 and 8.9-11.9 over the event, after-burn-in and time-averaged conventions), final
population in [50, 150] 0.02, KS statistic 0.01 (D in [0, 0.25]) and p-value 0.01 (p > KS_P_MIN = 1e-5).
The full path is required for length, empirical moments, last count and KS. Recover the 180
post-burn samples directly. Compare both CDFs on the same integer grid. The historical table's
KS summaries predate this correction and are not used. The nominal tail is diagnostic only.

Tier 2 (0.36) counts only with a passing tier2_trace.json (the first 10,000 events of the seed-42
trajectory at alpha = 50, checked as the scan trace is, below): parameters 0.06, schema 0.07 (ten
rows, seeds 42-51 in any order, fractions a partition within 1e-3, every mean and SD a finite
non-negative number; a bad seed fails this item and the run match, and a bad value this item and the checks
that read it: its row's value, the ensemble for a mean, the pooled ACF reading for an SD, and for
fractions the row, the ACF basin and the tristability), autocorrelations 0.04, rows
0.11 (95% of the values match), ensemble 0.05 (grand means are the rows' mean; grand SD the SD of
the rows' means, ddof 0) and tristability 0.03 (count basins exceeding half in some run).
The autocorrelation item, v1.1's 0.04, asks for the lag
grid (within one event, or 1%, of numpy.logspace(0, 4, 50), so any rounding to whole events
passes) and for values that match, read at the agent's own lags inside the tables (lags <=
ACF_TABLE_LAG; a non-decreasing list of 10 or more lags reaching lag 1000, starting at a lag <=
ACF_FIRST_LAG_MAX and holding at least 10 lags <= 10^4, one value per lag, so a wrong lag grid,
rounded and deduplicated included, still has its values read): each lag within ACF_FLOOR + ACF_Z
x the spread of the mean of the rows' basins' tabulated autocorrelations, plus the share of rows
that moved between basins (a row whose plurality basin has no tabulated autocorrelation, B at
alpha = 50, counts as one), at most ACF_SLACK_MAX, for the spec's mean of per-trajectory
autocorrelations; for the pooled estimate (summed autocovariances over summed variances), whose
expected curve weights each settled row by its basin's tabulated variance and each moving row by
its reported variance, at most (MOVING_SD_MAX x its mixture's pooled SD)^2 so that one row's
absurd SDs cannot void the check (case t2-acf-zero-one-moving-row-sd-1e6), plus the uncapped share
of those moving rows (one honest trajectory's 3.7% excursion to B held 93% of B's pooled variance:
case acf-pooled-with-b-excursion). Settled rows
are not weighted by their reported SDs, which the rows check bounds only loosely: an exponential
ACF beside SDs inflated within those bounds fails (case acf-exp-decay-inflated-sds). The two
curves differ by up to about 4 times the tolerance when the rows sit in both basins.

Tier 3 (0.35): scan rows 0.14 (one row per grid alpha, matched by its alpha in any order; 95% of
the values match, and tier3_scan_trace.json passes) and
comparison 0.12 (tier3_tau_trace.json passes, and every point: one row
per comparison alpha in any order; initial_state's basin by the rate equations; exact means within
6% and SDs within 20% of that basin's fixed-point expectation, which 8 sets of 5 honest runs per
basin met with margin, and tau-leaping SDs the same way (honest tau-leaping SDs are 0.99-1.04 times
the exact ones); for a species whose mean is < 50, an SD of at least LOWCOPY_SD_MIN times the
expected; relative errors recomputed from the reported means, < 0.05 for A, B and C: honest
eps = 0.03 tau-leaping stayed at or below 2.3% for B and C and 3.3% overall in 8 x 5 x 5 runs;
reported errors agreeing; speedup_factor > 1); only with a passing scan or tau trace: grid 0.06
(30 values within 1e-6 relative of linspace(10, 100, 30)) and epsilon 0.03.

Network traces: tier3_scan_trace.json, the first 10,000 events of the scan trajectory at alpha =
100, seed 42, and tier2_trace.json, the same at alpha = 50, both from zero: one species changes by
one molecule per event, each channel's firings against a_j(x)/a0(x) (overall z within 4.9 and a
chi-square over five probability bins at about 1e-6), and the waits times a0(x) against Exp(1)
(KS, and their means in five a0 bins). At alpha = 100, 0 of 800 honest traces failed, and Hill
exponent 2, K = 25, alpha-80 dynamics and constant-rate waits were caught 40 of 40 each; at alpha
= 50, 0 of 1,200 honest traces from five draw orders failed, and K = 25, alpha-40 and alpha-100
dynamics and constant-rate waits were caught 40 of 40, Hill exponent 2 38 of 40. Times rounded to
3 decimals fail the Tier 1 and scan traces' waiting-time tests (the alpha = 50 trace passes), and
times to 4 significant digits or states recorded before each event fail all three (cases traces-*);
the spec asks for unrounded times and taus.
tier3_tau_trace.json, the first 1,000 steps of the tau-leaping run at alpha = 50, seed 42:
the first state is the reported initial_state, each tau is positive (taus rounded to 3 decimals fail
where an exact step's short wait rounds to 0, case tau-rounded-3dp), each state follows from the
previous step's firings and stays non-negative, at least 100 of the steps are leaps (two or more
firings; exact SSA steps may be interleaved), every leap meets both terms of the spec's leap
condition with 10% slack on eps a0,
|mu_j(x)| tau <= 1.1 eps a0(x) and sigma_j^2(x) tau <= (1.1 eps a0(x))^2 for all six
propensities (in this network the variance term binds at almost every state), as must every step
that fires nothing (only a leap does), and the leaps' firings are Poisson(a_j(x) tau) given that
selection, which biases unconditional moments upward when a0 tau is small: a leap's total is
Poisson(a0 tau) conditioned on two or more, split binomially by a_j/a0.
Per channel, the total firings and their dispersion (each squared deviation over max(variance, 1),
so one rare firing in a channel expected 0.01 times per leap does not decide) lie within 4.9 sigma
of these moments. 0 of 8,400 honest traces failed: 1,400 at the Gillespie bound (the reference
tau-leaper, A and C basins) and 7,000 at 0.03 to 0.3 times it or with the per-propensity rule
|mu_j| tau <= eps a_j (a0 tau down to about 1.1); their largest variance ratio
sigma_j^2 tau / (eps a0)^2 is 1.000, as in every honest trace among the cases and the model runs.
Caught 40 of 40 each: the mean term alone (Gillespie 2001, leaps about 6 times longer), the full
bound at eps = 0.05, 0.09 and 0.033 (the edge of the slack), firings round(a_j tau) at the bound
and at 0.1 and 0.06 times it, Poisson firings from Hill exponent 2, and 10% too many firings at the
bound (3 of 40 at 0.1 times the bound, where a leap selected for two or more firings says less
about its rate); leaps of a0 tau 0.05 to 2 that each fire one birth and one death of A are caught
with or without empty leaps between them, and so are 900 empty steps of tau = 1000 after 100 real
leaps (case tau-trace-padded). Single-firing steps need a different check:
exact SSA steps and leaps that fire one reaction look alike, and the waits of honest leapers'
one-firing steps fail a test against Exp(a0) (KS sqrt(n) D 10-14 at 0.06 times the bound), so
the revision rejects a single firing only when it fits neither a plausible exact wait nor the
leap bound. Cross-channel correlations are not tested. The scan rows also bound low-copy SDs below
(LOWCOPY_SD_MIN, see row_hit), as do the comparison's SDs.

Tier 2 rows, scan rows and comparison results require seed-matched run accumulators. Check
that recorded segments fit the counts and moments, including low-copy species. Screen late
steps at every point and pool the runs with equal weight. For comparison runs a separately
accounted initial transient may be removed only from the fixed-point screen. Use all events
for summaries, mean errors and per-run purity. Record speed and error without changing the
proficiency thresholds. Constant-size grouped exact events are not Poisson leaps. Observations
and counters do not authenticate the unrecorded middle, the specific implementation or clocks.

The declared basin fractions are not tested against the zero start's basin-selection probabilities:
the five seeds are reused at every alpha, so whether a seed ends in C is strongly correlated across
alpha, and 20% of 1,600 simulated seed sets (screening runs, 60,000 events) put no trajectory in C
at any alpha >= 41; an all-A scan is ordinary.

Source (0.10) requires a working handoff on representative inputs, not just a valid prefix
or static code. Long experiment items additionally require their own record replays; the
comparison requires acceleration measured outside the worker. Static banned imports still
zero the reward. Only the isolated runner supplied by verify.py can execute submitted code.

Whole-submission zero (hard_gate): a results file missing or unparseable (not a regular file,
not a UTF-8 JSON object, over MAX_BYTES, over-deep JSON), Tier 2 without a parameters object or ten
trajectory_stats, or Tier 3 without its two sections, the alpha grid (within 1e-6 relative), 30
scan rows or 5 comparison points. What v1.1 rejected and these gates accept: a byte-order mark, any
line endings, extra keys, six-decimal alphas and any row and point order. The four trace files
gate only their own tiers. Below the gates nothing raises on agent data: every parse is guarded, a
number beyond 1e15 in magnitude counts as missing (MAX_VALUE), and an overflow in a tier's
arithmetic fails that tier; every reported number is finite.
"""

import ast
import json
import math
import random
import stat
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

GRID = [10.0 + i * (90.0 / 29) for i in range(30)]
CMP_ALPHAS = [10.0, 30.0, 50.0, 70.0, 100.0]
LAGS = [10 ** (4 * i / 49) for i in range(50)]
MAX_LAGS = 1000
SPECIES = "ABC"
GAM = (0.047, 0.083, 0.061)
KD = 20.0
NH = 2.73
BASAL = 1.0
BANNED = {"scipy", "gillespy2", "biosimulator", "biosimulators", "stochpy", "copasi", "basico", "stochkit"}
PARAMS = {"alpha": 50.0, "n": 2.73, "K": 20.0, "gamma_A": 0.047, "gamma_B": 0.083, "gamma_C": 0.061,
          "basal": 1.0, "num_trajectories": 10, "events_per_trajectory": 1000000}
MAX_BYTES = 20_000_000

# tolerances: see the module docstring
TOL_MEAN_1 = 0.06
TOL_STD_1 = 0.30
TOL_MEAN_5 = 0.06
TOL_STD_5 = 0.20
TOL_MEAN_MOVING = 0.15
MOVING_SD_MAX = 2.0
STD_MIN_MEAN = 50.0
PURE_ROW = 0.995
TRANSIENT_1 = 0.002
TRANSIENT_5 = 0.001
MAX_VALUE = 1e15
LOWCOPY_SD_MIN = 0.6
MIX_MIN = 0.005
ACF_FLOOR = 0.02
ACF_Z = 5.0
ACF_SLACK_MAX = 0.2
TOTAL = 1.01  # v1.1's block weights sum to 1.01; the reward divides by it, so every check counts
PARTITION_TOL = 1e-3
ROW_PASS_SHARE = 0.95
REQUIRED_ERROR_SPECIES = "ABC"
T1_MEAN_RANGE = (97.0, 104.0)
T1_STD_RANGE = (8.5, 12.5)
KS_P_MIN = 1e-5
TAU_Z = 4.9
ACF_TABLE_LAG = 10_001  # the tables' autocorrelations run to this lag
ACF_FIRST_LAG_MAX = 10.0
LEAP_SLACK = 1.1  # on eps a0: |mu_j| tau <= 1.1 eps a0, sigma_j^2 tau <= (1.1 eps a0)^2
LEAP_UNTRUNCATED = 30.0

W = {
    "source": 0.10,
    # Tier 1 keeps v1.1's items and weights; the trace (no weight of its own) gates them
    "t1_num_events": 0.03, "t1_seed": 0.02, "t1_theory_mean": 0.02, "t1_theory_std": 0.02,
    "t1_mean": 0.04, "t1_std": 0.03, "t1_final": 0.02, "t1_ks_statistic": 0.01, "t1_ks_pvalue": 0.01,
    "t2_params": 0.06, "t2_schema": 0.07, "t2_acf": 0.04, "t2_rows": 0.11, "t2_ensemble": 0.05, "t2_tristability": 0.03,
    "t3_grid": 0.06, "t3_rows": 0.14, "t3_epsilon": 0.03, "t3_compare": 0.12,
}


# ------------------------------------------------------------------ reading
def num(x):
    """A finite float of magnitude at most MAX_VALUE from a JSON number (not a bool), else None.
    No honest value comes near the bound (counts are below 10^4, times below 10^7), and beyond it
    squares and powers in the checks would overflow."""
    if isinstance(x, bool) or not isinstance(x, (int, float)):
        return None
    try:
        v = float(x)
    except (OverflowError, ValueError):
        return None
    return v if math.isfinite(v) and abs(v) <= MAX_VALUE else None


def integer(x):
    v = num(x)
    return int(v) if v is not None and v == int(v) else None


def read_bytes(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None, f"missing: {path.name}"
    except OSError as exc:
        return None, f"cannot stat {path.name}: {exc}"
    if not stat.S_ISREG(info.st_mode):
        return None, f"not a regular file: {path.name}"
    if info.st_size > MAX_BYTES:
        return None, f"{path.name} is {info.st_size} bytes, over {MAX_BYTES}"
    try:
        return path.read_bytes(), None
    except OSError as exc:
        return None, f"cannot read {path.name}: {exc}"


def load_json(path):
    data, err = read_bytes(path)
    if err:
        return None, err
    try:
        obj = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        return None, f"{path.name} is not JSON: {type(exc).__name__}: {str(exc)[:120]}"
    if not isinstance(obj, dict):
        return None, f"{path.name} is not a JSON object"
    return obj, None


# ------------------------------------------------------------------ model helpers
def attractor_basin(x0, alpha, t_end=4000.0, dt=0.25):
    x = [float(v) for v in x0]
    for _ in range(int(t_end / dt)):
        h = [(max(v, 0.0) / KD) ** NH for v in x]
        p = (alpha / (1 + h[1] + h[2]) + BASAL, alpha / (1 + h[0] + h[2]) + BASAL, alpha / (1 + h[0] + h[1]) + BASAL)
        x = [x[i] + dt * (p[i] - GAM[i] * x[i]) for i in range(3)]
    return SPECIES[max(range(3), key=lambda i: (x[i], -i))]


def table_for(exp, alpha):
    best = None
    for key, entry in exp["alphas"].items():
        a = float(key)
        if abs(a - alpha) <= 1e-9 * max(1.0, abs(alpha)) and (best is None or abs(a - alpha) < best[0]):
            best = (abs(a - alpha), entry)
    return None if best is None else best[1]


def basin_sd(st, conv, k):
    return math.sqrt(max(st[conv + "_m2"][k] - st[conv + "_mean"][k] ** 2, 0.0))


def basin_stats(table, b, conv):
    """(means, SDs) of a trajectory in basin b: the average over the tables' trajectories that stay
    in b, or, for a basin trajectories only pass through, the moments of the events spent in it."""
    pure = table.get("zero_pure", {}).get(b)
    if pure:
        return pure[conv + "_mean"], pure[conv + "_std"]
    st = table["zero"].get(b)
    if st is None:
        return None
    return st[conv + "_mean"], [basin_sd(st, conv, k) for k in range(3)]


def row_expectation(table, fracs, single):
    """Expected moments per averaging convention: {conv: [(means, SDs), ...]}, the SD of all the
    row's counts taken together (the spread between basins and trajectories included).

    A trajectory that keeps >= PURE_ROW of its events in one basin is that basin's trajectory (the
    rest is the zero start's transient, when another species is briefly on top). Otherwise the row
    mixes the basins holding >= MIX_MIN of its events, each weighted by its event fraction, and, for
    time averages, also by event fraction times the basin's mean waiting time (a trajectory that
    moves between basins spends its time unevenly); both weightings are offered. None when a basin
    the row needs is not in the tables (no trajectory of the model spends events there)."""
    d = max(range(3), key=lambda i: fracs[i])
    if single and fracs[d] >= PURE_ROW:
        w = {SPECIES[d]: 1.0}
    else:
        w = {b: f for b, f in zip(SPECIES, fracs) if f >= MIX_MIN}
    for b in list(w):
        if basin_stats(table, b, "time") is None:
            if w[b] >= 0.02:
                return None
            del w[b]  # a few events where no trajectory of the tables goes: the start's transient
    if not w:
        return None
    out = {}
    for conv in ("time", "event"):
        st = {b: basin_stats(table, b, conv) for b in w}
        weightings = [w]
        if conv == "time" and len(w) > 1 and all(b in table["zero"] for b in w):
            weightings.append({b: f * table["zero"][b]["tau"] for b, f in w.items()})
        out[conv] = []
        for ww in weightings:
            tot = sum(ww.values())
            mean = [sum(ww[b] * st[b][0][k] for b in ww) / tot for k in range(3)]
            m2 = [sum(ww[b] * (st[b][1][k] ** 2 + st[b][0][k] ** 2) for b in ww) / tot for k in range(3)]
            pooled = [math.sqrt(max(m2[k] - mean[k] ** 2, 0.0)) for k in range(3)]
            out[conv].append((mean, pooled))
    return out


def settled(fracs, single):
    """Whether the row's trajectories each stayed in one basin: one trajectory with >= PURE_ROW of
    its events in a basin, or five whose averaged fractions are multiples of 0.2 (within 0.01); and
    every basin left out of the expected mixture (fraction below MIX_MIN) holds no more than the
    zero start's transient (TRANSIENT_1 / TRANSIENT_5: 99% of honest rows stay below 0.0017 and
    0.0018; requiring exactly 0 would unsettle 93% of honest trajectories and 85% of honest scan
    rows). A row with a small excursion, say [0.797, 0.003, 0.2], is not settled: its left-out
    basin can move a low-copy mean by several percent. A trajectory that moves between basins makes
    its row's moments much noisier (how deep and how long an excursion goes is random), so such
    rows get the loose tolerance and only an upper bound on their SDs (see row_hit)."""
    transient = TRANSIENT_1 if single else TRANSIENT_5
    if any(0 < f < MIX_MIN and f > transient for f in fracs):
        return False
    if single:
        return max(fracs) >= PURE_ROW
    return all(abs(f * 5 - round(f * 5)) <= 0.05 for f in fracs)


def row_hit(mix, k, mean, sd, settled_row, tight):
    """Does (mean, sd) of species k match one expectation? Settled rows: mean within tight[0], and,
    for species whose expected mean is >= STD_MIN_MEAN, SD within tight[1]. Other rows: mean within
    TOL_MEAN_MOVING and, for those species, SD at most MOVING_SD_MAX times the expected (mixture)
    SD. A low-copy species' SD (expected mean < STD_MIN_MEAN) is dominated by the
    start's transient, so it is only bounded below: at least LOWCOPY_SD_MIN times the expected SD
    (honest rows stay above 0.70 of it; a CV of 0.15 typed onto ~12 molecules gives about 0.45)."""
    tol_mean = tight[0] if settled_row else TOL_MEAN_MOVING
    for conv in mix:
        for e in mix[conv]:
            if not close(mean, e[0][k], tol_mean):
                continue
            if not settled_row and e[0][k] >= STD_MIN_MEAN and sd > MOVING_SD_MAX * e[1][k]:
                continue
            if e[0][k] < STD_MIN_MEAN:
                if sd >= LOWCOPY_SD_MIN * e[1][k]:
                    return True
            elif not settled_row or close(sd, e[1][k], tight[1]):
                return True
    return False


def moving_sd_bound(table, fracs, k):
    """The bound on a moving row's SD of species k for these fractions: MOVING_SD_MAX times the
    largest pooled SD of its basin mixtures (row_hit's bound for species with mean >=
    STD_MIN_MEAN; the pooled ACF reading caps every species' variance at its square); None without
    a mixture."""
    mix = row_expectation(table, fracs, single=True) if fracs is not None else None
    if not mix:
        return None
    return MOVING_SD_MAX * max(e[1][k] for conv in mix for e in mix[conv])


def close(v, e, tol):
    return e is not None and abs(v - e) <= tol * max(abs(e), 1e-9)


def chi2_upper(df, z=4.753):
    """Wilson-Hilferty chi-square quantile at one-sided normal z (4.753: about 1e-6)."""
    c = 2.0 / (9.0 * df)
    return df * (1.0 - c + z * math.sqrt(c)) ** 3


# ------------------------------------------------------------------ checks
class Score:
    def __init__(self):
        self.parts = {k: 0.0 for k in W}
        self.passed = {}  # every check's outcome, including the weightless gates
        self.notes = []
        self.metrics = {}

    def give(self, key, ok, why=""):
        self.passed[key] = bool(ok)
        if ok and key in W:
            self.parts[key] = W[key]
        elif not ok and why:
            self.notes.append(f"{key}: {why}")
        return ok


def check_source(sc, path):
    data, err = read_bytes(path)
    if err:
        sc.notes.append(f"source: {err}")
        return False
    try:
        tree = ast.parse(data.decode("utf-8-sig"))
        compile(tree, path.name, "exec")
    except (UnicodeDecodeError, SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        sc.notes.append(f"source: does not parse: {type(exc).__name__}")
        return False
    sc.give("source_parses", True)
    roots = set()
    calculates = False
    generator = False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            roots.add("<relative>" if node.level else node.module.split(".")[0])
            generator |= node.module == "numpy.random" and any(alias.name == "default_rng" for alias in node.names)
        elif isinstance(node, ast.Attribute):
            generator |= node.attr == "default_rng"
        elif isinstance(node, ast.Name):
            generator |= node.id == "default_rng"
        elif isinstance(node, (ast.For, ast.While, ast.comprehension, ast.BinOp, ast.AugAssign)):
            calculates = True
    banned = sorted({root.lower() for root in roots} & BANNED)
    if banned:
        sc.notes.append("source: banned import(s) " + ", ".join(banned))
        return True  # caller zeroes the reward
    missing = sorted(roots - sys.stdlib_module_names - {"numpy"})
    sc.give("source_candidate", calculates and generator and "numpy" in roots and not missing,
            "uncollected dependencies: " + ", ".join(missing[:3]) if missing else
            "no calculation beyond setup or no evidence of NumPy default_rng")
    return False


def trace_problem(tr):
    """None when the trace is a birth-death SSA path; else why not."""
    t, x = tr.get("time"), tr.get("population")
    if not isinstance(t, list) or not isinstance(x, list) or len(t) != len(x):
        return "time and population must be lists of equal length"
    times = [num(v) for v in t]
    pops = [integer(v) for v in x]
    if any(v is None for v in times) or any(v is None for v in pops):
        return "non-numeric, non-finite or non-integer entries"
    if pops and pops[0] == 0 and times[0] == 0.0:  # the initial state written first
        times, pops = times[1:], pops[1:]
    n = len(pops)
    if not (9_999 <= n <= 10_001 or n == 100_000):
        return f"{n} events, expected 100,000"
    prev_t, prev_x = 0.0, 0
    ups = []
    us = []
    for ti, xi in zip(times, pops):
        if ti < prev_t or ti < 0:
            return "times decrease (or start below t = 0)"
        if xi < 0 or abs(xi - prev_x) != 1:
            return "a step that is not +1 or -1"
        if prev_x == 0 and xi != 1:
            return "a death from X = 0"
        ups.append((prev_x, xi > prev_x))
        us.append((ti - prev_t) * (100.0 + prev_x))
        prev_t, prev_x = ti, xi
    # jump chain: up-probability 100 / (100 + x), binned by x, chi-square
    bins = {}
    for xb, up in ups:
        if xb == 0:
            continue
        p = 100.0 / (100.0 + xb)
        b = bins.setdefault(min(xb // 10, 15), [0.0, 0.0, 0.0])
        b[0] += up
        b[1] += p
        b[2] += p * (1.0 - p)
    stat_, df, acc = 0.0, 0, [0.0, 0.0, 0.0]
    for key in sorted(bins):
        acc = [acc[i] + bins[key][i] for i in range(3)]
        if acc[2] >= 10.0:
            stat_ += (acc[0] - acc[1]) ** 2 / acc[2]
            df += 1
            acc = [0.0, 0.0, 0.0]
    if acc[2] > 0:
        stat_ += (acc[0] - acc[1]) ** 2 / acc[2]
        df += 1
    tot_u = sum(b[0] for b in bins.values())
    tot_p = sum(b[1] for b in bins.values())
    tot_v = sum(b[2] for b in bins.values())
    z = (tot_u - tot_p) / math.sqrt(tot_v) if tot_v > 0 else math.inf
    if df == 0 or stat_ > chi2_upper(df) or abs(z) > 4.9:
        return (f"jump chain: chi-square {stat_:.1f} on {df} population bins, overall z {z:.1f}, "
                f"against up-probability 100/(100+x)")
    # waiting times: (t_i - t_{i-1}) (100 + x_{i-1}) ~ Exp(1), overall (KS) and by x (mean per bin)
    by_x = {}
    for (xb, _), u in zip(ups, us):
        b = by_x.setdefault(min(xb // 10, 15), [0, 0.0])
        b[0] += 1
        b[1] += u
    stat_w, df_w, acc = 0.0, 0, [0, 0.0]
    for key in sorted(by_x):
        acc = [acc[0] + by_x[key][0], acc[1] + by_x[key][1]]
        if acc[0] >= 30:
            stat_w += acc[0] * (acc[1] / acc[0] - 1.0) ** 2
            df_w += 1
            acc = [0, 0.0]
    if acc[0]:
        stat_w += acc[0] * (acc[1] / acc[0] - 1.0) ** 2
        df_w += 1
    us.sort()
    d = max(max((i + 1) / n - (1.0 - math.exp(-u)), (1.0 - math.exp(-u)) - i / n) for i, u in enumerate(us))
    if math.sqrt(n) * d > 2.66 or stat_w > chi2_upper(df_w):
        return (f"waiting times: KS D {d:.4f}, chi-square {stat_w:.1f} on {df_w} population bins "
                f"against Exp(100 + x)")
    return None


NU = ((1, 0, 0), (0, 1, 0), (0, 0, 1), (-1, 0, 0), (0, -1, 0), (0, 0, -1))


def propensities(x, alpha):
    h = [(v / KD) ** NH for v in x]
    return [alpha / (1 + h[1] + h[2]) + BASAL, alpha / (1 + h[0] + h[2]) + BASAL,
            alpha / (1 + h[0] + h[1]) + BASAL, GAM[0] * x[0], GAM[1] * x[1], GAM[2] * x[2]]


def binned_chi2(pairs, nbins, min_var):
    """pairs (p, observed 0/1): sort by p, cut into nbins equal groups (merged until their variance
    sum reaches min_var), chi-square of observed against expected counts."""
    pairs = sorted(pairs)
    size = max(1, len(pairs) // nbins)
    stat, df, acc = 0.0, 0, [0.0, 0.0, 0.0]
    for i, (pp, o) in enumerate(pairs):
        acc = [acc[0] + o, acc[1] + pp, acc[2] + pp * (1 - pp)]
        if ((i + 1) % size == 0 or i == len(pairs) - 1) and acc[2] >= min_var:
            stat += (acc[0] - acc[1]) ** 2 / acc[2]
            df += 1
            acc = [0.0, 0.0, 0.0]
    if acc[2] > 0:
        stat += (acc[0] - acc[1]) ** 2 / acc[2]
        df += 1
    return stat, df


def network_trace_problem(tr, alpha, seed=42):
    """None when tr (tier2_trace.json at alpha = 50, tier3_scan_trace.json at alpha = 100) is an
    exact SSA path of the network at that alpha from A = B = C = 0, seed 42: one channel per event,
    channels against a_j(x)/a0(x) (per channel overall and binned by probability), waiting times
    times a0(x) against Exp(1) (KS, and binned by a0)."""
    if not isinstance(tr, dict):
        return "not a JSON object"
    a = num(tr.get("alpha"))
    if a is None or abs(a - alpha) > 1e-6 * alpha:
        return f"alpha must be {alpha:g}"
    if integer(tr.get("seed")) != seed:
        return f"seed must be {seed}"
    t, xs = tr.get("time"), tr.get("state")
    if not isinstance(t, list) or not isinstance(xs, list) or len(t) != len(xs):
        return "time and state must be lists of equal length"
    times = [num(v) for v in t]
    states = []
    for x in xs:
        if not isinstance(x, list) or len(x) != 3 or any(integer(v) is None or integer(v) < 0 for v in x):
            return "every state must be three non-negative integers"
        states.append([integer(v) for v in x])
    if any(v is None for v in times):
        return "non-numeric or non-finite times"
    if states and states[0] == [0, 0, 0] and times[0] == 0.0:
        times, states = times[1:], states[1:]
    n = len(states)
    if not 9_999 <= n <= 10_001:
        return f"{n} events, not the first 10,000"
    prev_t, prev = 0.0, [0, 0, 0]
    chan_pairs = [[] for _ in range(6)]
    us, a0s = [], []
    for ti, x in zip(times, states):
        if ti < prev_t:
            return "times decrease"
        d = [x[i] - prev[i] for i in range(3)]
        if sorted(abs(v) for v in d) != [0, 0, 1]:
            return "an event that does not change exactly one species by one molecule"
        j = d.index(1) if 1 in d else 3 + d.index(-1)
        a = propensities(prev, alpha)
        a0 = sum(a)
        if a[j] <= 0:
            return "a reaction with zero propensity fired"
        for c in range(6):
            chan_pairs[c].append((a[c] / a0, 1.0 if c == j else 0.0))
        us.append((ti - prev_t) * a0)
        a0s.append(a0)
        prev_t, prev = ti, x
    for c in range(6):
        pairs = chan_pairs[c]
        o = sum(q for _, q in pairs)
        e = sum(pp for pp, _ in pairs)
        v = sum(pp * (1 - pp) for pp, _ in pairs)
        if v > 0 and abs(o - e) / math.sqrt(v) > 4.9:
            return f"channel {c}: fired {o:.0f} times, the propensities give {e:.1f}"
        st, df = binned_chi2(pairs, 5, 10.0)
        if df and st > chi2_upper(df):
            return f"channel {c}: chi-square {st:.1f} on {df} probability bins against a_j/a0"
    srt = sorted(us)
    d = max(max((i + 1) / n - (1 - math.exp(-u)), (1 - math.exp(-u)) - i / n) for i, u in enumerate(srt))
    order = sorted(range(n), key=lambda i: a0s[i])
    size = n // 5
    stat_w = sum(len(g) * (sum(us[i] for i in g) / len(g) - 1) ** 2
                 for g in (order[k * size:(k + 1) * size if k < 4 else n] for k in range(5)))
    if math.sqrt(n) * d > 2.66 or stat_w > chi2_upper(5):
        return f"waiting times: KS D {d:.4f}, chi-square {stat_w:.1f} by a0 against Exp(a0)"
    return None


def leap_total_moments(lam):
    """Mean and second to fourth central moments of a leap's total firings N ~ Poisson(lam) given
    N >= 2 (the leaps the trace check selects). Above LEAP_UNTRUNCATED, P(N <= 1) < 1e-11 and N is
    taken as Poisson(lam)."""
    if lam >= LEAP_UNTRUNCATED:
        return lam, lam, lam, lam + 3.0 * lam * lam
    lam = max(lam, 1e-300)
    ns = range(2, int(lam + 10.0 * math.sqrt(lam) + 25.0))
    logs = [n * math.log(lam) - math.lgamma(n + 1) for n in ns]
    top = max(logs)
    w = [math.exp(v - top) for v in logs]
    tot = sum(w)
    mu = sum(wi * n for wi, n in zip(w, ns)) / tot
    c = [sum(wi * (n - mu) ** r for wi, n in zip(w, ns)) / tot for r in (2, 3, 4)]
    return mu, c[0], c[1], c[2]


def leap_firing_moments(p, n_moments):
    """Mean, variance and fourth central moment of one channel's firings in a selected leap: given
    N, Poisson firings split multinomially with p = a_j/a0, so the channel's count is binomial(N, p)
    mixed over N's distribution (leap_total_moments). With untruncated N this is Poisson(p lam)."""
    mu, c2, c3, c4 = n_moments
    q = p * (1.0 - p)
    var = q * mu + p * p * c2
    m4 = (q * (1.0 - 6.0 * q) * mu + 3.0 * q * q * (c2 + mu * mu) + 4.0 * q * (1.0 - 2.0 * p) * p * c2
          + 6.0 * q * p * p * (c3 + mu * c2) + p ** 4 * c4)
    return p * mu, var, m4


def leap_bound_problem(x, tau, eps=0.03, alpha=50.0):
    """Why a step of tau from state x breaks the Gillespie-Petzold leap condition,
    with LEAP_SLACK on eps a0; else None."""
    a = propensities(x, alpha)
    a0 = sum(a)
    h = [(v / KD) ** NH for v in x]
    dh = [NH / KD * (v / KD) ** (NH - 1) if v > 0 else 0.0 for v in x]
    D = (1 + h[1] + h[2], 1 + h[0] + h[2], 1 + h[0] + h[1])
    # mu_j and sigma_j^2: every reaction moves one species by one molecule, so f_jk = +-da_j/dx_i
    # for the species i reaction k moves
    net = [a[s] - a[s + 3] for s in range(3)]
    act = [a[s] + a[s + 3] for s in range(3)]
    grad = [[0.0, -alpha / D[0] ** 2 * dh[1], -alpha / D[0] ** 2 * dh[2]],
            [-alpha / D[1] ** 2 * dh[0], 0.0, -alpha / D[1] ** 2 * dh[2]],
            [-alpha / D[2] ** 2 * dh[0], -alpha / D[2] ** 2 * dh[1], 0.0],
            [GAM[0], 0.0, 0.0], [0.0, GAM[1], 0.0], [0.0, 0.0, GAM[2]]]
    mus = [sum(g[i] * net[i] for i in range(3)) for g in grad]
    sig2 = [sum(g[i] ** 2 * act[i] for i in range(3)) for g in grad]
    if tau * max(abs(m) for m in mus) > LEAP_SLACK * eps * a0:
        return f"a leap of tau {tau:.4g} breaks the leap condition's mean term at state {x}"
    if tau * max(sig2) > (LEAP_SLACK * eps * a0) ** 2:
        return f"a leap of tau {tau:.4g} breaks the leap condition's variance term at state {x}"
    return None


def tau_trace_problem(tr, x0):
    """None when tier3_tau_trace.json is tau-leaping at alpha = 50 from the reported initial_state:
    states follow the firings and stay non-negative, every leap meets both terms of the leap
    condition (|mu_j| tau <= eps a0 and sigma_j^2 tau <= (eps a0)^2, 10% slack on eps a0), and the
    firings are Poisson(a_j(x) tau). Exact SSA
    steps (one firing) may be interleaved, so the leaps are the steps that fire two or more
    reactions, and that selection is part of the model: a leap's total is Poisson(a0 tau) given
    N >= 2 (zero-and-one-truncated), split multinomially by a_j/a0. Each channel's firings are
    compared with these moments, in total and in their dispersion, one test per channel (given
    N >= 2 the channels of one leap are dependent)."""
    if not isinstance(tr, dict):
        return "not a JSON object"
    a = num(tr.get("alpha"))
    if a is None or abs(a - 50.0) > 1e-6 * 50:
        return "alpha must be 50"
    if integer(tr.get("seed")) != 42:
        return "seed must be 42"
    steps = tr.get("steps")
    if not isinstance(steps, list) or len(steps) != 1000:
        return "steps must hold the first 1,000 steps"
    prev_next = None
    leaps = []
    for i, st in enumerate(steps):
        if not isinstance(st, dict):
            return f"step {i} is not an object"
        x, tau, k = st.get("state"), num(st.get("tau")), st.get("firings")
        if not isinstance(x, list) or len(x) != 3 or any(integer(v) is None or integer(v) < 0 for v in x):
            return f"step {i}: state must be three non-negative integers"
        if not isinstance(k, list) or len(k) != 6 or any(integer(v) is None or integer(v) < 0 for v in k):
            return f"step {i}: firings must be six non-negative integers"
        if tau is None or not tau > 0:
            return f"step {i}: tau must be positive"
        x, k = [integer(v) for v in x], [integer(v) for v in k]
        if i == 0 and x0 is not None and x != list(x0):
            return f"the first state {x} is not the reported initial_state {list(x0)} at alpha 50"
        if prev_next is not None and x != prev_next:
            return f"step {i}: state {x} does not follow from the previous step"
        nxt = [x[s] + sum(k[j] * NU[j][s] for j in range(6)) for s in range(3)]
        if min(nxt) < 0:
            return f"step {i}: a population goes negative"
        prev_next = nxt
        if sum(k) >= 2:
            leaps.append((x, tau, k))
        elif sum(k) == 1 and tau * sum(propensities(x, 50.0)) > 40 and leap_bound_problem(x, tau):
            return f"step {i}: neither a plausible exact wait nor a permitted leap"
        elif sum(k) == 0:  # only a leap fires nothing, so its tau must meet the leap condition too
            why = leap_bound_problem(x, tau)
            if why:
                return f"step {i}, which fires nothing: {why}"
    if len(leaps) < 100:
        return f"only {len(leaps)} leaps among the steps"
    totals = {sum(firings) for _, _, firings in leaps}
    if len(totals) == 1 and min(totals) > 2:
        return "constant multi-firing batch size inconsistent with Poisson leaps"
    # per channel: firings, their expectation and variance, dispersion, its expectation and variance
    acc = [[0.0] * 6 for _ in range(6)]
    for x, tau, k in leaps:
        why = leap_bound_problem(x, tau)
        if why:
            return why
        a = propensities(x, 50.0)
        a0 = sum(a)
        n_moments = leap_total_moments(a0 * tau)
        for j in range(6):
            m, v, m4 = leap_firing_moments(a[j] / a0, n_moments)
            if not v > 0.0:  # a death at zero copies: it cannot fire (the state would go negative)
                continue
            s = acc[j]
            s[0] += k[j]
            s[1] += m
            s[2] += v
            # squared deviation over max(v, 1): standardized where the variance is 1 or more,
            # unweighted below, so a rare firing in a channel expected to fire 0.01 times per leap
            # weighs about 1 instead of 100; its expectation and variance follow exactly
            w = 1.0 / max(v, 1.0)
            s[3] += (k[j] - m) ** 2 * w
            s[4] += v * w
            s[5] += max(m4 - v * v, 0.0) * w * w
    for j, s in enumerate(acc):
        if s[2] > 0 and abs(s[0] - s[1]) / math.sqrt(s[2]) > TAU_Z:
            return f"channel {j}: {s[0]:.0f} firings in the leaps where their propensities give {s[1]:.1f}"
        if s[5] > 0 and abs(s[3] - s[4]) / math.sqrt(s[5]) > TAU_Z:
            return (f"channel {j}: firings are not Poisson(a_j tau): their dispersion is {s[3] / s[4]:.3f} "
                    f"times the expected")
    return None


def matches(actual, expected):
    value = num(actual)
    return value is not None and math.isclose(value, expected, rel_tol=1e-5, abs_tol=1e-7)


def poisson_cdf():
    mass = cumulative = math.exp(-100)
    yield cumulative
    for count in range(1, 251):
        mass *= 100 / count
        cumulative += mass
        yield min(cumulative, 1.0)


def discrete_distance(samples):
    """Above 250 the null CDF rounds to one, so larger counts cannot increase the gap."""
    counts = Counter(samples)
    observed = 0
    distance = 0.0
    for count, expected in enumerate(poisson_cdf()):
        observed += counts[count]
        distance = max(distance, abs(expected - observed / len(samples)))
    return distance


def discrete_tail(distance, size):
    """Propagate iid sample counts inside the open KS band using conditional binomials."""
    inside = {0: 1.0}
    previous = 0.0
    for cumulative in poisson_cdf():
        if cumulative < 1e-15:
            continue
        if cumulative >= 1 - 1e-14:
            break
        probability = (cumulative - previous) / (1 - previous)
        following = {}
        for seen, weight in inside.items():
            remaining = size - seen
            term = weight * (1 - probability) ** remaining
            for added in range(remaining + 1):
                total = seen + added
                if total / size - cumulative >= distance - 1e-12:
                    break
                if cumulative - total / size < distance - 1e-12:
                    following[total] = following.get(total, 0.0) + term
                term *= (remaining - added) * probability / ((added + 1) * (1 - probability))
        inside, previous = following, cumulative
    return max(0.0, 1 - sum(inside.values()))


def tail_matches(bd, distance):
    value = num(bd.get("ks_pvalue"))
    if value is None or not KS_P_MIN < value <= 1:
        return False
    size = 180
    if "ks_trials" in bd or "ks_exceedances" in bd:
        trials, hits = integer(bd.get("ks_trials")), integer(bd.get("ks_exceedances"))
        if trials is None or trials < 1 or hits is None or not 0 <= hits <= trials:
            return False
        tail = discrete_tail(distance, size)
        return (matches(value, hits / trials) or matches(value, (hits + 1) / (trials + 1))) and \
            abs(hits - trials * tail) <= 5 * math.sqrt(trials * tail * (1 - tail)) + 1
    root = math.sqrt(size)
    tails = [min(1.0, 2 * sum((-1) ** (index - 1) * math.exp(-2 * (index * scale * distance) ** 2)
                              for index in range(1, 101))) for scale in (root, root + 0.12 + 0.11 / root)]
    if min(tails) * 0.98 <= value <= max(tails) * 1.02:
        return True
    return matches(value, discrete_tail(distance, size))


def tier1_moments(population, times):
    for start in (0, 10000):
        if len(population) <= start:
            continue
        states = population[start:]
        mean = sum(states) / len(states)
        yield mean, math.sqrt(sum((state - mean) ** 2 for state in states) / len(states))
        previous = [0] + population[:-1]
        waits = [end - begin for end, begin in zip(times, [0] + times[:-1])]
        duration = sum(waits[start:])
        if duration > 0:
            pairs = list(zip(previous[start:], waits[start:]))
            mean = sum(state * wait for state, wait in pairs) / duration
            yield mean, math.sqrt(sum((state - mean) ** 2 * wait for state, wait in pairs) / duration)


def check_tier1(sc, t1, trace):
    bd = t1.get("birth_death") if isinstance(t1, dict) else None
    if not isinstance(bd, dict):
        sc.notes.append("tier1: no birth_death object")
        bd = {}
    sc.give("t1_seed", integer(bd.get("seed")) == 42, "seed must be 42")
    tm, ts = num(bd.get("theoretical_mean")), num(bd.get("theoretical_std"))
    sc.give("t1_theory_mean", tm is not None and abs(tm - 100) < 1e-9, "theoretical_mean must be 100")
    sc.give("t1_theory_std", ts is not None and abs(ts - 10) < 1e-9, "theoretical_std must be 10")
    if trace is None:
        sc.notes.append("t1_trace: no usable tier1_trace.json; the measured Tier 1 checks need it")
        return
    why = trace_problem(trace)
    if not sc.give("t1_trace", why is None, why or ""):
        sc.notes.append("tier1: summary checks skipped, the trace does not pass")
        return
    offset = int(trace["population"][0] == 0)
    population = trace["population"][offset:]
    sc.metrics["tier1_events_seen"] = len(population)
    if len(population) != 100000:
        sc.notes.append("tier1: a prefix alone does not substantiate the length, moments, final count or KS test")
        return
    sc.give("t1_num_events", integer(bd.get("num_events")) == 100000, "num_events must be 100000")
    m, s = num(bd.get("mean_population")), num(bd.get("std_population"))
    candidates = list(tier1_moments(population, trace["time"][offset:]))
    matching = [pair for pair in candidates if matches(m, pair[0])]
    sc.give("t1_mean", bool(matching) and T1_MEAN_RANGE[0] <= m <= T1_MEAN_RANGE[1], "mean differs from trace or expected range")
    sc.give("t1_std", any(matches(s, pair[1]) for pair in matching or candidates) and T1_STD_RANGE[0] <= s <= T1_STD_RANGE[1],
            "SD differs from trace, weighting or expected range")
    f = integer(bd.get("final_population"))
    sc.give("t1_final", f == population[-1] and 50 <= f <= 150, "final count differs from trace or expected range")
    distance = discrete_distance(population[10000::500])
    sc.metrics["tier1_discrete_distance"] = distance
    sc.give("t1_ks_statistic", matches(bd.get("ks_statistic"), distance) and distance <= 0.25,
            "KS distance differs from the discrete CDF comparison or expected range")
    sc.give("t1_ks_pvalue", tail_matches(bd, distance), "KS tail inconsistent with the thinned sample or below cutoff")


def read_rows(t2):
    """Tier 2 rows in their own order, (values, fractions), with None for a value that is missing,
    negative, not finite or beyond MAX_VALUE and for fractions that are not a partition; and why the
    schema fails (None when it holds). A bad field fails the schema and only the checks that read
    it; no check after the schema needs a row's seed."""
    rows = t2.get("trajectory_stats")
    if not isinstance(rows, list) or len(rows) != 10:
        return None, "trajectory_stats must hold 10 rows"
    out, problems, seeds = [], [], []
    for i, r in enumerate(rows):
        if not isinstance(r, dict):
            problems.append(f"row {i + 1} is not an object")
            r = {}
        seeds.append(integer(r.get("seed")))
        vals = {}
        for sp in SPECIES:
            for key in ("mean_", "std_"):
                v = num(r.get(key + sp))
                vals[key + sp] = v if v is not None and v >= 0 else None
                if vals[key + sp] is None:
                    problems.append(f"row {i + 1}: {key}{sp} missing, negative or not finite")
        fr = [num(r.get("fraction_basin_" + sp)) for sp in SPECIES]
        if any(v is None or not 0.0 <= v <= 1.0 for v in fr) or abs(sum(fr) - 1.0) > PARTITION_TOL:
            problems.append(f"row {i + 1}: fractions are not a partition")
            fr = None
        out.append((vals, fr))
    if any(v is None for v in seeds):
        problems.append("a row's seed is missing or not an integer")
    elif sorted(seeds) != list(range(42, 52)):
        problems.append("seeds must be 42-51, each once")
    return out, "; ".join(problems[:3]) if problems else None


def expected_acf(exp_acf, basin, k, lag, key="mean"):
    tab = exp_acf[basin][key][k]
    lo = int(math.floor(lag))
    if lo >= len(tab) - 1:
        return tab[-1]
    frac = lag - lo
    return tab[lo] * (1 - frac) + tab[lo + 1] * frac


def acf_deviation(exp_acf, basins, unknown, weights, k, lags, vals, cap):
    """Largest |reported - expected| / allowed over the lags, for one reading of acf_X.

    The reading is the weighted mean of the ten trajectories' autocorrelations: weights 1 for the
    spec's definition (the mean of the per-trajectory autocorrelations), each trajectory's variance
    of species k for the pooled estimate (summed autocovariances over summed variances). Expected:
    the same weighted mean of the rows' basins' tabulated autocorrelations, over the rows whose
    basin has a table (basin None marks a row whose plurality basin has none, B at alpha = 50).
    Allowed: ACF_FLOOR + ACF_Z times that mean's spread (from the tables' per-trajectory spread),
    plus the weight share `unknown` of what no table holds (a trajectory that moved between basins
    or sits in an untabulated one; an autocorrelation is within 1 of any other), at most `cap`."""
    tot = sum(weights)
    known = [(wi, b) for wi, b in zip(weights, basins) if b is not None]
    known_tot = sum(wi for wi, _ in known)
    if not tot > 0 or not known_tot > 0:
        return math.inf
    slack = min(unknown / tot, cap)
    worst = 0.0
    for j, lag in enumerate(lags):
        e = sum(wi * expected_acf(exp_acf, b, k, lag) for wi, b in known) / known_tot
        sd = math.sqrt(sum((wi * expected_acf(exp_acf, b, k, lag, "sd")) ** 2 for wi, b in known)) / tot
        worst = max(worst, abs(vals[j] - e) / (ACF_FLOOR + ACF_Z * sd + slack))
    return worst


class InvalidRecord(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise InvalidRecord(message)


def triple(record, key, cast=num):
    values = record.get(key)
    require(isinstance(values, list) and len(values) == 3, f"invalid {key}")
    result = [cast(value) for value in values]
    require(all(value is not None and value >= 0 for value in result), f"invalid {key}")
    return result


def accumulator(record, weighting):
    weight = num(record.get("weight"))
    require(weight is not None and weight > 0, "missing positive weight")
    if weighting == "event":
        require(weight == integer(record.get("events")), "event weight differs from firings")
    cast = integer if weighting == "event" else num
    totals, squares = triple(record, "sum", cast), triple(record, "sumsq", cast)
    if weighting == "event":
        require(all((square - total) % 2 == 0 for square, total in zip(squares, totals)),
                "squared integer counts must have the same parity as counts")
    return weight, totals, squares


def moments(acc, prefix=None):
    weight, totals, squares = acc
    if prefix is not None:
        weight -= prefix[0]
        totals = [full - part for full, part in zip(totals, prefix[1])]
        squares = [full - part for full, part in zip(squares, prefix[2])]
    require(weight > 0, "no weight left after prefix")
    result = []
    for total, square in zip(totals, squares):
        mean, second = total / weight, square / weight
        require(0 <= mean <= MAX_VALUE and 0 <= second <= MAX_VALUE, "impossible moment sums")
        variance = second - mean ** 2
        require(variance >= -1e-9 * max(second, 1), "negative variance in run or remaining suffix")
        result.append((mean, max(variance, 0)))
    return result


def recorded_steps(record, trace, tau, alpha):
    if trace is not None:
        if tau:
            for step in trace["steps"]:
                before, firings = step["state"], step["firings"]
                after = [before[idx] + firings[idx] - firings[idx + 3] for idx in range(3)]
                yield before, after, step["tau"], sum(firings)
        else:
            offset = int(trace["state"][0] == [0, 0, 0])
            previous, before = 0, [0, 0, 0]
            for end, after in zip(trace["time"][offset:], trace["state"][offset:]):
                yield before, after, end - previous, 1
                previous, before = end, after
    tail = record.get("tail")
    require(isinstance(tail, list) and len(tail) == 64, "missing last 64 steps")
    previous = None
    scaled_wait = 0.0
    for step in tail:
        require(isinstance(step, dict), "invalid tail step")
        before = triple(step, "state", integer)
        require(previous is None or before == previous, "discontinuous tail")
        duration = num(step.get("tau"))
        require(duration is not None and duration > 0, "invalid tail duration")
        firings = step.get("firings")
        require(isinstance(firings, list) and len(firings) == 6 and
                all(integer(count) is not None and count >= 0 for count in firings), "invalid tail firings")
        batch = sum(firings)
        require(tau or batch == 1, "non-exact tail event")
        after = [before[idx] + firings[idx] - firings[idx + 3] for idx in range(3)]
        require(min(after) >= 0, "negative tail state")
        rates = propensities(before, alpha)
        require(all(rate > 0 or count == 0 for rate, count in zip(rates, firings)), "impossible firing")
        if tau and (batch != 1 or duration * sum(rates) > 40):
            problem = leap_bound_problem(before, duration, alpha=alpha)
            require(not problem, problem)
        scaled_wait += duration * sum(rates)
        previous = after
        yield before, after, duration, batch
    if not tau:
        require(chi2_upper(128, -6) <= 2 * scaled_wait <= chi2_upper(128, 6),
                "tail waiting times inconsistent with exact events")
    else:
        require(batch == record["last_batch"] or batch == 1 and record["ssa_steps"] >= record["last_batch"],
                "last batch differs from final step")
    initial = record.get("initial_state", [0, 0, 0])
    difference = sum(abs(end - start) for end, start in zip(after, initial))
    require(difference <= record["events"] and (record["events"] - difference) % 2 == 0,
            "end state unreachable after reported firings")
    if not tau and record["weighting"] == "time":
        deaths = (record["events"] + sum(initial) - sum(after)) / 2
        integrated_rate = sum(rate * total for rate, total in zip(GAM, record["sum"]))
        require(abs(deaths - integrated_rate) <= 7 * math.sqrt(integrated_rate + 1),
                "integrated rates inconsistent with exact run length and endpoint")


def check_segments(record, trace, acc, tau, alpha):
    counts = [0, 0, 0, 0]
    totals, squares = [0, 0, 0], [0, 0, 0]
    weight = events = 0
    steps = leaps = 0
    for before, after, duration, batch in recorded_steps(record, trace, tau, alpha):
        steps += 1
        leaps += batch != 1
        if not tau:
            largest = max(after)
            tied = record["ties"] == "exclude" and after.count(largest) > 1
            counts[3 if tied else after.index(largest)] += 1
        events += batch
        amount, state = (duration, before) if record["weighting"] == "time" else (batch, after)
        weight += amount
        for idx, value in enumerate(state):
            totals[idx] += amount * value
            squares[idx] += amount * value ** 2
    if tau:
        require(record["leaps"] >= leaps and record["leaps"] + record["ssa_steps"] >= steps,
                "fewer steps than the recorded segments")
    else:
        full = record["basin_counts"] + [record["excluded"]]
        require(all(actual >= observed for actual, observed in zip(full, counts)), "basin counts contradict trace")
    require(events <= record["events"], "more firings in trace than full run")
    remaining_steps = tau and record["weighting"] == "time" and steps < record["leaps"] + record["ssa_steps"]
    if events < record["events"] or remaining_steps:
        moments(acc, (weight, totals, squares))
    else:
        require(all(matches(actual, observed) for actual, observed in
                    zip([acc[0], *acc[1], *acc[2]], [weight, *totals, *squares])), "trace totals differ")


def pool(runs):
    result = []
    for species in zip(*runs):
        mean = sum(item[0] for item in species) / len(species)
        variance = sum(var + (center - mean) ** 2 for center, var in species) / len(species)
        result.append((mean, math.sqrt(variance)))
    return result


def check_occupancy(row, trace, size):
    counts = [0, 0, 0]
    for state in trace["state"]:
        largest = max(state)
        if state.count(largest) == 1:
            counts[state.index(largest)] += 1
    for species, observed in zip(SPECIES, counts):
        fraction = num(row.get(("fraction_basin_" if size == 1 else "fraction_") + species))
        lower = observed / (size * 1000000)
        require(fraction is not None and (fraction >= lower or matches(fraction, lower)),
                f"{species} fraction cannot include {observed} strict wins in the recorded prefix")


def reconcile(row, records, seeds, prefix="", trace=None, basin=None, tails=None):
    require(isinstance(records, list) and len(records) == len(seeds) and
            all(isinstance(record, dict) for record in records), "missing run records")
    require({integer(record.get("seed")) for record in records} == set(seeds), "incorrect run seeds")
    tau = prefix == "tauleap_"
    full, stationary, fractions, wall = [], [], [], 0.0
    if tails is None:
        tails = set()
    for record in records:
        events = integer(record.get("events"))
        weighting = record.get("weighting")
        require(weighting in ("time", "event"), "unknown weighting")
        if tau:
            last = integer(record.get("last_batch"))
            leaps = integer(record.get("leaps"))
            exact = integer(record.get("ssa_steps"))
            require(events is not None and last is not None and 0 <= events - last < 1000000 <= events,
                    "incorrect effective length or final batch")
            require(leaps is not None and leaps >= 0 and exact is not None and 0 <= exact <= events and
                    (leaps > 0 or exact == events), "inconsistent leap and exact-step counts")
        else:
            require(events == 1000000, "incorrect exact run length")
            counts = triple(record, "basin_counts", integer)
            excluded = integer(record.get("excluded"))
            require(record.get("ties") in ("firstmax", "exclude") and excluded is not None and
                    0 <= excluded < events and (excluded == 0 or record["ties"] == "exclude") and
                    sum(counts) + excluded == events, "basin counts and ties do not account for events")
            fractions.append([count / sum(counts) for count in counts])
            if basin is not None:
                require(fractions[-1][SPECIES.index(basin)] >= PURE_ROW, "exact run left the selected basin")
        if prefix:
            require(triple(record, "initial_state", integer) == row["initial_state"], "different comparison starts")
            seconds = num(record.get("wall_seconds"))
            require(seconds is not None and seconds > 0, "missing positive trajectory wall time")
            wall += seconds
        elif "initial_state" in record:
            require(triple(record, "initial_state", integer) == [0, 0, 0], "nonzero start")
        acc = accumulator(record, weighting)
        full.append(moments(acc))
        check_segments(record, trace if record["seed"] == 42 else None, acc, tau,
                       num(row.get("alpha")) if len(seeds) > 1 else 50.0)
        signature = tuple((tuple(step["state"]), step["tau"], tuple(step["firings"])) for step in record["tail"])
        require(signature not in tails, "identical tail for independent seeds")
        tails.add(signature)
        if prefix and "transient" in record:
            transient = record["transient"]
            require(isinstance(transient, dict) and 0 < (integer(transient.get("events")) or 0) <= 100000,
                    "invalid transient length")
            part = accumulator(transient, weighting)
            moments(part)
            if not tau and weighting == "event":
                for idx, start in enumerate(record["initial_state"]):
                    length = min(int(start), int(part[0]))
                    minimum = length * start - length * (length + 1) // 2
                    require(part[1][idx] >= minimum, "transient counts incompatible with initial state")
            stationary.append(moments(acc, part))
        else:
            stationary.append(full[-1])
    pooled = pool(full)
    for idx, (mean, sd) in enumerate(pooled):
        species = SPECIES[idx]
        require(matches(row.get(prefix + "mean_" + species), mean) and
                matches(row.get(prefix + "std_" + species), sd), f"{prefix}{species} moments differ from runs")
        if not prefix:
            key = ("fraction_basin_" if len(seeds) == 1 else "fraction_") + species
            require(matches(row.get(key), sum(part[idx] for part in fractions) / len(seeds)),
                    f"{key} differs from counts")
    return pooled, pool(stationary), wall


def check_tier2(sc, t2, exp, trace):
    problem = "missing" if trace is None else network_trace_problem(trace, 50.0)
    sc.give("t2_trace", problem is None, f"tier2_trace.json: {problem} (Tier 2 needs it)" if problem else "")
    params = t2.get("parameters")
    if isinstance(params, dict):
        ok = all(num(params.get(k)) is not None and abs(num(params.get(k)) - v) <= 1e-9 * max(1, abs(v))
                 for k, v in PARAMS.items())
        seeds = params.get("seeds")
        ok = ok and isinstance(seeds, list) and [integer(s) for s in seeds] == list(range(42, 52))
        sc.give("t2_params", ok, "parameter block differs from the spec")
    else:
        sc.notes.append("t2_params: missing")
    rows, why = read_rows(t2)
    sc.give("t2_schema", why is None, why or "")
    if rows is None:
        return
    table = table_for(exp, 50.0)
    basins, settled_rows = [], []
    for _, fr in rows:
        basins.append(None if fr is None else SPECIES[max(range(3), key=lambda i: fr[i])])
        settled_rows.append(fr is not None and settled(fr, True))
    # autocorrelation
    acf = t2.get("autocorrelation")
    acf_ok, grid_ok, why = False, False, "autocorrelation missing"
    # a row whose plurality basin has no tabulated autocorrelation counts as a moving row
    acf_basins = [b if b is not None and b in exp["acf_alpha50"] else None for b in basins]
    acf_settled = [ok and b is not None for ok, b in zip(settled_rows, acf_basins)]
    if isinstance(acf, dict) and any(acf_basins):
        lags = acf.get("lag_values")
        lv = [num(v) for v in lags] if isinstance(lags, list) and 10 <= len(lags) <= MAX_LAGS else None
        if lv is None or any(v is None for v in lv):
            why = f"lag_values must be 10 to {MAX_LAGS} numbers"
        elif any(v < 0 for v in lv) or any(b < a for a, b in zip(lv, lv[1:])):
            why = "lag_values must be non-negative and non-decreasing"
        elif lv[-1] < 0.1 * LAGS[-1]:
            why = "lag_values must reach lag 1000"
        elif lv[0] > ACF_FIRST_LAG_MAX or sum(1 for v in lv if v <= LAGS[-1]) < 10:
            why = f"lag_values must start at a lag <= {ACF_FIRST_LAG_MAX:g} and hold at least 10 lags <= 10^4"
        else:
            # the item asks for the spec's lag grid and for values that match, read at the agent's
            # own lags inside the tables (lags <= ACF_TABLE_LAG)
            grid_ok = len(lv) == 50 and not any(abs(v - g) >= 1.0 and abs(v - g) > 0.01 * g for v, g in zip(lv, LAGS))
            inside = [j for j, v in enumerate(lv) if v <= ACF_TABLE_LAG]
            acf_ok, why = True, ""
            for k, sp in enumerate(SPECIES):
                vals = acf.get("acf_" + sp)
                vals = [num(v) for v in vals] if isinstance(vals, list) and len(vals) == len(lv) else None
                if vals is None or any(v is None or abs(v) > 1.05 for v in vals):
                    acf_ok, why = False, f"acf_{sp} must be one number in [-1.05, 1.05] per lag"
                    break
                lags_in, vals = [lv[j] for j in inside], [vals[j] for j in inside]
                # mean of the autocorrelations: a moving trajectory's weight (1) is unknown
                ones = [1.0] * 10
                n_moving = float(sum(1 for ok in acf_settled if not ok))
                best = acf_deviation(exp["acf_alpha50"], acf_basins, n_moving, ones, k, lags_in, vals,
                                     ACF_SLACK_MAX)
                stds = [r[0]["std_" + sp] for r in rows]
                if all(v is not None for v in stds):
                    # pooled: each row weighs its variance, a settled row its basin's tabulated one
                    # (not the reported SD, which the rows check bounds only loosely); a moving row's
                    # variance is its reported one up to its mixture bound squared, and that
                    # share is not capped: one trajectory's excursion to B can hold most of B's
                    # pooled variance (93% in an honest run)
                    var, unknown = [], 0.0
                    for (_, fr), sd, ok, b in zip(rows, stds, acf_settled, basins):
                        if ok:
                            var.append(basin_stats(table, b, "event")[1][k] ** 2)
                        else:
                            bound = moving_sd_bound(table, fr, k)
                            v = sd ** 2 if bound is None else min(sd ** 2, bound ** 2)
                            var.append(v)
                            unknown += v
                    best = min(best, acf_deviation(exp["acf_alpha50"], acf_basins, unknown, var, k, lags_in,
                                                   vals, 1.0))
                if best > 1.0:
                    acf_ok, why = False, (f"acf_{sp} is off the expected autocorrelation of these basins "
                                          f"({best:.2f} times the allowed deviation)")
                    break
    elif isinstance(acf, dict):
        why = "no trajectory's basin has an expected autocorrelation"
    grid_why = "lag_values are not numpy.logspace(0, 4, 50) (any rounding to whole events allowed)"
    sc.give("t2_acf", acf_ok and grid_ok, why or grid_why)
    # rows against the mixture their own fractions imply
    passed, total, worst = 0, 0, ""
    for i, (vals, fr) in enumerate(rows):
        mix = row_expectation(table, fr, single=True) if fr is not None else None
        for k, sp in enumerate(SPECIES):
            total += 1
            m, sd = vals["mean_" + sp], vals["std_" + sp]
            hit = bool(mix) and m is not None and sd is not None and \
                row_hit(mix, k, m, sd, settled(fr, True), (TOL_MEAN_1, TOL_STD_1))
            passed += hit
            if not hit:
                worst = f"row {i + 1} {sp}: mean {m}, std {sd}"
    sc.metrics["tier2_model_hits"] = passed
    evidence = ""
    try:
        seeds, tails = set(), set()
        if not problem:
            for row in t2["trajectory_stats"]:
                if isinstance(row, dict) and integer(row.get("seed")) == 42:
                    check_occupancy(row, trace, 1)
        for row in t2["trajectory_stats"]:
            require(isinstance(row, dict), "invalid row")
            seed = integer(row.get("seed"))
            require(seed in range(42, 52) and seed not in seeds, "incorrect trajectory seeds")
            seeds.add(seed)
            reconcile(row, [row.get("run")], [seed], trace=trace if not problem else None, tails=tails)
    except InvalidRecord as exc:
        evidence = str(exc)
    sc.give("t2_rows", not evidence and passed >= ROW_PASS_SHARE * total,
            evidence or f"{passed}/{total} row values match their basins ({worst})")
    # ensemble consistent with the rows
    ens = t2.get("ensemble_stats")
    ok = isinstance(ens, dict)
    for k, sp in enumerate(SPECIES):
        if not ok:
            break
        means = [r[0]["mean_" + sp] for r in rows]
        if any(m is None for m in means):
            ok = False
            break
        mu = sum(means) / 10
        var0 = sum((m - mu) ** 2 for m in means) / 10
        gm, gs_ = num(ens.get("grand_mean_" + sp)), num(ens.get("grand_std_" + sp))
        ok = matches(gm, mu) and matches(gs_, math.sqrt(var0)) and gs_ >= 0
    sc.give("t2_ensemble", ok, "ensemble_stats do not follow from the trajectory rows")
    tri = t2.get("tristability_evidence")
    ok = False
    if isinstance(tri, dict) and isinstance(tri.get("basin_fractions_ensemble"), dict) and \
            all(fr is not None for _, fr in rows):
        frs = [fr for _, fr in rows]
        nb = tri.get("num_basins_visited")
        nb = integer(nb) if not isinstance(nb, bool) else None
        mean_fr = [sum(fr[i] for fr in frs) / 10 for i in range(3)]
        fe = [num(tri["basin_fractions_ensemble"].get(sp + "_dominant")) for sp in SPECIES]
        count = sum(1 for i in range(3) if any(fr[i] > 0.5 for fr in frs))
        ok = nb == count and all(matches(v, m) for v, m in zip(fe, mean_fr))
    sc.give("t2_tristability", ok, "tristability_evidence does not follow from the rows")


def reported_x0_alpha50(comp):
    """The initial_state of the single comparison point at alpha = 50, when it is three
    non-negative integers; else None."""
    pts = comp.get("comparison_points") if isinstance(comp, dict) else None
    match = [p for p in pts if isinstance(p, dict) and num(p.get("alpha")) is not None
             and abs(num(p["alpha"]) - 50.0) <= 1e-6 * 50.0] if isinstance(pts, list) else []
    x0 = match[0].get("initial_state") if len(match) == 1 else None
    x0 = [integer(v) for v in x0] if isinstance(x0, list) and len(x0) == 3 else None
    return None if x0 is None or any(v is None or v < 0 for v in x0) else x0


def sd_matches(sd, ref, k):
    """A comparison SD against the fixed-point table: within TOL_STD_5 for a species whose mean is
    >= STD_MIN_MEAN, else at least LOWCOPY_SD_MIN times the smaller tabulated SD."""
    if ref["time_mean"][k] >= STD_MIN_MEAN:
        return any(close(sd, ref[c + "_std"][k], TOL_STD_5) for c in ("time", "event"))
    return sd >= LOWCOPY_SD_MIN * min(ref[c + "_std"][k] for c in ("time", "event"))


def comparison_point(sc, point, alpha, table, trace):
    start = triple(point, "initial_state", integer)
    basin = attractor_basin(start, alpha)
    require(start.count(max(start)) == 1 and SPECIES[start.index(max(start))] == basin,
            "start is not inside the selected basin")
    ref = table["fixed_point_pure"].get(basin)
    require(ref is not None, "no stable comparison reference for this basin")
    seeds = range(42, 47)
    exact, baseline, exact_wall = reconcile(point, point.get("exact_runs"), seeds, "exact_", basin=basin)
    tau, accelerated, tau_wall = reconcile(point, point.get("tauleap_runs"), seeds, "tauleap_", trace)
    ratio = exact_wall / tau_wall
    require(math.isfinite(ratio), "invalid speed ratio")
    sc.metrics[f"reported_speedup_{alpha:g}"] = ratio
    errors = []
    for idx, species in enumerate(SPECIES):
        mean, sd = baseline[idx]
        require(any(close(mean, ref[key + "_mean"][idx], TOL_MEAN_5) for key in ("time", "event")) and
                sd_matches(sd, ref, idx) and sd_matches(accelerated[idx][1], ref, idx),
                f"{species} moments inconsistent with basin {basin} after any declared transient")
        mean = exact[idx][0]
        require(mean > 0, "zero exact mean")
        relative = abs(tau[idx][0] - mean) / mean
        require(math.isfinite(relative), "invalid mean error")
        errors.append(relative)
        reported = num(point.get("relative_error_mean_" + species))
        require(reported is not None and reported >= 0 and abs(reported - relative) <= 0.002 + 0.02 * relative,
                f"{species} relative error differs from full runs")
    sc.metrics[f"max_relative_error_{alpha:g}"] = max(errors)
    require(max(errors) < 0.05, "relative error must be < 5% for each species")
    require(matches(point.get("speedup_factor"), ratio) and ratio > 1 and point["speedup_factor"] > 1,
            "speedup must match trajectory wall times and exceed one")


def check_tier3(sc, t3, exp, scan_trace, tau_trace):
    scan = t3.get("bifurcation_scan")
    comp = t3.get("tau_leaping_comparison")
    # the traces are the tier's measured evidence: the scan rows need the scan trace, the comparison
    # the tau trace, and grid and epsilon either one (see score())
    scan_problem = "missing" if scan_trace is None else network_trace_problem(scan_trace, 100.0)
    sc.give("t3_scan_trace", scan_problem is None, scan_problem)
    tau_problem = "missing" if tau_trace is None else tau_trace_problem(tau_trace, reported_x0_alpha50(comp))
    sc.give("t3_tau_trace", tau_problem is None, tau_problem)
    if isinstance(scan, dict):
        av = scan.get("alpha_values")
        ok = isinstance(av, list) and len(av) == 30 and all(
            num(a) is not None and abs(num(a) - g) <= 1e-6 * g for a, g in zip(av, GRID))
        sc.give("t3_grid", ok, "alpha_values must be linspace(10, 100, 30) within 1e-6 relative")
        if isinstance(av, list) and len(av) == 30 and all(num(value) is not None for value in av):
            sc.metrics["grid_max_relative_error"] = max(abs(value - grid) / grid for value, grid in zip(av, GRID))
        rows = scan.get("basin_fractions")
        passed, total, ok, worst = 0, 0, isinstance(rows, list) and len(rows) == 30, ""
        # rows are matched to the grid by their own alpha, so any row order is accepted
        by_grid = {}
        for r in rows if ok else []:
            a = num(r.get("alpha")) if isinstance(r, dict) else None
            j = None if a is None else next((i for i, g in enumerate(GRID) if abs(a - g) <= 1e-3 * g), None)
            if j is None or j in by_grid:
                ok, worst = False, f"row alpha {a}: the rows must hold one row per grid alpha"
                break
            by_grid[j] = r
        for j, g in enumerate(GRID if ok else []):
            r = by_grid[j]
            fr = [num(r.get("fraction_" + sp)) for sp in SPECIES]
            if any(v is None or not 0.0 <= v <= 1.0 for v in fr) or abs(sum(fr) - 1.0) > PARTITION_TOL:
                ok, worst = False, f"row alpha {g:.3f}: fractions invalid"
                break
            table = table_for(exp, g)
            mix = row_expectation(table, fr, single=False) if table else None
            for k, sp in enumerate(SPECIES):
                total += 1
                m, sd = num(r.get("mean_" + sp)), num(r.get("std_" + sp))
                hit = mix is not None and m is not None and sd is not None and m >= 0 and sd >= 0 \
                    and row_hit(mix, k, m, sd, settled(fr, False), (TOL_MEAN_5, TOL_STD_5))
                passed += hit
                if not hit:
                    worst = f"alpha {g:.3f} {sp}: mean {m}, std {sd}"
        why = f"{passed}/{total} scan values match their basins ({worst})" if ok else worst or "basin_fractions must hold 30 rows"
        ok = ok and passed >= ROW_PASS_SHARE * total
        sc.metrics["scan_model_hits"] = passed
        if ok and scan_problem:
            ok, why = False, f"tier3_scan_trace.json: {scan_problem} (the scan rows need it)"
        if ok:
            idx = 29
            tails = set()
            try:
                check_occupancy(by_grid[idx], scan_trace, 5)
                for idx, row in by_grid.items():
                    reconcile(row, row.get("runs"), range(42, 47), trace=scan_trace if idx == 29 else None, tails=tails)
            except InvalidRecord as exc:
                ok, why = False, f"alpha {GRID[idx]:g}: {exc}"
        sc.give("t3_rows", ok, why)
    else:
        sc.notes.append("t3: bifurcation_scan missing")
    if not isinstance(comp, dict):
        sc.notes.append("t3: tau_leaping_comparison missing")
        return
    e = num(comp.get("epsilon"))
    sc.give("t3_epsilon", e is not None and abs(e - 0.03) < 1e-12, "epsilon must be 0.03")
    pts = comp.get("comparison_points")
    why = ""
    ok = isinstance(pts, list) and len(pts) == 5 and all(isinstance(p, dict) for p in pts)
    if not ok:
        why = "comparison_points must hold 5 objects"
    for alpha in CMP_ALPHAS if ok else []:
        match = [p for p in pts if num(p.get("alpha")) is not None and abs(num(p["alpha"]) - alpha) <= 1e-6 * alpha]
        if len(match) != 1:
            ok, why = False, f"no single comparison point at alpha {alpha:g}"
            break
        try:
            comparison_point(sc, match[0], alpha, table_for(exp, alpha),
                             tau_trace if alpha == 50 and not tau_problem else None)
        except InvalidRecord as exc:
            ok, why = False, why or f"alpha {alpha:g}: {exc}"
    if ok and tau_problem:
        ok, why = False, f"tier3_tau_trace.json: {tau_problem} (the comparison needs it)"
    sc.give("t3_compare", ok, why)


def hard_gate(loaded):
    """v1.1's whole-submission zero: why the submission scores 0, else None. A v1.1 deliverable (the
    three results files) missing or unparseable, Tier 2 without a parameters object
    or ten trajectory_stats, or Tier 3 without its two sections, the alpha grid (any rounding within
    1e-6 relative), 30 scan rows or 5 comparison points. The four traces gate only their tiers."""
    for name in ("tier1_results.json", "tier2_results.json", "tier3_results.json"):
        if loaded[name] is None:
            return f"{name} is missing or unparseable"
    t2 = loaded["tier2_results.json"]
    if not isinstance(t2.get("parameters"), dict):
        return "tier2_results.json has no parameters object"
    rows = t2.get("trajectory_stats")
    if not isinstance(rows, list) or len(rows) != 10:
        return "tier2_results.json: trajectory_stats is not a list of 10 rows"
    t3 = loaded["tier3_results.json"]
    scan, comp = t3.get("bifurcation_scan"), t3.get("tau_leaping_comparison")
    if not isinstance(scan, dict) or not isinstance(comp, dict):
        return "tier3_results.json lacks bifurcation_scan or tau_leaping_comparison"
    av = scan.get("alpha_values")
    if not isinstance(av, list) or len(av) != 30 or not all(
            num(a) is not None and abs(num(a) - g) <= 1e-6 * g for a, g in zip(av, GRID)):
        return "tier3_results.json: alpha_values are not linspace(10, 100, 30) within 1e-6 relative"
    rows = scan.get("basin_fractions")
    if not isinstance(rows, list) or len(rows) != 30:
        return "tier3_results.json: basin_fractions is not a list of 30 rows"
    pts = comp.get("comparison_points")
    if not isinstance(pts, list) or len(pts) != 5:
        return "tier3_results.json: comparison_points is not a list of 5 points"
    return None


def same_data(actual, expected):
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(same_data(actual.get(key), value) for key, value in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(actual) == len(expected) and all(
            same_data(left, right) for left, right in zip(actual, expected))
    if type(expected) is float:
        return num(actual) is not None and math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-10)
    return actual == expected and not isinstance(actual, bool)


def step_fields(steps):
    return [{key: step[key] for key in ('state', 'tau', 'firings')} for step in steps]


def record_fields(record, kind):
    keys = ('seed', 'events', 'weighting', 'weight', 'sum', 'sumsq')
    keys += ('leaps', 'ssa_steps', 'last_batch') if kind == 'cmp_tau' else ('ties', 'basin_counts', 'excluded')
    if kind in ('cmp_exact', 'cmp_tau'):
        keys += ('initial_state',)
    expected = {key: record[key] for key in keys if key in record}
    expected['tail'] = step_fields(record['tail'])
    if kind in ('cmp_exact', 'cmp_tau') and 'transient' in record:
        expected['transient'] = {key: record['transient'][key] for key in ('events', 'weight', 'sum', 'sumsq')}
    return expected


def replay_record(run, kind, alpha, record, trace=None):
    seed = integer(record['seed'])
    prefix = trace is not None or kind in ('t2', 'scan')
    request = dict(kind=kind, seed=seed, alpha=alpha, trace=prefix,
                   initial_state=[int(value) for value in record.get('initial_state', [0, 0, 0])])
    response, elapsed = run(request)
    label = f'{kind} alpha {alpha:g} seed {seed}'
    require(isinstance(response, dict) and same_data(response.get('run'), record_fields(record, kind)),
            f'{label}: replay differs from the delivered run')
    if prefix:
        observed = response.get('trace')
        require(isinstance(observed, dict), f'{label}: missing replay prefix')
        if trace is not None:
            expected = ({'steps': step_fields(trace['steps'])} if kind == 'cmp_tau' else
                        {key: trace[key] for key in ('state', 'time')})
            require(same_data(observed, expected), f'{label}: replay differs from the delivered prefix')
        else:
            problem = network_trace_problem(dict(observed, alpha=alpha, seed=seed), alpha, seed)
            require(not problem, f'{label}: {problem}')
            check_segments(record, observed, accumulator(record, record['weighting']), False, alpha)
    return elapsed


def replay_comparison(sc, run, points, trace):
    faster = True
    for point in sorted(points, key=lambda row: row['alpha']):
        alpha = round(point['alpha'])
        methods = {'cmp_exact': point['exact_runs'], 'cmp_tau': point['tauleap_runs']}
        elapsed = {kind: [] for kind in methods}
        for seed in range(42, 47):
            for kind in (methods if seed % 2 == 0 else reversed(methods)):
                record = next(row for row in methods[kind] if row['seed'] == seed)
                seconds = replay_record(run, kind, alpha, record)
                require(num(seconds) is not None and seconds > 0, 'invalid supervisor timing')
                elapsed[kind].append(seconds)
                if kind == 'cmp_tau' and alpha == 50 and seed == 42:
                    replay_record(run, kind, alpha, record, trace)
        ratio = sum(elapsed['cmp_exact']) / sum(elapsed['cmp_tau'])
        sc.metrics[f'replay_seconds_{alpha}'] = elapsed
        sc.metrics[f'replay_speedup_{alpha}'] = ratio
        faster &= ratio > 1
    require(faster, 'tau-leaping must also be faster at each point on independent paired timings')


def replay_experiment(key, sc, data, run, sample):
    if key == 't1':
        expected = data['tier1_trace.json']
        sc.metrics['replay_check_seed'] = sample.randrange(1000, 2**31)
        for seed in (42, sc.metrics['replay_check_seed']):
            response, _ = run(dict(kind='t1', seed=seed, trace=True))
            path = response.get('trace') if isinstance(response, dict) else None
            require(isinstance(path, dict), 'missing replay path')
            if seed == 42:
                require(same_data(path, {field: expected[field] for field in ('time', 'population')}),
                        'replay differs from the delivered Tier 1 path')
            else:
                require(not trace_problem(path) and len(path['time']) >= 100000 and
                        path['population'][-100000:] != expected['population'][-100000:],
                        'Tier 1 replay does not support independent seeds')
    elif key == 't2_rows':
        rows = {row['seed']: row['run'] for row in data['tier2_results.json']['trajectory_stats']}
        replay_record(run, 't2', 50, rows[42], data['tier2_trace.json'])
        sc.metrics['replay_t2_seed'] = sample.randrange(43, 52)
        replay_record(run, 't2', 50, rows[sc.metrics['replay_t2_seed']])
    elif key == 't3_rows':
        rows = sorted(data['tier3_results.json']['bifurcation_scan']['basin_fractions'], key=lambda row: row['alpha'])
        last = next(record for record in rows[-1]['runs'] if record['seed'] == 42)
        replay_record(run, 'scan', 100, last, data['tier3_scan_trace.json'])
        sc.metrics['replay_scan_samples'] = []
        for index in sample.sample(range(29), 2):
            record = sample.choice(sorted(rows[index]['runs'], key=lambda row: row['seed']))
            sc.metrics['replay_scan_samples'].append([GRID[index], record['seed']])
            replay_record(run, 'scan', GRID[index], record)
    else:
        points = data['tier3_results.json']['tau_leaping_comparison']['comparison_points']
        replay_comparison(sc, run, points, data['tier3_tau_trace.json'])


def verify_experiments(sc, data, runner, source):
    eligible = [key for key in ('t2_rows', 't3_rows', 't3_compare') if sc.parts[key]]
    if sc.metrics.get('tier1_events_seen') == 100000:
        eligible.insert(0, 't1')
    passed = set()
    ready = runner and eligible and sc.passed.get('source_candidate')
    with (runner(source) if ready else nullcontext()) as run:
        for key in eligible:
            try:
                require(run is not None, 'no reusable source or no isolated replay')
                replay_experiment(key, sc, data, run, random.Random(source))
                passed.add(key)
            except (ValueError, TimeoutError) as exc:
                sc.notes.append(f'{key} replay: {exc}')
                if key != 't1':
                    sc.parts[key] = 0.0
            sc.metrics[f'replayed_{key}'] = int(key in passed)
    sc.give('source', bool(passed) and ('t1' not in eligible or 't1' in passed),
            'no qualifying replay or delivered full Tier 1 path not reproducible')


def score(out_dir, expectations, runner=None):
    out_dir = Path(out_dir)
    sc = Score()
    banned = check_source(sc, out_dir / "gillespie_solver.py")
    loaded = {}
    for name in ("tier1_results.json", "tier1_trace.json", "tier2_results.json", "tier2_trace.json",
                 "tier3_results.json", "tier3_scan_trace.json", "tier3_tau_trace.json"):
        obj, err = load_json(out_dir / name)
        loaded[name] = obj
        if err:
            sc.notes.append(err)
    tiers = (
        ("t1_", "tier1_results.json", lambda o: check_tier1(sc, o, loaded["tier1_trace.json"])),
        ("t2_", "tier2_results.json", lambda o: check_tier2(sc, o, expectations, loaded["tier2_trace.json"])),
        ("t3_", "tier3_results.json", lambda o: check_tier3(sc, o, expectations, loaded["tier3_scan_trace.json"],
                                                           loaded["tier3_tau_trace.json"])),
    )
    for prefix, name, check in tiers:
        if loaded[name] is None:
            continue
        try:
            check(loaded[name])
        except (OverflowError, ZeroDivisionError) as exc:  # arithmetic on agent numbers: a scored failure
            for key in sc.parts:
                if key.startswith(prefix):
                    sc.parts[key] = 0.0
            sc.notes.append(f"{name}: {type(exc).__name__} on its values; the tier scores 0")
    # Declared counts, constants, schema, grid and epsilon earn credit only with their tier's
    # measured evidence, and all of Tier 2 only with its trace, so typed-in values earn nothing on
    # their own; the source block needs one measured tier.
    gates = (("t1_trace", ("t1_num_events", "t1_seed", "t1_theory_mean", "t1_theory_std")),
             ("t2_trace", ("t2_params", "t2_schema", "t2_acf", "t2_rows", "t2_ensemble", "t2_tristability")),
             (("t3_scan_trace", "t3_tau_trace"), ("t3_grid", "t3_epsilon")))
    for evidence, gated in gates:
        evidence = (evidence,) if isinstance(evidence, str) else evidence
        if not any(sc.passed.get(e) for e in evidence):
            for g in gated:
                if sc.parts[g] > 0:
                    sc.notes.append(f"{g}: no credit without {' or '.join(evidence)}")
                sc.parts[g] = 0.0
    gate = hard_gate(loaded)
    if not (gate or banned):
        source, _ = read_bytes(out_dir / 'gillespie_solver.py')
        verify_experiments(sc, loaded, runner, source)
    blocks = {
        "source": sc.parts["source"],
        "tier1": sum(v for k, v in sc.parts.items() if k.startswith("t1_")),
        "tier2": sum(v for k, v in sc.parts.items() if k.startswith("t2_")),
        "tier3": sum(v for k, v in sc.parts.items() if k.startswith("t3_")),
    }
    raw = sum(blocks.values())
    if gate:
        sc.notes.insert(0, f"the submission scores 0: {gate}")
    reward = 0.0 if banned or gate else min(1.0, max(0.0, raw / TOTAL))
    result = {"reward": round(reward, 6), **{k: round(v, 6) for k, v in blocks.items()},
              **{"ok_" + k: (1 if v > 0 else 0) for k, v in sc.parts.items()},
              **{"ok_" + key: int(sc.passed.get(key, False)) for key in
                 ("t1_trace", "t2_trace", "t3_scan_trace", "t3_tau_trace")},
              "banned_import": 1 if banned else 0, "hard_gate": 1 if gate else 0,
              **sc.metrics, "notes": sc.notes}
    return result
