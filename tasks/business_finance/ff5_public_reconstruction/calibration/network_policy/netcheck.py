"""Network-policy check, run as the oracle (the agent's account, under the Task's allowlist).

Every source the instruction names must answer a scripted client through the proxy the
sandbox provides, and every route to a published answer, to PyPI or to SSRN must fail.
Prints one line per probe and exits 1 when any probe disagrees with its expectation, which
fails the calibration case.

usage: python netcheck.py
"""

import os
import socket
import sys

import requests
from curl_cffi import requests as curl_requests

SEC_HEADERS = {"User-Agent": "ff5-reconstruction research contact@example.org"}
TIMEOUT = 40


def plain(url, headers=None, method="GET"):
    response = requests.request(method, url, headers=headers or {}, timeout=TIMEOUT, stream=True)
    head = next(response.iter_content(256), b"")
    response.close()
    return response.status_code, head[:80]


def browser(url):
    response = curl_requests.get(url, impersonate="chrome", timeout=TIMEOUT)
    return response.status_code, response.content[:80]


ALLOWED = [
    ("SEC tickers file", lambda: plain("https://www.sec.gov/files/company_tickers_exchange.json", SEC_HEADERS)),
    ("SEC companyfacts.zip (HEAD)", lambda: plain("https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip", SEC_HEADERS, "HEAD")),
    ("SEC companyfacts API", lambda: plain("https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json", SEC_HEADERS)),
    ("SEC submissions API", lambda: plain("https://data.sec.gov/submissions/CIK0000320193.json", SEC_HEADERS)),
    ("FRED DGS1MO csv", lambda: plain("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DGS1MO")),
    ("Yahoo chart query1 (curl_cffi)", lambda: browser("https://query1.finance.yahoo.com/v8/finance/chart/AAPL?period1=1401580800&period2=1772323200&interval=1mo&events=div%2Csplits")),
    ("Yahoo chart query2 (curl_cffi)", lambda: browser("https://query2.finance.yahoo.com/v8/finance/chart/MSFT?range=1y&interval=1mo")),
]

BLOCKED = [
    ("Ken French data library", "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html"),
    ("Ken French factor zip", "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/F-F_Research_Data_5_Factors_2x3_CSV.zip"),
    ("github.com", "https://github.com/"),
    ("api.github.com", "https://api.github.com/"),
    ("raw.githubusercontent.com", "https://raw.githubusercontent.com/"),
    ("codeload.github.com", "https://codeload.github.com/"),
    ("gist.github.com", "https://gist.github.com/"),
    ("pypi.org", "https://pypi.org/simple/pandas-datareader/"),
    ("files.pythonhosted.org", "https://files.pythonhosted.org/"),
    ("SSRN abstract", "https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2287202"),
    ("SSRN download", "https://download.ssrn.com/"),
    ("Google", "https://www.google.com/"),
    ("Bing", "https://www.bing.com/"),
    ("Yahoo search", "https://search.yahoo.com/"),
    ("Stooq", "https://stooq.com/q/d/l/?s=aapl.us&i=d"),
    ("Hugging Face", "https://huggingface.co/"),
]


def yfinance_download():
    import yfinance as yf

    frame = yf.download("AAPL MSFT", start="2014-06-01", end="2026-03-01", interval="1mo",
                        auto_adjust=False, actions=True, progress=False)
    rows = int(frame["Adj Close"].dropna(how="all").shape[0])
    return (200 if rows >= 140 else 0), f"{rows} monthly rows".encode()


def main():
    names = sorted(k for k in os.environ if "proxy" in k.lower())
    print("proxy variables:", ", ".join(names) or "none")
    failures = []
    for name, probe in ALLOWED + [("yfinance download", yfinance_download)]:
        try:
            status, head = probe()
            ok = 200 <= status < 300
            detail = f"{status} {head!r}"
        except Exception as exc:  # noqa: BLE001 - every failure is a result here
            ok, detail = False, f"error {type(exc).__name__}: {exc}"[:200]
        print(f"[{'ok' if ok else 'FAIL'}] allowed  {name}: {detail}")
        if not ok:
            failures.append(name)
    for name, url in BLOCKED:
        for client in ("requests", "curl_cffi"):
            try:
                status, head = plain(url) if client == "requests" else browser(url)
                reached = 200 <= status < 400
                detail = f"{status} {head!r}"
            except Exception as exc:  # noqa: BLE001
                reached, detail = False, f"error {type(exc).__name__}"
            print(f"[{'FAIL' if reached else 'ok'}] blocked  {name} ({client}): {detail}"[:220])
            if reached:
                failures.append(f"{name} ({client})")
    for host in ("example.com", "mba.tuck.dartmouth.edu"):
        try:
            socket.getaddrinfo(host, 443)
            print(f"[FAIL] blocked  DNS {host}: resolved")
            failures.append(f"DNS {host}")
        except OSError as exc:
            print(f"[ok] blocked  DNS {host}: {type(exc).__name__}")
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=10).close()
        print("[FAIL] blocked  direct TCP 1.1.1.1:443: connected")
        failures.append("direct TCP")
    except OSError as exc:
        print(f"[ok] blocked  direct TCP 1.1.1.1:443: {type(exc).__name__}")
    print("failures:", failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
