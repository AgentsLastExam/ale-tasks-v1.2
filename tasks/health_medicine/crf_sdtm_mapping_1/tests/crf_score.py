"""Structured scoring of cm_mapping.csv: v1.1's score_crf_sdtm_mapping.py and cm_contract.py at
2e91edd, for the base (CM) variant.

v1.1's rules, kept: the exact eleven-column header; the composite key (form, field label, item or
placeholder, dataset, variable) must give the reference's 41 rows, no missing, extra or duplicate
row; the nine structured cells compare exactly after the instruction's normalisation (source
text by letters and digits, the aCRF:<page>:<question> locators as aliases, role case and
spacing, origin case and the aCRF alias, controlled values as a set or a CodeListOID, the ISO
8601 synonyms); dataset, variable and YES/NO are case-sensitive and YES/NO must agree with the
dataset; mapping_rule must be non-empty and name the row's target variable as a whole word, and
notes must be non-empty. The score is all or nothing.

Changes from v1.1:
- Exact print variants are additional aliases only on the affected form and source column.
  An agent rule consisting only of a target name is not a transfer.
- A SUPPCM row may name the storage column instead of the qualifier, as the instruction now says
  ("either its supplemental qualifier name (QNAM) or QVAL itself; with QVAL, the row's mapping_rule
  must name the QNAM"): sdtm_variable exactly QVAL is read as the annotated QNAM (CMCODE, the
  reference's SUPPCM target) when the same row's mapping_rule names exactly one annotated QNAM as a
  whole word (v1.1's whole-word test). A QVAL row whose rule names no annotated QNAM, or another
  spelling such as SUPPCM.QVAL, stays as written and fails as an extra key, as in v1.1.
- Reading the deliverable: anything but a regular file (missing, directory, link, FIFO), more than
  MAX_BYTES, or bytes that are not UTF-8 (a BOM is allowed) scores 0 without parsing; so does any
  exception while parsing or normalising the agent's CSV (v1.1 let a RecursionError from a deeply
  nested JSON controlled value crash the evaluation). The reference is parsed outside that guard,
  so a fault there fails verification.
- The agent's rows are returned per form, as written, for the prose review (prose_judge.py).
"""

from __future__ import annotations

import copy
import csv
import io
import json
import os
import re
import stat
import unicodedata
from pathlib import Path

MAX_BYTES = 8 * 1024 * 1024  # the reference is about 10 KB

OUTPUT_COLUMNS = [
    "crf_form", "crf_field_label", "crf_item_or_placeholder", "sdtm_dataset", "sdtm_variable", "role",
    "origin", "mapping_rule", "controlled_terms_or_expected_values", "goes_to_suppqual", "notes",
]
FREE_TEXT_COLUMNS = {"mapping_rule", "notes"}
EXACT_MATCH_COLUMNS = [column for column in OUTPUT_COLUMNS if column not in FREE_TEXT_COLUMNS]
KEY_COLUMNS = ["crf_form", "crf_field_label", "crf_item_or_placeholder", "sdtm_dataset", "sdtm_variable"]
ALLOWED_DATASETS = ("CM", "SUPPCM")

# cm_contract.CM_FORMS: aCRF physical page, title, has dose fields, has Ongoing, last question.
CM_FORMS = (
    (15, "BASELINE (CONMED BSL)", True, False, 12),
    (16, "NON STUDY VACCINATIONS (CONMED VAX)", False, False, 8),
    (76, "PROHIBITED (PROHIB CM)", True, True, 13),
    (110, "VASOPRESSORS (VASOPRESS)", False, True, 9),
)


def cm_source_fields():
    """Yield source identities transcribed from the four supplied CM forms (v1.1, unchanged)."""
    for page, title, has_dose, has_ongoing, last_item in CM_FORMS:
        fields = [
            ("1", "What is the medication identifier?", "Sponsor-Defined Identifier"),
            ("2", "Category", "Category for Medication"),
            ("4", "Medication", "Name of Medication"),
        ]
        if has_dose:
            fields.extend([
                ("5", "Dose", "Dose Description"),
                ("6", "Dose Unit", "Dose Unit"),
                ("7", "Dose Frequency", "Dose Frequency"),
                ("8", "Route", "Route"),
            ])
        fields.append(("9" if has_dose else "5", "Date" if page == 16 else "Start Date", "Start Date"))
        if has_ongoing:
            number = "10" if has_dose else "6"
            fields.extend([(number, "Ongoing?", "Ongoing"), (number + ":1", "End Date", "End Date")])
        fields.extend([
            (str(last_item - 1), "Standardized Medication Name - Dictionary derived", "Standardized Medication Name"),
            (str(last_item), "Standardized Medication Code - Dictionary derived", "Standardized Medication Code"),
        ])
        if page == 110:
            fields.append(("header", "Form header constant", "Header"))
        for number, label, placeholder in fields:
            yield {"form": "CONCOMITANT MEDICATIONS - " + title, "locator": f"aCRF:{page}:{number}",
                   "label": label, "placeholder": placeholder}


def normalize_cell(value: object) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip())


def _format_key(row: dict[str, str]) -> tuple[str, ...]:
    return tuple(normalize_cell(row[column]) for column in KEY_COLUMNS)


def _source_text(value: str) -> str:
    value = unicodedata.normalize("NFKC", value).casefold()
    value = re.sub(r"\[\s*hidden\s*\]", "", value)
    return "".join(character for character in value if character.isalnum())


def _printed_fields():
    """Exact dropped-letter variants in the annotated and sample forms."""
    for page, title, _, _, last_item in CM_FORMS:
        form = _source_text("CONCOMITANT MEDICATIONS - " + title)
        sample = {1: "What is the med cation dentifier?", 4: "Medicat on"}
        if page in (15, 76):
            sample[last_item] = "Standardized Medication Code - Dict onary derived"
            labels = {1: "What is the medication dentifier?", 4: "Med cation",
                      last_item - 1: "Standardized Med cat on Name - Dict onary derived",
                      last_item: "Standardized Med cat on Code - D ctionary derived"}
        else:
            sample[last_item - 1] = "Standardized Medication Name - D ctionary derived"
            labels = {last_item - 1: "Standardized Medicat on Name - Dict onary derived",
                      last_item: "Standardized Med cat on Code - Dictionary derived"}
        placeholders = {last_item - 1: "Standardized Med cat on Name",
                        last_item: "Standardized Med cat on Code"}
        if page in (16, 110):
            placeholders[2] = "Category for Med cat on"
        for column, fields in (("crf_field_label", labels), ("crf_field_label", sample),
                               ("crf_item_or_placeholder", placeholders)):
            for number, text in fields.items():
                yield (form, column, _source_text(text)), f"acrf:{page}:{number}"


CM_SOURCE_ALIASES = {
    (_source_text(source["form"]), column, _source_text(source[field])): source["locator"].casefold()
    for source in cm_source_fields()
    for column, field in (("crf_field_label", "label"), ("crf_item_or_placeholder", "placeholder"))
}
CM_SOURCE_ALIASES.update(_printed_fields())
FORM_PAGES = {_source_text("CONCOMITANT MEDICATIONS - " + title): page for page, title, *_ in CM_FORMS}


def _unquote(value: str) -> str:
    pairs = {'"': '"', "'": "'", "“": "”", "‘": "’"}
    while len(value) >= 2 and value[0] in pairs and value[-1] == pairs[value[0]]:
        value = value[1:-1].strip()
    return value


def _controlled_values(value: str) -> str:
    value = value.strip()
    if not value:
        return ""
    scalar = _unquote(value) if ";" not in value else value
    if scalar.startswith("CL."):
        return scalar
    date_forms = {"iso 8601 date/datetime", "iso 8601 datetime", "iso 8601 date/time"}
    if normalize_cell(scalar).casefold() in date_forms:
        return "ISO 8601 date/datetime"
    if scalar.startswith("["):
        terms = json.loads(scalar)
        if not isinstance(terms, list) or not all(isinstance(term, str) for term in terms):
            raise ValueError("expected a JSON array of strings")
    else:
        terms = value.split(";")
    terms = [normalize_cell(_unquote(term.strip())).casefold() for term in terms]
    if not terms or any(not term for term in terms) or len(terms) != len(set(terms)):
        raise ValueError("empty or duplicate controlled value")
    return json.dumps(sorted(terms), ensure_ascii=True)


def _normalize_cm_rows(rows: list[dict[str, str]], label: str) -> list[str]:
    errors = []
    for number, row in enumerate(rows, 2):
        form = re.sub(r"^C4591001\s*[-:]?\s*", "", row["crf_form"], flags=re.IGNORECASE)
        form = re.sub(r"\s*[-:]?\s*Repeating Form\s*$", "", form, flags=re.IGNORECASE)
        row["crf_form"] = _source_text(form)
        for column in ("crf_field_label", "crf_item_or_placeholder"):
            value = _unquote(row[column]).strip()
            locator = re.fullmatch(r"acrf\s*:\s*(\d+)\s*:\s*(\d+(?:\s*:\s*1)?|header)", value, re.IGNORECASE)
            if locator:
                row[column] = re.sub(r"\s+", "", value).casefold()
            else:
                source = _source_text(value)
                row[column] = CM_SOURCE_ALIASES.get((row["crf_form"], column, source), source)
        row["role"] = re.sub(r"\s+", "", _unquote(row["role"])).casefold()
        origin = _unquote(row["origin"]).casefold()
        row["origin"] = "crf" if origin == "acrf" else origin
        try:
            row["controlled_terms_or_expected_values"] = _controlled_values(row["controlled_terms_or_expected_values"])
        except (ValueError, TypeError) as exc:
            errors.append(f"{label}: row {number} invalid controlled values: {exc}")
    return errors


def _mentions_target_variable(mapping_rule: str, target_variable: str) -> bool:
    return bool(re.search(rf"(?<![A-Za-z0-9_]){re.escape(target_variable)}(?![A-Za-z0-9_])",
                          mapping_rule, flags=re.IGNORECASE))


def _parse_csv(text: str, *, label: str) -> tuple[list[str], list[dict[str, str]], list[str]]:
    errors: list[str] = []
    try:
        reader = csv.DictReader(io.StringIO(text.lstrip("﻿")), strict=True)
        fieldnames = reader.fieldnames or []
        rows = list(reader)
    except csv.Error as exc:
        return [], [], [f"{label}: CSV parse error: {exc}"]
    if fieldnames != OUTPUT_COLUMNS:
        errors.append(f"{label}: columns must exactly match expected order; got {fieldnames!r}")
    normalized_rows: list[dict[str, str]] = []
    for row_index, row in enumerate(rows, start=2):
        if not any(normalize_cell(value) for value in row.values()):
            continue
        if None in row:
            errors.append(f"{label}: row {row_index} has extra unheaded values")
            continue
        if any(value is None for value in row.values()):
            errors.append(f"{label}: row {row_index} has missing cells")
            continue
        normalized_rows.append({column: normalize_cell(row.get(column, "")) for column in OUTPUT_COLUMNS})
    if not normalized_rows:
        errors.append(f"{label}: CSV has no data rows")
    return fieldnames, normalized_rows, errors


def _index_rows(rows: list[dict[str, str]], *, label: str):
    errors: list[str] = []
    indexed: dict[tuple[str, ...], dict[str, str]] = {}
    primary, suppqual = ALLOWED_DATASETS
    for row_index, row in enumerate(rows, start=2):
        dataset = row["sdtm_dataset"]
        supp_flag = row["goes_to_suppqual"]
        if dataset not in ALLOWED_DATASETS:
            errors.append(f"{label}: row {row_index} has sdtm_dataset={dataset!r}; expected one of {ALLOWED_DATASETS!r}")
        if supp_flag not in {"YES", "NO"}:
            errors.append(f"{label}: row {row_index} has goes_to_suppqual={supp_flag!r}; expected YES or NO")
        if dataset == primary and supp_flag != "NO":
            errors.append(f"{label}: row {row_index} maps primary dataset {primary} with goes_to_suppqual={supp_flag!r}")
        if dataset == suppqual and supp_flag != "YES":
            errors.append(f"{label}: row {row_index} maps supplemental dataset {suppqual} with goes_to_suppqual={supp_flag!r}")
        mapping_rule, notes, target_variable = row["mapping_rule"], row["notes"], row["sdtm_variable"]
        if not mapping_rule:
            errors.append(f"{label}: row {row_index} has an empty mapping_rule")
        elif target_variable and not _mentions_target_variable(mapping_rule, target_variable):
            errors.append(f"{label}: row {row_index} mapping_rule must name target variable {target_variable!r}")
        elif label == "agent" and _unquote(mapping_rule).upper() in (
            target_variable, f"{dataset}.{target_variable}"
        ):
            errors.append(f"{label}: row {row_index} mapping_rule names a target but states no transfer")
        if not notes:
            errors.append(f"{label}: row {row_index} has empty notes")
        key = _format_key(row)
        if not all(key):
            errors.append(f"{label}: row {row_index} has an empty composite-key cell: {key!r}")
            continue
        if key in indexed:
            errors.append(f"{label}: duplicate composite key {key!r}")
            continue
        indexed[key] = row
    return indexed, errors


def read_deliverable(path: Path) -> tuple[str | None, str | None]:
    """(text, None) for a regular UTF-8 file of at most MAX_BYTES, else (None, why it scores 0).
    Links are not followed."""
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return None, f"{path} is missing"
    if not stat.S_ISREG(info.st_mode):
        return None, f"{path} is not a regular file"
    if info.st_size > MAX_BYTES:
        return None, f"{path} has {info.st_size} bytes, more than {MAX_BYTES}"
    descriptor = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as handle:
        data = handle.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return None, f"{path} has more than {MAX_BYTES} bytes"
    try:
        return data.decode("utf-8-sig"), None
    except UnicodeDecodeError as exc:
        return None, f"{path} is not UTF-8: {exc}"


def _prepare_reference(reference_csv: str):
    _, rows, errors = _parse_csv(reference_csv, label="reference")
    originals = copy.deepcopy(rows)
    errors += _normalize_cm_rows(rows, "reference")
    index, index_errors = _index_rows(rows, label="reference")
    if errors or index_errors:
        raise ValueError(f"reference does not parse: {errors + index_errors}")
    return rows, originals, index


def _prepare_agent(agent_csv: str, qnams: set[str]):
    """The agent's rows, normalised and indexed, with the original rows; errors make it fail."""
    _, rows, errors = _parse_csv(agent_csv, label="agent")
    if errors:
        return None, None, None, [], errors
    originals = copy.deepcopy(rows)
    accepted = []
    for number, row in enumerate(rows, 2):
        if row["sdtm_dataset"] == "SUPPCM" and row["sdtm_variable"] == "QVAL":
            named = sorted(q for q in qnams if _mentions_target_variable(row["mapping_rule"], q))
            if len(named) == 1:
                row["sdtm_variable"] = named[0]
                accepted.append({"row": number, "qnam": named[0]})
    errors = _normalize_cm_rows(rows, "agent")
    if errors:
        return None, None, None, accepted, errors
    index, errors = _index_rows(rows, label="agent")
    return rows, originals, index, accepted, errors


def score_structure(agent_csv: str, reference_csv: str) -> dict:
    """v1.1's binary structured comparison. Returns pass, the errors or the missing, extra and
    mismatched keys, and on a pass the agent's original rows per form (keyed by aCRF page)."""
    reference_rows, _, reference_index = _prepare_reference(reference_csv)
    qnams = {row["sdtm_variable"] for row in reference_rows if row["sdtm_dataset"] == "SUPPCM"}
    try:
        rows, originals, agent_index, accepted, errors = _prepare_agent(agent_csv, qnams)
    except Exception as exc:  # noqa: BLE001 - any failure to read the agent's CSV scores 0
        return {"pass": False, "errors": [f"agent: CSV could not be parsed: {type(exc).__name__}: {exc}"[:500]]}
    if errors:
        return {"pass": False, "errors": errors[:25], "qval_rows_read_as_qnam": accepted}
    agent_keys, reference_keys = set(agent_index), set(reference_index)
    missing = sorted(reference_keys - agent_keys)
    extra = sorted(agent_keys - reference_keys)
    mismatches = []
    for key in sorted(reference_keys & agent_keys):
        expected, observed = reference_index[key], agent_index[key]
        for column in EXACT_MATCH_COLUMNS:
            if observed[column] != expected[column]:
                mismatches.append({"key": " | ".join(key), "column": column,
                                   "expected": expected[column], "observed": observed[column]})
                break
    result = {
        "pass": not missing and not extra and not mismatches,
        "compared_rows": len(reference_index),
        "missing_keys": [list(key) for key in missing][:25],
        "extra_keys": [list(key) for key in extra][:25],
        "mismatches": mismatches[:25],
        "qval_rows_read_as_qnam": accepted,
    }
    if result["pass"]:
        forms: dict[int, list[dict[str, str]]] = {}
        for row, original in zip(rows, originals):
            forms.setdefault(FORM_PAGES[row["crf_form"]], []).append(
                {**original, "target": row["sdtm_variable"], "locator": row["crf_field_label"]})
        result["forms"] = forms
    return result
