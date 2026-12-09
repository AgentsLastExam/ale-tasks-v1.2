"""Score an ar_full outcome: the selected filings (file half) and final_dataset.xlsx (data half).

Both halves are v1.1's: 50 points each, 5 points off per error, so ten errors empty a half.

File half: every file_list entry must be in output/downloads under its own name, byte for
byte the edition the instruction's rule selects (SHA-256 against assets/reference.json). A
missing or different file is one error.

Data half: hidden samples of (person, column) cells, each unique pair counted once, plus the
instruction's structural rules. Errors are
- a sampled cell that does not match;
- each sheet beyond the first, each required column missing and each column beyond the 21;
- each row for a person an earlier row already gives;
- each sampled person who is not core technical personnel (a negative sample) found as a row;
- each person on the roster (assets/reference.json "roster": every core technical person of a
  hidden sample of issuers, as their filings formally designate them, each with the file and page)
  who has no row. A roster person may be keyed by any of the person's name forms, as above, and two
  rows for one roster person under different forms are a repeated row.
A person whose documents give both a foreign and a Chinese name (assets/reference.json
"aliases": the issuer's short name and the two names, with the file and page that print them)
may be keyed and named by either name alone, either with the other in brackets, or both run
together; a row under any of these forms is that person's row, so two rows for one person under
different forms are a repeated row.
Comparison, as the instruction states it: text is compared after Unicode NFKC and with all
whitespace removed; 识别码 and 姓名 also ignore letter case; 国籍 accepts the country alone or
followed by 籍 or 国籍 (中国, 中国籍, 中国国籍); 证券代码 compares as a number; every other
numeric column must lie within 0.01 of the reference; 简历 must equal, after the same
normalization and with a leading list number (1、 1. （1） 1） or a circled ①) and then a leading
name (and 先生/女士 and one punctuation mark) removed, one of the person's biography entries in
the listed documents (assets/reference.json lists every accepted entry).
"""

from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from pathlib import Path
from typing import Any, Sequence

COLUMNS = ["识别码", "证券代码", "股票简称", "姓名", "性别", "年龄", "国籍", "最高学历", "简历"] + [
    f"{y}{k}" for k in ("薪酬", "持股") for y in range(2019, 2025)]
NUMERIC = {"年龄", "最高学历"} | {f"{y}{k}" for k in ("薪酬", "持股") for y in range(2019, 2025)}
TOLERANCE = 0.01
POINTS, PENALTY = 50, 5
WS = re.compile(r"\s+")


def norm_text(value: Any) -> str:
    return WS.sub("", unicodedata.normalize("NFKC", str(value)))


def norm_key(value: Any) -> str:
    return norm_text(value).casefold()


def name_forms(names: Sequence[str]) -> set[str]:
    """The accepted spellings of a person with a foreign and a Chinese name, as norm_key values:
    either name alone, either with the other in brackets, and both run together."""
    a, b = names
    return {norm_key(f) for f in (a, b, f"{a}({b})", f"{b}({a})", a + b, b + a)}


def strip_name(text: str, name: str, aliases: Sequence[str] = ()) -> str:
    """Drop a leading name (any accepted form, or one Latin word of it), (离任), 先生/女士 and one punctuation mark, twice."""
    alias = re.match(r"^(.*?)[(（]([^)）]+)[)）]$", str(name).strip())
    parts = [str(name)] + ([alias.group(1), alias.group(2)] if alias else []) + list(aliases)
    words = {w.casefold() for p in parts for w in p.split() if len(w) >= 3 and re.fullmatch(r"[A-Za-z\-]+", w)}
    forms = name_forms(aliases) if len(aliases) == 2 else set()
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
    if blank(actual):
        return False
    if column == "简历":
        return norm_bio(actual, sample["person_name"], alias["names"] if alias else ()) in set(sample["versions"])
    if column == "证券代码":
        got = number(actual)
        return got is not None and got == float(sample["value"])
    if column in NUMERIC:
        got = number(actual)
        return got is not None and abs(got - float(sample["value"])) < TOLERANCE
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
        elif path.stat().st_size != expected["size"] or sha256(path) != expected["sha256"]:
            different.append(name)
    errors = len(missing) + len(different)
    return {"file_score": max(0, POINTS - PENALTY * errors), "files_expected": len(files),
            "files_missing": len(missing), "files_different": len(different),
            "missing_examples": missing[:20], "different_examples": different[:20]}


def read_workbook(path: Path) -> tuple[list[str], list[list[Any]]]:
    """Sheet names and the first sheet's rows, values only."""
    from openpyxl import load_workbook

    book = load_workbook(path, read_only=True, data_only=True)
    try:
        names = list(book.sheetnames)
        rows = [list(r) for r in book[names[0]].iter_rows(values_only=True)] if names else []
    finally:
        book.close()
    return names, rows


def roster_keys(person: dict[str, Any]) -> set[str]:
    """Every accepted 识别码 of a roster person: the stock name with any one name form, and with any
    two forms in the combinations name_forms accepts."""
    forms = person["forms"]
    keys = {norm_key(person["stock"] + f) for f in forms}
    for i, a in enumerate(forms):
        for b in forms[i + 1:]:
            keys |= {norm_key(person["stock"]) + k for k in name_forms((a, b))}
    return keys


def score_workbook(path: Path, reference: dict[str, Any]) -> dict[str, Any]:
    samples, negatives = reference["samples"], reference["negatives"]
    if not samples:
        raise ValueError("the reference lists no samples")
    report: dict[str, Any] = {"samples": len(samples), "negatives": len(negatives)}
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
    aliases = {norm_key(a["row_id"]): a for a in reference.get("aliases", [])}
    # every accepted 识别码 of a person with two names -> the person's reference row_id
    person_of = {k: rid for rid, a in aliases.items() for k in alias_keys(a)}
    # roster people: all their forms are one person, under a sampled row_id when they have one
    sampled = {norm_key(s["row_id"]) for s in samples} | {norm_key(n["row_id"]) for n in negatives}
    roster = []
    for person in reference.get("roster", []):
        keys = roster_keys(person)
        rid = (next((person_of[k] for k in sorted(keys) if k in person_of), None)
               or next((k for k in sorted(keys) if k in sampled), None)
               or norm_key(person["stock"] + person["forms"][0]))
        for k in keys:
            person_of.setdefault(k, rid)
        roster.append((rid, person))
    by_key: dict[str, list[Any]] = {}
    duplicates = 0
    if "识别码" in index:
        k = index["识别码"]
        for r in body:
            if k >= len(r) or blank(r[k]):
                continue
            key = norm_key(r[k])
            key = person_of.get(key, key)
            if key in by_key:
                duplicates += 1
            else:
                by_key[key] = r
    if duplicates:
        structural.append(f"{duplicates} rows repeat an earlier row's person")
    wrong = []
    for s in samples:
        row = by_key.get(norm_key(s["row_id"]))
        col = index.get(s["column"])
        actual = row[col] if row is not None and col is not None and col < len(row) else None
        if not cell_matches(s, actual, aliases.get(norm_key(s["row_id"]))):
            if len(wrong) < 30:
                shown = actual if isinstance(actual, (str, int, bool)) or actual is None else str(actual)
                wrong.append({"row_id": s["row_id"], "column": s["column"],
                              "actual": shown if row is not None else "(no such row)"})
            else:
                wrong.append(None)
    present = [n["row_id"] for n in negatives if norm_key(n["row_id"]) in by_key]
    absent = [p["stock"] + p["forms"][0] for rid, p in roster if rid not in by_key]
    errors = len(wrong) + len(structural) - (1 if duplicates else 0) + duplicates + len(present) + len(absent)
    return {**report, "data_score": max(0, POINTS - PENALTY * errors), "data_errors": errors,
            "samples_wrong": len(wrong), "structural_errors": structural, "non_core_rows": present,
            "roster": len(roster), "roster_missing": absent,
            "rows": len(by_key) + duplicates, "wrong_examples": [w for w in wrong if w][:30]}


def score(output: Path, reference: dict[str, Any]) -> dict[str, Any]:
    files = score_files(output / "downloads", reference["files"])
    data = score_workbook(output / "final_dataset.xlsx", reference)
    total = (files["file_score"] + data["data_score"]) / 100
    return {"reward": min(1.0, max(0.0, total)), **files, **data}
