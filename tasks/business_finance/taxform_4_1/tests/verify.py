"""Score output/form1040_output.json, the Form 1040 the agent saved from the browser.

v1.1's scoring intent is kept: each item has equal weight, and the items are the fields a
correct return fills (39 of the form's 191). What changed, and why (the Task's conversion notes
carry the same list):

- One complete reference: the $15,750 standard deduction the supplied form prints and the tax
  from the 2025 Tax Table the Task stages (taxable income 36,700: tax 4,169, refund 1,631), as
  the Form 1040 instructions require below $100,000 of taxable income; every amount is a whole
  dollar (4169 and 4169.00 alike). v1.1 had two references, one on the outdated $15,000
  deduction and one with the tax from the bracket rates to the cent (4,165.50), and accepted a
  field if it matched either, so a return mixing two deductions and two refunds scored 1.0.
- One more item, so 40 in all: every monetary line that the reference leaves blank is blank or
  zero ("0", "0.00", "$0", "-0-", "-" and dashes count as zero), and every dependent, spouse
  and paid-preparer field is blank (the narrative states no dependents, Single, no credits or
  additional taxes, no paid preparer). v1.1 never looked at a field its reference left blank.
  The item is credited only on a return that has at least one of the 39 fields right, so a
  blank form saved unchanged still scores 0. The apartment number, the Presidential Election
  Campaign boxes, the third-party designee and line 1h's type are not scored, as in v1.1.
- Amounts on line_* fields compare as numbers after removing "$", commas and whitespace, within
  0.01, as v1.1 did after removing commas only. SSNs and the routing and account numbers
  compare by their digits, and so does the phone number once a leading country code 1 is
  dropped ("+1 (619) 555-0238" = "619-555-0238"). The signature date compares as a date:
  04/15/2026, 4/15/2026, 2026-04-15, 04-15-2026, 15/04/2026 (a first number above 12 is the
  day), April 15, 2026 and 15 April 2026 are the same date; the year has four digits, and a
  slash or dash date whose first number could be a month is read month first, as the form's
  MM/DD/YYYY. The state accepts its two-letter code or its full name (CA or California). The
  other text fields ignore case and runs of whitespace; the first name, the signature and the
  street address also ignore periods and commas ("Lisa M" = "Lisa M."), and the street
  address's last word compares by its USPS standard suffix abbreviation (Publication 28:
  "Drive" = "Dr", "Street" = "St", "Avenue" = "Ave"). Radio buttons and checkboxes compare
  exactly (checkboxes as sets), as in v1.1.
- The file is decoded as UTF-8 with or without a byte-order mark (v1.1 scored a BOM 0).

Schema gates, as in v1.1 (the whole return scores 0, with the reason): the file must parse to
one JSON object holding only "fields" and "pagination"; "fields" must be an object whose names
are all the form's, each entry an object whose "type" is the form's type for it and whose value
is a string (a list of strings for a checkbox). A field missing from the file is blank; a scored
field missing counts as unmatched. "pagination" is not scored. A malformed file is a 0 with its
reason; a failure inside this scorer itself raises, so the Episode records a verifier error.
"""

from __future__ import annotations

import datetime
import json
import math
import re
from pathlib import Path

from orbit_verify import write

OUTPUT = Path("/media/user/data/agenthle/business_finance/taxform_4_1/variant_1/output/form1040_output.json")
REFERENCE = Path("assets/form1040_reference.json")
MAX_BYTES = 5_000_000
TOP_LEVEL_KEYS = {"fields", "pagination"}
STRING_TYPES = {"text", "textarea", "radio", "select"}
DIGIT_FIELDS = {"your_ssn_1", "your_ssn_2", "your_ssn_3", "phone", "line_35b_routing", "line_35d_account"}
# Not scored in either direction (v1.1 did not score them either): blank and filled are both valid.
UNSCORED = {"apt_no", "pec_you", "pec_spouse", "third_party", "designee_name", "designee_phone",
            "designee_pin", "line_1h_type"}
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september",
          "october", "november", "december"]
STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
}
ZERO_MARKS = {"-", "-0-", "–", "—", "−", "–0–", "—0—"}
# Compared without periods and commas.
NO_PUNCTUATION = {"your_first_name", "your_signature", "home_address"}
# Common street suffixes and their USPS standard abbreviations (Publication 28, appendix C1).
STREET_SUFFIXES = {
    "alley": "aly", "avenue": "ave", "boulevard": "blvd", "bypass": "byp", "causeway": "cswy",
    "center": "ctr", "circle": "cir", "court": "ct", "cove": "cv", "creek": "crk", "crescent": "cres",
    "crossing": "xing", "drive": "dr", "expressway": "expy", "freeway": "fwy", "gardens": "gdns",
    "heights": "hts", "highway": "hwy", "hill": "hl", "hollow": "holw", "junction": "jct", "lake": "lk",
    "landing": "lndg", "lane": "ln", "manor": "mnr", "meadows": "mdws", "parkway": "pkwy", "place": "pl",
    "plaza": "plz", "point": "pt", "ridge": "rdg", "road": "rd", "route": "rte", "square": "sq",
    "station": "sta", "street": "st", "terrace": "ter", "trail": "trl", "turnpike": "tpke",
    "valley": "vly", "view": "vw", "village": "vlg",
}


def amount(value: str) -> float | None:
    """The text as a finite number once '$', commas and whitespace are removed, else None."""
    text = re.sub(r"[\s$,]", "", value)
    try:
        number = float(text)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def is_blank(entry: dict | None) -> bool:
    if entry is None:
        return True
    value = entry["value"]
    return value == [] if isinstance(value, list) else value.strip() == ""


def is_blank_or_zero(entry: dict | None) -> bool:
    if is_blank(entry):
        return True
    text = re.sub(r"[\s$,]", "", entry["value"])
    return text in ZERO_MARKS or amount(entry["value"]) == 0


def as_date(value: str) -> datetime.date | None:
    """The date a text names (see the module docstring for the forms read), else None."""
    text = " ".join(value.replace(",", " ").split()).casefold()
    month_of = lambda word: next((i + 1 for i, m in enumerate(MONTHS)
                                  if len(word.rstrip(".")) >= 3 and m.startswith(word.rstrip("."))), None)
    try:
        if m := re.fullmatch(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text):
            return datetime.date(int(m[1]), int(m[2]), int(m[3]))
        if m := re.fullmatch(r"(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})", text):
            first, second, year = int(m[1]), int(m[2]), int(m[3])
            return (datetime.date(year, first, second) if first <= 12
                    else datetime.date(year, second, first))
        if (m := re.fullmatch(r"([a-z.]+) (\d{1,2}) (\d{4})", text)) and month_of(m[1]):
            return datetime.date(int(m[3]), month_of(m[1]), int(m[2]))
        if (m := re.fullmatch(r"(\d{1,2}) ([a-z.]+) (\d{4})", text)) and month_of(m[2]):
            return datetime.date(int(m[3]), month_of(m[2]), int(m[1]))
    except ValueError:  # no such day
        return None
    return None


def phone_digits(value: str) -> str:
    """The phone number's digits without a leading country code 1."""
    digits = re.sub(r"\D", "", value)
    return digits[1:] if len(digits) == 11 and digits.startswith("1") else digits


def words(name: str, value: str) -> list[str]:
    """A text field's words as compared: case-folded, and per the module docstring for the first
    name, the signature and the street address."""
    text = value.casefold()
    if name in NO_PUNCTUATION:
        text = re.sub(r"[.,]", "", text)
    out = text.split()
    if name == "home_address" and out:
        out[-1] = STREET_SUFFIXES.get(out[-1], out[-1])
    return out


def matches(name: str, ftype: str, expected, actual) -> bool:
    if ftype == "checkbox":
        return set(expected) == set(actual)
    if name == "phone":
        return phone_digits(expected) == phone_digits(actual)
    if name in DIGIT_FIELDS:
        return re.sub(r"\D", "", expected) == re.sub(r"\D", "", actual)
    if name == "your_sign_date":
        want = as_date(expected)
        if want is None:
            raise ValueError(f"reference value of {name} is not a date: {expected!r}")
        return as_date(actual) == want
    if name == "state":
        got = " ".join(actual.split()).casefold()
        return expected.upper() in (got.upper(), STATES.get(got))
    if name.startswith("line_") and ftype == "text":
        want, got = amount(expected), amount(actual)
        if want is None:
            raise ValueError(f"reference value of {name} is not an amount: {expected!r}")
        return got is not None and abs(want - got) < 0.01
    if ftype == "text":
        return words(name, expected) == words(name, actual)
    return expected == actual


def echo(value) -> object:
    """A JSON-safe, short copy of an agent value for the report."""
    if isinstance(value, str):
        return value if len(value) <= 120 else value[:120] + "..."
    if isinstance(value, list):
        return [echo(v) for v in value[:10]]
    return repr(value)[:120]


def load_reference() -> tuple[dict[str, dict], dict[str, str], list[str], list[str], list[str]]:
    ref = json.loads(REFERENCE.read_text(encoding="utf-8"))["fields"]
    schema = {n: e["type"] for n, e in ref.items()}
    filled = [n for n, e in ref.items() if not is_blank(e)]
    if len(filled) != 39:
        raise ValueError(f"expected 39 scored fields, the reference fills {len(filled)}")
    free = [n for n in schema if n not in filled and n not in UNSCORED]
    # Monetary lines: blank or zero.
    zero_lines = [n for n in free if n.startswith("line_") and schema[n] == "text" and n not in DIGIT_FIELDS]
    # Dependent, spouse and paid-preparer fields, of any type: blank.
    empty_fields = [n for n in free
                    if n.startswith("dep") or n == "more_than_4_dep"
                    or "spouse" in n or "_sp_" in n
                    or n.startswith("preparer_") or n.startswith("firm_")]
    return ref, schema, filled, zero_lines, empty_fields


def read_output() -> tuple[dict | None, str | None]:
    """The submitted fields after the schema gates, or None and the reason it scores 0."""
    if OUTPUT.is_symlink() or not OUTPUT.is_file():
        return None, "missing output/form1040_output.json"
    if OUTPUT.stat().st_size > MAX_BYTES:
        return None, f"form1040_output.json is larger than {MAX_BYTES} bytes"
    try:
        text = OUTPUT.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        return None, f"form1040_output.json is not UTF-8: {exc}"
    try:
        payload = json.loads(text)
    except (ValueError, RecursionError) as exc:
        return None, f"form1040_output.json is not JSON: {type(exc).__name__}: {str(exc)[:200]}"
    return payload, None


def check_schema(payload, schema: dict[str, str]) -> str | None:
    if not isinstance(payload, dict):
        return f"the JSON root is a {type(payload).__name__}, not an object"
    extra_keys = sorted(set(payload) - TOP_LEVEL_KEYS)
    if extra_keys:
        return f"unexpected top-level keys: {extra_keys[:10]}"
    fields = payload.get("fields")
    if not isinstance(fields, dict):
        return "'fields' is missing or not an object"
    extra = sorted(set(fields) - set(schema))
    if extra:
        return f"fields the form does not have: {[echo(n) for n in extra[:10]]}"
    for name, entry in fields.items():
        if not isinstance(entry, dict):
            return f"field {name} is not an object"
        if entry.get("type") != schema[name]:
            return f"field {name} has type {echo(entry.get('type'))}, the form's is {schema[name]}"
        value = entry.get("value")
        if schema[name] == "checkbox":
            if not (isinstance(value, list) and all(isinstance(v, str) for v in value)):
                return f"checkbox {name} has a value that is not a list of strings: {echo(value)}"
        elif schema[name] in STRING_TYPES:
            if not isinstance(value, str):
                return f"field {name} has a value that is not a string: {echo(value)}"
        else:
            raise ValueError(f"unknown field type in the reference: {schema[name]}")
    return None


def main() -> None:
    ref, schema, filled, zero_lines, empty_fields = load_reference()
    total = len(filled) + 1
    payload, reason = read_output()
    if reason is None:
        reason = check_schema(payload, schema)
    if reason is not None:
        write({"reward": 0.0, "hard_fail_reason": reason, "items_matched": 0, "items_total": total})
        return
    fields = payload["fields"]

    wrong = []
    for name in filled:
        entry = fields.get(name)
        if entry is None or not matches(name, schema[name], ref[name]["value"], entry["value"]):
            wrong.append({"field": name, "expected": ref[name]["value"],
                          "got": None if entry is None else echo(entry["value"])})
    fields_matched = len(filled) - len(wrong)

    not_blank = ([n for n in zero_lines if not is_blank_or_zero(fields.get(n))]
                 + [n for n in empty_fields if not is_blank(fields.get(n))])
    not_blank = [{"field": n, "got": echo(fields[n]["value"])} for n in not_blank]
    blank_item = 1 if (not not_blank and fields_matched > 0) else 0

    items = fields_matched + blank_item
    write({
        "reward": min(1.0, max(0.0, items / total)),
        "items_matched": items,
        "items_total": total,
        "fields_matched": fields_matched,
        "blank_lines_item": blank_item,
        "wrong_fields": wrong,
        "entries_where_blank_expected": not_blank[:40],
        "blank_lines_checked": len(zero_lines),
        "blank_fields_checked": len(empty_fields),
        "hard_fail_reason": None,
    })


if __name__ == "__main__":
    main()
