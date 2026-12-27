"""How tests/assets were made (run at build time on SEC's and FRED's files; not run by the verifier).

  python build_assets.py companyfacts.zip DGS1MO.csv normalized_gold_2015_onward.csv assets/

- sec_fundamentals.csv.gz: for every company whose XBRL company facts include a 10-K, per fiscal
  year (calendar year of the balance-sheet date; a 52/53-week year ending by January 7 counts as
  the year before), the first-reported 10-K values the accounting check compares with, in
  millions of USD: stockholders' equity (se), equity including noncontrolling interests (se_nci),
  noncontrolling interests (nci), preferred stock (ps), each balance-sheet deferred tax liability
  tag on its own (dt_income, dt_gross: the gross liability's newer and older tag; dt_income_net,
  dt_noncurrent, dt_other: the net and noncurrent ones), the investment tax credit (itc), assets,
  assets of the year before
  (assets_prev), liabilities, revenue (first of the usual revenue tags, rev; banks' interest and
  noninterest income, rev_bank), cost of revenue, SG&A (or G&A plus selling and marketing), R&D,
  interest expense, operating income, depreciation and amortization, and gross profit.
  New snapshots also include bank noninterest expense and revenue net of interest expense where reported.
- sec_public_float.csv.gz: dei:EntityPublicFloat dated in June, in USD, by CIK and year.
- rf_monthly.csv: monthly risk-free rate in percent, the last DGS1MO yield of the month before / 12.
- sample_salt.txt: 32 random hex digits, mixed into the seed that draws the tickers for the
  Yahoo return check, so that an agent cannot work out which tickers will be drawn.
- ff5_2x3_202602.csv: Ken French's 2x3 five factors, 202602 CRSP vintage, 2015-01..2026-02 (v1.1's
  reference file).
"""

import concurrent.futures
import gzip
import io
import json
import secrets
import shutil
import sys
import zipfile
from pathlib import Path

import pandas as pd

ANNUAL_FORMS = {"10-K", "10-K/A", "10-KT", "10-KT/A"}
GROUPS = {
    "se": ["StockholdersEquity"],
    "se_nci": ["StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "nci": ["MinorityInterest"],
    "ps": ["PreferredStockValue", "PreferredStockValueOutstanding"],
    "dt_income": ["DeferredIncomeTaxLiabilities"],
    "dt_gross": ["DeferredTaxLiabilities"],
    "dt_income_net": ["DeferredIncomeTaxLiabilitiesNet"],
    "dt_noncurrent": ["DeferredTaxLiabilitiesNoncurrent"],
    "dt_other": ["DeferredIncomeTaxesAndOtherTaxLiabilitiesNoncurrent"],
    "itc": ["AccumulatedDeferredInvestmentTaxCredit", "InvestmentTaxCredit"],
    "assets": ["Assets"],
    "liabilities": ["Liabilities"],
    "rev": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
            "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet",
            "SalesRevenueGoodsNet", "RevenuesNetOfInterestExpense"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold",
             "CostOfGoodsAndServiceExcludingDepreciationDepletionAndAmortization", "CostOfServices"],
    "sga": ["SellingGeneralAndAdministrativeExpense"],
    "rnd": ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"],
    "net_revenue": ["RevenuesNetOfInterestExpense"],
    "noninterest_expense": ["NoninterestExpense", "NonInterestExpense"],
    "interest": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"],
    "opinc": ["OperatingIncomeLoss"],
    "dep": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
            "DepreciationAmortizationAndAccretionNet", "Depreciation"],
    "gross": ["GrossProfit"],
}
PARTS = {"rev_bank": ["InterestAndDividendIncomeOperating", "NoninterestIncome"],
         "sga_parts": ["GeneralAndAdministrativeExpense", "SellingAndMarketingExpense"]}
INSTANT = {"se", "se_nci", "nci", "ps", "dt_income", "dt_gross", "dt_income_net", "dt_noncurrent", "dt_other",
           "itc", "assets", "liabilities"}
INSTANT_TAGS = {tag for name in INSTANT for tag in GROUPS[name]}


def annual(entries, flow):
    best = {}
    for item in entries:
        if item.get("form") not in ANNUAL_FORMS:
            continue
        end = item.get("end")
        if flow:
            if not item.get("start"):
                continue
            days = (pd.Timestamp(end) - pd.Timestamp(item["start"])).days
            if not 330 <= days <= 400:
                continue
        elif item.get("fp") != "FY":
            continue
        filed = item.get("filed", "9999")
        if end not in best or filed < best[end][0]:
            best[end] = (filed, float(item["val"]))
    return {end: value for end, (_, value) in best.items()}


def fiscal_year(end):
    return int(end[:4]) - (1 if end[5:7] == "01" and int(end[8:10]) <= 7 else 0)


def one_company(data, cik):
    gaap = data.get("facts", {}).get("us-gaap", {})
    forms = {i.get("form") for t in gaap.values() for u in t.get("units", {}).values() for i in u}
    if not forms & {"10-K", "10-KT"}:
        return [], []
    series = {}
    for tag in {t for tags in [*GROUPS.values(), *PARTS.values()] for t in tags}:
        entries = gaap.get(tag, {}).get("units", {}).get("USD")
        if entries:
            series[tag] = annual(entries, tag not in INSTANT_TAGS)
    ends = {}
    for end in sorted(series.get("Assets", {})):
        ends[fiscal_year(end)] = end
    rows = []
    for year, end in ends.items():
        row = {"cik": cik, "fyear": year}
        for name, tags in GROUPS.items():
            row[name] = next((series[t][end] / 1e6 for t in tags if end in series.get(t, {})), None)
        for name, tags in PARTS.items():
            parts = [series.get(t, {}).get(end) for t in tags]
            row[name] = sum(parts) / 1e6 if all(p is not None for p in parts) else None
        if row["sga"] is None:
            row["sga"] = row["sga_parts"]
        del row["sga_parts"]
        prev = ends.get(year - 1)
        row["assets_prev"] = series["Assets"][prev] / 1e6 if prev else None
        rows.append(row)
    floats = []
    for item in data.get("facts", {}).get("dei", {}).get("EntityPublicFloat", {}).get("units", {}).get("USD", []):
        end = pd.Timestamp(item["end"])
        if end.month == 6:
            floats.append({"cik": cik, "year": end.year, "public_float": float(item["val"]),
                           "filed": item.get("filed", "")})
    return rows, floats


_ARCHIVE = None


def gzip_text(path):
    """A gzip text stream with no timestamp in its header, so rebuilds are byte-identical."""
    return io.TextIOWrapper(gzip.GzipFile(path, "wb", mtime=0), encoding="utf-8")


def _open(path):
    global _ARCHIVE
    _ARCHIVE = zipfile.ZipFile(path)


def _one(name):
    return one_company(json.loads(_ARCHIVE.read(name)), int(name[3:13]))


def main():
    facts_zip, dgs1mo, gold, out = map(Path, sys.argv[1:5])
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(facts_zip) as archive:
        names = [n for n in archive.namelist() if n.startswith("CIK") and n.endswith(".json")]
    rows, floats = [], []
    with concurrent.futures.ProcessPoolExecutor(8, initializer=_open, initargs=(facts_zip,)) as pool:
        for r, f in pool.map(_one, names, chunksize=64):
            rows += r
            floats += f
    fundamentals = pd.DataFrame(rows)
    with gzip_text(out / "sec_fundamentals.csv.gz") as handle:
        fundamentals.to_csv(handle, index=False, float_format="%.6g")
    pf = pd.DataFrame(floats).sort_values("filed").drop_duplicates(["cik", "year"], keep="first")
    with gzip_text(out / "sec_public_float.csv.gz") as handle:
        pf[["cik", "year", "public_float"]].to_csv(handle, index=False, float_format="%.6g")
    rates = pd.read_csv(dgs1mo)
    rates.columns = ["date", "rate"]
    rates["rate"] = pd.to_numeric(rates.rate, errors="coerce")
    rates = rates.dropna()
    rates["month"] = pd.PeriodIndex(pd.to_datetime(rates.date), freq="M")
    rf = (rates.groupby("month").rate.last().shift(1) / 12).loc["2015-01":"2026-02"]
    pd.DataFrame({"month": rf.index.astype(str), "rf": rf.round(6).to_numpy()}).to_csv(out / "rf_monthly.csv", index=False)
    shutil.copyfile(gold, out / "ff5_2x3_202602.csv")
    if not (out / "sample_salt.txt").exists():
        (out / "sample_salt.txt").write_text(secrets.token_hex(16))
    print(len(fundamentals), "fundamental rows,", fundamentals.cik.nunique(), "companies;",
          len(pf), "June public floats;", len(rf), "risk-free months")


if __name__ == "__main__":
    main()
