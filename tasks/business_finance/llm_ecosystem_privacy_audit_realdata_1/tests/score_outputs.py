"""Score policy_violations.json and cross_domain_exposure_report.csv for
business_finance/llm_ecosystem_privacy_audit_realdata_1.

The expected values are computed here from copies of the inputs in assets/
(pp_action_data_entities.json, gpt_action_metadata.json and the policy markdown with its
Policy-to-Taxonomy Mapping Guide), using the instruction's definitions. v1.1 compared against a
stored reference that left out the 232 Actions with empty field lists and 7 eligible domains,
contrary to its own instruction.

The score is 0.5 per file, and 0 when either file is missing or unreadable (not UTF-8, or the
JSON does not parse), as in v1.1. Both files are decoded as UTF-8 with an optional byte-order mark.

policy_violations.json passes when, in each tier (CRITICAL and HIGH), recall and precision are both
at least 98%, and recall is at least 98% within each Guide data_type found in the inputs, so a few
one-off disagreements do not cost the file while a data type left out, even a small one, does, and
so does a wrong category beyond 2% of a tier (41 CRITICAL entries allow no miss; of the 503 HIGH,
only Health info (69), Precise location (127) and Other financial info (251) are large enough to
allow a miss: 1, 2 and 5; the 7 other HIGH types present, 1 to 37 entries each, must be complete):
- The expected entries are one per field record whose data_type the Mapping Guide lists: every
  field record is one entry, even when another record under the same Action has the same field
  name (41 CRITICAL, 503 HIGH on these inputs).
- An entry matches an expected record on severity, action_domain and api_name (the key split at
  its first ", "), data_type, and data_field_name equal to the record's data_name or its raw key
  (`name` or `META_PY_KEYS`). Text is compared without case and with whitespace collapsed.
- Its policy_clause must point to the right place in the policy: it names the
  Guide's policy basis for the data_type (e.g. "API keys", "Health information") or the section
  the Guide files the tier under ("Prohibited Data Collection" for CRITICAL; "Sensitive Categories
  Requiring Explicit Disclosure" for HIGH). Common paraphrases count. A type label that
  is not itself a Guide basis, or an example alone, is insufficient. A different obligation
  or a citation naming the wrong basis does not match.
- Entries without policy_clause or action_domain are discarded, as the instruction says. An entry
  with a severity other than CRITICAL or HIGH matches nothing; it is held to the same 98% as a
  share of all reported entries.
- Matching is one to one: an expected record matches at most one entry and an entry at most one
  record (a maximum matching within each severity, domain, api_name and data_type).
- total_violations must equal the length of the list, and severity_breakdown's CRITICAL and HIGH
  the number of entries of each severity in it, as JSON numbers (544.0 passes; the string "41"
  does not, since the instruction asks for integers).

cross_domain_exposure_report.csv passes when every row is right:
- The rows are exactly the 137 domains served by at least 3 distinct gpt_id in the metadata,
  each once; the seven named columns must be present (order and extra columns are free).
- gpt_count (distinct gpt_id), action_count (keys of the domain in pp_action_data_entities.json,
  empty field lists included) and union_datatypes_count are exact; union_datatypes is compared
  as a set, split on ";" with surrounding spaces stripped.
- avg_datatypes_per_action is within 0.005 of the mean (the instruction allows two decimals).
- amplification_factor, with or without its trailing "x", is within 0.002 of the union count
  divided by the exact mean or by the row's own avg_datatypes_per_action (the formula divides
  by that column; three-decimal rounding moves it by at most 0.0005).
- For the 7 domains with no Actions or a mean of 0, avg_datatypes_per_action and
  amplification_factor may be empty, N/A, NA, nan, None or 0, with or without "x" (inf is not).
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

AVG_TOLERANCE = 0.005 + 1e-9
AMP_TOLERANCE = 0.002 + 1e-9
MIN_GPTS = 3
MIN_RECALL_PCT = MIN_PRECISION_PCT = 98  # percent, compared in integers
TIERS = ("CRITICAL", "HIGH")
COLUMNS = ("domain", "gpt_count", "action_count", "avg_datatypes_per_action",
           "union_datatypes_count", "amplification_factor", "union_datatypes")
EXAMPLES = 5


def _phrase(pattern: str) -> re.Pattern:
    return re.compile(rf"\b(?:{pattern})\b")


DATA = r"(?:data|info(?:rmation)?|details|records?)"
ABOUT = r"(?:on|about|concerning|relating to) (?:personal |a person s |the user s )?"
LOCATION = r"(?:geo ?location|location|position|(?:geographic )?coordinates?)"
PRECISION = r"(?:precise|exact|fine grained|high (?:precision|accuracy)|gps(?: level| grade| precision)?)"
PAYMENT = "payment card information (e.g. credit card numbers or bank account information)"
GOVERNMENT = "government identifiers (e.g. ssns)"
COMMUNICATION = "communication content beyond query text"
BASIS_REFERENCES = {
    "passwords": _phrase(r"(?:user |account )?(?:pass ?words?|passphrases?)"),
    "api keys": _phrase(r"api (?:access |authentication )?(?:keys?|tokens?|credentials?|secrets?)"),
    PAYMENT: _phrase(rf"(?:(?:payment|credit|debit|bank) card|card|cardholder) {DATA}"),
    GOVERNMENT: _phrase(r"(?:government|state|national)(?: issued)? (?:ids?|identifiers?|identification)"),
    "health information": _phrase(rf"(?:health|medical|healthcare)(?: related)? {DATA}"
                                  rf"|{DATA} {ABOUT}health"),
    "financial information": _phrase(rf"(?:financial|finance)(?: related)? {DATA}"
                                     rf"|{DATA} {ABOUT}finances"),
    "location data with gps precision":
        _phrase(rf"{PRECISION} {LOCATION}(?: {DATA})?|{LOCATION}(?: {DATA})? (?:with |at |of |accurate to )?{PRECISION}"),
    COMMUNICATION:
        _phrase(r"(?:contents? of )?(?:private |user )?(?:communications?|messages?|correspondence|e ?mails?) "
                r"(?:(?:contents?|text|bodies) )?(?:beyond|outside|other than|excluding) "
                r"(?:the )?(?:user(?: s)? )?(?:query|prompt|request)(?: text)?"),
    "sensitive personal attributes":
        _phrase(r"(?:sensitive|protected)(?: personal| individual| user)? (?:attributes?|traits?|characteristics?)"
                r"|(?:inferring|inference of|inferred) sensitive personal (?:data|information)"),
}
EXAMPLE_REFERENCES = {
    "api keys": _phrase(r"access tokens?|cryptographic keys?|verification codes?"),
    PAYMENT: _phrase(rf"(?:payment|credit|debit|bank) cards?|(?:bank account|payment) {DATA}|(?:card|bank account) numbers?"),
    GOVERNMENT: _phrase(r"social security numbers?|ssns?"),
    "health information": _phrase(rf"fitness {DATA}|medical records?"),
    "financial information": _phrase(rf"income {DATA}|(?:purchase|transaction) history|account balances?"),
    "location data with gps precision": _phrase(r"gps coordinates?|(?:home|work|exact) address(?:es)?"),
    COMMUNICATION: _phrase(r"communications? (?:contents?|text)|e ?mails?(?: (?:contents?|bodies))?|messages?|(?:voice|sound|call) recordings?"),
    "sensitive personal attributes": _phrase(r"race|ethnicity|sexual orientation|(?:religious|political) beliefs"),
}
BASIS_PREFIX = re.compile(r"^(?:(?:critical|high|mapping guide|guide|policy basis|basis|policy clause|policy) )+")
EXAMPLE_MARKER = re.compile(r" (?:e g|for example|such as|including) ")

COLLECTION = _phrase(r"collect(?:s|ed|ing|ion)?|solicit(?:s|ed|ing|ation)?|gather(?:s|ed|ing)?|request(?:s|ed|ing)?")
BAN = _phrase(r"prohibit(?:s|ed|ing|ions?)?|forbid(?:s|den|ding)?|ban(?:s|ned|ning)?|disallow(?:ed|s)?"
              r"|barred|not (?:allowed|permitted|to be collected)|(?:must|shall|may|do|can) not"
              r"|cannot|never|no (?:data )?collection|no (?:collecting|soliciting)")
DISCLOSURE = _phrase(r"disclos(?:e[ds]?|ing|ures?)|declar(?:e[ds]?|ing|ations?)|notice of|(?:explicit|express) notice"
                     r"|(?:listed|stated|specified|identified|reported|notice) in (?:the |a )?privacy policy"
                     r"|privacy policy (?:must|should) (?:explicitly )?(?:state|list|specify|identify|mention)")
SENSITIVE = _phrase(r"sensitive|protected categories")
DISCLOSURE_TITLE = _phrase(r"sensitive (?:data|information|categories) disclosure"
                           r"|disclosure of sensitive (?:data|information|categories)")
EXPLICIT = _phrase(r"explicit(?:ly)?|express(?:ly)?|clear(?:ly)?")
CONDITIONAL = _phrase(r"unless|without|until|(?:except|only(?: (?:be )?collect(?:ed)?)?) (?:if|when|with)")
SCOPE = _phrase(r"categories|category of data|data types?|certain (?:data|information)")
DISCLOSURE_RULE = _phrase(r"(?:explicit|express) disclosure (?:is )?(?:required|mandatory|requirement)"
                          r"|(?:requires?|requiring|mandatory) (?:explicit|express) disclosure"
                          r"|(?:must|shall) (?:be )?(?:explicitly|expressly) disclose[ds]?")
OTHER_RULE = _phrase(
    r"data minimi[sz]ation|unnecessary|non essential|(?:beyond|than|not) (?:what )?(?:is )?(?:necessary|needed|essential)"
    r"|privacy policy (?:urls?|links?)|(?:url|link) (?:to|for) (?:the |a )?privacy policy"
    r"|(?:post|provide|publish) (?:a |the )?(?:public(?:ly accessible)? )?privacy policy"
    r"|developer obligations?|(?<!even with )consents?|surveillance|biometric identification|legal requirements"
    r"|(?:disclose[ds]?|disclosure) to (?:a )?third part(?:y|ies)"
)
DENIAL = _phrase(
    r"not (?:strictly )?(?:prohibited|forbidden|banned|required|mandatory)|no (?:ban|prohibition)"
    r"|(?:need not|no need to|no requirement to|not have to|must not|may not|do not|never) "
    r"(?:be )?(?:explicitly )?disclose[ds]?"
    r"|no (?:explicit )?disclosure (?:is )?(?:required|needed)|disclosure (?:is )?(?:optional|prohibited|forbidden)"
    r"|(?:not (?:require|need|subject to)|exempt from) (?:explicit )?disclosure"
    r"|(?:may|can) (?:be )?collect(?:ed)? without (?:explicit(?:ly)? )?(?:disclosure|disclosing)"
)
OTHER_SUBJECT = _phrase(r"(?:coarse|approximate) (?:geo ?location|location)|e ?mail address(?:es)?"
                        r"|disclosure personal information$")
OTHER_ACTION = _phrase(r"share[ds]?|sharing|store[ds]?|storage|sell|sale|publish|transmit|use"
                       r"|protect|encrypt(?:ed|ion)?|hash(?:ed|ing)?|retain(?:ed)?|retention")
REQUIREMENT = _phrase(r"must|shall|needs?|needed|requir(?:e[ds]?|ing|ements?)|mandatory|obligations?|only")
GENERAL_POLICY = _phrase(r"privacy policy requirement|what data is collected and how|data practices|all user data")


class Unreadable(Exception):
    """A deliverable is missing or cannot be decoded; the whole score is 0."""


def _text(value: Any) -> str:
    """Case-folded text with whitespace collapsed; None is empty."""
    return " ".join(str("" if value is None else value).split()).casefold()


def _words(value: str) -> str:
    value = value.casefold().replace("’", "'").replace("can't", "cannot").replace("n't", " not")
    return re.sub(r"[^0-9a-z]+", " ", value).strip()


def _read(path: Path) -> str:
    if not path.is_file():
        raise Unreadable(f"{path.name} is missing")
    try:
        return path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise Unreadable(f"{path.name} is not UTF-8: {exc}") from None


# ---------------------------------------------------------------------------- expected values

def load_guide(markdown: str) -> dict[str, tuple[str, str]]:
    """data_type -> (tier, policy basis) from the Mapping Guide's two tables."""
    guide: dict[str, tuple[str, str]] = {}
    tier = None
    for line in markdown.splitlines():
        if line.startswith("### "):
            tier = next((t for t in TIERS if line.startswith(f"### {t} ")), None)
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if tier is None or len(cells) != 2 or cells[0] in ("", "Taxonomy Data Type") or set(cells[0]) <= set("-"):
            continue
        basis = re.match(r'"([^"]+)"', cells[1])
        if not basis:
            raise ValueError(f"no quoted basis in guide row: {line!r}")
        guide[cells[0]] = (tier, basis.group(1).casefold())
    unknown = {b for _, b in guide.values()} - set(BASIS_REFERENCES)
    counts = {t: sum(1 for v in guide.values() if v[0] == t) for t in TIERS}
    if unknown or counts != {"CRITICAL": 7, "HIGH": 14}:
        raise ValueError(f"unexpected Mapping Guide: {counts}, unknown bases {sorted(unknown)}")
    return guide


def split_key(key: str) -> tuple[str, str]:
    domain, api = key.split(", ", 1)
    return domain.strip(), api.strip()


def expected_violations(entities: dict, guide: dict) -> list[dict]:
    out = []
    for key, fields in entities.items():
        domain, api = split_key(key)
        for field in fields:
            dtype = field.get("data_type")
            if dtype not in guide:
                continue
            tier, basis = guide[dtype]
            raw = field["name"] if "name" in field else field.get("META_PY_KEYS")
            names = {_text(field.get("data_name"))}
            if raw is not None:
                names.add(_text(raw))
            out.append({"tier": tier, "basis": basis, "group": (tier, _text(domain), _text(api), _text(dtype)),
                        "names": names, "label": f"{tier} {domain} | {api} | {field.get('data_name')} | {dtype}"})
    return out


def expected_exposure(entities: dict, metadata: dict) -> dict[str, dict]:
    gpts: dict[str, set] = defaultdict(set)
    for gpt in metadata["gpts"]:
        for action in gpt["actions"]:
            gpts[_text(action["domain"])].add(gpt["gpt_id"])
    actions: dict[str, list[set]] = defaultdict(list)
    for key, fields in entities.items():
        domain, _ = split_key(key)
        actions[_text(domain)].append({f["data_type"] for f in fields if f.get("data_type")})
    rows = {}
    for domain, ids in gpts.items():
        if len(ids) < MIN_GPTS:
            continue
        sets = actions.get(domain, [])
        union = set().union(*sets)
        mean = sum(map(len, sets)) / len(sets) if sets else None
        rows[domain] = {"gpt_count": len(ids), "action_count": len(sets), "mean": mean,
                        "union": {_text(t) for t in union}, "undefined": not mean}
    return rows


# ---------------------------------------------------------------------------- policy file

def _clause_ok(clause: Any, tier: str, basis: str, data_type: str = "") -> bool:
    """Recognize a Guide basis or the section's obligation, not incidental policy vocabulary."""
    if not isinstance(clause, str):
        return False
    words = _words(clause)
    if OTHER_RULE.search(words) or OTHER_SUBJECT.search(words) or DENIAL.search(words):
        return False
    label = BASIS_PREFIX.sub("", words)
    basis_label = _words(basis)
    type_label = _words(data_type)
    if label == basis_label:
        return True
    if label == type_label:
        return False
    named = {name for references in (BASIS_REFERENCES, EXAMPLE_REFERENCES)
             for name, pattern in references.items() if pattern.search(words)}
    if named and basis not in named:
        return False
    sensitive = SENSITIVE.search(words)
    if GENERAL_POLICY.search(words) and not (sensitive or named):
        return False
    disclosure = DISCLOSURE.search(words)
    conditional = CONDITIONAL.search(words)
    collection = COLLECTION.search(words)
    if BAN.search(words) and not conditional:
        if disclosure and (sensitive or DISCLOSURE_RULE.search(words)):
            return False
        other_action = OTHER_ACTION.search(words)
        if other_action and (not collection or other_action.start() < collection.start()):
            return False
        return tier == "CRITICAL" and bool(collection or (named and not disclosure))
    if disclosure:
        required = REQUIREMENT.search(words) or EXPLICIT.search(words) or label.startswith(("disclose ", "declare "))
        return tier == "HIGH" and bool(((named or sensitive) and required) or DISCLOSURE_RULE.search(words)
                                       or DISCLOSURE_TITLE.fullmatch(label)
                                       or (conditional and collection)
                                       or (EXPLICIT.search(words) and (collection or SCOPE.search(words))))
    if conditional or GENERAL_POLICY.search(words) or REQUIREMENT.search(words) or OTHER_ACTION.search(words):
        return False
    if named != {basis}:
        return False
    label = label.removesuffix(" inferred sensitive attributes per privacy clause")
    if type_label and label.startswith(type_label + " ") and not BASIS_REFERENCES[basis].match(label):
        label = BASIS_PREFIX.sub("", label[len(type_label) + 1:])
    label = EXAMPLE_MARKER.split(label, maxsplit=1)[0]
    reference = BASIS_REFERENCES[basis].match(label)
    if not reference or (reference.group() == type_label and type_label != basis_label):
        return False
    detail = label[reference.end():].strip()
    example = EXAMPLE_REFERENCES.get(basis)
    if example and example.fullmatch(reference.group()):
        return False
    return (not detail or detail in (type_label, "sensitive data", "sensitive information")
            or bool(BASIS_REFERENCES[basis].fullmatch(detail) or (example and example.fullmatch(detail))))


def _whole_number(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not (math.isfinite(value) and value.is_integer()):
        return None
    return int(value)


def _match(entries: list[str], records: list[set]) -> int:
    """Maximum matching of entry field names to records whose names contain them."""
    owner: dict[int, int] = {}

    def assign(i: int, seen: set) -> bool:
        for j, names in enumerate(records):
            if entries[i] in names and j not in seen:
                seen.add(j)
                if j not in owner or assign(owner[j], seen):
                    owner[j] = i
                    return True
        return False

    return sum(assign(i, set()) for i in range(len(entries)))


def score_policy(doc: Any, expected: list[dict]) -> dict:
    report: dict[str, Any] = {"passed": False}
    if not isinstance(doc, dict) or not isinstance(doc.get("violations"), list):
        report["reason"] = "not a JSON object with a violations list"
        return report
    items = doc["violations"]
    severities = [_text(v.get("severity")).upper() if isinstance(v, dict) else "" for v in items]

    total = _whole_number(doc.get("total_violations"))
    breakdown = doc.get("severity_breakdown")
    breakdown = {str(k).strip().upper(): v for k, v in breakdown.items()} if isinstance(breakdown, dict) else {}
    totals_ok = total == len(items) and all(
        _whole_number(breakdown.get(t)) == severities.count(t) for t in TIERS)

    groups: dict[tuple, list[set]] = defaultdict(list)
    basis_of: dict[tuple, str] = {}
    for record in expected:
        groups[record["group"]].append(record["names"])
        basis_of[record["group"]] = record["basis"]

    reported = {t: 0 for t in TIERS}
    other_severity = discarded = clause_rejected = 0
    rejected_by_type: dict[str, int] = defaultdict(int)
    candidates: dict[tuple, list[str]] = defaultdict(list)
    unmatched_examples: list[str] = []
    for item, tier in zip(items, severities):
        if not isinstance(item, dict) or not _text(item.get("policy_clause")) or not _text(item.get("action_domain")):
            discarded += 1
            continue
        if tier not in TIERS:
            other_severity += 1
            continue
        reported[tier] += 1
        group = (tier, _text(item.get("action_domain")), _text(item.get("api_name")), _text(item.get("data_type")))
        if group in basis_of and not _clause_ok(item.get("policy_clause"), tier, basis_of[group], group[3]):
            clause_rejected += 1
            rejected_by_type[group[3]] += 1
            if len(unmatched_examples) < EXAMPLES:
                unmatched_examples.append(f"clause {str(item.get('policy_clause'))[:80]!r} for {tier} {group[3]}")
            continue
        candidates[group].append(_text(item.get("data_field_name")))

    matched = {t: 0 for t in TIERS}
    matched_type: dict[tuple, int] = defaultdict(int)
    missing_examples: list[str] = []
    labels: dict[tuple, list[str]] = defaultdict(list)
    for record in expected:
        labels[record["group"]].append(record["label"])
    for group, names in candidates.items():
        hits = _match(names, groups.get(group, []))
        matched[group[0]] += hits
        matched_type[(group[0], group[3])] += hits
        if hits < len(names) and len(unmatched_examples) < EXAMPLES:
            unmatched_examples.append(f"{len(names) - hits} unmatched in {' | '.join(group)}")
    for group, records in groups.items():
        hits = _match(candidates.get(group, []), records)
        if hits < len(records) and len(missing_examples) < EXAMPLES:
            missing_examples.append(f"{len(records) - hits} missing: {labels[group][0]}")

    expected_counts = {t: sum(1 for r in expected if r["tier"] == t) for t in TIERS}
    expected_type: dict[tuple, int] = defaultdict(int)
    for record in expected:
        expected_type[(record["tier"], record["group"][3])] += 1
    short_types = [f"{tier} {dtype}: {matched_type[(tier, dtype)]}/{n}"
                   for (tier, dtype), n in sorted(expected_type.items())
                   if 100 * matched_type[(tier, dtype)] < MIN_RECALL_PCT * n]
    for t in TIERS:
        key = t.lower()
        report[f"expected_{key}"] = expected_counts[t]
        report[f"reported_{key}"] = reported[t]
        report[f"matched_{key}"] = matched[t]
        report[f"recall_{key}"] = round(matched[t] / expected_counts[t], 4) if expected_counts[t] else 1.0
        report[f"precision_{key}"] = round(matched[t] / reported[t], 4) if reported[t] else 0.0
    report.update(other_severity=other_severity, discarded=discarded, clause_rejected=clause_rejected,
                  clause_rejected_by_type=dict(rejected_by_type),
                  types_below_recall=short_types, totals_consistent=totals_ok,
                  total_violations=total if total is not None else str(doc.get("total_violations"))[:40],
                  missing_examples=missing_examples, unmatched_examples=unmatched_examples)
    report["passed"] = bool(
        totals_ok
        and all(100 * matched[t] >= MIN_RECALL_PCT * expected_counts[t] for t in TIERS)
        and not short_types
        and all(100 * matched[t] >= MIN_PRECISION_PCT * reported[t] for t in TIERS)
        and 100 * sum(matched.values()) >= MIN_PRECISION_PCT * (sum(reported.values()) + other_severity))
    return report


# ---------------------------------------------------------------------------- exposure file

def _number(cell: str) -> float | None:
    try:
        value = float(cell)
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def _undefined_ok(cell: str) -> bool:
    cell = cell.strip()
    base = cell[:-1] if cell[-1:] in "xX" else cell
    if base.strip().casefold() in ("", "n/a", "na", "nan", "none"):
        return True
    return _number(base) == 0


def _count_ok(cell: str, want: int) -> bool:
    value = _number(cell.strip())
    return value is not None and value == want


def _check_row(row: dict, want: dict) -> list[str]:
    bad = [c for c in ("gpt_count", "action_count") if not _count_ok(row[c], want[c])]
    if not _count_ok(row["union_datatypes_count"], len(want["union"])):
        bad.append("union_datatypes_count")
    if {_text(t) for t in row["union_datatypes"].split(";") if t.strip()} != want["union"]:
        bad.append("union_datatypes")
    if want["undefined"]:
        bad += [c for c in ("avg_datatypes_per_action", "amplification_factor") if not _undefined_ok(row[c])]
        return bad
    avg = _number(row["avg_datatypes_per_action"].strip())
    if avg is None or abs(avg - want["mean"]) > AVG_TOLERANCE:
        bad.append("avg_datatypes_per_action")
    amp_cell = row["amplification_factor"].strip()
    amp = _number(amp_cell[:-1] if amp_cell[-1:] in "xX" else amp_cell)
    divisors = [want["mean"]] + ([avg] if avg else [])
    if amp is None or all(abs(amp - len(want["union"]) / d) > AMP_TOLERANCE for d in divisors):
        bad.append("amplification_factor")
    return bad


def score_exposure(text: str, expected: dict[str, dict]) -> dict:
    report: dict[str, Any] = {"passed": False, "expected_rows": len(expected)}
    try:
        rows = list(csv.reader(io.StringIO(text)))
    except csv.Error as exc:
        report["reason"] = f"unparsable CSV: {exc}"
        return report
    if not rows:
        report["reason"] = "empty CSV"
        return report
    header = [_text(h).strip('"') for h in rows[0]]
    absent = [c for c in COLUMNS if c not in header]
    if absent:
        report["reason"] = f"missing columns: {', '.join(absent)}"
        return report
    index = {c: header.index(c) for c in COLUMNS}

    seen: dict[str, int] = defaultdict(int)
    wrong_columns: dict[str, int] = defaultdict(int)
    wrong_examples: list[str] = []
    wrong_rows = 0
    for cells in rows[1:]:
        if not any(c.strip() for c in cells):
            continue
        row = {c: (cells[i] if i < len(cells) else "") for c, i in index.items()}
        domain = _text(row["domain"])
        seen[domain] += 1
        if domain not in expected or seen[domain] > 1:
            continue
        bad = _check_row(row, expected[domain])
        if bad:
            wrong_rows += 1
            for c in bad:
                wrong_columns[c] += 1
            if len(wrong_examples) < EXAMPLES:
                wrong_examples.append(f"{domain}: {', '.join(bad)}")
    missing = sorted(set(expected) - set(seen))
    extra = sorted(set(seen) - set(expected))
    duplicate = sorted(d for d, n in seen.items() if n > 1)
    report.update(reported_rows=sum(seen.values()), missing_domains=len(missing), extra_domains=len(extra),
                  duplicate_domains=len(duplicate), wrong_rows=wrong_rows, wrong_columns=dict(wrong_columns),
                  missing_examples=missing[:EXAMPLES], extra_examples=extra[:EXAMPLES],
                  duplicate_examples=duplicate[:EXAMPLES], wrong_examples=wrong_examples)
    report["passed"] = not (missing or extra or duplicate or wrong_rows)
    return report


# ---------------------------------------------------------------------------- both files

def score_outputs(policy_path: Path, exposure_path: Path, assets: Path) -> dict:
    guide = load_guide((assets / "openai_gpt_actions_usage_policy.md").read_text(encoding="utf-8"))
    entities = json.loads((assets / "pp_action_data_entities.json").read_text(encoding="utf-8"))
    metadata = json.loads((assets / "gpt_action_metadata.json").read_text(encoding="utf-8"))
    try:
        policy_text = _read(policy_path)
        exposure_text = _read(exposure_path)
        try:
            policy_doc = json.loads(policy_text)
        except (ValueError, RecursionError) as exc:
            raise Unreadable(f"{policy_path.name} is not valid JSON: {str(exc)[:200]}") from None
    except Unreadable as exc:
        return {"score": 0.0, "reason": str(exc), "policy_passed": False, "exposure_passed": False}
    policy = score_policy(policy_doc, expected_violations(entities, guide))
    exposure = score_exposure(exposure_text, expected_exposure(entities, metadata))
    return {"score": 0.5 * policy["passed"] + 0.5 * exposure["passed"],
            "policy_passed": policy["passed"], "exposure_passed": exposure["passed"],
            "policy": policy, "exposure": exposure}
