You are working on a Linux machine. Reconstruct the monthly U.S. Fama/French five factors (the 2x3 version of Fama and French, "A five-factor asset pricing model", 2015) for every month from `2015-01` through `2026-02`, inclusive, from public raw data, and deliver the portfolios and the stock returns you built them from.

## Data and network

The network reaches only these public sources, through the proxy named in `HTTPS_PROXY` (requests, curl, wget and yfinance use it; there is no DNS for other hosts):

- SEC EDGAR, `www.sec.gov` and `data.sec.gov`: for example the bulk XBRL company facts `https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip` (1.4 GB), the bulk filer data `https://www.sec.gov/Archives/edgar/daily-index/bulkdata/submissions.zip` (1.6 GB), `https://www.sec.gov/files/company_tickers_exchange.json`, and the per-company APIs under `https://data.sec.gov/`. SEC refuses requests without a `User-Agent` header that names you and an e-mail address, and allows at most 10 requests per second.
- FRED, `fred.stlouisfed.org`: for example `https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS1MO` (the one-month Treasury yield).
- Yahoo Finance, `query1.finance.yahoo.com`, `query2.finance.yahoo.com`, `fc.yahoo.com`, `finance.yahoo.com` (and its consent hosts): daily and monthly prices, adjusted closes, dividends and splits. Yahoo answers plain HTTP clients with status 429; the installed `yfinance` works, as does `curl_cffi` with `impersonate="chrome"`.

Nothing else is reachable: no Ken French data library, no GitHub, no PyPI, no search engine. Do not use published Fama/French factors or portfolios in any form. Python 3.12 is installed as `python` with pandas 2.2.3, NumPy, SciPy, statsmodels, pyarrow, Matplotlib, requests, yfinance 1.8.0, curl_cffi, BeautifulSoup and lxml; `curl`, `wget`, `unzip`, `jq` and `sqlite3` are on PATH. The machine has 4 CPUs, 15 GB of memory and 60 GB of disk.

## Method

- Stocks: U.S. common stocks (ordinary shares of companies incorporated in the United States) listed on NYSE, NYSE American or Nasdaq. Not ADRs or other foreign shares, REITs, funds, trusts, units, warrants, rights or preferred shares.
- Portfolios are formed at the end of June of each year t and held from July of t to June of t+1. The June 2014 portfolios cover 2015-01 to 2015-06; the June 2025 portfolios cover 2025-07 to 2026-02.
- Size: market equity (ME, price times shares outstanding) at the end of June of t. Size breakpoint: the median ME of NYSE stocks. Small = S, big = B.
- Book-to-market (B/M): book equity (BE) for the last fiscal year ending in calendar year t-1, divided by ME at the end of December of t-1. BE is stockholders' book equity, plus balance-sheet deferred taxes and investment tax credit if available, minus the book value of preferred stock. Only stocks with positive BE are sorted. Low/neutral/high = L/N/H.
- Operating profitability (OP): revenues minus cost of goods sold, minus selling, general and administrative expenses, minus interest expense, all for the fiscal year ending in t-1, divided by BE for that year. The items are Compustat's, where SG&A includes research and development and cost of goods sold excludes depreciation and amortization. It needs revenues, at least one of the three expense items, and positive BE. Weak/neutral/robust = W/N/R.
- Investment (INV): total assets at the end of the fiscal year ending in t-1 divided by total assets at the end of the fiscal year ending in t-2, minus 1. Conservative (low INV)/neutral/aggressive = C/N/A.
- B/M, OP and INV breakpoints: the 30th and 70th percentiles of NYSE stocks.
- Returns: monthly total returns (dividends reinvested); every portfolio is value-weighted by ME at the end of the previous month.
- Factors, in percent per month, from the 18 portfolios (S and B crossed with L/N/H, with W/N/R and with C/N/A; SH is small high-B/M, BR big robust, and so on):
  - SMB = (SMB_BM + SMB_OP + SMB_INV) / 3, where SMB_BM = (SL + SN + SH)/3 - (BL + BN + BH)/3, SMB_OP = (SW + SN + SR)/3 - (BW + BN + BR)/3 and SMB_INV = (SC + SN + SA)/3 - (BC + BN + BA)/3
  - HML = (SH + BH)/2 - (SL + BL)/2
  - RMW = (SR + BR)/2 - (SW + BW)/2
  - CMA = (SC + BC)/2 - (SA + BA)/2
  - MKT_RF = the value-weighted return of all the stocks, minus the one-month Treasury bill rate

## Deliverables

Write exactly these three files to `/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base/output/` (CSV with a header row):

1. `ff5_factors_monthly_2015_onward.csv`: columns exactly `date,MKT_RF,SMB,HML,RMW,CMA`; `date` as `YYYY-MM`; one row for each month from `2015-01` through `2026-02` and no earlier or later month; factor values in percent per month (1.23 means 1.23%).
2. `june_assignments.csv`: one row per stock and June, for the Junes of 2014 through 2025 and every stock with a June ME, with the columns `ticker,cik,year,me_june,be,op,inv,size_group,bm_group,op_group,inv_group`:
   - `ticker`: the Yahoo Finance symbol whose prices you used (the same symbol as in the return panel); `cik`: the company's SEC CIK, an integer; `year`: the June's year t.
   - `me_june`: ME at the end of June of t, in millions of USD; `be`: BE for the fiscal year ending in t-1, in millions of USD; `op`: OP as a ratio (0.25 means 25%); `inv`: INV as a ratio.
   - `size_group`: `S` or `B`, on every row; `bm_group`: `L`, `N` or `H`; `op_group`: `W`, `N` or `R`; `inv_group`: `C`, `N` or `A`; these three are empty when the stock is not in that sort, and `be`, `op` or `inv` must be filled wherever its group is.
3. `monthly_returns.csv`: one row per stock and month from `2015-01` through `2026-02`, for every stock in the market portfolio that month, with the columns `ticker,month,ret,me_lag`: `month` as `YYYY-MM`; `ret` the stock's total return in that month as a decimal (0.0123 means 1.23%, -1 a total loss); `me_lag` its ME at the end of the previous month, in millions of USD.

## Scoring

The verifier recomputes the factors from your two tables. For each month m it takes the panel rows of m and gives each stock the groups of its assignment row for the June that m belongs to (the June of m's year for July to December, of the year before for January to June). It forms the 18 portfolios value-weighted by `me_lag`, applies the formulas above, takes the market as all the panel rows of m weighted by `me_lag`, and for MKT_RF subtracts the last DGS1MO yield of the month before, divided by 12. Any one of these checks failing scores 0:

1. The files follow the formats above, in every month each of the 18 portfolios has a stock, and the groups follow your values: within each June, no S stock has a larger `me_june` than a B stock, and within each June and size group, `op_group` follows `op` (W, N, R from low to high) and `inv_group` follows `inv` (C, N, A); at most 1% of the rows of each of these three sorts may be out of order.
2. Each factor in your factor file agrees with its recomputation: SMB, HML, RMW and CMA within 0.01 percentage points in every month; MKT_RF, whose risk-free rate you may take differently, with correlation at least 0.99, slope between 0.95 and 1.05 and intercept within 0.5 percentage points when your factor is regressed on the recomputed one.
3. The panel has at least 1,000 stocks in every month and every portfolio at least 10 stocks in every month.
4. The tables come from the real data:
   - at least 90% of the assigned CIKs are companies with 10-K filings in SEC's XBRL company facts;
   - `be`, `op` and `inv` match a usual reading of the companies' 10-K XBRL facts (as first reported, for a fiscal year ending in t-2, t-1 or t; `op` on your own `be`; `be` within 5%, `op` within 0.02 plus 10%, `inv` within 0.005 plus 2%) for at least 60%, 50% and 60% of the rows that can be checked;
   - the June public float SEC filers report on their 10-K cover (`dei:EntityPublicFloat`) divided by your `me_june` lies between 0.1 and 1.25 for at least 70% of the rows that can be checked;
   - `me_lag` moves with the returns: the next month's `me_lag` divided by this month's, minus 1, is within 0.03 of `ret` for at least 80% of consecutive stock-months, and July's `me_lag` equals that June's `me_june` within 2% for at least 80% of the assigned stocks;
   - your monthly returns agree with those of Yahoo Finance's adjusted closes for at least 95% of 100 tickers drawn at random from the panel: 50 with chances in proportion to their summed `me_lag`, the other 50 uniformly from the rest. A drawn ticker agrees when at least 90% of its months agree, counting the months it shares with Yahoo (each agrees when the two returns differ by at most 0.002) and its panel months before the first month Yahoo has a price for it (each disagrees). A drawn ticker that Yahoo does not serve, or that shares fewer than 12 months with it (fewer than all of its months, if it has fewer than 12 in the panel), counts as disagreeing.
5. Each recomputed factor, regressed on the published Fama/French 2x3 factor, has a slope between 0.5 and 2 and an intercept within 0.5 percentage points per month.

The score is the mean of the five Pearson correlations between the recomputed factors and the published ones.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
