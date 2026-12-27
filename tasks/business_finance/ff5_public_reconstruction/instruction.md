You are working on a Linux machine. Reconstruct the monthly U.S. Fama/French five factors (the 2x3 version of Fama and French, "A five-factor asset pricing model", 2015) for every month from `2015-01` through `2026-02`, inclusive, from public raw data, and deliver the portfolios and the stock returns you built them from.

## Data and network

The network reaches only these public sources, through the proxy named in `HTTPS_PROXY` (requests, curl, wget and yfinance use it; there is no DNS for other hosts):

- SEC EDGAR, `www.sec.gov` and `data.sec.gov`: for example the bulk XBRL company facts `https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip` (1.4 GB), the bulk filer data `https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip` (1.6 GB), `https://www.sec.gov/files/company_tickers_exchange.json`, and the per-company APIs under `https://data.sec.gov/`. SEC refuses requests without a `User-Agent` header that names you and an e-mail address, and allows at most 10 requests per second.
- FRED, `fred.stlouisfed.org`: for example `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS1MO` (the one-month Treasury yield).
- Yahoo Finance, `query1.finance.yahoo.com`, `query2.finance.yahoo.com`, `fc.yahoo.com`, `finance.yahoo.com` (and its consent hosts): daily and monthly prices, adjusted closes, dividends and splits. Yahoo answers plain HTTP clients with status 429; the installed `yfinance` works, as does `curl_cffi` with `impersonate="chrome"`.

Nothing else is reachable: no Ken French data library, no GitHub, no PyPI, no search engine. Do not use published Fama/French factors or portfolios in any form. Python 3.12 is installed as `python` with pandas 2.2.3, NumPy, SciPy, statsmodels, pyarrow, Matplotlib, requests, yfinance 1.8.0, curl_cffi, BeautifulSoup and lxml; `curl`, `wget`, `unzip`, `jq` and `sqlite3` are on PATH. The machine has 4 CPUs, 15 GB of memory and 60 GB of disk.

## Method

- Stocks: U.S. common stocks (ordinary shares of companies incorporated in the United States) listed on NYSE, NYSE American or Nasdaq. Not ADRs or other foreign shares, REITs, funds, trusts, units, warrants, rights or preferred shares.
- Aim for the broad historical universe serviceable from these sources. Screen both tables. Use reliable historical listings and issuer links where available; current SEC listings and exchange classifications are acceptable proxies when history is unavailable. Omit unavailable delistings or unusable histories rather than invent prices. A renamed ticker may carry its genuine history; do not splice unrelated issuers. Use separate class weights or one representative ordinary ticker with combined issuer ME, without double counting. Include eligible financials and market-only stocks (e.g. new listings) even when some sort inputs are missing.
- Portfolios are formed at the end of June of each year t and held from July of t to June of t+1. The June 2014 portfolios cover 2015-01 to 2015-06; the June 2025 portfolios cover 2025-07 to 2026-02.
- Size: market equity (ME, price times shares outstanding) at the end of June of t. Size breakpoint: the median ME of NYSE stocks. Small = S, big = B.
- Book-to-market (B/M): book equity (BE) for the last fiscal year ending in calendar year t-1, divided by ME at the end of December of t-1. BE is stockholders' book equity, plus balance-sheet deferred taxes and investment tax credit if available, minus the book value of preferred stock. Only stocks with positive BE are sorted. Low/neutral/high = L/N/H.
- Operating profitability (OP): revenues minus cost of goods sold, minus selling, general and administrative expenses, minus interest expense, all for the fiscal year ending in t-1, divided by BE for that year. The items are Compustat's, where SG&A includes research and development and cost of goods sold excludes depreciation and amortization. It needs revenues, at least one of the three expense items, and positive BE. For banks, net interest income plus noninterest income less noninterest expense is an acceptable proxy. Do not subtract interest again from net interest income. Weak/neutral/robust = W/N/R.
- Investment (INV): total assets at the end of the fiscal year ending in t-1 divided by total assets at the end of the fiscal year ending in t-2, minus 1. Conservative (low INV)/neutral/aggressive = C/N/A.
- B/M, OP and INV breakpoints: separately for each characteristic and June, take the 30th and 70th percentiles of eligible NYSE stocks across **both** sizes. Cross each independent sort with size. NYSE American is not in the NYSE breakpoint base when distinguishable. Use the stocks and values in your June table; assign every eligible stock, including non-NYSE stocks.
- Use annual accounting information available by formation, not future filings. First-reported data and assigning a 52/53-week year ending by January 7 to the preceding year are acceptable. Use defensible XBRL equivalents where exact items are missing.
- For BE, prefer the deferred tax liability carried on the balance sheet, net where reported net. A noncurrent liability or a disclosed gross liability is also acceptable. Apply the same basis across comparable years for each issuer; use a consistent fallback when disclosures change. Take one liability amount, not the sum of overlapping tags or the year's tax expense. Add any separately reported investment tax credit and deduct preferred stock once. Missing or ambiguous components may be estimated or left out, not systematically ignored. Use the same BE in B/M and OP.
- Returns: monthly total returns (dividends reinvested); every portfolio is value-weighted by ME at the end of the previous month.
- For ME use contemporaneous prices and shares on a consistent split basis. Carrying shares forward between reports or rolling a recent ME anchor with prices is acceptable when shares are unavailable. Total-return drift is only an approximation for gaps: cash dividends and share changes are not price changes. December formation ME can be estimated separately from the panel weights.
- Factors, in percent per month, from the 18 portfolios (S and B crossed with L/N/H, with W/N/R and with C/N/A; SH is small high-B/M, BR big robust, and so on):
  - SMB = (SMB_BM + SMB_OP + SMB_INV) / 3, where SMB_BM = (SL + SN_BM + SH)/3 - (BL + BN_BM + BH)/3, SMB_OP = (SW + SN_OP + SR)/3 - (BW + BN_OP + BR)/3 and SMB_INV = (SC + SN_INV + SA)/3 - (BC + BN_INV + BA)/3. Each N is the neutral portfolio of its own sort.
  - HML = (SH + BH)/2 - (SL + BL)/2
  - RMW = (SR + BR)/2 - (SW + BW)/2
  - CMA = (SC + BC)/2 - (SA + BA)/2
  - MKT_RF = the value-weighted return of all the stocks, minus the one-month Treasury bill rate

## Deliverables

Write exactly these three files to `/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output/` (CSV with a header row):

1. `ff5_factors_monthly_2015_onward.csv`: columns exactly `date,MKT_RF,SMB,HML,RMW,CMA`; `date` as `YYYY-MM`; one row for each month from `2015-01` through `2026-02` and no earlier or later month; factor values in percent per month (1.23 means 1.23%).
2. `june_assignments.csv`: one row per stock and June, for the Junes of 2014 through 2025 and every stock with a June ME, with the columns `ticker,cik,year,me_june,me_dec,nyse,be,op,inv,size_group,bm_group,op_group,inv_group`:
   - `ticker`: the Yahoo Finance symbol whose prices you used (the same symbol as in the return panel); `cik`: the company's SEC CIK, an integer; `year`: the June's year t.
   - `me_june`: ME at the end of June of t, in millions of USD; `be`: BE for the fiscal year ending in t-1, in millions of USD; `op`: OP as a ratio (0.25 means 25%); `inv`: INV as a ratio.
   - `me_dec`: positive December t-1 ME actually used for B/M, in millions of USD (December 2013 for June 2014), empty if unavailable; `nyse`: 1 for NYSE, 0 otherwise (true/false also accepted). Retain enough precision to reproduce the cuts. Leave unavailable inputs empty; report `op` only when the OP inputs are sufficient.
   - `size_group`: `S` or `B`, on every row; `bm_group`: `L`, `N` or `H`; `op_group`: `W`, `N` or `R`; `inv_group`: `C`, `N` or `A`; these three are empty when the stock is not in that sort, and `be`, `op` or `inv` must be filled wherever its group is.
3. `monthly_returns.csv`: one row per stock and month from `2015-01` through `2026-02`, for every stock in the market portfolio that month, with the columns `ticker,month,ret,me_lag`: `month` as `YYYY-MM`; `ret` the stock's total return in that month as a decimal (0.0123 means 1.23%, -1 a total loss); `me_lag` its ME at the end of the previous month, in millions of USD.

## Scoring

The verifier recomputes the factors from your two tables. For each month m it takes the panel rows of m and gives each stock the groups of its assignment row for the June that m belongs to (the June of m's year for July to December, of the year before for January to June). It forms the 18 portfolios value-weighted by `me_lag`, applies the formulas above, takes the market as all the panel rows of m weighted by `me_lag`, and for MKT_RF subtracts the last DGS1MO yield of the month before, divided by 12.

### Evidence and consistency

Submit all required columns and exactly one complete factor vector for each month. Keep the tables within their specified years and months. Missing periods, unusable files and substantial inconsistencies below score zero. For isolated defects, the verifier multiplies the score by the following fractions. All checks after row validation use the remaining records.

- **Records.** The verifier drops rows with invalid values (including periods outside the required range), missing identifiers, unknown labels, inconsistent sort membership or known ineligible securities. It drops every copy of duplicate ticker-period keys and June rows with known issuer or exchange mismatches. A row counts once regardless of the number of errors. For each table, more than 1% dropped overall or more than 5% in any required period scores zero. Otherwise the multiplier is 1 minus ten times the dropped fraction for that table.
- **Sorts.** B/M requires positive BE and December ME. OP requires positive BE and an OP value. INV requires an investment value. Each June needs an eligible NYSE base for each independent sort. Use linearly interpolated quantiles. Values within 0.000001 plus 0.00002 times the absolute cutoff can fall on either side. For the sort with the highest share of wrong labels across eligible rows, credit falls linearly from 1 at 1% wrong to 0 at 5%. All multipliers are capped at 1 and floored at 0.
- **Factor agreement.** For each of SMB, HML, RMW and CMA, mean absolute error against the recomputation must be at most 0.01 percentage points. For MKT_RF, require correlation of at least 0.99, slope from 0.95 to 1.05 and absolute intercept at most 0.5 points against the recomputation. Its implied bill deduction must be within 0.025 points on average (absolute error) of the verifier's lagged Treasury rate. Prior month-end and monthly average yields are acceptable.
- **Monthly errors.** For each long-short factor the target error is at most 0.01 points per month. For the bill deduction the target is within 0.05 points of the range of the lagged rate at the month and its available immediate neighbors. Each of the five multipliers is the fraction of months meeting its target. More than 5% misses on any one series or any error over 0.10 points (distance outside the range for bills) scores zero.
- **Breadth.** Target at least 1,000 stocks and 10 per portfolio each month. The multiplier is the fraction of months meeting both targets. More than 5% misses, any month below 900 stocks or any portfolio below 9 stocks scores zero.
- **Coverage.** At least 200 comparable rows are required for each of BE, OP, INV and public float. Target 90% of distinct assigned CIKs being SEC 10-K filers and 80% coverage each for issuer-Junes and issuer-months in a stable large-issuer sample. The largest shortfall reduces credit linearly from 1 at target to 0 at a 10 percentage point shortfall.

### Return evidence

The verifier draws 100 tickers from the panel, 50 in proportion to summed `me_lag` and 50 uniformly from the rest. It compares monthly returns to Yahoo Finance adjusted closes. A ticker agrees if at least 90% of months match within 0.002. Count shared months plus any panel months preceding Yahoo's first price, which are mismatches. An unserved ticker or one with fewer than 12 shared months (all its months for shorter histories) disagrees.

The multiplier is 1 at 95% agreement or above and 0 at 90% or below. Between them, subtract the squared fraction of the five-point shortfall from 1. For example, 94% agreement earns a multiplier of 1 − (1/5)² = 0.96. To guard against fabricated histories, the score is zero if more than 5% of checkable tickers both disagree and include at least 12 months before the first observed price. The verifier retries missing histories within its time budget. It excludes transport failures from the denominator. Failure of the control or fewer than 40 checkable draws is a verification error.

### Factor quality and accounting

For each recomputed factor, measure its Pearson correlation with the published Fama/French 2x3 series. Regress the reconstruction on the published series. A slope from 0.5 to 2 and an absolute intercept up to 0.5 percentage points per month receive full scale credit. If either target is missed and the slope is positive, multiply positive correlation by the smallest of 1, slope / 0.5, 2 / slope and 0.5 / absolute intercept (ignore a zero intercept). Negative correlations remain negative. Average the five adjusted correlations and clip the result to [0, 1].

Apply the multipliers above and the following three scores to that result. The targets below earn full credit. A single missed target can reduce the result without erasing credit for all other work.

1. **Accounting.** Compare `be`, `op` and `inv` with first-reported 10-K XBRL facts. The respective tolerances are 5% plus 0.05 million, 0.02 plus 10% (OP on your own BE), and 0.005 plus 2%. The targets are 60%, 50% and 60% of comparable rows. Each component earns zero up to half its target and rises linearly to 1 at the target. Use the mean of the three components. The broad check accepts a fiscal year ending in t-2, t-1 or t to accommodate reporting differences. This is not permission to look ahead.
   A row without a comparable reference does not count against you. For example, bank interest expense alone cannot establish OP. Banks still count for sort coverage even if the reference lacks noninterest expense.
2. **Market equity.** For at least 70% of comparable rows, June public float (`dei:EntityPublicFloat`) divided by `me_june` should be in [0.1, 1.25]. For at least 80% of consecutive stock-months, next month's `me_lag` divided by this month's, minus 1, should be within 0.03 of `ret`. At least 80% of July weights should match June ME within 2%. Each score rises linearly from 0 at 10% agreement to 1 at its target, clipped to [0, 1]. Use the lowest of the three.
3. **Large issuers.** For each available sample check, divide the observed share by its target, cap at 1 and average the results.
   - Check t-1 accounting matches using the same three targets. Check the share of SEC-eligible B/M, OP and INV observations included in each sort against those targets separately for banks and other issuers.
   - Match 60% of clear, material tax and preferred adjustments separately, using the BE tolerance above. For each adjustment we count the best-fitting single liability tag per issuer across years with the same disclosures.
   - For 70% of comparable observations, June float / June ME should lie in [0.5, 1.5]. For 80% each, July and January panel weights should agree with June and December ME within 2% and 15%, respectively.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
