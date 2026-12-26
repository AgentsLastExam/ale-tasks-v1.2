"""Score one scenario's CSV, manifest and memo outputs against the reference (v1.1's components).

Every function takes the raw bytes the CLI wrote and returns ``(fraction, messages)``; a file
that cannot be decoded or parsed gives that component 0 with a message, never an exception.
Files are UTF-8 with or without a byte-order mark; CSV headers and cells are stripped.

v1.1's per-component rules are kept: CSV rows are matched on their keys and any missing,
extra or duplicate key scores the whole table 0; the fraction is the share of checked cells
that match. What changed (all stated in the scenario contract):

- HRR rows are matched on case_id and numeric time_s within 0.01 s (v1.1: the literal string).
- Tolerances are the data's precision: times 0.5 s, temperatures 0.5 C, HRR 0.5 kW, visibility
  0.05 m, dx 0.001 m, Dstar 0.002 m, dstar_over_dx 0.01 (v1.1: up to 25 kW, 18 s, 8 C, 6 %).
- Labels (phase, activation_basis, accepted, detector_type, manifest type and quantity) are the
  published sets, compared ignoring case and treating '-', '_' and blanks alike; accepted is
  true/false. A heat detector's soot_threshold_time_s is empty (or n/a, na, nan, none, null, -).
- grid activation_time_delta_s is not scored (v1.1 used an undisclosed formula).
- Memo credit is for populated sections, ramp rationale, scope, and findings linked to
  both the submitted and reference tables. See the scenario contract for citation formats.
"""

from __future__ import annotations

import csv
import io
import json
import math
import re
from collections import Counter

TIME_TOL, TEMP_TOL, HRR_TOL, VIS_TOL = 0.5, 0.5, 0.5, 0.05
HRR_KEY_TOL = 0.01
DX_TOL, DSTAR_TOL, RATIO_TOL = 0.001, 0.002, 0.01
MEMO_RATIO_TOL, MEMO_TIME_TOL = 0.05, 0.5
XYZ_TOL = 0.005
EPS = 1e-9  # a value exactly at a tolerance passes, whatever the binary rounding
BLANKS = {"", "n/a", "na", "nan", "none", "null", "-"}
MEMO_HEADINGS = (
    "## Incident Reconstruction Summary",
    "## HRR Ramp Rationale",
    "## Mesh and Dstar Sensitivity",
    "## Detector Placement and Activation",
    "## Tenability Findings",
    "## FDS and Smokeview Package Notes",
    "## Assumptions and Limits",
)


def decode(data: bytes) -> str:
    return data.decode("utf-8-sig")


def label(value) -> str | None:
    if not isinstance(value, str):
        return None
    return re.sub(r"[\s_-]+", "_", value.strip().lower())


def number(value) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        out = float(value)
    elif isinstance(value, str):
        try:
            out = float(value.strip())
        except ValueError:
            return None
    else:
        return None
    return out if math.isfinite(out) else None


def read_table(data: bytes, required: list[str]) -> list[dict[str, str]]:
    reader = csv.reader(io.StringIO(decode(data), newline=""))
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        raise ValueError("empty CSV")
    header = [cell.strip() for cell in rows[0]]
    missing = [name for name in required if name not in header]
    if missing:
        raise ValueError(f"missing columns {missing}")
    out = []
    for row in rows[1:]:
        cells = [cell.strip() for cell in row] + [""] * (len(header) - len(row))
        out.append(dict(zip(header, cells)))
    return out


def _cell_numeric(actual: str, expected: str, tol: float) -> bool:
    if expected.strip() == "":
        return actual.strip().lower() in BLANKS
    a, e = number(actual), number(expected)
    return a is not None and e is not None and abs(a - e) <= tol + EPS


def compare_keyed(name: str, data: bytes, reference: bytes, keys: tuple[str, ...], numeric: dict[str, float],
                  labels: list[str]) -> tuple[float, list[str]]:
    try:
        expected = read_table(reference, list(keys) + list(numeric) + labels)
        actual = read_table(data, list(keys) + list(numeric) + labels)
    except (UnicodeDecodeError, ValueError, csv.Error) as exc:
        return 0.0, [f"{name}: {exc}"]
    a_keys = [tuple(row[k] for k in keys) for row in actual]
    e_keys = [tuple(row[k] for k in keys) for row in expected]
    if len(set(a_keys)) != len(a_keys):
        return 0.0, [f"{name}: duplicate rows"]
    if set(a_keys) != set(e_keys):
        return 0.0, [f"{name}: rows {sorted(set(a_keys) ^ set(e_keys))[:6]} do not match the expected rows"]
    by_key = dict(zip(a_keys, actual))
    return _cells(name, [(by_key[k], e, k) for k, e in zip(e_keys, expected)], numeric, labels)


def _cells(name, pairs, numeric, labels) -> tuple[float, list[str]]:
    checks = passed = 0
    messages = []
    for act, exp, key in pairs:
        for col in labels:
            checks += 1
            if label(act.get(col)) == label(exp.get(col)):
                passed += 1
            else:
                messages.append(f"{name} {key} {col}: expected {exp.get(col)!r}, got {act.get(col)!r}")
        for col, tol in numeric.items():
            checks += 1
            if _cell_numeric(act.get(col, ""), exp.get(col, ""), tol):
                passed += 1
            else:
                messages.append(f"{name} {key} {col}: expected {exp.get(col)!r}, got {act.get(col)!r}")
    return (passed / checks if checks else 0.0), messages[:12]


def score_hrr(data: bytes, reference: bytes) -> tuple[float, list[str]]:
    name = "hrr_reconstruction.csv"
    cols = ["case_id", "time_s", "hrr_kw", "phase"]
    try:
        expected = read_table(reference, cols)
        actual = read_table(data, cols)
    except (UnicodeDecodeError, ValueError, csv.Error) as exc:
        return 0.0, [f"{name}: {exc}"]
    if len(actual) != len(expected):
        return 0.0, [f"{name}: {len(actual)} rows, expected {len(expected)}"]
    pairs, used = [], set()
    for exp in expected:
        t = float(exp["time_s"])
        found = [i for i, act in enumerate(actual) if act["case_id"] == exp["case_id"]
                 and number(act["time_s"]) is not None and abs(number(act["time_s"]) - t) <= HRR_KEY_TOL + EPS]
        if len(found) != 1 or found[0] in used:
            return 0.0, [f"{name}: no single row at time_s {t:.2f} (within {HRR_KEY_TOL} s)"]
        used.add(found[0])
        pairs.append((actual[found[0]], exp, exp["time_s"]))
    return _cells(name, pairs, {"hrr_kw": HRR_TOL}, ["phase"])


def score_detectors(data: bytes, reference: bytes) -> tuple[float, list[str]]:
    return compare_keyed("detector_activation.csv", data, reference, ("case_id", "detector_id"),
                         {"activation_time_s": TIME_TOL, "peak_local_temp_c": TEMP_TOL,
                          "soot_threshold_time_s": TIME_TOL},
                         ["detector_type", "activation_basis"])


def score_tenability(data: bytes, reference: bytes) -> tuple[float, list[str]]:
    return compare_keyed("tenability_summary.csv", data, reference, ("case_id", "target_id"),
                         {"temperature_threshold_time_s": TIME_TOL, "visibility_threshold_time_s": TIME_TOL,
                          "first_untenable_time_s": TIME_TOL, "peak_upper_layer_temp_c": TEMP_TOL,
                          "min_visibility_m": VIS_TOL}, [])


def score_grid(data: bytes, reference: bytes) -> tuple[float, list[str]]:
    return compare_keyed("grid_sensitivity.csv", data, reference, ("case_id", "mesh_id"),
                         {"dx_m": DX_TOL, "dstar_m": DSTAR_TOL, "dstar_over_dx": RATIO_TOL}, ["accepted"])


def score_manifest(data: bytes, reference: bytes) -> tuple[float, list[str]]:
    name = "device_manifest.json"
    expected = json.loads(decode(reference))
    try:
        actual = json.loads(decode(data))
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        return 0.0, [f"{name}: not JSON ({exc})"[:300]]
    if not isinstance(actual, dict) or not isinstance(actual.get("devices"), list):
        return 0.0, [f"{name}: not an object with a devices list"]
    devices = [d for d in actual["devices"] if isinstance(d, dict)]
    ids = [d.get("id") for d in devices]
    want = {d["id"]: d for d in expected["devices"]}
    if (len(devices) != len(actual["devices"]) or not all(isinstance(i, str) for i in ids)
            or len(set(ids)) != len(ids) or set(ids) != set(want)):
        return 0.0, [f"{name}: device IDs {ids!r} are not {sorted(want)}"[:300]]
    checks, passed, messages = 1, 0, []
    if actual.get("case_id") == expected["case_id"]:
        passed += 1
    else:
        messages.append(f"{name}: case_id is not {expected['case_id']!r}")
    for dev in devices:
        exp = want[dev["id"]]
        for col in ("type", "quantity"):
            checks += 1
            if label(dev.get(col)) == label(exp[col]):
                passed += 1
            else:
                messages.append(f"{name} {dev['id']} {col}: expected {exp[col]!r}")
        xyz = dev.get("xyz")
        for i, e in enumerate(exp["xyz"]):
            checks += 1
            a = number(xyz[i]) if isinstance(xyz, list) and len(xyz) == 3 else None
            if a is not None and abs(a - e) <= XYZ_TOL + EPS:
                passed += 1
            else:
                messages.append(f"{name} {dev['id']} xyz[{i}]: expected {e}")
    return passed / checks, messages[:12]


_MEMO_NUMBER = r"[-+]?(?:\d+(?:\.\d+)?|\.\d+)(?:[eE][-+]?\d+)?"
_RATIO = r"(?:dstar_over_dx|d(?:star|\*)\s*/\s*dx|d\* to cell[- ]size ratio)"
_FIRST = r"(?:first[_ -]untenable(?:[_ -]time(?:_s)?)?|(?:first )?becomes? untenable)"


def _sections(text: str) -> dict[str, str]:
    parts = re.split(r"(?m)^ {0,3}(#{1,2} [^\n]+)$", text)
    sections = {"": parts[0].strip()}
    for header, body in zip(parts[1::2], parts[2::2]):
        header = header.rstrip(" #\t")
        sections[header] = (sections.get(header, "") + "\n" + body).strip()
    counts = Counter(sections.values())
    return {header: body for header, body in sections.items() if body and counts[body] == 1}


def _memo_rows(data: bytes, key: str, metric: str | None) -> dict:
    rows = read_table(data, ["case_id", key] + ([metric] if metric else []))
    counts = Counter((row["case_id"], row[key]) for row in rows)
    return {(row["case_id"], row[key]): row for row in rows if counts[row["case_id"], row[key]] == 1}


def _assertions(text: str, identifiers: re.Pattern, key: str, metric: str):
    """Read labelled values from their own table cell or the preceding ID's clause."""
    field = re.compile(rf"\b{metric}\b\s*(?:\(s\)\s*)?(?:=|:|is|at|of)?\s*"
                       rf"({_MEMO_NUMBER})s?(?!\w|\.\d)", re.I)
    columns = None
    for line in text.splitlines():
        if "|" in line:
            cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
            names = [label(cell) for cell in cells]
            if key in names or key.removesuffix("_id") in names:
                id_col = names.index(key if key in names else key.removesuffix("_id"))
                metrics = [col for col, cell in enumerate(cells)
                           if re.fullmatch(rf"{metric}\s*(?:\(s\))?", cell, re.I)]
                columns = (id_col, metrics[0]) if len(metrics) == 1 else None
            elif columns and len(cells) > max(columns) and identifiers.fullmatch(cells[columns[0]]):
                value = re.fullmatch(rf"({_MEMO_NUMBER})\s*(?:s)?", cells[columns[1]], re.I)
                yield cells[columns[0]], number(value[1]) if value else None
            continue
        columns = None
        for sentence in re.split(r"[.!?]\s+", line):
            mentions = list(identifiers.finditer(sentence))
            for pos, mention in enumerate(mentions):
                end = mentions[pos + 1].start() if pos + 1 < len(mentions) else len(sentence)
                for match in field.finditer(sentence, mention.end(), end):
                    yield mention[0], number(match[1])


def _finding(text, submitted, reference, key, metric=None, pattern=None, csv_tol=None, memo_tol=None):
    expected = _memo_rows(reference, key, metric)
    try:
        actual = _memo_rows(submitted, key, metric)
    except (UnicodeDecodeError, ValueError, csv.Error):
        return f"cannot read submitted {key} rows"
    row_keys = {ident: (case, ident) for case, ident in expected}
    identifiers = re.compile(r"(?<![\w-])(?:" + "|".join(map(re.escape, row_keys)) + r")(?![\w-])")
    if not metric:
        if any(row_keys[match[0]] in actual for match in identifiers.finditer(text)):
            return None
        return f"no {key} linked to a unique scenario row"
    found = False
    for ident, value in _assertions(text, identifiers, key, pattern):
        pair = row_keys[ident]
        gold = float(expected[pair][metric])
        reported = number(actual.get(pair, {}).get(metric))
        if (value is None or reported is None or abs(reported - gold) > csv_tol + EPS
                or abs(value - gold) > memo_tol + EPS or abs(value - reported) > memo_tol + EPS):
            return f"{ident} {metric} is not supported by both the submitted row and the reference"
        found = True
    return None if found else f"no {key} with a labelled {metric}"


def _rationale(body: str) -> bool:
    observations = r"\b(?:traces?|observ\w*|samples?|readings?|measure\w*|data|anchors?)\b"
    rules = (
        (r"ignit\w*|onset|start\w*", r"(?:last|final) zero"),
        (r"grow\w*|ris\w*|ramp", r"first (?:peak|maximum)|quadratic|t[- ]?squared|t\s*(?:²|\^2|\*\*2)"),
        (r"steady|plateau", r"(?:last|final) (?:peak|maximum)|hold\w* (?:the )?peak"),
        (r"decay\w*|declin\w*|fall\w*", r"linear\w*|first (?:later |subsequent )?zero"),
    )
    return bool(re.search(observations, body, re.I)) and any(
        re.search(phase, sentence, re.I) and re.search(rule, sentence, re.I)
        for sentence in re.split(r"[.!?]\s+", body) for phase, rule in rules)


def _limits(body: str) -> bool:
    qualification = r"\b(?:not|no|cannot|without|rather than|only|assume[ds]?|exclud\w*|neglect\w*|omit\w*|limited)\b"
    scope = (r"\b(?:cfd|simulat\w*|solve|model\w*|validat\w*|safety|design|screening|traces?|data|"
             r"synthetic|observ\w*|response|transport|leakage|uncertainty)\b")
    return any(re.search(qualification, sentence, re.I) and re.search(scope, sentence, re.I)
               for sentence in re.split(r"[.!?]\s+", body))


def score_memo(data: bytes, submitted: dict[str, bytes], reference: dict[str, bytes]) -> tuple[float, list[str]]:
    name = "engineering_memo.md"
    if not data:
        return 0.0, [f"{name}: missing or empty"]
    try:
        text = decode(data)
    except UnicodeDecodeError as exc:
        return 0.0, [f"{name}: not UTF-8 ({exc})"]
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    sections = _sections(text)
    messages = [f"{name}: missing, empty or repeated section {header!r}"
                for header in MEMO_HEADINGS if header not in sections]
    points = 1 - len(messages) / len(MEMO_HEADINGS)
    for header, check in ((MEMO_HEADINGS[1], _rationale), (MEMO_HEADINGS[-1], _limits)):
        if check(" ".join(sections.get(header, "").split())):
            points += 1
        else:
            messages.append(f"{name}: missing explanation in {header}")
    findings = "\n\n".join(sections.values()).replace("`", "").replace("**", "")
    for table, weight, fields in (
        ("detector_activation.csv", 1, ("detector_id",)),
        ("grid_sensitivity.csv", 2, ("mesh_id", "dstar_over_dx", _RATIO, RATIO_TOL, MEMO_RATIO_TOL)),
        ("tenability_summary.csv", 2, ("target_id", "first_untenable_time_s", _FIRST, TIME_TOL, MEMO_TIME_TOL)),
    ):
        problem = _finding(findings, submitted[table], reference[table], *fields)
        if problem:
            messages.append(f"{name}: {problem}")
        else:
            points += weight
    return points / 8, messages
