"""Read the five artifacts of one case and score them independently.

Every reader takes the file's bytes (None when it is missing or unusable) and raises Unusable
for anything that is not the documented artifact, never another exception: a malformed, empty,
binary or oddly encoded file is "not satisfied", whatever the CLI wrote.

- remediated_records.xml (25): the MARC content of the records, in order. Per record: the leader,
  the control fields (tag, text) and the data fields (tag, ind1, ind2, subfields (code, text with
  surrounding whitespace removed)). Fields are ordered by tag and subfields by code, each stably,
  so the order of repeated fields with one tag and of repeated subfields with one code is kept,
  as OUTPUT_CONTRACT.md says. Elements are matched by the MARC21 slim namespace, whatever its
  prefix; attribute order, xsi:* attributes, the record's type attribute and anything outside
  leader, controlfield, datafield and subfield are ignored (v1.1 compared ET.tostring strings and
  failed a reordered attribute or a schemaLocation). Indicators are compared exactly.
- overlay_decisions.csv (15): compare structured rows as a multiset, ignoring column order.
- folio_import_plan.json (25): JSON equality including the SRS boolean type.
- qa_report.json (10): fraction of the nine counts correct in a well-formed report.
- Handoff (5): memo (3) and explanatory CSV reasons (2), independent of machine credit.

load(..., strict=True) also checks the documented shape of a submitted artifact on its own: the
CSV's action and match_key values are documented ones; the plan has exactly the documented
top-level and per-record keys and string profile names; the QA report has exactly the nine counts
as non-negative integers. (The XML always must be a MARCXML collection or record whose records
have one leader, and fields and subfields their tag, indicators and code.)
"""

from __future__ import annotations

import csv
import io
import json
import math
from collections import Counter
from xml.etree import ElementTree as ET

import handoff

NS = "http://www.loc.gov/MARC21/slim"
OUTPUTS = ("remediated_records.xml", "overlay_decisions.csv", "folio_import_plan.json", "qa_report.json",
           "remediation_summary.md")
WEIGHTS = {"remediated_records.xml": 25, "overlay_decisions.csv": 15, "folio_import_plan.json": 25,
           "qa_report.json": 10, "remediation_summary.md": 5}
CASE_TOTAL = sum(WEIGHTS.values())
XML, CSV, PLAN, QA, MEMO = OUTPUTS
COLUMNS = ("record_id", "normalized_oclc", "match_key", "matched_instance_hrid", "action", "reason")
ACTIONS = {"update_instance", "create_instance", "suppress_duplicate"}
MATCH_KEYS = {"oclc", "lccn", "isbn", "no_match", "duplicate_oclc"}
PLAN_KEYS = {"folioRelease", "jobProfileName", "matchProfiles", "actionProfiles", "records"}
RECORD_KEYS = {"record_id", "action", "match_key", "matched_instance_hrid", "source_record_id", "instance",
               "holdings", "item", "srs"}
QA_KEYS = {"records_received", "active_records", "duplicate_suppressions", "update_instance_actions",
           "create_instance_actions", "rda_conversions", "authority_replacements", "holdings_payloads",
           "item_payloads"}


class Unusable(Exception):
    """The bytes are not the documented artifact."""


def _text(data: bytes | None) -> str:
    if data is None:
        raise Unusable("missing")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Unusable(f"not UTF-8 ({exc.reason} at byte {exc.start})") from None


def _q(tag: str) -> str:
    return f"{{{NS}}}{tag}"


def marc(data: bytes | None, strict: bool = False) -> list:
    """The records' MARC content in comparable form (the same with or without strict)."""
    if data is None:
        raise Unusable("missing")
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise Unusable(f"not well-formed XML ({str(exc)[:200]})") from None
    except Exception as exc:  # expat limits (entity amplification), recursion, memory
        raise Unusable(f"XML not parsed ({type(exc).__name__})") from None
    if root.tag == _q("record"):
        records = [root]
    elif root.tag == _q("collection"):
        records = [child for child in root if child.tag == _q("record")]
    else:
        raise Unusable(f"root element {root.tag[:120]!r} is not a MARCXML collection")
    content = []
    for number, record in enumerate(records, 1):
        leaders = [child.text or "" for child in record if child.tag == _q("leader")]
        if len(leaders) != 1:
            raise Unusable(f"record {number} has {len(leaders)} leaders")
        controls, fields = [], []
        for child in record:
            if child.tag == _q("controlfield"):
                if child.get("tag") is None:
                    raise Unusable(f"record {number} has a controlfield without a tag")
                controls.append((child.get("tag"), child.text or ""))
            elif child.tag == _q("datafield"):
                if child.get("tag") is None or child.get("ind1") is None or child.get("ind2") is None:
                    raise Unusable(f"record {number} has a datafield without tag, ind1 or ind2")
                codes = []
                for sub in child:
                    if sub.tag == _q("subfield"):
                        if sub.get("code") is None:
                            raise Unusable(f"record {number} has a subfield without a code")
                        codes.append((sub.get("code"), (sub.text or "").strip()))
                codes.sort(key=lambda pair: pair[0])
                fields.append((child.get("tag"), child.get("ind1"), child.get("ind2"), tuple(codes)))
        controls.sort(key=lambda pair: pair[0])
        fields.sort(key=lambda field: field[0])
        content.append((leaders[0], tuple(controls), tuple(fields)))
    return content


def decision_rows(data: bytes | None, strict: bool = False) -> list:
    rows = list(csv.reader(io.StringIO(_text(data), newline="")))
    if not rows:
        raise Unusable("empty CSV")
    header = rows[0]
    if len(set(header)) != len(header) or set(header) not in (set(COLUMNS), set(COLUMNS[:-1])):
        raise Unusable(f"columns {header[:12]!r}, expected {list(COLUMNS)}")
    out = []
    for number, row in enumerate(rows[1:], 2):
        if not row:
            continue  # a blank line, as csv.DictReader skips it
        if len(row) != len(header):
            raise Unusable(f"line {number} has {len(row)} fields")
        values = dict(zip(header, row))
        values.setdefault("reason", "")
        if strict and (values["action"] not in ACTIONS or values["match_key"] not in MATCH_KEYS):
            raise Unusable(f"line {number}: action {values['action'][:40]!r} or match_key "
                           f"{values['match_key'][:40]!r} is not a documented value")
        out.append(values)
    return out


def decisions(data: bytes | None, strict: bool = False) -> list:
    out = decision_rows(data, strict)
    for values in out:
        del values["reason"]
    return sorted(out, key=lambda values: json.dumps(values, sort_keys=True))


def _json(data: bytes | None):
    try:
        return json.loads(_text(data))
    except (ValueError, RecursionError) as exc:
        raise Unusable(f"not JSON ({str(exc)[:120]})") from None


def plan(data: bytes | None, strict: bool = False):
    value = _json(data)
    if strict:
        if not isinstance(value, dict) or set(value) != PLAN_KEYS:
            raise Unusable(f"top-level keys {sorted(value)[:12] if isinstance(value, dict) else type(value).__name__}")
        if not isinstance(value["records"], list) or not all(isinstance(r, dict) and set(r) == RECORD_KEYS
                                                             for r in value["records"]):
            raise Unusable("records is not a list of objects with exactly the documented keys")
        if not (isinstance(value["jobProfileName"], str) and isinstance(value["folioRelease"], str)
                and all(isinstance(value[k], list) and all(isinstance(p, str) for p in value[k])
                        for k in ("matchProfiles", "actionProfiles"))):
            raise Unusable("profile names are not strings and lists of strings")
    if isinstance(value, dict) and isinstance(value.get("records"), list):
        for position, record in enumerate(value["records"], 1):
            srs = record.get("srs") if isinstance(record, dict) else None
            if not isinstance(srs, dict) or not isinstance(srs.get("rdaConverted"), bool):
                raise Unusable(f"record {position}: srs.rdaConverted must be a JSON boolean")
    return value


def qa_report(data: bytes | None, strict: bool = False):
    value = _json(data)
    if strict:
        if not isinstance(value, dict) or set(value) != QA_KEYS:
            raise Unusable(f"keys {sorted(value)[:12] if isinstance(value, dict) else type(value).__name__}")
        for key, count in value.items():
            integral = (isinstance(count, int) and not isinstance(count, bool)) or (
                isinstance(count, float) and math.isfinite(count) and count.is_integer())
            if not integral or count < 0:
                raise Unusable(f"{key} is not a non-negative integer count")
    return value


LOADERS = {"remediated_records.xml": marc, "overlay_decisions.csv": decisions,
           "folio_import_plan.json": plan, "qa_report.json": qa_report}


def load(name: str, data: bytes | None, strict: bool = False):
    """The comparable form of one structured artifact; Unusable when it is not one."""
    try:
        return LOADERS[name](data, strict)
    except Unusable:
        raise
    except Exception as exc:  # whatever the bytes provoke is the artifact's fault, not the verifier's
        raise Unusable(f"{type(exc).__name__}: {str(exc)[:120]}") from None


def expected_forms(files: dict[str, bytes]) -> dict:
    """The reference outputs of one case, loaded strictly (a failure is a verifier error)."""
    forms = {name: load(name, files[name], strict=True) for name in LOADERS}
    memo = handoff.flat(handoff.rendered(_text(files[MEMO])))
    profiles = [forms[PLAN]['jobProfileName'], *forms[PLAN]['matchProfiles'], *forms[PLAN]['actionProfiles']]
    if not all(label.casefold() in memo for label in ['decision', 'assumption', *profiles]):
        raise RuntimeError("reference memo missing sections or profiles")
    if not all(row['reason'].strip() for row in decision_rows(files[CSV])):
        raise RuntimeError("empty reference reason")
    if len(forms[PLAN]['records']) != len(forms[XML]):
        raise RuntimeError("reference plan and XML do not cover the same number of records")
    return forms


def same(a, b) -> bool:
    try:
        return bool(a == b)
    except Exception:  # RecursionError on absurd nesting: not the same
        return False


def record_diagnostics(name, candidate, target):
    if name == QA:
        wrong = sorted(key for key in target if candidate[key] != target[key])
        return {"correct": len(target) - len(wrong), "expected": len(target), "wrong_counts": wrong}
    detail = {}
    if name == PLAN:
        detail['profiles_correct'] = all(same(candidate[key], target[key]) for key in PLAN_KEYS - {'records'})
        candidate, target = candidate['records'], target['records']
        detail['components_correct'] = {
            key: sum(same(mine[key], gold[key]) for mine, gold in zip(candidate, target))
            for key in sorted(RECORD_KEYS)}
    if name == CSV:
        def counts(rows):
            return Counter(tuple(row[key] for key in COLUMNS[:-1]) for row in rows)

        correct = sum((counts(candidate) & counts(target)).values())
    else:
        correct = sum(same(mine, gold) for mine, gold in zip(candidate, target))
    return {**detail, "correct": correct, "expected": len(target), "received": len(candidate)}


def check_handoff(files, expected):
    try:
        rows = decision_rows(files.get(CSV))
    except (Unusable, csv.Error):
        rows = []
    reasons = handoff.check_reasons(rows, expected[CSV], expected[PLAN], expected[XML])
    try:
        memo = handoff.check_memo(_text(files.get(MEMO)), expected[PLAN], expected[QA],
                                  rows or expected[CSV], expected[XML])
    except Unusable as exc:
        memo = str(exc)
    return {"memo": memo, "reasons": reasons}


def compare(actual: dict[str, bytes | None], expected: dict) -> tuple[float, dict]:
    checks, earned, diagnostics = {}, {}, {}
    for name in LOADERS:
        try:
            candidate = load(name, actual.get(name), strict=True)
            detail = diagnostics[name] = record_diagnostics(name, candidate, expected[name])
            matched = same(candidate, expected[name])
            checks[name] = "ok" if matched else "differs from the reference"
            fraction = detail["correct"] / detail["expected"] if name == QA else int(matched)
            earned[name] = WEIGHTS[name] * fraction
        except Unusable as exc:
            checks[name], earned[name] = f"unusable: {exc}", 0
    report = check_handoff(actual, expected)
    checks[MEMO] = report["memo"]
    earned[MEMO] = 3 * int(checks[MEMO] == "ok")
    earned["reasons"] = 2 * report["reasons"]["fraction"]
    return sum(earned.values()), {**checks, "earned": earned, "diagnostics": diagnostics, "handoff": report}


def agreement(submitted: dict[str, bytes | None], rerun: dict[str, bytes | None]) -> tuple[bool, dict]:
    """Compare the four structured outputs; explanations have separate handoff credit."""
    checks = {}
    for name in LOADERS:
        try:
            mine = load(name, submitted.get(name), strict=True)
        except Unusable as exc:
            checks[name] = f"submitted file unusable: {exc}"
            continue
        try:
            theirs = load(name, rerun.get(name), strict=True)
        except Unusable as exc:
            checks[name] = f"the rerun's file is unusable: {exc}"
            continue
        checks[name] = "ok" if same(mine, theirs) else "differs from what the CLI writes when rerun"
    return all(value == "ok" for value in checks.values()), checks
