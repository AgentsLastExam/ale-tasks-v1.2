"""Reference solution: rebuild the monthly Fama/French 2x3 five factors for 2015-01..2026-02 from
the sources the instruction allows, and write the three deliverables.

Sources, all fetched live: SEC's company_tickers_exchange.json (universe, exchange), the bulk
submissions.zip (entity type, SIC code, state of incorporation) and companyfacts.zip (XBRL
accounting, shares outstanding); Yahoo Finance monthly bars through yfinance (adjusted and
split-adjusted closes, splits); FRED DGS1MO (one-month Treasury rate).

Conventions (one honest reading of the method in the instruction; not the only valid one):
- Universe: one security per CIK (its first ordinary ticker in the SEC file) on NYSE, NYSE American or Nasdaq,
  an operating company incorporated in a US state or DC that files 10-K
  reports, excluding REITs (SIC 6798), blank checks (6770), commodity trusts (6221) and funds
  (6722, 6726). This is today's listing, so firms delisted since are missing.
- Market equity: split-adjusted close times the latest dei:EntityCommonStockSharesOutstanding
  (summed over share classes on one date), restated in today's share units with Yahoo's splits.
  Cleaning: a share count 3x off its neighbours (XBRL scale errors) is dropped; ME is dropped
  where the price undone for splits is above $20,000 or below $0.0001 or ME exceeds 1,000 times
  total assets (Yahoo over-adjusts some penny stocks for reverse splits), and for a holding
  year when the June public float and ME disagree by more than 50x or float exceeds ME twice;
  returns above 1,000% are dropped.
- Accounting for June of year t: the fiscal year whose balance-sheet date falls in calendar
  year t-1 (a 52/53-week year ending by January 7 counts as the year before), as first
  reported in a 10-K. BE = stockholders' equity (else equity including noncontrolling
  interests less those interests, else assets less liabilities), plus one deferred liability
  and any investment tax credit, less preferred stock. Prefer net, then noncurrent, then
  gross liabilities. Use the combined tax-liability tag only as a fallback.
  OP = (operating income + depreciation and amortization - interest expense) / BE: Compustat's
  cost of goods sold excludes depreciation and its SG&A includes R&D, so revenue - COGS - SG&A
  is operating income before depreciation; firms without operating income use revenue - cost
  of revenue - SG&A - R&D - interest. INV = assets(t-1) / assets(t-2) - 1.
- Breakpoints from the NYSE-listed stocks; value weights are last month's market equity; the
  risk-free rate is the last DGS1MO yield of the month before / 12.

Variants for calibration cases: "alternative" takes the month's mean DGS1MO; "components" computes OP from
revenue - cost of revenue - SG&A - interest without R&D (its RMW falls outside the band); "items"
computes it item by item as the instruction reads with Compustat's items: revenue - cost of
goods sold (the XBRL tag without depreciation where a company uses it) - SG&A - R&D - interest;
"deftax" prefers the gross rather than net or noncurrent deferred tax tag; "dividends"
computes each month's total return from the split-adjusted close and the dividends instead of
the adjusted close: (close + dividends) / last month's close - 1.

usage: python ff5_reference.py --out OUTPUT_DIR --work WORK_DIR
       [--variant alternative|components|items|deftax|dividends]
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
import requests

SEC_HEADERS = {"User-Agent": "ff5-reconstruction research contact@example.org"}
FIRST, LAST = pd.Period("2015-01", "M"), pd.Period("2026-02", "M")
YEARS = list(range(2014, 2026))
US_STATES = set(
    "AL AK AZ AR CA CO CT DE FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM "
    "NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY DC".split()
)
EXCLUDED_SIC = {"6798", "6770", "6221", "6722", "6726"}
NON_COMMON = re.compile(r"-(P[A-Z]?|WT|WS|UN|U|W|R|RI|RT)$")

REVENUE = ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
           "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
           "SalesRevenueGoodsNet", "RevenuesNetOfInterestExpense"]
BANK_REVENUE = ["InterestAndDividendIncomeOperating", "NoninterestIncome"]
COGS = ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold",
        "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization", "CostOfServices"]
# cost of goods sold without depreciation first, as Compustat's (the "items" variant)
COGS_EX_DA = ["CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization", "CostOfRevenue",
              "CostOfGoodsAndServicesSold", "CostOfGoodsSold", "CostOfServices"]
SGA = ["SellingGeneralAndAdministrativeExpense"]
SGA_PARTS = ["GeneralAndAdministrativeExpense", "SellingAndMarketingExpense"]
RND = ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"]
INTEREST = ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"]
OPERATING_INCOME = ["OperatingIncomeLoss"]
DEPRECIATION = ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                "DepreciationAmortizationAndAccretionNet", "Depreciation"]
EQUITY = ["StockholdersEquity"]
EQUITY_NCI = ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"]
NCI = ["MinorityInterest"]
PREFERRED = ["PreferredStockValue", "PreferredStockValueOutstanding"]
# balance-sheet deferred taxes, the gross liability first (the "deftax" variant), and the
# investment tax credit
GROSS_TAX = ["DeferredIncomeTaxLiabilities", "DeferredTaxLiabilities"]
NET_OR_NONCURRENT_TAX = ["DeferredIncomeTaxLiabilitiesNet", "DeferredTaxLiabilitiesNoncurrent"]
OTHER_TAX = ["DeferredIncomeTaxesAndOtherTaxLiabilitiesNoncurrent"]
DEFERRED_TAX = NET_OR_NONCURRENT_TAX + GROSS_TAX + OTHER_TAX
TAX_CREDIT = ["AccumulatedDeferredInvestmentTaxCredit", "InvestmentTaxCredit"]
INSTANTS = ["Assets", "Liabilities"] + EQUITY + EQUITY_NCI + NCI + PREFERRED + DEFERRED_TAX + TAX_CREDIT
FLOWS = REVENUE + BANK_REVENUE + COGS + SGA + SGA_PARTS + RND + INTEREST + OPERATING_INCOME + DEPRECIATION
ANNUAL_FORMS = {"10-K", "10-K/A", "10-KT", "10-KT/A"}


def log(*args):
    print(time.strftime("%H:%M:%S"), *args, flush=True)


def download(url: str, path: Path, headers=None) -> Path:
    if path.exists() and path.stat().st_size > 0:
        return path
    part = path.with_name(path.name + ".part")
    for attempt in range(6):
        try:
            with requests.get(url, headers=headers, stream=True, timeout=300) as response:
                response.raise_for_status()
                with open(part, "wb") as handle:
                    for chunk in response.iter_content(1 << 22):
                        handle.write(chunk)
            part.rename(path)
            log("downloaded", url, path.stat().st_size, "bytes")
            return path
        except Exception as exc:  # noqa: BLE001 - retried, then raised
            log("download failed", url, repr(exc)[:200])
            time.sleep(15 * (attempt + 1))
    raise RuntimeError(f"could not download {url}")


# ---------------------------------------------------------------- universe


def universe(work: Path, variant: str = "reference") -> pd.DataFrame:
    tickers = json.loads(download("https://www.sec.gov/files/company_tickers_exchange.json",
                                  work / "company_tickers_exchange.json", SEC_HEADERS).read_text())
    rows, seen = [], set()
    for cik, name, ticker, exchange in tickers["data"]:
        if exchange not in ("NYSE", "NYSE American", "Nasdaq") or not ticker or cik in seen:
            continue
        if NON_COMMON.search(ticker) or (len(ticker) == 5 and ticker[-1] in "WURP" and exchange == "Nasdaq"):
            continue
        seen.add(cik)
        rows.append({"cik": int(cik), "ticker": ticker, "exchange": exchange, "name": name})
    frame = pd.DataFrame(rows)
    subs = download("https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip",
                    work / "submissions.zip", SEC_HEADERS)
    keep = []
    with zipfile.ZipFile(subs) as archive:
        names = set(archive.namelist())
        for row in frame.itertuples():
            entry = f"CIK{row.cik:010d}.json"
            if entry not in names:
                continue
            info = json.loads(archive.read(entry))
            state = (info.get("stateOfIncorporation") or "").upper()
            if info.get("entityType") != "operating" or info.get("sic") in EXCLUDED_SIC:
                continue
            if state not in US_STATES:
                continue
            keep.append(row.cik)
    frame = frame[frame.cik.isin(keep)].reset_index(drop=True)
    log("universe after SEC filters:", len(frame))
    return frame


# ---------------------------------------------------------------- company facts

_ARCHIVE = None


def _open(path):
    global _ARCHIVE
    _ARCHIVE = zipfile.ZipFile(path)


def _annual(entries, flow):
    """{balance-sheet or period end date: value} from 10-K facts, first-reported value."""
    best = {}
    for item in entries:
        if item.get("form") not in ANNUAL_FORMS:
            continue
        end = item.get("end")
        if flow:
            start = item.get("start")
            if not start:
                continue
            days = (pd.Timestamp(end) - pd.Timestamp(start)).days
            if not 330 <= days <= 400:
                continue
        elif item.get("fp") != "FY":
            continue
        filed = item.get("filed", "9999")
        formation = int(end[:4]) + (0 if end[5:] <= "01-07" else 1)
        if filed > f"{formation}-06-30":
            continue
        if end not in best or filed < best[end][0]:
            best[end] = (filed, float(item["val"]))
    return {end: value for end, (filed, value) in best.items()}


def company(cik: int) -> dict | None:
    try:
        data = json.loads(_ARCHIVE.read(f"CIK{cik:010d}.json"))
    except KeyError:
        return None
    facts = data.get("facts", {})
    gaap, dei = facts.get("us-gaap", {}), facts.get("dei", {})
    forms = {item.get("form") for tag in gaap.values() for unit in tag.get("units", {}).values()
             for item in unit}
    if not forms & {"10-K", "10-KT"}:
        return None
    shares, filed = {}, {}
    for item in dei.get("EntityCommonStockSharesOutstanding", {}).get("units", {}).get("shares", []):
        key = (item["end"], item.get("accn"))
        shares[key] = shares.get(key, 0.0) + float(item["val"])  # share classes add up
        filed[key] = item.get("filed", "")
    by_end = {}
    for key in sorted(shares, key=lambda k: filed[k]):
        by_end[key[0]] = shares[key]  # the latest filing that reported this date wins
    floats = {}
    for item in dei.get("EntityPublicFloat", {}).get("units", {}).get("USD", []):
        floats[item["end"]] = float(item["val"])
    values = {}
    for tag in INSTANTS + FLOWS:
        entries = gaap.get(tag, {}).get("units", {}).get("USD")
        if entries:
            values[tag] = _annual(entries, tag in FLOWS)
    return {"cik": cik, "shares": by_end, "float": floats, "values": values}


def first(values, tags, end):
    for tag in tags:
        value = values.get(tag, {}).get(end)
        if value is not None:
            return value
    return None


def accounting(record: dict, variant: str) -> dict:
    """{calendar year of fiscal year end: {be, op, assets}} for one company."""
    values = record["values"]
    ends = sorted(values.get("Assets", {}))
    by_year = {}
    for end in ends:
        # a 52/53-week year ending in the first days of January belongs to the year before
        year = int(end[:4]) - (1 if end[5:7] == "01" and int(end[8:10]) <= 7 else 0)
        by_year[year] = end  # a fiscal-year change keeps the later year end
    out = {}
    for year, end in by_year.items():
        assets = values["Assets"][end]
        equity = first(values, EQUITY, end)
        if equity is None:
            with_nci = first(values, EQUITY_NCI, end)
            if with_nci is not None:
                equity = with_nci - (first(values, NCI, end) or 0.0)
            elif values.get("Liabilities", {}).get(end) is not None:
                equity = assets - values["Liabilities"][end]
        be = None
        if equity is not None:
            preferred = first(values, PREFERRED, end) or 0.0
            tax_tags = GROSS_TAX + NET_OR_NONCURRENT_TAX + OTHER_TAX if variant == "deftax" else DEFERRED_TAX
            deferred = first(values, tax_tags, end) or 0.0
            be = equity + deferred + (first(values, TAX_CREDIT, end) or 0.0) - preferred
        revenue = first(values, REVENUE, end)
        if revenue is None and variant != "components":
            parts = [values.get(tag, {}).get(end) for tag in BANK_REVENUE]
            if any(p is not None for p in parts):
                revenue = sum(p or 0.0 for p in parts)
        cogs = first(values, COGS_EX_DA if variant == "items" else COGS, end)
        sga = first(values, SGA, end)
        if sga is None:
            parts = [values.get(tag, {}).get(end) for tag in SGA_PARTS]
            if any(p is not None for p in parts):
                sga = sum(p or 0.0 for p in parts)
        rnd = None if variant == "components" else first(values, RND, end)
        interest = first(values, INTEREST, end)
        op = None
        operating = first(values, OPERATING_INCOME, end)
        eligible = revenue is not None and be is not None and be > 0 and any(
            expense is not None for expense in (cogs, sga, interest))
        if eligible and variant not in ("components", "items") and operating is not None:
            # Compustat's cost of goods sold excludes depreciation and its SG&A includes R&D,
            # so revenue - COGS - SG&A is operating income before depreciation
            op = (operating + (first(values, DEPRECIATION, end) or 0) - (interest or 0)) / be
        elif eligible:
            op = (revenue - (cogs or 0) - (sga or 0) - (rnd or 0) - (interest or 0)) / be
        out[year] = {"be": be, "op": op, "assets": assets}
    return out


def companyfacts(work: Path, ciks: list[int], jobs: int) -> dict:
    path = download("https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip",
                    work / "companyfacts.zip", SEC_HEADERS)
    out = {}
    with concurrent.futures.ProcessPoolExecutor(jobs, initializer=_open, initargs=(path,)) as pool:
        for record in pool.map(company, ciks, chunksize=64):
            if record:
                out[record["cik"]] = record
    log("company facts parsed:", len(out))
    return out


# ---------------------------------------------------------------- prices


def prices(work: Path, tickers: list[str]) -> dict:
    import yfinance as yf

    cache = work / "yahoo_monthly.pkl"
    out = pd.read_pickle(cache) if cache.exists() else {}
    symbols = {t: t.replace(".", "-") for t in tickers}
    pending = [t for t in symbols if t not in out]
    for attempt in range(4):
        missing = []
        for i in range(0, len(pending), 200):
            batch = pending[i:i + 200]
            frame = yf.download([symbols[t] for t in batch], start="2013-11-01", end="2026-03-01",
                                interval="1mo", auto_adjust=False, actions=True,
                                progress=False, threads=True, group_by="ticker")
            for ticker in batch:
                sym = symbols[ticker]
                if isinstance(frame.columns, pd.MultiIndex):
                    if sym not in frame.columns.get_level_values(0):
                        missing.append(ticker)
                        continue
                    one = frame[sym]
                else:
                    one = frame
                one = one.dropna(subset=["Adj Close", "Close"])
                if one.empty:
                    missing.append(ticker)
                    continue
                for action in ("Stock Splits", "Dividends"):
                    if action not in one:
                        one = one.assign(**{action: 0.0})
                out[ticker] = one[["Adj Close", "Close", "Stock Splits", "Dividends"]].fillna(
                    {"Stock Splits": 0.0, "Dividends": 0.0})
        log(f"prices attempt {attempt + 1}: {len(out)} with data, {len(missing)} missing")
        if not missing or not pending:
            break
        pending = missing
        time.sleep(20)
    pd.to_pickle(out, cache)
    return {t: out[t] for t in tickers if t in out}


def monthly_panel(bars: dict, facts: dict, cik_of: dict, variant: str = "reference") -> pd.DataFrame:
    rows = []
    for ticker, frame in bars.items():
        record = facts.get(cik_of[ticker])
        if not record or not record["shares"]:
            continue
        months = pd.PeriodIndex(frame.index, freq="M")
        frame = frame.groupby(months).agg({
            "Adj Close": "last", "Close": "last", "Dividends": "sum",
            "Stock Splits": lambda s: s[s > 0].prod() if (s > 0).any() else 0.0})
        ordinal = frame.index.asi8
        splits = frame["Stock Splits"]
        split_ord, split_ratio = ordinal[splits.to_numpy() > 0], splits.to_numpy()[splits.to_numpy() > 0]
        dates = sorted(record["shares"])
        share_ord = pd.PeriodIndex(pd.to_datetime(dates), freq="M").asi8
        share_values = np.array([record["shares"][d] for d in dates])
        # restate each share count in today's units, the units of the split-adjusted close:
        # multiply by every split after the month it was reported
        factor = np.array([split_ratio[split_ord > m].prod() for m in share_ord])
        restated = share_values * factor
        # XBRL cover pages carry scale errors (a count 10^6 or 10^9 too large): drop a count
        # more than 3x off the median of its neighbours, once restated in today's units
        neighbours = pd.Series(restated).rolling(7, center=True, min_periods=1).median().to_numpy()
        keep = (restated > neighbours / 3) & (restated < neighbours * 3)
        if not keep.any():
            continue
        share_ord, restated = share_ord[keep], restated[keep]
        adj = frame["Adj Close"].to_numpy()
        ret = np.full(len(adj), np.nan)
        if variant == "dividends":  # dividends paid in the month, added to its close
            close = frame["Close"].to_numpy()
            ret[1:] = (close[1:] + frame["Dividends"].to_numpy()[1:]) / close[:-1] - 1
        else:
            ret[1:] = adj[1:] / adj[:-1] - 1
        ret[1:][np.diff(ordinal) != 1] = np.nan  # a gap in the bars: no return
        position = np.searchsorted(share_ord, ordinal, side="right") - 1
        too_early = (position < 0) & (share_ord[0] - ordinal > 12)
        shares_now = restated[np.clip(position, 0, None)]
        me = frame["Close"].to_numpy() * shares_now / 1e6
        # the price on the day, undoing the split adjustment: Yahoo adjusts some penny stocks
        # for more reverse splits than it lists, which shows as prices no stock trades at
        raw = frame["Close"].to_numpy() * np.array([split_ratio[split_ord > m].prod() for m in ordinal])
        # and market equity a thousand times total assets is a broken price or share count
        assets = record["values"].get("Assets", {})
        cap = np.full(len(me), np.inf)
        if assets:
            asset_ord = pd.PeriodIndex(pd.to_datetime(sorted(assets)), freq="M").asi8
            asset_val = np.array([assets[d] for d in sorted(assets)]) / 1e6
            at = np.searchsorted(asset_ord, ordinal, side="right") - 1
            cap = np.where(at >= 0, 1000 * asset_val[np.clip(at, 0, None)], 1000 * asset_val[0])
        me[too_early | ~(me > 0) | (raw > 20000) | (raw < 1e-4) | (me > cap)] = np.nan
        rows.append(pd.DataFrame({"ticker": ticker, "month": frame.index, "ret": ret, "me": me}))
    panel = pd.concat(rows, ignore_index=True)
    panel = panel.sort_values(["ticker", "month"])
    previous = panel.groupby("ticker")["month"].shift(1)
    panel["me_lag"] = panel.groupby("ticker")["me"].shift(1)
    panel.loc[previous != panel["month"] - 1, "me_lag"] = np.nan
    return panel


def drop_implausible_me(panel: pd.DataFrame, facts: dict, cik_of: dict) -> pd.DataFrame:
    """Drop a stock for the twelve months after a June in which its market equity and the public
    float SEC has for that June disagree by more than a factor of 50 or float exceeds ME twice
    (one of the two is broken), and months with a return above 1,000% (bad price bars)."""
    june = panel[panel.month.dt.month == 6]
    bad = []
    for row in june.itertuples():
        floats = facts[cik_of[row.ticker]]["float"]
        value = next((v for d, v in floats.items() if d[:7] == str(row.month)), None)
        if value and row.me and np.isfinite(row.me):
            ratio = value / (row.me * 1e6)
            if ratio < 0.02 or ratio > 2.0:
                bad.append((row.ticker, row.month.year))
    holding = np.where(panel.month.dt.month >= 7, panel.month.dt.year, panel.month.dt.year - 1)
    # the June itself belongs to the year before's holding period, but its ME starts the next
    key = pd.MultiIndex.from_arrays([panel.ticker, holding])
    june_key = pd.MultiIndex.from_arrays([panel.ticker, panel.month.dt.year])
    drop = key.isin(bad) | (june_key.isin(bad) & (panel.month.dt.month == 6))
    log("stock-years dropped for implausible market equity:", len(bad))
    panel = panel[~drop].copy()
    panel.loc[panel.ret > 10, "ret"] = np.nan
    previous = panel.groupby("ticker")["month"].shift(1)
    panel["me_lag"] = panel.groupby("ticker")["me"].shift(1)
    panel.loc[previous != panel["month"] - 1, "me_lag"] = np.nan
    return panel


# ---------------------------------------------------------------- portfolios


def nyse_breaks(values: pd.Series, nyse: pd.Series, quantiles):
    base = values[nyse & values.notna()]
    return [base.quantile(q) for q in quantiles]


def assignments(panel, facts, uni, variant) -> pd.DataFrame:
    me = panel.set_index(["ticker", "month"])["me"]
    acct = {cik: accounting(record, variant) for cik, record in facts.items()}
    out = []
    for year in YEARS:
        june, december = pd.Period(f"{year}-06", "M"), pd.Period(f"{year - 1}-12", "M")
        rows = []
        for row in uni.itertuples():
            me_june = me.get((row.ticker, june))
            if me_june is None or not np.isfinite(me_june):
                continue
            a = acct.get(row.cik, {})
            last, before = a.get(year - 1, {}), a.get(year - 2, {})
            me_dec = me.get((row.ticker, december))
            be = last.get("be")
            inv = None
            if last.get("assets") and before.get("assets") and before["assets"] > 0:
                inv = last["assets"] / before["assets"] - 1
            rows.append({"ticker": row.ticker, "cik": row.cik, "year": year,
                         "me_june": me_june, "me_dec": me_dec,
                         "be": None if be is None else be / 1e6, "op": last.get("op"), "inv": inv,
                         "nyse": row.exchange == "NYSE"})
        frame = pd.DataFrame(rows)
        frame["bm"] = np.where((frame.be > 0) & (frame.me_dec > 0), frame.be / frame.me_dec, np.nan)
        frame.loc[~(frame.be > 0), "op"] = np.nan
        nyse = frame.nyse
        (median,) = nyse_breaks(frame.me_june, nyse, [0.5])
        frame["size_group"] = np.where(frame.me_june <= median, "S", "B")
        for column, labels, name in (("bm", "LNH", "bm_group"), ("op", "WNR", "op_group"),
                                     ("inv", "CNA", "inv_group")):
            low, high = nyse_breaks(frame[column].astype(float), nyse, [0.3, 0.7])
            values = frame[column].astype(float)
            frame[name] = np.select([values <= low, values <= high, values > high],
                                    list(labels), default="")
            frame.loc[values.isna(), name] = ""
        out.append(frame)
    result = pd.concat(out, ignore_index=True)
    log("assignment rows:", len(result))
    return result


def factors(panel: pd.DataFrame, table: pd.DataFrame, rf: pd.Series) -> pd.DataFrame:
    """The recomputation the instruction describes (the verifier's, too)."""
    p = panel[(panel.month >= FIRST) & (panel.month <= LAST)].dropna(subset=["ret", "me_lag"]).copy()
    p["year"] = np.where(p.month.dt.month >= 7, p.month.dt.year, p.month.dt.year - 1)
    p = p.merge(table[["ticker", "year", "size_group", "bm_group", "op_group", "inv_group"]],
                on=["ticker", "year"], how="left")
    p["w"] = p.me_lag
    p["wr"] = p.w * p.ret

    def vw(frame, keys):
        g = frame.groupby(keys)[["wr", "w"]].sum()
        return g.wr / g.w

    mkt = vw(p, ["month"])
    out = {"MKT_RF": (mkt * 100 - rf.reindex(mkt.index).to_numpy())}
    legs = {}
    for name, labels in (("bm_group", "LNH"), ("op_group", "WNR"), ("inv_group", "CNA")):
        cell = vw(p[p[name].isin(list(labels))], ["month", "size_group", name]).unstack([1, 2])
        legs[name] = cell
    bm, op, inv = legs["bm_group"], legs["op_group"], legs["inv_group"]
    smb = lambda c, a, b, d: (c["S"][a] + c["S"][b] + c["S"][d]) / 3 - (c["B"][a] + c["B"][b] + c["B"][d]) / 3  # noqa: E731
    out["SMB"] = (smb(bm, "L", "N", "H") + smb(op, "W", "N", "R") + smb(inv, "C", "N", "A")) / 3 * 100
    out["HML"] = ((bm["S"]["H"] + bm["B"]["H"]) / 2 - (bm["S"]["L"] + bm["B"]["L"]) / 2) * 100
    out["RMW"] = ((op["S"]["R"] + op["B"]["R"]) / 2 - (op["S"]["W"] + op["B"]["W"]) / 2) * 100
    out["CMA"] = ((inv["S"]["C"] + inv["B"]["C"]) / 2 - (inv["S"]["A"] + inv["B"]["A"]) / 2) * 100
    frame = pd.DataFrame(out)
    frame.index = frame.index.astype(str)
    return frame


def risk_free(work: Path, variant: str = "reference") -> pd.Series:
    path = download("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS1MO", work / "DGS1MO.csv")
    rates = pd.read_csv(path)
    rates.columns = ["date", "rate"]
    rates["rate"] = pd.to_numeric(rates.rate, errors="coerce")
    rates = rates.dropna()
    rates["month"] = pd.PeriodIndex(pd.to_datetime(rates.date), freq="M")
    if variant == "alternative":  # the month's average yield
        return (rates.groupby("month").rate.mean() / 12).rename("RF")
    last = rates.groupby("month").rate.last()
    return (last.shift(1) / 12).rename("RF")  # previous month's last yield, monthly percent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--work", required=True, type=Path)
    parser.add_argument("--variant", default="reference", choices=["reference", "alternative", "components", "items", "deftax", "dividends"])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    args.work.mkdir(parents=True, exist_ok=True)
    args.out.mkdir(parents=True, exist_ok=True)

    uni = universe(args.work, args.variant)
    facts = companyfacts(args.work, uni.cik.tolist(), args.jobs)
    uni = uni[uni.cik.isin(facts)].reset_index(drop=True)
    bars = prices(args.work, uni.ticker.tolist())
    uni = uni[uni.ticker.isin(bars)].reset_index(drop=True)
    cik_of = dict(zip(uni.ticker, uni.cik))
    panel = monthly_panel({t: bars[t] for t in uni.ticker}, facts, cik_of, args.variant)
    panel = drop_implausible_me(panel, facts, cik_of)
    table = assignments(panel, facts, uni, args.variant)
    rf = risk_free(args.work, args.variant)

    returns = panel[(panel.month >= FIRST) & (panel.month <= LAST)].dropna(subset=["ret", "me_lag"])
    returns = returns[returns.ret > -1]
    result = factors(returns, table, rf)
    result.index.name = "date"
    log("factor rows:", len(result), "stocks per month:",
        int(returns.groupby("month").size().min()), "-", int(returns.groupby("month").size().max()))

    returns = returns.assign(month=returns.month.astype(str))
    returns[["ticker", "month", "ret", "me_lag"]].to_csv(args.out / "monthly_returns.csv", index=False,
                                                          float_format="%.6g")
    columns = ["ticker", "cik", "year", "me_june", "me_dec", "nyse", "be", "op", "inv",
               "size_group", "bm_group", "op_group", "inv_group"]
    table[columns].to_csv(args.out / "june_assignments.csv", index=False, float_format="%.6g")
    result.round(4).to_csv(args.out / "ff5_factors_monthly_2015_onward.csv")
    log("wrote", sorted(p.name for p in args.out.iterdir()))


if __name__ == "__main__":
    sys.exit(main())
