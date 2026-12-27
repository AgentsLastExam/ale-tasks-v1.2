"""Score an ar_full outcome: the selected filings (file half) and final_dataset.xlsx (data half).

Both halves are v1.1's: 50 points each, 5 points off per error, so ten errors empty a half.

File half: every file_list entry must be in output/downloads under its own name, byte for
byte an edition the instruction's rule selects (assets/reference.json and coverage.json). A
missing or different file is one error.

Data half: hidden samples of (person, column) cells, each unique pair counted once, plus the
instruction's structural rules. Errors are
- a sampled cell that does not match;
- each sheet beyond the first, each required column missing and each column beyond the 21;
- each row for a person an earlier row already gives;
- missing people in audited issuer panels (not counted again if sampled cells were missed),
  extra people in those panels, known negatives and nonempty rows without identifiers.
A person whose documents give both a foreign and a Chinese name (assets/reference.json
"aliases": the issuer's short name and the two names, with the file and page that print them)
may be keyed and named by either name alone, either with the other in brackets, or both run
together; a row under any of these forms is that person's row, so two rows for one person under
different forms are a repeated row.
Comparison, as the instruction states it: text is compared after Unicode NFKC and with all
whitespace removed; 识别码 and 姓名 also ignore letter case; 国籍 accepts the country alone or
followed by 籍 or 国籍 (中国, 中国籍, 中国国籍); nonnumeric application codes compare as text;
numeric values other than codes must differ by less than 0.01; 简历 must equal, after the same
normalization and with a leading list number (1、 1. （1） 1） or a circled ①) and then a leading
name (and 先生/女士 and one punctuation mark) removed, one of the person's biography entries in
the listed documents (assets/reference.json lists every accepted entry).
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import unicodedata
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any, Sequence

COLUMNS = ["识别码", "证券代码", "股票简称", "姓名", "性别", "年龄", "国籍", "最高学历", "简历"] + [
    f"{y}{k}" for k in ("薪酬", "持股") for y in range(2019, 2025)]
NUMERIC = {"年龄", "最高学历"} | {f"{y}{k}" for k in ("薪酬", "持股") for y in range(2019, 2025)}
TOLERANCE = Decimal('0.01')
POINTS, PENALTY = 50, 5
WS = re.compile(r"\s+")
COVERAGE = json.loads(Path(__file__).with_name("coverage.json").read_text(encoding="utf-8"))


def norm_text(value: Any) -> str:
    return WS.sub("", unicodedata.normalize("NFKC", str(value)))


def norm_key(value: Any) -> str:
    return norm_text(value).casefold()


def name_forms(names: Sequence[str]) -> set[str]:
    """Pair the first name with each documented spelling of its counterpart."""
    forms = {norm_key(name) for name in names}
    for alternate in names[1:]:
        for first, second in ((names[0], alternate), (alternate, names[0])):
            forms.update((norm_key(f"{first}({second})"), norm_key(first + second)))
    return forms


def strip_name(text: str, name: str, aliases: Sequence[str] = ()) -> str:
    """Drop a leading name (any accepted form, or one Latin word of it), (离任), 先生/女士 and one punctuation mark, twice."""
    alias = re.match(r"^(.*?)[(（]([^)）]+)[)）]$", str(name).strip())
    parts = [str(name)] + ([alias.group(1), alias.group(2)] if alias else []) + list(aliases)
    words = {w.casefold() for p in parts for w in p.split() if len(w) >= 3 and re.fullmatch(r"[A-Za-z\-]+", w)}
    forms = name_forms(aliases)
    variants = sorted({norm_key(p) for p in parts} | forms | words, key=len, reverse=True)
    for _ in range(2):
        low = text.casefold()
        hit = next((v for v in variants if v and low.startswith(v)), None)
        if hit is None:
            break
        text = text[len(hit):]
        text = re.sub(r"^[(（][^)）]{1,12}[)）]", "", text)
        text = re.sub(r"^(先生|女士|博士)", "", text)
        text = re.sub(r"^[：:，,、]", "", text)
    return text


CIRCLED = re.compile(r"^[①-⑳⓫-⓴⓵-⓾❶-➓㉑-㉟㊱-㊿]")
LIST_NUMBER = re.compile(r"^(?:\d{1,3}[、.)]|\(\d{1,3}\))")


def strip_list_number(value: Any) -> str:
    """norm_text of a 简历 without a leading list number such as 1、, 1., （1）, 1） or ①, which a
    prospectus prints before each person's paragraph. Circled numbers are removed before NFKC,
    which would turn ① into a bare 1; fullwidth forms become 1、 1. (1) 1) under NFKC."""
    return LIST_NUMBER.sub("", norm_text(CIRCLED.sub("", str(value).lstrip())))


def norm_bio(value: Any, name: str, aliases: Sequence[str] = ()) -> str:
    return strip_name(strip_list_number(value), name, aliases)


def nationality_forms(value: Any) -> set[str]:
    """The accepted spellings of a reference country: 中国, 中国籍 and 中国国籍."""
    v = norm_text(value)
    return {v, v + "籍", v + "国籍"}


def blank(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    return isinstance(value, str) and norm_text(value).casefold() in ("", "nan", "none", "null")


def number(value: Any) -> float | None:
    if isinstance(value, bool) or blank(value):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
    text = norm_text(value).replace(",", "")
    try:
        result = float(text)
    except ValueError:
        return None
    return result if math.isfinite(result) else None


def cell_matches(sample: dict[str, Any], actual: Any, alias: dict[str, Any] | None = None) -> bool:
    """Whether a submitted cell matches a sample; alias is the person's entry in reference["aliases"]."""
    column = sample["column"]
    if column in NUMERIC and sample["value"] is None:
        return blank(actual)
    if blank(actual):
        return False
    if column == "简历":
        return norm_bio(actual, sample["person_name"], alias["names"] if alias else ()) in set(sample["versions"])
    if column == "证券代码":
        if number(sample["value"]) is None:
            return norm_text(actual) == norm_text(sample["value"])
        got = number(actual)
        return got is not None and got == float(sample["value"])
    if column in NUMERIC:
        got = number(actual)
        return got is not None and abs(Decimal(str(got)) - Decimal(str(sample["value"]))) < TOLERANCE
    if column == "姓名":
        return norm_key(actual) in {norm_key(sample["value"])} | (name_forms(alias["names"]) if alias else set())
    if column == "识别码":
        return norm_key(actual) in {norm_key(sample["value"])} | (alias_keys(alias) if alias else set())
    if column == "国籍":
        return norm_text(actual) in nationality_forms(sample["value"])
    return norm_text(actual) == norm_text(sample["value"])


def alias_keys(alias: dict[str, Any]) -> set[str]:
    """Every accepted 识别码 of a person with a foreign and a Chinese name, as norm_key values."""
    return {norm_key(alias["stock"]) + f for f in name_forms(alias["names"])}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def score_files(downloads: Path, files: dict[str, dict[str, Any]]) -> dict[str, Any]:
    if not files:
        raise ValueError("the reference lists no files")
    missing, different = [], []
    for name, expected in sorted(files.items()):
        path = downloads / name
        if not path.is_file() or path.is_symlink():
            missing.append(name)
            continue
        editions = [expected]
        if name in COVERAGE["additional_files"]:
            editions.append(COVERAGE["additional_files"][name])
        size = path.stat().st_size
        hashes = {edition["sha256"] for edition in editions if edition["size"] == size}
        if not hashes or sha256(path) not in hashes:
            different.append(name)
    errors = len(missing) + len(different)
    return {"file_score": max(0, POINTS - PENALTY * errors), "files_expected": len(files),
            "files_matched": len(files) - errors, "file_errors": errors,
            "file_match_rate": (len(files) - errors) / len(files),
            "files_missing": len(missing), "files_different": len(different),
            "missing_examples": missing[:20], "different_examples": different[:20]}


def read_workbook(path: Path) -> tuple[list[str], list[list[Any]]]:
    """Sheet names and the first sheet's rows, values only."""
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=True, data_only=True, keep_links=False)
    try:
        names = list(book.sheetnames)
        rows = [list(r) for r in book[names[0]].iter_rows(values_only=True)] if names else []
    finally:
        book.close()
    return names, rows


def workbook_targets(reference, years, canonical):
    """Merge sourced panel cells with the imported sample by canonical person and column."""
    samples = {(canonical(sample["row_id"]), sample["column"]): sample for sample in reference["samples"]}
    roster = {}
    for stock, panel in COVERAGE["panels"].items():
        if norm_key(stock) not in years:
            continue
        for person in panel["roster"]:
            key = canonical(stock + person)
            if key in roster:
                raise ValueError(f"duplicate reference identity for {key}")
            roster[key] = (stock, person)
        for check in panel["checks"]:
            for person, value in check["values"].items():
                pair = canonical(stock + person), check["column"]
                if pair[0] not in roster or pair[1] not in COLUMNS:
                    raise ValueError(f"invalid panel cell for {pair}")
                if pair in samples and samples[pair]["value"] != value:
                    raise ValueError(f"conflicting reference values for {pair}")
                samples[pair] = {"row_id": stock + person, "column": check["column"],
                                 "value": value, "stratum": check["source"]}
    return samples, roster


def filing_years(files):
    """Year coverage by file-list short name, including issuers without annual reports."""
    years = {}
    for name in files:
        parts = name.split("_")
        if len(parts) < 2:
            continue
        annuals = years.setdefault(norm_key(parts[-2]), set())
        if parts[-1].endswith("年年报.pdf"):
            annuals.add(parts[-1][:4])
    return years


def sample_group(sample, years):
    column = sample["column"]
    source = sample.get("stratum", "imported")
    if source == "imported" and column.endswith("薪酬") and sample.get("person_name"):
        stock = norm_key(sample["row_id"]).removesuffix(norm_key(sample["person_name"]))
        if stock in years:
            if column[:4] in years[stock]:
                source = "annual_pay"
            elif not years[stock] or column[:4] < min(years[stock]):
                source = "prospectus_pay"
    return source + ":" + column


def score_workbook(path: Path, reference: dict[str, Any]) -> dict[str, Any]:
    if not reference["samples"]:
        raise ValueError("the reference lists no samples")
    aliases = {norm_key(alias["row_id"]): alias
               for alias in [*reference.get("aliases", []), *COVERAGE["aliases"]]}
    person_of = {key: rid for rid, alias in aliases.items() for key in alias_keys(alias)}

    def canonical(value):
        key = norm_key(value)
        return person_of.get(key, key)

    years = filing_years(reference.get("files", {}))
    samples, roster = workbook_targets(reference, years, canonical)
    audited = {norm_key(stock) for stock, person in roster.values()}
    negatives = {canonical(item["row_id"]) for item in reference["negatives"]}
    sampled_people = {key for key, column in samples}
    if negatives & (roster.keys() | sampled_people):
        raise ValueError("conflicting positive and negative identities")
    if any(key.startswith(tuple(audited)) for key in sampled_people - roster.keys()):
        raise ValueError("an audited roster excludes an imported sampled person")
    report = {"samples": len(samples), "negatives": len(negatives), "samples_matched": 0,
              "sample_match_rate": 0.0, "issuers_expected": len(years), "issuers_represented": 0,
              "roster_expected": len(roster), "roster_found": 0, "roster_issuers": len(audited),
              "roster_issuers_missing": len(audited)}
    if not path.is_file():
        return {**report, "data_score": 0, "data_note": "final_dataset.xlsx is missing"}
    try:
        sheets, rows = read_workbook(path)
    except Exception as exc:  # noqa: BLE001 - an unreadable workbook is the agent's failure
        return {**report, "data_score": 0, "data_note": f"final_dataset.xlsx is unreadable: {type(exc).__name__}"}
    while rows and all(blank(v) for v in rows[-1]):
        rows.pop()
    header = [norm_text(v) if not blank(v) else "" for v in (rows[0] if rows else [])]
    body = rows[1:]
    # a column with no header and no value anywhere is not a column
    used = [i for i, h in enumerate(header) if h or any(i < len(r) and not blank(r[i]) for r in body)]
    names = [header[i] for i in used]
    index = {}
    for i in used:
        index.setdefault(header[i], i)
    structural = []
    if len(sheets) > 1:
        structural += [f"extra sheet {s}" for s in sheets[1:]]
    structural += [f"missing column {c}" for c in COLUMNS if c not in index]
    seen_cols = set()
    for h in names:
        if h not in COLUMNS or h in seen_cols:
            structural.append(f"extra column {h or '(no header)'}")
        seen_cols.add(h)
    def field(row, column):
        position = index.get(column)
        return row[position] if position is not None and position < len(row) else None

    by_key: dict[str, list[Any]] = {}
    duplicates = 0
    unkeyed = 0
    if "识别码" in index:
        for row in body:
            identifier = field(row, "识别码")
            if blank(identifier):
                unkeyed += any(not blank(value) for value in row)
                continue
            key = canonical(identifier)
            if key in by_key:
                duplicates += 1
            else:
                by_key[key] = row
    structural_count = len(structural) + duplicates + unkeyed
    if duplicates:
        structural.append(f"{duplicates} rows repeat an earlier row's person")
    if unkeyed:
        structural.append(f"{unkeyed} nonempty rows lack an identifier")
    wrong = []
    checked, matched = Counter(), Counter()
    for (key, column), sample in samples.items():
        row = by_key.get(key)
        actual = field(row, column) if row is not None else None
        group = sample_group(sample, years)
        checked[group] += 1
        if row is not None and column in index and cell_matches(sample, actual, aliases.get(key)):
            matched[group] += 1
        else:
            if len(wrong) < 30:
                shown = actual if isinstance(actual, (str, int, bool)) or actual is None else str(actual)
                wrong.append({"row_id": sample["row_id"], "column": column,
                              "actual": shown if row is not None else "(no such row)"})
    missing = roster.keys() - by_key.keys()
    present_issuers = {norm_key(roster[key][0]) for key in roster.keys() & by_key.keys()}
    known_negatives = negatives & by_key.keys()
    panel_extras = set()
    inconsistent = set()
    represented = set()
    for key, row in by_key.items():
        stock = norm_key(field(row, "股票简称"))
        if stock in years and key.startswith(stock):
            represented.add(stock)
        if key in roster:
            issuer, person = roster[key]
            for column, value in (("股票简称", issuer), ("姓名", person)):
                if column in index and (key, column) not in samples:
                    target = {"column": column, "value": value}
                    if not cell_matches(target, field(row, column), aliases.get(key)):
                        inconsistent.add(key)
        elif stock in audited or any(key.startswith(prefix) for prefix in audited):
            panel_extras.add(key)
    extra = known_negatives | panel_extras
    misses = len(samples) - sum(matched.values())
    omissions = len(missing - sampled_people)
    errors = misses + structural_count + omissions + len(extra) + len(inconsistent)
    return {**report, "data_score": max(0, POINTS - PENALTY * errors), "data_errors": errors,
            "samples_wrong": misses, "samples_matched": len(samples) - misses,
            "sample_match_rate": (len(samples) - misses) / len(samples),
            "sample_groups": {group: {"checked": count, "matched": matched[group]}
                              for group, count in checked.items()},
            "issuers_represented": len(represented), "roster_found": len(roster) - len(missing),
            "roster_issuers_missing": len(audited - present_issuers),
            "roster_missing": len(missing), "missing_people_examples": sorted(missing)[:30],
            "roster_omission_errors": omissions, "identity_errors": len(inconsistent),
            "roster_extra": len(panel_extras), "negative_hits": len(known_negatives),
            "identity_examples": sorted(inconsistent)[:30], "extra_people": len(extra),
            "duplicate_rows": duplicates, "unkeyed_rows": unkeyed, "structural_errors": structural,
            "non_core_rows": sorted(extra), "rows": len(by_key) + duplicates + unkeyed,
            "wrong_examples": wrong}


def score(output: Path, reference: dict[str, Any]) -> dict[str, Any]:
    files = score_files(output / "downloads", reference["files"])
    data = score_workbook(output / "final_dataset.xlsx", reference)
    total = (files["file_score"] + data["data_score"]) / 100
    return {"reward": min(1.0, max(0.0, total)), **files, **data}
