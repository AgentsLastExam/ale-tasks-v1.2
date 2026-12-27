"""Score an FF5 reconstruction from the portfolios it declares, not from the factors it declares.

The agent delivers three files: the factor series, the June portfolio assignments and the
monthly return panel it used. The verifier recomputes value-weighted portfolio returns and the
five factors from the assignments and the panel, requires the delivered factors to agree with
that recomputation, checks that the assignments and the panel come from real data, and discounts
the mean correlation with the published Fama/French 2x3 factors (202602 vintage) for scale
errors and incomplete financial evidence.

The first hard failure sets `failed_check` and the reward to 0. See the instruction for
partial-credit ranges. Checks below describe the full-credit targets.
  1 factor file: columns exactly date,MKT_RF,SMB,HML,RMW,CMA; YYYY-MM dates, each month of
    2015-01..2026-02 exactly once and no other month; finite numbers (v1.1's gate, except that
    a month before 2015-01 now fails, as the instruction always said)
  2 assignment file: the required columns, one row per ticker and June 2014..2025, size_group S
    or B on every row, the other groups valid or empty, me_june > 0, and be / op / inv present
    wherever a stock is in that sort
  3 return panel: ticker,month,ret,me_lag; months inside 2015-01..2026-02, each ticker-month
    once, ret >= -1 (a total loss is a valid return) and me_lag > 0
  4 portfolios: all 18 populated; eligible groups follow independent June NYSE cuts. Legacy
    tables receive ordering and offline diagnostics only, never credit without nyse and me_dec.
  5 consistency: each delivered factor against the recomputed one: SMB, HML, RMW and CMA within
    0.01 percentage points every month; MKT_RF correlation >= 0.99, slope 0.95-1.05 and
    |intercept| <= 0.5 percentage points and a monthly Treasury deduction near DGS1MO.
    Honest bundles match to 1e-4: a correlation test alone passed an SMB whose
    three legs all took the investment sort's neutral portfolios (up to 1.0 point a month off)
  6 breadth: >= 1,000 stocks every month and >= 10 in each of the 18 portfolios every month
  7 identity: >= 90% of the assigned CIKs are 10-K filers in the verifier's SEC snapshot
  8 accounting targets: be, op and inv match a usual reading of the snapshot's first-reported 10-K
    values for a fiscal year ending in t-2, t-1 or t (be, stockholders' equity in four readings,
    plus or not any one balance-sheet deferred tax tag with the investment tax credit, less or
    not preferred stock, within 5%; op, on the agent's own be,
    within 0.02 + 10%; inv within 0.005 + 2%) for >= 60%, >= 50% and >= 60% of the checkable rows
    (at least 200 of each). Stable-filer checks also score t-1 matches, sort coverage and
    material BE adjustments consistent across comparable filings.
  9 market equity targets: June public float / me_june within [0.1, 1.25], for
    >= 70% of checkable rows; me_lag moves with the returns (|me_lag[m+1]/me_lag[m] - 1 - ret[m]|
    <= 0.03) for >= 80% of consecutive stock-months; me_lag of July equals me_june within 2%
    for >= 80% of assigned stocks
 10 scale targets: each recomputed factor regressed on the published one: slope 0.5-2, |intercept|
    <= 0.5 (v1.1's percent-unit check, widened from 0.8-1.25; stated in the instruction)
 11 returns: 100 tickers are drawn from all the panel's tickers, without replacement and seeded by
    the panel file's hash and a salt in assets/ (the agent cannot know them in advance; tickers
    are taken in sorted order, so the same file draws the same tickers): 50 with chances in
    proportion to their summed me_lag (their weight in the market portfolio over the panel), so
    the stocks that carry the factors are nearly always checked, and 50 uniformly from the rest,
    so a fabrication spread thinly over many small stocks is checked too. A drawn ticker agrees
    with Yahoo Finance when it shares at least min(12, its panel months) months with Yahoo's
    adjusted-close returns and at least 90% of its months agree: a shared month agrees when the
    two returns differ by at most 0.002, and a panel month before the first month Yahoo has a
    price for disagrees (a recently listed ticker cannot carry invented earlier history). At
    least 95% of checkable tickers must agree for full credit. Panels built from Yahoo's adjusted closes
    match it exactly; one built from close plus dividends loses about one ticker in 200 (at most
    1 of 100 in eight draws; the worst, a monthly-distribution partnership, at 88% of months); a
    real panel whose portfolios are shifted by fractions of a point to reproduce a recalled
    series keeps at most half of a ticker's months within 0.002. A ticker Yahoo answers for but does not serve (404 or another 4xx, no history)
    counts as disagreeing. Only a network error, a timeout, 429 or a 5xx (after retries with
    backoff) leaves a ticker out, as does running past a time budget of 600 seconds; requests
    are spaced by 0.25 seconds. The check first fetches the control symbol SPY; if
    Yahoo does not serve it, or fewer than 40 drawn tickers are left to check, the verifier
    raises (a verifier error, never a 0)
Checks 7-9 also audit a subset of stable issuers before the live request. See broad_credit,
weight_credit and issuer_credit for the multipliers and scale_credit for the per-factor scale penalty.
"""

from __future__ import annotations

import hashlib
import io
import math
import re
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import numpy as np
import pandas as pd

FACTORS = ["MKT_RF", "SMB", "HML", "RMW", "CMA"]
FIRST, LAST = pd.Period("2015-01", "M"), pd.Period("2026-02", "M")
MONTHS = pd.period_range(FIRST, LAST, freq="M")
YEARS = list(range(2014, 2026))
DATE = re.compile(r"^\d{4}-\d{2}$")
ASSIGNMENT_COLUMNS = ["ticker", "cik", "year", "me_june", "be", "op", "inv",
                      "size_group", "bm_group", "op_group", "inv_group"]
SORT_INPUTS = ["nyse", "me_dec"]
RETURN_COLUMNS = ["ticker", "month", "ret", "me_lag"]
SORTS = (("bm_group", "LNH", "be"), ("op_group", "WNR", "op"), ("inv_group", "CNA", "inv"))

CONSISTENCY = {"max_monthly_error": 0.01, "min_corr": 0.99, "min_slope": 0.95, "max_slope": 1.05,
               "max_abs_intercept": 0.5}
BAND = {"min_slope": 0.5, "max_slope": 2.0, "max_abs_intercept": 0.5}
MIN_STOCKS, MIN_CELL = 1000, 10
MIN_IDENTITY = 0.90
MIN_MATCH = {"be": 0.60, "op": 0.50, "inv": 0.60}
MIN_CHECKABLE = 200
FLOAT_BAND, MIN_FLOAT = (0.1, 1.25), 0.70
PATH_TOL, MIN_PATH, JULY_TOL, MIN_JULY = 0.03, 0.80, 0.02, 0.80
SAMPLE, MIN_SERVED, MIN_AGREE = 100, 40, 0.95
RETURN_TOL, MIN_MONTHS_AGREE, MIN_COMMON = 0.002, 0.90, 12  # per drawn ticker
PAUSE, RETRIES, RETURN_BUDGET = 0.25, 5, 600  # Yahoo: seconds between requests, tries, seconds in all
MAX_DISORDER = 0.01
MAX_BAD_ROWS, MAX_BAD_IN_PERIOD = 0.01, 0.05
MAX_MONTH_SHARE, MAX_POINT_ERROR = 0.05, 0.10
DEFERRED_TAX = ["dt_income", "dt_gross", "dt_income_net", "dt_noncurrent", "dt_other"]
CONTROL = "SPY"  # fetched first: if Yahoo does not serve it, Yahoo is down, never the agent's tickers
NASDAQ_SAMPLE = {"AAPL": 320193, "AMZN": 1018724, "CSCO": 858877, "INTC": 50863,
                 "MSFT": 789019, "NVDA": 1045810}
BANK_SAMPLE = {"BAC": 70858, "GS": 886982, "JPM": 19617, "PNC": 713676, "USB": 36104, "WFC": 72971}
ISSUERS = {**NASDAQ_SAMPLE, **BANK_SAMPLE, "IBM": 51143, "KO": 21344, "PFE": 78003}
EXCLUDED = {"SPY", "QQQ", "DIA", "IWM", "VTI", "TSM", "BABA", "TM", "NVO", "ACN", "O", "SPG", "AMT"}


class Fail(Exception):
    def __init__(self, check: int, reason: str, **details):
        super().__init__(reason)
        self.check, self.reason, self.details = check, reason, details


def finite(value):
    if isinstance(value, (float, np.floating)):
        return float(value) if math.isfinite(value) else str(value)
    if isinstance(value, dict):
        return {k: finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite(v) for v in value]
    if isinstance(value, np.integer):
        return int(value)
    return value


def read_csv(path: Path, check: int, name: str, dtype=None) -> pd.DataFrame:
    if not path.is_file():
        raise Fail(check, f"{name} is missing")
    try:
        text = path.read_bytes().decode("utf-8-sig")
        frame = pd.read_csv(io.StringIO(text), dtype=dtype, keep_default_na=False)
    except Exception as exc:  # noqa: BLE001 - any unreadable file is the agent's failure
        raise Fail(check, f"{name} is not a readable CSV: {exc}"[:300]) from None
    frame.columns = [str(c).strip() for c in frame.columns]
    return frame


def numbers(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series.astype(str).str.strip().replace("", np.nan), errors="coerce")


def consistent(factor: str, c: dict) -> bool:
    """Check 5 for one factor (the module docstring)."""
    if factor != "MKT_RF":
        return (c["max_monthly_error"] <= MAX_POINT_ERROR + 1e-10
                and c["mean_abs_error"] <= CONSISTENCY["max_monthly_error"] + 1e-10
                and c["outside_share"] <= MAX_MONTH_SHARE)
    return (c["corr"] >= CONSISTENCY["min_corr"]
            and CONSISTENCY["min_slope"] <= c["slope"] <= CONSISTENCY["max_slope"]
            and abs(c["intercept"]) <= CONSISTENCY["max_abs_intercept"])


def fit(y: pd.Series, x: pd.Series):
    """Correlation, and the slope and intercept of y regressed on x (v1.1's affine map)."""
    if y.nunique() <= 1 or x.nunique() <= 1:
        return 0.0, 0.0, float(y.mean())
    corr = float(y.corr(x))
    slope = float(x.cov(y, ddof=0) / x.var(ddof=0))
    return (0.0 if math.isnan(corr) else corr), slope, float(y.mean() - slope * x.mean())


# ---------------------------------------------------------------- files


def load_factors(path: Path) -> pd.DataFrame:
    frame = read_csv(path, 1, "the factor file", dtype=str)
    if list(frame.columns) != ["date", *FACTORS]:
        raise Fail(1, f"factor columns must be exactly date,{','.join(FACTORS)}; got {list(frame.columns)}")
    dates = frame["date"].astype(str).str.strip()
    if frame.empty or not dates.map(lambda d: bool(DATE.match(d))).all():
        raise Fail(1, "factor dates must be YYYY-MM")
    try:
        months = pd.PeriodIndex(dates, freq="M")
    except Exception:  # noqa: BLE001
        raise Fail(1, "factor dates must be valid months") from None
    if months.duplicated().any():
        raise Fail(1, "a month appears twice in the factor file")
    values = frame[FACTORS].apply(numbers)
    if not np.isfinite(values.to_numpy(dtype=float)).all():
        raise Fail(1, "factor values must be finite numbers")
    values.index = months
    if sorted(values.index) != list(MONTHS):
        raise Fail(1, "the factor file must hold exactly the months 2015-01 through 2026-02")
    return values.sort_index()


def valid_rows(frame: pd.DataFrame, errors: dict, period: str, check: int,
               audit: dict | None) -> pd.DataFrame:
    """Quarantine entire records, counting each row once even across several defects.

    Drop all copies of duplicate keys. A second record must never overwrite the
    first or count twice towards breadth. Enforce both pooled and per-period caps.
    """
    errors["duplicate"] = frame.duplicated(["ticker", period], keep=False)
    errors["missing_ticker"] = frame.ticker.eq("")
    bad = pd.DataFrame(errors).any(axis=1)
    by_period = bad.groupby(frame[period]).mean()
    if by_period.empty:
        raise Fail(check, f"no in-range {period} values")
    stats = {"rows": len(frame), "dropped": int(bad.sum()), "share": float(bad.mean()),
             "worst_period_share": float(by_period.max()),
             "reasons": {key: int(mask.sum()) for key, mask in errors.items() if mask.any()}}
    if audit is not None:
        audit[period] = stats
    if stats["share"] > MAX_BAD_ROWS or stats["worst_period_share"] > MAX_BAD_IN_PERIOD:
        raise Fail(check, f"too many unusable ticker-{period} rows", invalid_rows=stats)
    return frame.loc[~bad].reset_index(drop=True)


def load_assignments(path: Path, audit: dict | None = None) -> pd.DataFrame:
    frame = read_csv(path, 2, "june_assignments.csv", dtype=str)
    missing = [c for c in ASSIGNMENT_COLUMNS if c not in frame.columns]
    if missing:
        raise Fail(2, f"june_assignments.csv lacks columns {missing}")
    extra = [column for column in SORT_INPUTS if column in frame]
    frame = frame[ASSIGNMENT_COLUMNS + extra].copy()
    errors = {}
    if extra:
        require_sort_inputs(frame)
        flag = frame.nyse.str.strip().str.lower().map({"0": False, "1": True, "false": False, "true": True})
        errors["nyse"] = flag.isna()
        frame["nyse"] = flag.eq(True)
        december = numbers(frame.me_dec)
        errors["me_dec"] = frame.me_dec.str.strip().ne("") & ~(np.isfinite(december) & december.gt(0))
        frame["me_dec"] = december
    for column in ("ticker", "size_group", "bm_group", "op_group", "inv_group"):
        frame[column] = frame[column].astype(str).str.strip()
    for column in ("cik", "year", "me_june", "be", "op", "inv"):
        parsed = numbers(frame[column])
        if extra:
            errors[column] = frame[column].str.strip().ne("") & ~np.isfinite(parsed)
        frame[column] = parsed
    errors["year"] = ~frame.year.isin(YEARS)
    frame["year"] = frame.year.mask(errors["year"])
    if set(frame.year.dropna()) != set(YEARS):
        raise Fail(2, "assignments must cover every June from 2014 through 2025")
    errors["cik"] = ~frame.cik.between(1, 9_999_999_999) | frame.cik.mod(1).ne(0)
    errors["me_june"] = ~np.isfinite(frame.me_june) | ~frame.me_june.gt(0)
    errors["size_group"] = ~frame.size_group.isin(["S", "B"])
    for group, labels, value in SORTS:
        errors[group] = (~frame[group].isin(["", *labels])
                         | (frame[group].ne("") & ~np.isfinite(frame[value])))
    if extra:
        expected = {"bm_group": frame.be.gt(0) & frame.me_dec.gt(0),
                    "op_group": frame.op.notna() & frame.be.gt(0),
                    "inv_group": frame.inv.notna()}
        for group, eligible in expected.items():
            errors[group] |= eligible.ne(frame[group].ne(""))
        errors["op"] |= frame.op.notna() & ~frame.be.gt(0)
        symbols = frame.ticker.str.upper()
        errors["excluded_security"] = symbols.isin(EXCLUDED)
        errors["issuer_link"] = symbols.isin(ISSUERS) & (
            frame.cik.ne(symbols.map(ISSUERS)) | frame.nyse.ne(~symbols.isin(NASDAQ_SAMPLE)))
    frame = valid_rows(frame, errors, "year", 2, audit)
    frame["year"], frame["cik"] = frame.year.astype(int), frame.cik.astype(int)
    return frame


def load_returns(path: Path, audit: dict | None = None, *, legacy: bool = False) -> pd.DataFrame:
    frame = read_csv(path, 3, "monthly_returns.csv", dtype=str)
    missing = [c for c in RETURN_COLUMNS if c not in frame.columns]
    if missing:
        raise Fail(3, f"monthly_returns.csv lacks columns {missing}")
    frame = frame[RETURN_COLUMNS].copy()
    frame["ticker"] = frame.ticker.astype(str).str.strip()
    months = frame.month.astype(str).str.strip()
    invalid_month = ~months.isin(MONTHS.astype(str))
    if frame.empty or (legacy and invalid_month.any()):
        raise Fail(3, "panel months must be YYYY-MM in 2015-01 through 2026-02")
    frame["month"] = pd.PeriodIndex(months.mask(invalid_month, None), freq="M")
    frame["ret"], frame["me_lag"] = numbers(frame.ret), numbers(frame.me_lag)
    errors = {"month": invalid_month, "ret": ~np.isfinite(frame.ret) | ~frame.ret.ge(-1),
              "me_lag": ~np.isfinite(frame.me_lag) | ~frame.me_lag.gt(0)}
    # Historical files without the two mandatory sort inputs get their original
    # offline diagnostics only. They cannot reach the issuer audit or earn credit.
    if not legacy:
        errors["excluded_security"] = frame.ticker.str.upper().isin(EXCLUDED)
    return valid_rows(frame, errors, "month", 3, audit)


# ---------------------------------------------------------------- recomputation


def recompute(panel: pd.DataFrame, table: pd.DataFrame, rf: pd.Series):
    p = panel.copy()
    p["year"] = np.where(p.month.dt.month >= 7, p.month.dt.year, p.month.dt.year - 1)
    p = p.merge(table[["ticker", "year", "size_group", "bm_group", "op_group", "inv_group"]],
                on=["ticker", "year"], how="left")
    p["wr"] = p.me_lag * p.ret

    def vw(frame, keys):
        g = frame.groupby(keys)[["wr", "me_lag"]].sum()
        return g.wr / g.me_lag

    counts = {"stocks": p.groupby("month").size().reindex(MONTHS, fill_value=0)}
    market = vw(p, ["month"]).reindex(MONTHS)
    cells = {}
    for group, labels, _ in SORTS:
        sub = p[p[group].isin(list(labels)) & p.size_group.isin(["S", "B"])]
        cell = vw(sub, ["month", "size_group", group]).unstack([1, 2])
        n = sub.groupby(["month", "size_group", group]).size().unstack([1, 2])
        wanted = pd.MultiIndex.from_product([["S", "B"], list(labels)])
        cells[group] = cell.reindex(index=MONTHS, columns=wanted)
        counts[group] = n.reindex(index=MONTHS, columns=wanted).fillna(0)
    empty = [g for g in cells if cells[g].isna().any().any()] + (["market"] if market.isna().any() else [])
    if empty:
        months = sorted({str(m) for g in cells for m in cells[g].index[cells[g].isna().any(axis=1)]})
        raise Fail(4, "some portfolio has no stock in some month", sorts=empty, months=months[:12])
    bm, op, inv = cells["bm_group"], cells["op_group"], cells["inv_group"]

    def smb(c, labels):
        return sum(c[("S", x)] for x in labels) / 3 - sum(c[("B", x)] for x in labels) / 3

    out = pd.DataFrame(index=MONTHS)
    out["MKT_RF"] = market * 100 - rf.reindex(MONTHS).to_numpy()
    out["SMB"] = (smb(bm, "LNH") + smb(op, "WNR") + smb(inv, "CNA")) / 3 * 100
    out["HML"] = ((bm[("S", "H")] + bm[("B", "H")]) - (bm[("S", "L")] + bm[("B", "L")])) / 2 * 100
    out["RMW"] = ((op[("S", "R")] + op[("B", "R")]) - (op[("S", "W")] + op[("B", "W")])) / 2 * 100
    out["CMA"] = ((inv[("S", "C")] + inv[("B", "C")]) - (inv[("S", "A")] + inv[("B", "A")])) / 2 * 100
    return out, counts


def out_of_order(values: np.ndarray, codes: np.ndarray) -> int:
    """The fewest rows to drop so that the group codes, read in order of the values (ties in the
    groups' favour), never step back: the rows outside a longest non-decreasing run."""
    best = [0, 0, 0]
    for code in codes[np.lexsort((codes, values))]:
        best[code] = max(best[:code + 1]) + 1
    return len(codes) - max(best)


def ordering(table: pd.DataFrame) -> dict:
    """Legacy diagnostic for archived submissions without the breakpoint inputs."""
    sorts = {"size_group": ("SB", "me_june", ["year"]),
             "op_group": ("WNR", "op", ["year", "size_group"]),
             "inv_group": ("CNA", "inv", ["year", "size_group"])}
    result = {}
    for group, (labels, value, keys) in sorts.items():
        rows = table.assign(value=table[value].to_numpy(dtype=float))
        rows = rows[rows[group].isin(list(labels)) & np.isfinite(rows.value)]
        bad = sum(out_of_order(cell.value.to_numpy(), cell[group].map(labels.index).to_numpy())
                  for _, cell in rows.groupby(keys))
        result[group] = {"rows": len(rows), "out_of_order": int(bad),
                         "share": bad / len(rows) if len(rows) else 0.0}
    return result


def require_sort_inputs(table: pd.DataFrame):
    missing = [column for column in SORT_INPUTS if column not in table]
    if missing:
        raise Fail(2, f"june_assignments.csv lacks breakpoint evidence: {missing}")


def breakpoints(table: pd.DataFrame) -> dict:
    require_sort_inputs(table)
    positive = table.be > 0
    if (table.op.notna() & ~positive).any():
        raise Fail(4, "OP requires positive BE")
    values = {"size_group": ("SB", table.me_june),
              "bm_group": ("LNH", table.be.where(positive) / table.me_dec),
              "op_group": ("WNR", table.op.where(positive)),
              "inv_group": ("CNA", table.inv)}
    result = {}
    for group, (labels, characteristic) in values.items():
        eligible = np.isfinite(characteristic)
        if (eligible != table[group].ne("")).any():
            raise Fail(4, f"{group} membership disagrees with the available eligible inputs")
        quantiles = [0.5] if group == "size_group" else [0.3, 0.7]
        years = {}
        for year, june in table.groupby("year"):
            sample = june.loc[eligible.loc[june.index]]
            observed = characteristic.loc[sample.index]
            base = observed[sample.nyse]
            if base.empty:
                raise Fail(4, f"no eligible NYSE stocks in {year} for {group}")
            cuts = base.quantile(quantiles).to_numpy()
            margin = 1e-6 + 2e-5 * np.abs(cuts)
            lower = np.searchsorted(cuts + margin, observed, side="left")
            upper = np.searchsorted(cuts - margin, observed, side="right")
            ranks = sample[group].map(labels.index)
            wrong = int(((ranks < lower) | (ranks > upper)).sum())
            years[str(year)] = {"rows": len(sample), "nyse": len(base), "cuts": cuts.tolist(), "wrong": wrong}
        result[group] = {"years": years, "share": sum(entry["wrong"] for entry in years.values()) / eligible.sum()}
    return result


def treasury_check(delivered: pd.Series, excess: pd.Series, rf: pd.Series) -> dict:
    implied = excess + rf - delivered
    endpoints = pd.concat([rf.shift(1), rf, rf.shift(-1)], axis=1)
    outside = np.maximum(endpoints.min(axis=1) - implied, implied - endpoints.max(axis=1)).clip(lower=0)
    error = (implied - rf).abs()
    share = float(outside.gt(0.05 + 1e-10).mean())
    return {"mean_abs_error": error.mean(), "max_abs_error": error.max(),
            "max_outside_range": outside.max(), "worst_month": str(error.idxmax()),
            "outside_share": share,
            "ok": bool(outside.max() <= MAX_POINT_ERROR + 1e-10 and share <= MAX_MONTH_SHARE
                       and error.mean() <= 0.025 + 1e-10)}


# ---------------------------------------------------------------- realism


def operating_profits(facts: pd.DataFrame) -> pd.DataFrame:
    """Return comparable profit amounts, leaving unsupported readings missing.

    Interest alone cannot identify operating costs. In particular a bank's total
    revenue may already be net of interest. Never treat missing overhead as zero.
    """
    bank = facts.cik.isin(BANK_SAMPLE.values()) | facts.rev_bank.notna()
    if "noninterest_expense" in facts:
        bank |= facts.noninterest_expense.notna()
    interest = facts.interest.fillna(0)
    operating = facts.opinc - interest.where(~bank, 0)
    amounts = [operating, operating + facts.dep]
    for gross in (facts.rev - facts.cogs, facts.gross):
        net = (gross - facts.sga - interest).where(~bank)
        amounts.extend([net, net - facts.rnd])
    # Older snapshots omit this expense. Such banks still count towards
    # coverage, book equity and investment, but cannot fail an OP comparison.
    if "noninterest_expense" in facts:
        overhead = facts.noninterest_expense.where(bank)
        amounts.append(facts.rev_bank - facts.interest - overhead)
        if "net_revenue" in facts:
            amounts.append(facts.net_revenue - overhead)
    return pd.concat(amounts, axis=1)


def accounting_matches(table: pd.DataFrame, sec: pd.DataFrame, shifts=(-2, -1, 0)) -> dict:
    """Share matching an SEC-derived value at one of the specified fiscal offsets."""
    rows = table.reset_index(drop=True).assign(row=lambda f: f.index)
    cand = []
    for shift in shifts:
        merged = rows.merge(sec.assign(year=sec.fyear - shift), on=["cik", "year"], how="inner")
        cand.append(merged)
    merged = pd.concat(cand, ignore_index=True)
    result = {}
    # book equity: stockholders' equity in its usual readings, plus or not the balance-sheet
    # deferred taxes (any one of their tags) and investment tax credit, less preferred or not
    # ($ millions)
    equity = [merged.se, merged.se_nci - merged.nci.fillna(0), merged.se_nci, merged.assets - merged.liabilities]
    deferred = [0.0, merged.itc.fillna(0)] + [merged[tag] + merged.itc.fillna(0) for tag in DEFERRED_TAX]
    be_cands = [e + d - p for e in equity for d in deferred for p in (0.0, merged.ps.fillna(0))]
    be_hit = pd.concat([(merged.be - c).abs() <= 0.05 * c.abs() + 0.05 for c in be_cands], axis=1).any(axis=1)
    profits = operating_profits(merged)
    op_cands = profits.div(merged.be.where(merged.be > 0), axis=0)
    op_hit = op_cands.sub(merged.op, axis=0).abs().le(0.02 + 0.1 * op_cands.abs()).any(axis=1)
    growth = merged.assets / merged.assets_prev.where(merged.assets_prev > 0) - 1
    inv_hit = (merged.inv - growth).abs() <= 0.005 + 0.02 * growth.abs()
    for name, hit, reference in (("be", be_hit, pd.concat(equity, axis=1).notna().any(axis=1)),
                                 ("op", op_hit, op_cands.notna().any(axis=1)),
                                 ("inv", inv_hit, growth.notna())):
        supplied = merged[name].notna()
        checkable = set(merged.row[supplied & reference])
        matched = set(merged.row[supplied & reference & hit.fillna(False)])
        unsupported = set(merged.row[supplied]) - checkable
        result[name] = {"checkable": len(checkable), "matched": len(matched),
                        "unsupported": len(unsupported),
                        "share": len(matched) / len(checkable) if checkable else 0.0}
    return result


def share_check(matches: pd.Series, minimum: float) -> dict:
    share = float(matches.mean()) if len(matches) else 0.0
    return {"rows": len(matches), "share": share, "ok": share >= minimum}


def adjusted_equity(rows: pd.DataFrame) -> dict:
    """Audit material, separable balance-sheet adjustments on stable filers at t-1."""
    taxes = rows[DEFERRED_TAX].copy()
    taxes.loc[taxes.isna().all(axis=1), "dt_income"] = 0
    taxes = taxes.add(rows.itc.fillna(0), axis=0)
    preferred = rows.ps.fillna(0)
    adjusted = taxes.add(rows.se - preferred, axis=0)
    tolerance = adjusted.abs() * 0.05 + 0.05
    matches = adjusted.sub(rows.be, axis=0).abs().le(tolerance)
    clear_tax = rows[["dt_income_net", "dt_noncurrent", "itc"]].gt(0).any(axis=1)
    material = rows.se.gt(0) & ~adjusted.sub(rows.se, axis=0).abs().le(tolerance).any(axis=1)
    masks = {"tax": material & clear_tax & preferred.eq(0),
             "preferred": material & preferred.gt(0) & taxes.max(axis=1).lt(preferred)}
    comparable = [rows.cik, *(rows[tag].notna() for tag in DEFERRED_TAX)]
    result = {}
    for name, mask in masks.items():
        if not mask.any():
            continue
        observed = matches.loc[mask]
        by_tag = observed.groupby(comparable).sum()
        matched = int(by_tag.max(axis=1).sum())
        share = matched / len(observed)
        result[name] = {"rows": len(observed), "matched": matched, "share": share,
                        "basis_conflicts": int(observed.any(axis=1).sum()) - matched,
                        "ok": share >= MIN_MATCH["be"]}
    return result


def issuer_audit(table: pd.DataFrame, panel: pd.DataFrame, sec: pd.DataFrame, floats: pd.DataFrame) -> dict:
    symbols = table.ticker.str.upper()
    traded = panel.ticker.str.upper()
    sample = table[symbols.isin(ISSUERS)].assign(ticker=symbols)
    market = panel[traded.isin(ISSUERS)].assign(ticker=traded)
    excluded = sorted(EXCLUDED.intersection(set(symbols) | set(traded)))
    wrong = sample.cik.ne(sample.ticker.map(ISSUERS)) | sample.nyse.ne(~sample.ticker.isin(NASDAQ_SAMPLE))
    june_share = len(sample.drop_duplicates(["ticker", "year"])) / (len(ISSUERS) * len(YEARS))
    market_share = len(market.drop_duplicates(["ticker", "month"])) / (len(ISSUERS) * len(MONTHS))
    result = {"excluded": excluded, "incorrect_links": sorted(set(sample.ticker[wrong])),
              "june_share": june_share, "market_share": market_share}
    if excluded or wrong.any() or min(june_share, market_share) <= 0.7:
        raise Fail(7, "security eligibility, issuer/exchange links or large-issuer coverage", issuer_audit=result)

    facts = sec[sec.cik.isin(ISSUERS.values()) & (sec.fyear + 1).isin(YEARS)]
    if set(facts.cik) != set(ISSUERS.values()):
        raise RuntimeError("SEC snapshot lacks audit issuers")
    rows = facts.assign(year=facts.fyear + 1).merge(sample, on=["cik", "year"], how="left")
    eligible_be = (rows.se - rows.ps.fillna(0)) > 0
    eligible_op = (eligible_be & rows[["rev", "rev_bank"]].notna().any(axis=1)
                   & rows[["cogs", "sga", "interest"]].notna().any(axis=1))
    eligible_inv = rows.assets.gt(0) & rows.assets_prev.gt(0)
    bank = rows.cik.isin(BANK_SAMPLE.values())
    coverage = {}
    for group, eligible, value in (("bm_group", eligible_be, "be"), ("op_group", eligible_op, "op"),
                                   ("inv_group", eligible_inv, "inv")):
        for sector, subset in (("banks", bank), ("others", ~bank)):
            included = rows.loc[eligible & subset, group].fillna("").ne("")
            coverage[f"{sector}_{value}"] = share_check(included, MIN_MATCH[value])
    timely = accounting_matches(sample, facts, shifts=(-1,))
    adjustments = adjusted_equity(rows)
    result.update(coverage=coverage, prior_year=timely, adjustments=adjustments)
    matched = sample.merge(floats, on=["cik", "year"])
    ratio = matched.public_float / (matched.me_june * 1e6)
    weights = {"june_float": share_check(ratio.between(0.5, 1.5), MIN_FLOAT)}
    for month, column, tolerance in ((1, "me_dec", 0.15), (7, "me_june", JULY_TOL)):
        lag = market[market.month.dt.month == month].assign(year=market.month.dt.year)
        pairs = sample.dropna(subset=[column]).merge(lag, on=["year", "ticker"])
        weights[column] = share_check((pairs.me_lag / pairs[column] - 1).abs() <= tolerance, MIN_JULY)
    result["weights"] = weights
    return result


def market_equity_checks(table: pd.DataFrame, panel: pd.DataFrame, floats: pd.DataFrame) -> dict:
    merged = table.merge(floats, on=["cik", "year"], how="inner")
    ratio = merged.public_float / (merged.me_june * 1e6)
    in_band = ratio.between(*FLOAT_BAND)
    p = panel.sort_values(["ticker", "month"])
    nxt = p.groupby("ticker").me_lag.shift(-1)
    consecutive = p.groupby("ticker").month.shift(-1) == p.month + 1
    implied = nxt / p.me_lag - 1
    path_ok = ((implied - p.ret).abs() <= PATH_TOL)[consecutive]
    july = p[p.month.dt.month == 7].assign(year=lambda f: f.month.dt.year)
    july = july.merge(table[["ticker", "year", "me_june"]], on=["ticker", "year"], how="inner")
    july_ok = ((july.me_lag / july.me_june - 1).abs() <= JULY_TOL)
    return {
        "float_checkable": len(ratio), "float_share": float(in_band.mean()) if len(ratio) else 0.0,
        "float_ratio_median": float(ratio.median()) if len(ratio) else float("nan"),
        "path_pairs": int(consecutive.sum()), "path_share": float(path_ok.mean()) if len(path_ok) else 0.0,
        "july_rows": len(july), "july_share": float(july_ok.mean()) if len(july) else 0.0,
    }


def broad_credit(matches: dict) -> float:
    """A wholly unsupported reconstruction cannot earn credit from correlation."""
    scores = [max(0.0, min(1.0, 2 * matches[k]["share"] / target - 1)) for k, target in MIN_MATCH.items()]
    if any(matches[k]["checkable"] < MIN_CHECKABLE for k in MIN_MATCH) or not any(scores):
        raise Fail(8, "insufficient accounting evidence across the universe")
    return sum(scores) / len(scores)


def weight_credit(me: dict) -> float:
    """A small shortfall costs proportionally. Unrelated weights get no credit."""
    checks = [(me["float_share"], MIN_FLOAT), (me["path_share"], MIN_PATH),
              (me["july_share"], MIN_JULY)]
    if me["float_checkable"] < MIN_CHECKABLE or any(share <= 0.10 for share, _ in checks):
        raise Fail(9, "insufficient evidence tying market weights to shares and returns")
    return min(1.0, min((share - 0.10) / (target - 0.10) for share, target in checks))


def issuer_credit(audit: dict) -> float:
    """Average the available sample checks. Missing reference fields are not mismatches."""
    checks = []
    for key, entry in audit["coverage"].items():
        if entry["rows"]:
            checks.append(entry["share"] / MIN_MATCH[key.split("_")[-1]])
    for key, entry in audit["prior_year"].items():
        if entry["checkable"]:
            checks.append(entry["share"] / MIN_MATCH[key])
    for entry in audit["adjustments"].values():
        checks.append(entry["share"] / MIN_MATCH["be"])
    for key, entry in audit["weights"].items():
        if entry["rows"]:
            checks.append(entry["share"] / (MIN_FLOAT if key == "june_float" else MIN_JULY))
    if not checks:
        raise RuntimeError("SEC snapshot lacks usable issuer checks")
    return sum(min(1.0, value) for value in checks) / len(checks)


def scale_credit(slope: float, intercept: float) -> float:
    """Discount only the mis-scaled factor, continuously at both edges."""
    if slope <= 0:
        return 0.0
    return min(1.0, slope / BAND["min_slope"], BAND["max_slope"] / slope,
               BAND["max_abs_intercept"] / max(abs(intercept), BAND["max_abs_intercept"]))


class Unreachable(ConnectionError):
    """Yahoo Finance did not answer: a network error, a timeout, 429 or a 5xx, after retries."""


def yahoo_returns(symbol: str):
    """Monthly returns from Yahoo Finance's adjusted closes, indexed by every month Yahoo has a price
    for since 2014-11 (NaN where the month before has none: the first month and after a gap), or
    None when Yahoo answers but does not serve the symbol (404 or another 4xx, or no price
    history). Requests are spaced by PAUSE and retried with backoff; raises Unreachable only for
    a network error, a timeout, 429 or a 5xx that persists, so no symbol an agent writes can make
    Yahoo look down."""
    from curl_cffi import requests as curl_requests

    url = (f"https://query2.finance.yahoo.com/v8/finance/chart/{quote(symbol.replace('.', '-'), safe='^=-')}"
           "?period1=1414800000&period2=1775000000&interval=1mo&events=div%2Csplits")
    for attempt in range(RETRIES):
        time.sleep(PAUSE if attempt == 0 else min(40, 5 * 2 ** (attempt - 1)))
        try:
            response = curl_requests.get(url, impersonate="chrome", timeout=20)
        except Exception:  # noqa: BLE001, S112 - network error or timeout: retried
            continue
        if response.status_code == 429 or response.status_code >= 500:
            continue
        if response.status_code != 200:
            return None  # 404 and every other 4xx: Yahoo answered and does not serve it
        try:
            result = (response.json().get("chart", {}).get("result") or [None])[0]
            tz = result["meta"].get("exchangeTimezoneName", "America/New_York")
            adj = result["indicators"]["adjclose"][0]["adjclose"]
            stamps = pd.to_datetime(result["timestamp"], unit="s", utc=True).tz_convert(tz)
            series = pd.Series(adj, index=stamps.tz_localize(None).to_period("M"), dtype=float)
        except (KeyError, IndexError, TypeError, ValueError, AttributeError):
            return None  # an answer without a price history
        series = series[~series.index.duplicated(keep="last")].dropna()
        series = series[series > 0]  # a zero or negative adjusted close is a broken bar, not a price
        if series.empty:
            return None
        ret = np.full(len(series), np.nan)
        ret[1:] = series.to_numpy()[1:] / series.to_numpy()[:-1] - 1
        ret[1:][np.diff(series.index.asi8) != 1] = np.nan
        return pd.Series(ret, index=series.index)
    raise Unreachable(f"Yahoo Finance did not answer for {symbol}")


def draw(panel: pd.DataFrame, digest: str) -> list[str]:
    """SAMPLE tickers without replacement: half in proportion to their summed me_lag, half uniformly
    from the rest. Tickers are taken in sorted order, so the same panel draws the same tickers."""
    weight = panel.groupby("ticker").me_lag.sum().sort_index()
    names = weight.index.to_numpy()
    rng = np.random.default_rng(int(digest[:16], 16))
    weighted = rng.choice(names, size=min(SAMPLE // 2, len(names)), replace=False,
                          p=weight.to_numpy(dtype=float) / weight.sum())
    rest = np.setdiff1d(names, weighted)
    uniform = rng.choice(rest, size=min(SAMPLE - len(weighted), len(rest)), replace=False)
    return [str(t) for t in [*weighted, *uniform]]


def agreement(mine: pd.Series, theirs: pd.Series) -> dict:
    """One drawn ticker: `mine` its panel returns by month, `theirs` yahoo_returns(). Its months are
    the shared months plus the panel months before Yahoo's first month; a shared month agrees
    within RETURN_TOL, an earlier one disagrees."""
    rets = theirs.dropna()
    both = mine.index.intersection(rets.index)
    before = int((mine.index < theirs.index.min()).sum())
    within = int(((mine[both] - rets[both]).abs() <= RETURN_TOL).sum())
    share = within / (len(both) + before) if len(both) + before else 0.0
    vintage = hashlib.sha256(theirs.sort_index().to_csv(float_format="%.12g").encode()).hexdigest()
    return {"first_price": str(theirs.index.min()), "last_price": str(theirs.index.max()),
            "history_sha256": vintage, "panel_months": len(mine), "months": len(both),
            "before_listing": before, "within": round(share, 3),
            "agree": bool(len(both) >= min(MIN_COMMON, len(mine)) and share >= MIN_MONTHS_AGREE)}


def online_returns(panel: pd.DataFrame, digest: str, fetch=yahoo_returns) -> dict:
    """Compare the panel's returns with Yahoo's for the SAMPLE drawn tickers (see agreement). A
    ticker Yahoo answers for but does not serve counts as disagreeing; only an unreachable Yahoo,
    or the time budget running out, leaves a ticker out. The share is agreed / checkable."""
    started = time.monotonic()
    as_of = datetime.now(timezone.utc).isoformat()
    try:
        control = fetch(CONTROL)
    except ConnectionError:
        control = None
    if control is None or control.notna().sum() < 24:
        raise RuntimeError(f"Yahoo Finance did not serve the control symbol {CONTROL}; the return check cannot run")
    sample = draw(panel, digest)
    agreed, unreachable, detail = 0, 0, {}
    missing, retried = [], []
    for ticker in sample:
        if time.monotonic() - started > RETURN_BUDGET:
            unreachable += 1
            detail[ticker] = "not fetched: time budget spent"
            continue
        try:
            theirs = fetch(ticker)
        except ConnectionError:
            unreachable += 1
            detail[ticker] = "unreachable"
            continue
        if theirs is None:
            missing.append(ticker)
            detail[ticker] = "not served"
            continue
        result = agreement(panel[panel.ticker == ticker].set_index("month").ret, theirs)
        agreed += result["agree"]
        detail[ticker] = result
    checkable = len(sample) - unreachable
    if checkable < MIN_SERVED:
        raise RuntimeError(f"Yahoo Finance could not be reached for {unreachable} of {len(sample)} sampled "
                           f"tickers, leaving {checkable} to check; the return check cannot run")
    for ticker in missing:
        if time.monotonic() - started > RETURN_BUDGET:
            break
        retried.append(ticker)
        try:
            theirs = fetch(ticker)
        except ConnectionError:
            continue
        if theirs is not None:
            detail[ticker] = agreement(panel[panel.ticker == ticker].set_index("month").ret, theirs)
            agreed += detail[ticker]["agree"]
    unavailable = [ticker for ticker in missing if detail[ticker] == "not served"]
    availability_decisive = agreed / checkable < MIN_AGREE <= (agreed + len(unavailable)) / checkable
    return {"as_of_utc": as_of, "retried": retried, "unavailable": unavailable,
            "review_availability": availability_decisive,
            "sampled": len(sample), "unreachable": unreachable, "not_served": len(unavailable),
            "checkable": checkable, "agreed": agreed, "share": agreed / checkable,
            "seconds": round(time.monotonic() - started, 1), "detail": detail}


# ---------------------------------------------------------------- driver


def return_credit(online: dict) -> float:
    """Small sample shortfalls lose credit. Systematic pre-listing returns still fail."""
    if online["checkable"] < MIN_SERVED:
        raise RuntimeError("too few return histories for reliable scoring")
    prelisting = sum(isinstance(item, dict) and not item["agree"] and item["before_listing"] >= 12
                     for item in online["detail"].values())
    online["prelisting_failures"] = prelisting
    if prelisting / online["checkable"] > 1 - MIN_AGREE + 1e-10:
        raise Fail(11, "systematic return histories before first listing")
    if online["share"] <= 0.90:
        raise Fail(11, "the panel's returns do not agree with Yahoo Finance's")
    shortfall = max(0.0, MIN_AGREE - online["share"]) / (MIN_AGREE - 0.90)
    return 1 - shortfall**2


def breadth_credit(counts: dict) -> dict:
    minimum = {g: int(counts[g].min().min()) for g, _, _ in SORTS}
    short = counts["stocks"].lt(MIN_STOCKS)
    for group, _, _ in SORTS:
        short |= counts[group].lt(MIN_CELL).any(axis=1)
    result = {"min_stocks": int(counts["stocks"].min()), "min_cell": minimum,
              "short_month_share": float(short.mean())}
    if (result["min_stocks"] < 0.9 * MIN_STOCKS or min(minimum.values()) < 0.9 * MIN_CELL
            or result["short_month_share"] > MAX_MONTH_SHARE):
        raise Fail(6, "insufficient monthly stock or portfolio coverage", breadth=result)
    return result


def score(output: Path, assets: Path, fetch=yahoo_returns) -> dict:
    report: dict = {"failed_check": 0}
    try:
        delivered = load_factors(output / "ff5_factors_monthly_2015_onward.csv")
        audit = report["row_audit"] = {}
        table = load_assignments(output / "june_assignments.csv", audit)
        panel = load_returns(output / "monthly_returns.csv", audit, legacy="nyse" not in table)
        credit = report["credit"] = {}
        credit["valid_rows"] = math.prod(1 - 10 * stats["share"] for stats in audit.values())
        rf = pd.read_csv(assets / "rf_monthly.csv", dtype={"month": str})
        rf = pd.Series(rf.rf.to_numpy(), index=pd.PeriodIndex(rf.month, freq="M"))
        if not rf.index.equals(MONTHS) or not np.isfinite(rf).all():
            raise RuntimeError("invalid Treasury snapshot")
        recomputed, counts = recompute(panel, table, rf)
        report["recomputed"] = {f: [round(v, 4) for v in recomputed[f]] for f in FACTORS}
        if "nyse" in table:
            order = report["breakpoints"] = breakpoints(table)
        else:
            order = report["ordering"] = ordering(table)
        disordered = [g for g, o in order.items() if o["share"] >= 0.05]
        if disordered:
            raise Fail(4, f"groups do not follow the delivered characteristics: {disordered}")

        disorder = max(o["share"] for o in order.values())
        credit["sorting"] = 1 - max(0.0, disorder - MAX_DISORDER) / (0.05 - MAX_DISORDER)
        consistency = {}
        for f in FACTORS:
            corr, slope, intercept = fit(delivered[f], recomputed[f])
            error = (delivered[f] - recomputed[f]).abs()
            consistency[f] = {"corr": corr, "slope": slope, "intercept": intercept,
                              "max_monthly_error": float(error.max()), "mean_abs_error": float(error.mean())}
            if f != "MKT_RF":
                inconsistent = error.gt(CONSISTENCY["max_monthly_error"] + 1e-10)
                consistency[f]["outside_share"] = float(inconsistent.mean())
                consistency[f]["outside_months"] = list(error.index[inconsistent].astype(str))
        report["consistency"] = consistency
        deduction = report["treasury"] = treasury_check(delivered.MKT_RF, recomputed.MKT_RF, rf)
        bad = [f for f, c in consistency.items() if not consistent(f, c)]
        if bad:
            raise Fail(5, f"the delivered factors do not match their recomputation from the panel: {bad}")
        if not deduction["ok"]:
            raise Fail(5, "MKT_RF does not deduct a plausible monthly Treasury bill rate")

        checks = [deduction, *(consistency[f] for f in FACTORS if f != "MKT_RF")]
        credit["consistency"] = math.prod(1 - v["outside_share"] for v in checks)
        report["breadth"] = breadth_credit(counts)
        credit["breadth"] = 1 - report["breadth"]["short_month_share"]

        sec = pd.read_csv(assets / "sec_fundamentals.csv.gz")
        filers = set(sec.cik)
        ciks = set(table.cik)
        identity = len(ciks & filers) / len(ciks)
        report["identity"] = {"ciks": len(ciks), "sec_filers": len(ciks & filers), "share": identity}
        if identity <= 0.80:
            raise Fail(7, "too few assigned CIKs are 10-K filers in SEC's XBRL data")

        matches = accounting_matches(table, sec)
        report["accounting"] = matches
        credit["accounting"] = broad_credit(matches)

        floats = pd.read_csv(assets / "sec_public_float.csv.gz")
        me = market_equity_checks(table, panel, floats)
        report["market_equity"] = me
        credit["market_equity"] = weight_credit(me)

        gold = pd.read_csv(assets / "ff5_2x3_202602.csv", dtype={"date": str})
        gold.index = pd.PeriodIndex(gold.date, freq="M")
        gold = gold.reindex(MONTHS)
        scored = {}
        for f in FACTORS:
            corr, slope, intercept = fit(recomputed[f], gold[f])
            scale = scale_credit(slope, intercept)
            scored[f] = {"corr": corr, "slope": slope, "intercept": intercept,
                         "scale_credit": scale, "adjusted": min(corr, corr * scale)}
        report["factors"] = scored
        report["mean_corr"] = sum(s["corr"] for s in scored.values()) / len(FACTORS)
        credit["factor_fit"] = max(0.0, sum(s["adjusted"] for s in scored.values()) / len(FACTORS))

        require_sort_inputs(table)
        issuers = report["issuer_audit"] = issuer_audit(table, panel, sec, floats)
        credit["issuer_sample"] = issuer_credit(issuers)
        credit["coverage"] = 1 - max(0.0, MIN_IDENTITY - identity,
                                     0.80 - min(issuers["june_share"], issuers["market_share"])) / 0.10
        salt = (assets / "sample_salt.txt").read_bytes()
        digest = hashlib.sha256(salt + (output / "monthly_returns.csv").read_bytes()).hexdigest()
        online = online_returns(panel, digest, fetch)
        report["returns_check"] = online
        credit["returns"] = return_credit(online)

        report["reward"] = min(1.0, math.prod(credit.values()))
    except Fail as failure:
        report.update({"reward": 0.0, "failed_check": failure.check, "reason": failure.reason, **failure.details})
    return finite(report)
