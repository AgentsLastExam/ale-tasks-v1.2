"""Reference solution: extract every filing from its PDF with pdfplumber, as the instruction asks.

For each of the 100 filings in manifest.json it reads every page with pdfplumber, writes the
page texts in order as the raw extraction, finds the consolidated income statement and balance
sheet (in <stem>_EX13.pdf for the eight filings that incorporate them from Exhibit 13), reads
the current-year column of the lines normalization_rules.txt names, writes the JSON, computes
the three answers from those values, and re-extracts the five validation PDFs for run2. It reads
nothing but input/; no answer is copied.

usage: extract.py [--pages-cache DIR] or extract.py --one PDF ENTRY_JSON
"""

from __future__ import annotations

import calendar
import json
import os
import re
import shutil
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

BASE = Path(os.environ.get("TASK_BASE", "/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base"))
INPUT, OUTPUT = BASE / "input", BASE / "output"
FIELDS = ["revenue", "cost_of_revenue", "operating_income", "net_income", "total_assets",
          "total_liabilities", "stockholders_equity", "cash_and_equivalents", "eps_basic", "eps_diluted"]
APOS = "['’]"

# Per issuer: statement titles, then for each field the line labels in order of preference
# (normalization_rules.txt), or None where the rules say null. EPS entries are
# (section header or None, label); the value taken is the first per-share amount after it.
SPECS = {
    "AAPL": {"income": r"consolidated statements of operations", "balance": r"consolidated balance sheets",
             "revenue": [r"total net sales", r"net sales"], "cost_of_revenue": [r"total cost of sales", r"cost of sales"],
             "operating_income": [r"operating income"], "net_income": [r"net income"],
             "eps_basic": (r"earnings per share", r"basic"), "eps_diluted": (r"earnings per share", r"diluted"),
             "total_assets": [r"total assets"], "total_liabilities": [r"total liabilities"],
             "stockholders_equity": [rf"total shareholders{APOS}? equity"], "cash_and_equivalents": [r"cash and cash equivalents"]},
    "MSFT": {"income": r"income statements", "balance": r"balance sheets",
             "revenue": [r"total revenue", r"revenue"], "cost_of_revenue": [r"total cost of revenue", r"cost of revenue"],
             "operating_income": [r"operating income"], "net_income": [r"net income"],
             "eps_basic": (r"earnings per share", r"basic"), "eps_diluted": (r"earnings per share", r"diluted"),
             "total_assets": [r"total assets"], "total_liabilities": [r"total liabilities"],
             "stockholders_equity": [rf"total stockholders{APOS}? equity"], "cash_and_equivalents": [r"cash and cash equivalents"]},
    "BAC": {"income": r"consolidated statement of income", "balance": r"consolidated balance sheet",
            "revenue": [r"total revenue, net of interest expense"], "cost_of_revenue": None, "operating_income": None,
            "net_income": [r"net income(?! applicable)"],
            "eps_basic": (r"per common share information", r"earnings"),
            "eps_diluted": (r"per common share information", r"diluted earnings"),
            "total_assets": [r"total assets"], "total_liabilities": [r"total liabilities"],
            "stockholders_equity": [rf"total shareholders{APOS}? equity"], "cash_and_equivalents": [r"cash and cash equivalents"]},
    "JPM": {"income": r"consolidated statements of income", "balance": r"consolidated balance sheets",
            "revenue": [r"total net revenue"], "cost_of_revenue": None, "operating_income": None,
            "net_income": [r"net income(?! applicable)"],
            "eps_basic": (None, r"(?:net income: )?basic earnings per share|net income: basic"),
            "eps_diluted": (None, r"diluted earnings per share|diluted"),
            "total_assets": [r"total assets"], "total_liabilities": [r"total liabilities"],
            "stockholders_equity": [rf"total stockholders{APOS}? equity"], "cash_and_equivalents": None},
    "CVX": {"income": r"consolidated statement of income", "balance": r"consolidated balance sheet",
            "revenue": [r"sales and other operating revenues"], "cost_of_revenue": None, "operating_income": None,
            "net_income": [r"net income (?:\(loss\) )?attributable to chevron corporation"],
            "eps_basic": (r"per share", r"[-–—]\s*basic"),
            "eps_diluted": (r"per share", r"[-–—]\s*diluted"),
            "total_assets": [r"total assets"], "total_liabilities": [r"total liabilities"],
            "stockholders_equity": [r"total equity"], "cash_and_equivalents": [r"cash and cash equivalents"]},
    "XOM": {"income": r"consolidated statement of income", "balance": r"consolidated balance sheet",
            "revenue": [r"sales and other operating revenue"], "cost_of_revenue": None, "operating_income": None,
            "net_income": [r"net income (?:\(loss\) )?attributable to exxonmobil"],
            "eps_basic": (None, r"earnings (?:\(loss\) )?per common share \(dollars\)"),
            "eps_diluted": (None, r"earnings (?:\(loss\) )?per common share - assuming dilution \(dollars\)"),
            "total_assets": [r"total assets"], "total_liabilities": [r"total liabilities"],
            "stockholders_equity": [r"total equity"], "cash_and_equivalents": [r"cash and cash equivalents(?! [-–—] restricted)"]},
    "JNJ": {"income": r"consolidated statements of earnings", "balance": r"consolidated balance sheets",
            "revenue": [r"sales to customers"], "cost_of_revenue": [r"cost of products sold"], "operating_income": None,
            "net_income": [r"net earnings(?! from| per| attributable)"],
            "eps_basic": (None, r"total net earnings per share [-–—] basic|basic"),
            "eps_diluted": (None, r"total net earnings per share [-–—] diluted|diluted"),
            "total_assets": [r"total assets"], "total_liabilities": [r"total liabilities"],
            "stockholders_equity": [rf"total shareholders{APOS}? equity"], "cash_and_equivalents": [r"cash and cash equivalents"]},
    "PFE": {"income": r"consolidated statements of (?:income|operations)", "balance": r"consolidated balance sheets",
            "revenue": [r"total revenues", r"revenues"], "cost_of_revenue": [r"cost of sales"], "operating_income": None,
            "net_income": [r"net income attributable to pfizer inc\.(?: common shareholders)?"],
            "eps_basic": (r"earnings per common share\s*[-–—]+\s*basic", r"net income attributable to pfizer inc\. common shareholders"),
            "eps_diluted": (r"earnings per common share\s*[-–—]+\s*diluted", r"net income attributable to pfizer inc\. common shareholders"),
            "total_assets": [r"total assets"], "total_liabilities": [r"total liabilities"],
            "stockholders_equity": [r"total equity"], "cash_and_equivalents": [r"cash and cash equivalents"]},
    "UNH": {"income": r"consolidated statements of operations", "balance": r"consolidated balance sheets",
            "revenue": [r"total revenues"], "cost_of_revenue": [r"cost of products sold"],
            "operating_income": [r"earnings from operations"],
            "net_income": [r"net earnings attributable to unitedhealth group common (?:shareholders|stockholders)"],
            "eps_basic": (None, r"basic earnings per share attributable to unitedhealth group common (?:shareholders|stockholders)|basic"),
            "eps_diluted": (None, r"diluted earnings per share attributable to unitedhealth group common (?:shareholders|stockholders)|diluted"),
            "total_assets": [r"total assets"], "total_liabilities": [r"total liabilities"],
            "stockholders_equity": [r"total equity"], "cash_and_equivalents": [r"cash and cash equivalents"]},
    "WMT": {"income": r"consolidated statements of income", "balance": r"consolidated balance sheets",
            "revenue": [r"net sales"], "cost_of_revenue": [r"cost of sales"], "operating_income": [r"operating income"],
            "net_income": [r"consolidated net income attributable to walmart"],
            "eps_basic": (None, r"basic net income per common share attributable to walmart"),
            "eps_diluted": (None, r"diluted net income per common share attributable to walmart"),
            "total_assets": [r"total assets"], "total_liabilities": None,
            "stockholders_equity": [r"total equity"], "cash_and_equivalents": [r"cash and cash equivalents"]},
}
INCOME_FIELDS = ["revenue", "cost_of_revenue", "operating_income", "net_income", "eps_basic", "eps_diluted"]
BALANCE_FIELDS = ["total_assets", "total_liabilities", "stockholders_equity", "cash_and_equivalents"]

FOOTNOTE = re.compile(r"^\s*(?:\((?:[a-z]|\d|[a-z],\s*[a-z]|notes? [^)]*)\)\s*|\*+\s*)+", re.I)
AMOUNT = re.compile(r"^\s*\$?\s*(\()?\s*\$?\s*([-−–]?)\s*(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*(\))?")
DASH = re.compile(r"^\s*\$?\s*[—–-]{1,2}(?:\s|$)")


NOTE_COLUMN = re.compile(r"^\s*\d{1,2}\s+(?=[$(\d-])")


def amount(rest: str) -> tuple[float, bool] | None:
    """The first amount at the start of rest, and whether it has decimals. Footnote markers and a
    note-reference column (Exxon Mobil prints "Note Reference" before the year columns) are skipped."""
    rest = FOOTNOTE.sub("", rest)
    rest = NOTE_COLUMN.sub("", rest, count=1)
    m = AMOUNT.match(rest)
    if not m:
        return (0.0, False) if DASH.match(rest) else None
    value = float(m.group(3).replace(",", "") + (m.group(4) or ""))
    if (m.group(1) and m.group(5)) or m.group(2):
        value = -value
    return value, bool(m.group(4))


def find(lines: list[str], label: str, start: int = 0, per_share: bool = False) -> float | None:
    """The amount on the first line from start that begins with label (a label may wrap once)."""
    # A footnote marker can be glued to the label ("Total Liabilities3", "...Corporation1,2",
    # "Total Liabilities*", "Cost of sales(b), (c)").
    pattern = re.compile(rf"^\s*(?:{label})(?:\d(?:,\d)*|\*+|\([a-z]\)(?:,\s*\([a-z]\))*)?(?=\s|$)", re.I)
    for i in range(start, len(lines)):
        for text in (lines[i], lines[i] + " " + lines[i + 1] if i + 1 < len(lines) else None):
            if text is None:
                continue
            m = pattern.match(text)
            if not m:
                continue
            got = amount(text[m.end():])
            if got and got[1] == per_share:
                return got[0]
    return None


NEXT_STATEMENT = re.compile(
    r"^\s*(?:.*\bsubsidiar(?:y|ies)\s+)?(?:consolidated\s+)?"
    r"(?:statements? of [a-z’' ,()]+|balance sheets?|(?:comprehensive )?income statements|cash flows statements"
    r"|stockholders.? equity statements|notes to (?:the )?consolidated financial statements|report of independent.*)"
    r"\s*(?:\(continued\))?\s*$", re.I)


def title_line(title: str) -> re.Pattern:
    """A statement title on a line of its own, possibly after the company name or before
    "(continued)" or a table-of-contents link."""
    return re.compile(rf"^\s*(?:.*\bsubsidiar(?:y|ies)\s+)?(?:{title})(?:\s*\(continued\))?"
                      r"(?:\s*financial table of contents)?\s*$", re.I)


def region(pages: list[str], first: int, title_re: re.Pattern) -> list[str]:
    """The statement starting on page first: Chrome's printing breaks a long table across pages
    (sometimes with a nearly empty page between) without repeating its title, so following pages
    are added up to the next statement's title."""
    lines = pages[first].split("\n")
    for page in pages[first + 1:first + 4]:
        rows = page.split("\n")
        cut = next((i for i, row in enumerate(rows) if NEXT_STATEMENT.search(row) and not title_re.match(row)), None)
        lines += rows[:cut]
        if cut is not None:
            break
    return lines


def statement(pages: list[str], title: str, labels: list[tuple[str, bool]]) -> list[str]:
    """The statement whose page carries the title near its top and that holds most of the labels."""
    title_re = title_line(title)
    best, best_score = [], 0
    for i, page in enumerate(pages):
        if not any(title_re.match(row) for row in page.split("\n")[:14]):
            continue
        lines = region(pages, i, title_re)
        score = sum(find(lines, label, per_share=per_share) is not None for label, per_share in labels)
        if score > best_score:
            best, best_score = lines, score
    return best


def scale(lines: list[str]) -> int:
    head = " ".join(lines[:15]).lower()
    if "thousands" in head and "millions" not in head:
        return 1000
    if "billions" in head and "millions" not in head:
        return 10**9
    return 10**6


def statement_lines(ticker: str, pages: list[str], kind: str) -> list[str]:
    spec = SPECS[ticker]
    names = INCOME_FIELDS if kind == "income" else BALANCE_FIELDS
    labels = ([(spec[f][0], False) for f in names if isinstance(spec[f], list)]
              + [(spec[f][1], True) for f in names if isinstance(spec[f], tuple)])
    return statement(pages, spec[kind], labels)


def financials(ticker: str, pages: list[str]) -> dict:
    spec = SPECS[ticker]
    income = statement_lines(ticker, pages, "income")
    balance = statement_lines(ticker, pages, "balance")
    out = {}
    for field in FIELDS:
        rule = spec[field]
        lines = income if field in INCOME_FIELDS else balance
        if rule is None:
            out[field] = None
        elif field.startswith("eps_"):
            section, label = rule
            start = 0
            if section:
                hits = [i for i, line in enumerate(lines) if re.search(section, line, re.I)]
                start = hits[0] if hits else len(lines)
            value = find(lines, label, start, per_share=True)
            out[field] = None if value is None else round(value, 2)
        else:
            value = next((v for v in (find(lines, label) for label in rule) if v is not None), None)
            out[field] = None if value is None else int(round(value * scale(lines)))
    return out


MONTHS = {name.lower(): number for number, name in enumerate(calendar.month_name) if name}


def fiscal_year_end(pages: list[str]) -> str | None:
    text = re.sub(r"\s+", " ", " ".join(pages[:2]))
    start = re.search(r"fiscal year ended", text, re.I)
    if not start:
        return None
    # The cover's table layout can put a few words between the phrase and the date.
    for m in re.finditer(r"([A-Za-z]+)\s+(\d{1,2})\s*,\s*(\d{4})", text[start.end():start.end() + 80]):
        if m.group(1).lower() in MONTHS:
            return f"{int(m.group(3)):04d}-{MONTHS[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"
    return None


def read_pages(path: str) -> list[str]:
    import logging

    import pdfplumber

    logging.getLogger("pdfminer").setLevel(logging.ERROR)
    texts = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            texts.append(page.extract_text() or "")
            page.close()  # drop the page's parsed objects; a 600-page filing would hold them all
    return texts


def extraction(entry: dict, pages: list[str], statements: list[str]) -> dict:
    return {"company_name": entry["company_name"], "ticker": entry["ticker"], "cik": entry["cik"],
            "filing_date": entry["filing_date"], "fiscal_year_end": fiscal_year_end(pages),
            "financials": financials(entry["ticker"], statements)}


def answers(extractions: dict[str, dict]) -> dict:
    by = {}
    for stem, record in extractions.items():
        by.setdefault(record["ticker"], {})[int(stem[-4:])] = record["financials"]
    growth = []
    for ticker, years in by.items():
        have = sorted(y for y, f in years.items() if f["revenue"])
        if len(have) >= 2:
            growth.append(((years[have[-1]]["revenue"] / years[have[0]]["revenue"] - 1) * 100, ticker))
    pct, q1 = max(growth)
    margins = [(f["operating_income"] / f["revenue"] * 100, ticker, year) for ticker, years in by.items()
               for year, f in years.items() if f["operating_income"] is not None and f["revenue"]]
    margin, q2, year = min(margins)
    ranking = sorted(by, key=lambda t: -(by[t][2023]["stockholders_equity"] or 0))
    return {"Q1": {"ticker": q1, "pct_increase": round(pct, 1)},
            "Q2": {"ticker": q2, "fiscal_year": year, "operating_margin_pct": round(margin, 2)},
            "Q3": {"ranking": ranking}}


def main() -> None:
    if sys.argv[1:2] == ["--one"]:
        pages = read_pages(sys.argv[2])
        entry = json.loads(Path(sys.argv[3]).read_text())
        print(json.dumps(extraction(entry, pages, pages)))
        return
    workflow = OUTPUT / "workflow"
    workflow.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(__file__, workflow / "extract.py")
    (workflow / "run.sh").write_text('exec python extract.py --one "$@"\n')
    cache = Path(sys.argv[sys.argv.index("--pages-cache") + 1]) if "--pages-cache" in sys.argv else None
    manifest = json.loads((INPUT / "filings/manifest.json").read_text())
    filings = INPUT / "filings"
    paths = [filings / e["local_path"] for e in manifest] + sorted(filings.glob("*_EX13.pdf"))
    # The second pass reads the validation PDFs again, as files of their own.
    paths += sorted((INPUT / "validation").glob("*.pdf"))
    keys = [f"{p.parent.name}/{p.stem}" for p in paths]
    if cache:
        pages = {k: json.loads((cache / f"{k.split('/')[1]}.json").read_text()) for k in keys}
    else:
        with ProcessPoolExecutor(int(os.environ.get("EXTRACT_JOBS", "4"))) as pool:
            pages = dict(zip(keys, pool.map(read_pages, map(str, paths))))
    for sub in ("extractions", "raw_extractions", "run2_extractions"):
        (OUTPUT / sub).mkdir(parents=True, exist_ok=True)
    extractions = {}
    for entry in manifest:
        stem = entry["local_path"][:-4]
        own = pages[f"filings/{stem}"]
        (OUTPUT / "raw_extractions" / f"{stem}.txt").write_text("\n\n".join(own), encoding="utf-8")
        statements = pages.get(f"filings/{stem}_EX13", own)
        extractions[stem] = extraction(entry, own, statements)
        (OUTPUT / "extractions" / f"{stem}.json").write_text(json.dumps(extractions[stem], indent=2) + "\n")
    (OUTPUT / "qa_answers.json").write_text(json.dumps(answers(extractions), indent=2) + "\n")
    by_stem = {e["local_path"][:-4]: e for e in manifest}
    for key in keys:
        folder, stem = key.split("/")
        if folder == "validation":
            record = extraction(by_stem[stem], pages[key], pages[key])
            (OUTPUT / "run2_extractions" / f"{stem}.json").write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(answers(extractions)))


if __name__ == "__main__":
    main()
