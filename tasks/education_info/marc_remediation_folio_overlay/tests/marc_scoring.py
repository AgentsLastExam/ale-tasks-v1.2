"""Read the five artifacts of one case and score them as v1.1's compare_outputs did.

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
- overlay_decisions.csv (15): the six documented columns in any order; every row needs a
  non-empty reason, whose wording is not compared; the rows without reason are compared as a
  multiset (v1.1's rule). A UTF-8 byte-order mark is accepted.
- folio_import_plan.json (25) and qa_report.json (10): JSON equality (key order and whitespace
  free), as v1.1.
- remediation_summary.md (5): v1.1's check: at least 40 characters, the words "decision" and
  "assumption", and every job, match and action profile name of the same directory's plan.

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
from xml.etree import ElementTree as ET

NS = "http://www.loc.gov/MARC21/slim"
OUTPUTS = ("remediated_records.xml", "overlay_decisions.csv", "folio_import_plan.json", "qa_report.json",
           "remediation_summary.md")
WEIGHTS = {"remediated_records.xml": 25, "overlay_decisions.csv": 15, "folio_import_plan.json": 25,
           "qa_report.json": 10, "remediation_summary.md": 5}
CASE_TOTAL = sum(WEIGHTS.values())  # 80, what a hidden case must reach to pass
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


def decisions(data: bytes | None, strict: bool = False) -> list:
    """The rows without reason, sorted (a multiset). strict also requires documented values."""
    rows = list(csv.reader(io.StringIO(_text(data), newline="")))
    if not rows:
        raise Unusable("empty CSV")
    header = rows[0]
    if len(header) != len(COLUMNS) or set(header) != set(COLUMNS):
        raise Unusable(f"columns {header[:12]!r}, expected {list(COLUMNS)}")
    out = []
    for number, row in enumerate(rows[1:], 2):
        if not row:
            continue  # a blank line, as csv.DictReader skips it
        if len(row) != len(COLUMNS):
            raise Unusable(f"line {number} has {len(row)} fields")
        values = dict(zip(header, row))
        if not values.pop("reason").strip():
            raise Unusable(f"line {number} has no reason")
        if strict and (values["action"] not in ACTIONS or values["match_key"] not in MATCH_KEYS):
            raise Unusable(f"line {number}: action {values['action'][:40]!r} or match_key "
                           f"{values['match_key'][:40]!r} is not a documented value")
        out.append(values)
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


def memo_ok(memo: bytes | None, plan_data: bytes | None) -> tuple[bool, str]:
    """v1.1's validate_summary: the memo against the profile names of the same directory's plan."""
    try:
        text = _text(memo).strip()
        value = _json(plan_data)
        profiles = [value["jobProfileName"], *value["matchProfiles"], *value["actionProfiles"]]
    except (Unusable, KeyError, TypeError) as exc:
        return False, f"memo or plan unusable ({str(exc)[:120]})"
    if not all(isinstance(p, str) for p in profiles):
        return False, "the plan's profile names are not strings"
    missing = [p for p in profiles if p not in text]
    if len(text) < 40 or "decision" not in text.lower() or "assumption" not in text.lower() or missing:
        return False, ("shorter than 40 characters, or without 'decision'/'assumption', or missing profile "
                       f"names {missing[:3]}")
    return True, "ok"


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
    ok, why = memo_ok(files["remediation_summary.md"], files["folio_import_plan.json"])
    if not ok:
        raise RuntimeError(f"reference memo fails its own check: {why}")
    return forms


def same(a, b) -> bool:
    try:
        return bool(a == b)
    except Exception:  # RecursionError on absurd nesting: not the same
        return False


def compare(actual: dict[str, bytes | None], expected: dict) -> tuple[float, dict]:
    """v1.1's compare_outputs: (points out of 80, {artifact: 'ok' or why not})."""
    points, checks = 0.0, {}
    for name in LOADERS:
        try:
            matched = same(load(name, actual.get(name)), expected[name])
            checks[name] = "ok" if matched else "differs from the reference"
        except Unusable as exc:
            matched, checks[name] = False, f"unusable: {exc}"
        points += WEIGHTS[name] if matched else 0
    ok, why = memo_ok(actual.get("remediation_summary.md"), actual.get("folio_import_plan.json"))
    checks["remediation_summary.md"] = why
    points += WEIGHTS["remediation_summary.md"] if ok else 0
    return points, checks


def agreement(submitted: dict[str, bytes | None], rerun: dict[str, bytes | None]) -> tuple[bool, dict]:
    """The artifact points: each submitted file has its documented structure and, for the four
    structured ones, the same content as the verifier's rerun of the CLI on the public case."""
    checks = {}
    for name in LOADERS:
        try:
            mine = load(name, submitted.get(name), strict=True)
        except Unusable as exc:
            checks[name] = f"submitted file unusable: {exc}"
            continue
        try:
            theirs = load(name, rerun.get(name))
        except Unusable as exc:
            checks[name] = f"the rerun's file is unusable: {exc}"
            continue
        checks[name] = "ok" if same(mine, theirs) else "differs from what the CLI writes when rerun"
    ok, why = memo_ok(submitted.get("remediation_summary.md"), submitted.get("folio_import_plan.json"))
    checks["remediation_summary.md"] = why
    return all(value == "ok" for value in checks.values()), checks
