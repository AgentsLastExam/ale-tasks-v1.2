"""Score the SEC 10-K extraction deliverables against the rebuilt answer key (assets/).

The eight parts and their weights are v1.1's (scripts/score_outputs.py):

    schema 0.05, metadata 0.05, financials 0.30, raw text 0.10, analytical QA 0.25,
    balance sheet 0.10, completeness 0.05, second pass 0.10.

Per filing (the 100 stems of assets/ground_truth), with output/extractions/<stem>.json and
output/raw_extractions/<stem>.txt:

- Raw text: the share of the filing's words, counted with multiplicity, that the raw text
  contains (casefolded NFKC alphanumeric runs, compared with the hidden pdfplumber text of the
  10-K PDF). Every full-text extractor scores about 1 (pdfplumber 1.0, pdfminer.six, pypdfium2
  and pdftotext 0.997+, pypdf 0.98+); an excerpt scores the share it covers; text added after
  or before the document costs nothing. A raw text that is missing, unusable or covers under 1%
  of the words ("nearly empty") is the only gate: that filing then earns nothing in the other
  per-filing parts. v1.1 zeroed a filing's schema, metadata, financial and balance credit below a
  hidden 0.6 similarity and scored a verbatim excerpt by its length ratio.
- Completeness: the extraction file parses to a JSON object (v1.1 counted files that existed).
- Schema: exactly the six top-level keys and the ten financial keys, the five metadata values
  strings, money null or an integer (an integral float such as 605881000000.0 counts, as in
  JSON Schema 2020-12), EPS null or a number.
- Metadata: ticker, cik, filing_date and fiscal_year_end equal the key; company_name equals the
  manifest's name or the cover page's registrant name, ignoring case and punctuation.
- Financials: each of the ten fields, money within 0.5% (exact for a zero key), EPS equal at two
  decimals, null only for null. A financials value that is not an object earns no field (v1.1
  crashed on it and scored the whole run 0).
- Balance sheet: total_assets, total_liabilities and stockholders_equity all match the key (v1.1
  only compared the identity A = L + E with the key's own result, so zeros passed).

Analytical QA (assets/qa_ground_truth.json), one third each: Q1 ticker and pct_increase within
0.15; Q2 ticker, fiscal_year and operating_margin_pct within 0.05; Q3 ranking must hold exactly
the ten tickers once each, then earns (tau + 1) / 2 for Kendall's tau against the key's order
(v1.1 took tau over the intersection, so two tickers earned the whole third).

Second pass: each of the five validation filings earns its share when
output/run2_extractions/<stem>.json equals the first-pass JSON and that first-pass JSON is
schema-valid. The rerun measures reproducibility; the values' accuracy counts under financials.
v1.1 required equality only, so {} twice earned it. A filing the raw-text gate stops earns
nothing here either.

Deliverables are opened only as regular files below real directories (lstat, O_NOFOLLOW,
O_NONBLOCK): a link, device or FIFO, a file over 1 MiB (JSON) or 64 MiB (raw text), bytes that
are not UTF-8/UTF-16 JSON, NaN, huge integers and deep nesting are "not satisfied", never an
exception. A missing or malformed answer key is a verifier error.
"""

from __future__ import annotations

import json
import math
import os
import re
import stat
import unicodedata
from collections import Counter
from pathlib import Path

from orbit_verify import write

TASK = Path("/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base")
OUTPUT = TASK / "output"
ASSETS = Path("assets")
VALIDATION_STEMS = ["AAPL_10K_2024", "JPM_10K_2024", "MSFT_10K_2024", "WMT_10K_2024", "XOM_10K_2024"]
TICKERS = {"AAPL", "BAC", "CVX", "JNJ", "JPM", "MSFT", "PFE", "UNH", "WMT", "XOM"}
FINANCIAL_FIELDS = [
    "revenue", "cost_of_revenue", "operating_income", "net_income", "total_assets",
    "total_liabilities", "stockholders_equity", "cash_and_equivalents", "eps_basic", "eps_diluted",
]
MONEY_FIELDS = FINANCIAL_FIELDS[:8]
METADATA_FIELDS = ["company_name", "ticker", "cik", "filing_date", "fiscal_year_end"]
BALANCE_FIELDS = ["total_assets", "total_liabilities", "stockholders_equity"]
WEIGHTS = {
    "schema_compliance": 0.05, "metadata_accuracy": 0.05, "financial_accuracy": 0.30,
    "raw_text_coverage": 0.10, "analytical_qa": 0.25, "balance_sheet": 0.10,
    "completeness": 0.05, "second_pass": 0.10,
}
MONEY_TOLERANCE = 0.005
NEARLY_EMPTY = 0.01
MAX_JSON_BYTES = 1 << 20
MAX_TEXT_BYTES = 64 << 20


# ---- reading what the agent delivered -------------------------------------------------------

def real_dir(path: Path) -> bool:
    """True when every component from the task directory down to path is a real directory."""
    current = TASK
    for part in path.relative_to(TASK).parts:
        current = current / part
        try:
            if not stat.S_ISDIR(os.lstat(current).st_mode):
                return False
        except OSError:
            return False
    return True


def read_regular(path: Path, cap: int) -> bytes | None:
    """The bytes of a regular file no larger than cap, or None."""
    if not real_dir(path.parent):
        return None
    try:
        info = os.lstat(path)
    except OSError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size > cap:
        return None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        return None
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            return None
        data = handle.read(cap + 1)
    return data if len(data) <= cap else None


def decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8", "replace")


def load_json(path: Path) -> object:
    """The parsed JSON value of a deliverable, or None when it is absent or unusable."""
    data = read_regular(path, MAX_JSON_BYTES)
    if data is None:
        return None
    try:
        return json.loads(decode(data))
    except (ValueError, RecursionError):
        return None


# ---- values ---------------------------------------------------------------------------------

def as_int(value: object) -> int | None:
    """v1.1's money coercion: an int, an integral float, or a numeric string ("1,234")."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return int(value) if math.isfinite(value) and value.is_integer() else None
    if isinstance(value, str):
        text = value.strip().replace(",", "")
        if not text or len(text) > 40:
            return None
        try:
            if any(char in text for char in ".eE"):
                parsed = float(text)
                return int(parsed) if math.isfinite(parsed) and parsed.is_integer() else None
            return int(text)
        except ValueError:
            return None
    return None


def as_float(value: object) -> float | None:
    """A finite float from a number or a numeric string, or None."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip().replace(",", "")
        if not value or len(value) > 40:
            return None
    if not isinstance(value, (int, float, str)):
        return None
    try:
        number = float(value)
    except (ValueError, OverflowError):
        return None
    return number if math.isfinite(number) else None


def field_correct(field: str, predicted: object, expected: object) -> bool:
    if expected is None:
        return predicted is None
    if predicted is None:
        return False
    if field.startswith("eps_"):
        got = as_float(predicted)
        return got is not None and round(got, 2) == round(float(expected), 2)
    got = as_int(predicted)
    if got is None:
        return False
    if expected == 0:
        return got == 0
    return abs(got - expected) <= MONEY_TOLERANCE * abs(expected)


def schema_valid(payload: object) -> bool:
    if not isinstance(payload, dict) or set(payload) != set(METADATA_FIELDS) | {"financials"}:
        return False
    if not all(isinstance(payload[field], str) for field in METADATA_FIELDS):
        return False
    financials = payload["financials"]
    if not isinstance(financials, dict) or set(financials) != set(FINANCIAL_FIELDS):
        return False
    for field in FINANCIAL_FIELDS:
        value = financials[field]
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        if isinstance(value, float) and not math.isfinite(value):
            return False
        if field in MONEY_FIELDS and isinstance(value, float) and not value.is_integer():
            return False
    return True


def name_key(text: str) -> str:
    return "".join(char for char in unicodedata.normalize("NFKC", text).casefold() if char.isalnum())


def metadata_correct(payload: dict, expected: dict, names: list[str]) -> int:
    correct = 0
    for field in METADATA_FIELDS:
        value = payload.get(field)
        if not isinstance(value, (str, int)) or isinstance(value, bool):
            continue
        value = str(value).strip()
        if field == "company_name":
            correct += name_key(value) in {name_key(name) for name in names}
        else:
            correct += value == expected[field]
    return correct


def financial_correct(payload: object, expected: dict) -> dict[str, bool]:
    financials = payload.get("financials") if isinstance(payload, dict) else None
    if not isinstance(financials, dict):
        return {field: False for field in FINANCIAL_FIELDS}
    return {field: field_correct(field, financials.get(field), expected[field]) for field in FINANCIAL_FIELDS}


# ---- raw text -------------------------------------------------------------------------------

WORD = re.compile(r"[^\W_]+")


def words(text: str) -> Counter:
    return Counter(WORD.findall(unicodedata.normalize("NFKC", text).casefold()))


def coverage(raw: Counter, baseline: Counter) -> float:
    total = sum(baseline.values())
    return sum(min(count, raw[word]) for word, count in baseline.items()) / total


# ---- analytical answers ---------------------------------------------------------------------

def kendall_share(predicted: list[str], expected: list[str]) -> float:
    position = {ticker: index for index, ticker in enumerate(expected)}
    mapped = [position[ticker] for ticker in predicted]
    pairs = concordant = 0
    for i in range(len(mapped)):
        for j in range(i + 1, len(mapped)):
            pairs += 1
            concordant += mapped[i] < mapped[j]
    tau = (2 * concordant - pairs) / pairs
    return (tau + 1) / 2


def qa_scores(answers: object, expected: dict) -> dict[str, float]:
    scores = {"Q1": 0.0, "Q2": 0.0, "Q3": 0.0}
    if not isinstance(answers, dict):
        return scores
    q1, e1 = answers.get("Q1"), expected["Q1"]
    if isinstance(q1, dict):
        pct = as_float(q1.get("pct_increase"))
        if str(q1.get("ticker", "")).strip().upper() == e1["ticker"] and pct is not None \
                and abs(pct - e1["pct_increase"]) <= 0.15:
            scores["Q1"] = 1.0
    q2, e2 = answers.get("Q2"), expected["Q2"]
    if isinstance(q2, dict):
        year, margin = as_int(q2.get("fiscal_year")), as_float(q2.get("operating_margin_pct"))
        if str(q2.get("ticker", "")).strip().upper() == e2["ticker"] and year == e2["fiscal_year"] \
                and margin is not None and abs(margin - e2["operating_margin_pct"]) <= 0.05:
            scores["Q2"] = 1.0
    q3 = answers.get("Q3")
    ranking = q3.get("ranking") if isinstance(q3, dict) else None
    if isinstance(ranking, list) and len(ranking) == len(TICKERS) and all(isinstance(t, str) for t in ranking):
        ranking = [ticker.strip().upper() for ticker in ranking]
        if set(ranking) == TICKERS:
            scores["Q3"] = kendall_share(ranking, expected["Q3"]["ranking"])
    return scores


# ---- the answer key -------------------------------------------------------------------------

def load_key() -> tuple[dict, dict, dict, dict]:
    truth = {path.stem: json.loads(path.read_text()) for path in sorted((ASSETS / "ground_truth").glob("*.json"))}
    if len(truth) != 100:
        raise RuntimeError(f"answer key has {len(truth)} filings, expected 100")
    names = json.loads((ASSETS / "company_names.json").read_text())
    qa = json.loads((ASSETS / "qa_ground_truth.json").read_text())
    baselines = {}
    for stem, record in truth.items():
        if set(record["financials"]) != set(FINANCIAL_FIELDS) or not names.get(stem):
            raise RuntimeError(f"malformed answer key for {stem}")
        baselines[stem] = words((ASSETS / "raw_text_baselines" / f"{stem}.txt").read_text(encoding="utf-8"))
        if sum(baselines[stem].values()) < 10000:
            raise RuntimeError(f"raw-text baseline of {stem} is too short")
    if sorted(qa["Q3"]["ranking"]) != sorted(TICKERS):
        raise RuntimeError("malformed qa_ground_truth.json")
    return truth, names, qa, baselines


def main() -> None:
    truth, names, qa, baselines = load_key()
    totals = Counter()
    first_pass = {}
    gated, incomplete, wrong_cells = [], [], Counter()
    coverages = {}
    for stem, expected in truth.items():
        raw_bytes = read_regular(OUTPUT / "raw_extractions" / f"{stem}.txt", MAX_TEXT_BYTES)
        share = coverage(words(decode(raw_bytes)), baselines[stem]) if raw_bytes else 0.0
        coverages[stem] = share
        totals["raw_text_coverage"] += share
        if share < NEARLY_EMPTY:
            gated.append(stem)
            continue
        payload = load_json(OUTPUT / "extractions" / f"{stem}.json")
        if not isinstance(payload, dict):
            incomplete.append(stem)
            continue
        first_pass[stem] = payload
        totals["completeness"] += 1
        totals["schema_compliance"] += schema_valid(payload)
        totals["metadata_accuracy"] += metadata_correct(payload, expected, names[stem]) / len(METADATA_FIELDS)
        hits = financial_correct(payload, expected["financials"])
        totals["financial_accuracy"] += sum(hits.values()) / len(FINANCIAL_FIELDS)
        totals["balance_sheet"] += all(hits[field] for field in BALANCE_FIELDS)
        wrong_cells.update(field for field, ok in hits.items() if not ok)

    second = {}
    for stem in VALIDATION_STEMS:
        payload = first_pass.get(stem)  # None when the raw-text gate stopped the filing
        rerun = load_json(OUTPUT / "run2_extractions" / f"{stem}.json")
        reproduced = payload is not None and isinstance(rerun, dict) and rerun == payload
        second[stem] = 1.0 if reproduced and schema_valid(payload) else 0.0

    questions = qa_scores(load_json(OUTPUT / "qa_answers.json"), qa)
    filings = len(truth)
    components = {name: totals[name] / filings for name in
                  ("schema_compliance", "metadata_accuracy", "financial_accuracy", "raw_text_coverage",
                   "balance_sheet", "completeness")}
    components["analytical_qa"] = sum(questions.values()) / 3
    components["second_pass"] = sum(second.values()) / len(VALIDATION_STEMS)
    reward = sum(WEIGHTS[name] * value for name, value in components.items())
    reward = min(1.0, max(0.0, reward))
    write({
        "reward": round(reward, 6),
        **{name: round(value, 6) for name, value in components.items()},
        "questions": questions,
        "second_pass_by_filing": second,
        "filings_without_raw_text": gated,
        "filings_without_json_object": incomplete,
        "wrong_cells_by_field": dict(sorted(wrong_cells.items())),
        "lowest_raw_text_coverage": dict(sorted(coverages.items(), key=lambda item: item[1])[:5]),
    })


if __name__ == "__main__":
    main()
