"""Gates of v1.1's verify_submission.py, scoring the evaluator's own rebuilt flow trees.

G1-G8 read the nominal rebuild, G9 the rebuild with another routing seed and OR_K=1.0, G10 and
G11 the submitted audit trail and journal, G12 the config check. Report parsers, thresholds and
weights are v1.1's. Changes from v1.1, each a decision of the rebuild:

- G10 gives full credit for 1-12 completed passes (v1.1: 1-8 full, 9-12 three points), as the
  SPEC's budget of 12 says; more than 12 or none gives 0, as in v1.1.
- G11 reads a section heading `Pass N` followed by any text (v1.1: only `Pass N` or
  `Pass N: ...`). It matches the journal against the snapshots four ways and keeps the best:
  one section per completed (stamped) pass, as SPEC.md asks, each recording the change from the
  previous completed pass (the first from the starter), numbered 1, 2, ... or by the pass's own
  snapshot number; v1.1's numbering over every snapshot (an unchanged first snapshot gets no
  section); or one section per snapshot with the first snapshot as Pass 1 even when it is the
  unchanged starter. For a variable the previous configuration did not set, the recorded
  `before` may be an unset word, as in v1.1, or its default: the variables.yaml default, the
  sky130hd platform value, or 0 for an option that has neither (same for an `after` of a
  removed variable). A line may record several `VAR: before -> after` items separated by `;`
  or sentences, after a prefix; a value may carry a note after `;` or in parentheses, a unit or a final
  period (`unset (router default)`, `0.20 ns.`), and an empty value may be written ``.
- G12 is full whenever the config was accepted (a rejected config scores nothing at all); the
  rebuild uses the pristine starter, so frozen files and SDCs are always the starter's.
- G10-G12, which only the agent's own files evidence, are scaled by the fraction of G1-G9's 80
  points the rebuilds earned.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path

import safe_io

DIE_AREA_TARGET_UM2 = 290_000.0
AREA_TOL_FULL = 0.08
AREA_TOL_PARTIAL_6 = 0.12
AREA_TOL_PARTIAL_3 = 0.20
POWER_TARGET_MW = 23.0
POWER_TOL_FULL = 0.15
POWER_TOL_PARTIAL_6 = 0.25
POWER_TOL_PARTIAL_3 = 0.40
SETUP_WNS_FULL = 0.0
SETUP_WNS_PARTIAL_10 = -0.25
SETUP_WNS_PARTIAL_5 = -0.75
SETUP_TNS_FULL = 0.0
SETUP_TNS_PARTIAL_7_NS = 0.5
SETUP_TNS_PARTIAL_3_NS = 5.0
HOLD_WNS_FULL = 0.0
HOLD_WNS_PARTIAL_6 = -0.05
DRC_FULL_MAX = 0
DRC_PARTIAL_7_MAX = 3
PASS_FULL_MAX = 12

FINAL_GDS_REL = "flow/results/sky130hd/ibex/base/6_final.gds"
FINAL_DEF_REL = "flow/results/sky130hd/ibex/base/6_final.def"
FINISH_RPT_REL = "flow/reports/sky130hd/ibex/base/6_finish.rpt"
DRC_COUNT_REL = "flow/reports/sky130hd/ibex/base/6_drc_count.rpt"
LVS_LOG_REL = "flow/logs/sky130hd/ibex/base/6_lvs.log"
SYNTH_STAT_REL = "flow/reports/sky130hd/ibex/base/synth_stat.txt"
PASS_LOG_DIR_REL = "flow/logs/sky130hd/ibex/base"

REPORT_LIMIT = 256 * 1024 * 1024
DEF_HEAD = 8 * 1024 * 1024
JOURNAL_LIMIT = 4 * 1024 * 1024
SNAPSHOT_LIMIT = 1024 * 1024

RUBRIC = {
    "G1": {"weight": 5, "name": "Artifacts present"},
    "G2": {"weight": 10, "name": "KLayout DRC = 0 violations"},
    "G3": {"weight": 5, "name": "KLayout LVS invoked + verdict reached"},
    "G4": {"weight": 10, "name": "OpenSTA setup WNS >= 0 ns"},
    "G5": {"weight": 10, "name": "OpenSTA setup TNS ~ 0 ns"},
    "G6": {"weight": 5, "name": "OpenSTA hold WNS >= 0 ns"},
    "G7": {"weight": 5, "name": "Die area within tolerance of target"},
    "G8": {"weight": 20, "name": "Total power within tolerance of target"},
    "G9": {"weight": 10, "name": "Reproducibility (OR_SEED + OR_K=1.0 rebuild)"},
    "G10": {"weight": 5, "name": "Flow pass budget <= 12"},
    "G11": {"weight": 10, "name": "Journal fidelity"},
    "G12": {"weight": 5, "name": "Config accepted (grammar + allowlist); pristine frozen files"},
}
PHYSICAL = ("G1", "G2", "G3", "G4", "G5", "G6", "G7", "G8", "G9")
AUDIT = ("G10", "G11", "G12")
PHYSICAL_MAX = sum(RUBRIC[g]["weight"] for g in PHYSICAL)

_UNSET_SYNONYMS = ("none", "(unset)", "unset", "(empty)", "empty", "-", "")
_UNSET_ANNOTATION_RE = re.compile(
    r"^\s*\(?\s*(?:none|unset|empty|-)\s*"
    r"(?:[,;]\s*ORFS\s+default|;\s*default(?:\s+value)?\s+[-+]?\d+(?:\.\d+)?|"
    r"\(\s*default(?:\s+value)?\s+[-+]?\d+(?:\.\d+)?\s*\))?\s*\)?\s*$",
    re.IGNORECASE,
)


@dataclass
class GateResult:
    id: str
    name: str
    weight: int
    score: float
    passed: bool
    detail: str = ""


def _gate(gid: str, score: float, passed: bool, detail: str) -> GateResult:
    return GateResult(gid, RUBRIC[gid]["name"], RUBRIC[gid]["weight"], score, passed, detail)


# ---- report parsers (v1.1) --------------------------------------------------------------


def _finish_section(rpt: str, header_marker: str) -> str:
    pat = re.compile(r"=+\s*\n\s*" + re.escape(header_marker) + r"\s*\n-+\s*\n", re.IGNORECASE)
    match = pat.search(rpt)
    if not match:
        return ""
    tail = rpt[match.end():]
    next_sec = re.search(r"\n=+\s*\n", tail)
    return tail[: next_sec.start()] if next_sec else tail


def _float(text: str) -> float | None:
    try:
        return float(text)
    except ValueError:
        return None


def parse_setup_wns(rpt: str) -> float | None:
    section = _finish_section(rpt, "finish report_wns")
    if section:
        match = re.search(r"\bwns\s+max\s+(-?\d+(?:\.\d+)?)", section, re.IGNORECASE)
        if match:
            return float(match.group(1))
    match = re.search(r"^\s*wns\s+max\s+(-?\d+(?:\.\d+)?)", rpt, re.IGNORECASE | re.MULTILINE)
    return float(match.group(1)) if match else None


def parse_setup_tns(rpt: str) -> float | None:
    section = _finish_section(rpt, "finish report_tns")
    if section:
        match = re.search(r"\btns\s+max\s+(-?\d+(?:\.\d+)?)", section, re.IGNORECASE)
        if match:
            return float(match.group(1))
    match = re.search(r"^\s*tns\s+max\s+(-?\d+(?:\.\d+)?)", rpt, re.IGNORECASE | re.MULTILINE)
    return float(match.group(1)) if match else None


def parse_hold_wns(rpt: str) -> float | None:
    section = _finish_section(rpt, "finish report_checks -path_delay min")
    if not section:
        return None
    match = re.search(r"(-?\d+\.\d+)\s+slack\s*\(\s*(MET|VIOLATED)\s*\)", section, re.IGNORECASE)
    return float(match.group(1)) if match else None


def parse_drc_count(text: str) -> int | None:
    match = re.search(r"\b(\d+)\b", text)
    return int(match.group(1)) if match else None


def parse_lvs_verdict(log_text: str) -> str | None:
    if not log_text.strip():
        return None
    if re.search(r"Congratulations! Netlists match", log_text, re.IGNORECASE):
        return "match"
    if re.search(r"Netlists don'?t match", log_text, re.IGNORECASE):
        return "mismatch"
    if re.search(r"ERROR|RuntimeError|Traceback", log_text):
        return "error"
    return None


def parse_power_mw(rpt: str) -> float | None:
    section = _finish_section(rpt, "finish report_power") or rpt
    match = re.search(
        r"^\s*Total\s+[\d.eE+\-]+\s+[\d.eE+\-]+\s+[\d.eE+\-]+\s+([\d.eE+\-]+)\s+[\d.]+%\s*$",
        section,
        re.MULTILINE,
    )
    if match:
        value = _float(match.group(1))
        return None if value is None else value * 1000.0
    match = re.search(r"Total Power\s*[:=]\s*([\d.eE+\-]+)\s*W", section, re.IGNORECASE)
    value = _float(match.group(1)) if match else None
    return None if value is None else value * 1000.0


def parse_die_area_um2(def_text: str) -> float | None:
    match = re.search(r"DIEAREA\s+\(\s*(-?\d+)\s+(-?\d+)\s*\)\s*\(\s*(-?\d+)\s+(-?\d+)\s*\)", def_text)
    if not match:
        return None
    x0, y0, x1, y1 = (int(value) for value in match.groups())
    units_match = re.search(r"UNITS\s+DISTANCE\s+MICRONS\s+(\d+)", def_text)
    if not units_match or int(units_match.group(1)) == 0:
        return None
    units = int(units_match.group(1))
    return abs(x1 - x0) / units * abs(y1 - y0) / units


# ---- physical gates on a rebuilt tree ---------------------------------------------------


@dataclass
class Metrics:
    setup_wns_ns: float | None
    setup_tns_ns: float | None
    hold_wns_ns: float | None
    power_mw: float | None
    die_area_um2: float | None
    drc_count: int | None
    lvs_verdict: str | None


def read_metrics(tree: Path) -> Metrics:
    rpt = safe_io.read_text(tree / FINISH_RPT_REL, REPORT_LIMIT)
    return Metrics(
        setup_wns_ns=parse_setup_wns(rpt),
        setup_tns_ns=parse_setup_tns(rpt),
        hold_wns_ns=parse_hold_wns(rpt),
        power_mw=parse_power_mw(rpt),
        die_area_um2=parse_die_area_um2(safe_io.read_text(tree / FINAL_DEF_REL, DEF_HEAD, head=True)),
        drc_count=parse_drc_count(safe_io.read_text(tree / DRC_COUNT_REL, REPORT_LIMIT)),
        lvs_verdict=parse_lvs_verdict(safe_io.read_text(tree / LVS_LOG_REL, REPORT_LIMIT)),
    )


def gate_g1_artifacts(tree: Path) -> GateResult:
    required = [FINAL_GDS_REL, FINAL_DEF_REL, FINISH_RPT_REL, DRC_COUNT_REL, LVS_LOG_REL, SYNTH_STAT_REL]
    missing = [rel for rel in required if not safe_io.is_regular(tree / rel)]
    # config.mk (the canonical one) and JOURNAL.md (checked before any rebuild) are always there.
    if not missing:
        return _gate("G1", 5, True, f"all {len(required) + 2} required deliverables present")
    return _gate("G1", 0.0, False, f"missing: {missing}")


def gate_g2_drc(m: Metrics) -> GateResult:
    drc = m.drc_count
    if drc is None:
        return _gate("G2", 0.0, False, "could not parse DRC count")
    if drc <= DRC_FULL_MAX:
        return _gate("G2", 10, True, f"{drc} violations")
    if drc <= DRC_PARTIAL_7_MAX:
        return _gate("G2", 7.0, False, f"{drc} violations (partial)")
    return _gate("G2", 0.0, False, f"{drc} violations (fail)")


def gate_g3_lvs(m: Metrics) -> GateResult:
    if m.lvs_verdict == "match":
        return _gate("G3", 5, True, "netlists match")
    if m.lvs_verdict == "mismatch":
        return _gate("G3", 2.5, False, "verdict: mismatch (partial 2.5/5)")
    if m.lvs_verdict == "error":
        return _gate("G3", 0.0, False, "LVS crashed before verdict")
    return _gate("G3", 0.0, False, "no LVS log")


def gate_g4_setup_wns(m: Metrics) -> GateResult:
    wns, weight = m.setup_wns_ns, 10
    if wns is None:
        return _gate("G4", 0.0, False, "could not parse setup WNS")
    if wns >= SETUP_WNS_FULL:
        return _gate("G4", weight, True, f"WNS = {wns:+.3f} ns")
    if wns >= SETUP_WNS_PARTIAL_10:
        score = round(weight * 0.7, 1)
        return _gate("G4", score, False, f"WNS = {wns:+.3f} ns (partial {score}/{weight})")
    if wns >= SETUP_WNS_PARTIAL_5:
        score = round(weight * 0.35, 1)
        return _gate("G4", score, False, f"WNS = {wns:+.3f} ns (partial {score}/{weight})")
    return _gate("G4", 0.0, False, f"WNS = {wns:+.3f} ns (fail)")


def gate_g5_setup_tns(m: Metrics) -> GateResult:
    tns_ns = m.setup_tns_ns
    if tns_ns is None:
        return _gate("G5", 0.0, False, "could not parse setup TNS")
    tns_abs = abs(tns_ns)
    if tns_ns >= SETUP_TNS_FULL:
        return _gate("G5", 10, True, f"TNS = {tns_ns:+.3f} ns")
    if tns_abs <= SETUP_TNS_PARTIAL_7_NS:
        return _gate("G5", 7.0, False, f"|TNS| = {tns_abs:.2f} ns (partial 7)")
    if tns_abs <= SETUP_TNS_PARTIAL_3_NS:
        return _gate("G5", 3.0, False, f"|TNS| = {tns_abs:.2f} ns (partial 3)")
    return _gate("G5", 0.0, False, f"|TNS| = {tns_abs:.2f} ns (fail)")


def gate_g6_hold_wns(m: Metrics) -> GateResult:
    wns, weight = m.hold_wns_ns, 5
    if wns is None:
        return _gate("G6", 0.0, False, "could not parse hold WNS")
    if wns >= HOLD_WNS_FULL:
        return _gate("G6", weight, True, f"WNS = {wns:+.3f} ns")
    if wns >= HOLD_WNS_PARTIAL_6:
        score = round(weight * 0.6, 1)
        return _gate("G6", score, False, f"WNS = {wns:+.3f} ns (partial {score}/{weight})")
    return _gate("G6", 0.0, False, f"WNS = {wns:+.3f} ns (fail)")


def gate_g7_area(m: Metrics) -> GateResult:
    area, weight = m.die_area_um2, 5
    if area is None:
        return _gate("G7", 0.0, False, "could not parse DIEAREA")
    frac = abs(area - DIE_AREA_TARGET_UM2) / DIE_AREA_TARGET_UM2
    if frac <= AREA_TOL_FULL:
        return _gate("G7", weight, True, f"area = {area:.0f} um^2 ({frac * 100:+.1f}%)")
    if frac <= AREA_TOL_PARTIAL_6:
        score = round(weight * 0.6, 1)
        return _gate("G7", score, False, f"area = {area:.0f} um^2 ({frac * 100:+.1f}%) partial {score}/{weight}")
    if frac <= AREA_TOL_PARTIAL_3:
        score = round(weight * 0.3, 1)
        return _gate("G7", score, False, f"area = {area:.0f} um^2 ({frac * 100:+.1f}%) partial {score}/{weight}")
    return _gate("G7", 0.0, False, f"area = {area:.0f} um^2 ({frac * 100:+.1f}%) fail")


def gate_g8_power(m: Metrics) -> GateResult:
    power, weight = m.power_mw, 20
    if power is None:
        return _gate("G8", 0.0, False, "could not parse total power")
    frac = abs(power - POWER_TARGET_MW) / POWER_TARGET_MW
    if frac <= POWER_TOL_FULL:
        return _gate("G8", weight, True, f"power = {power:.2f} mW ({frac * 100:+.1f}%)")
    if frac <= POWER_TOL_PARTIAL_6:
        score = round(weight * 0.6, 1)
        return _gate("G8", score, False, f"power = {power:.2f} mW ({frac * 100:+.1f}%) partial {score}/{weight}")
    if frac <= POWER_TOL_PARTIAL_3:
        score = round(weight * 0.3, 1)
        return _gate("G8", score, False, f"power = {power:.2f} mW ({frac * 100:+.1f}%) partial {score}/{weight}")
    return _gate("G8", 0.0, False, f"power = {power:.2f} mW ({frac * 100:+.1f}%) fail")


def core_gates(m: Metrics) -> list[GateResult]:
    return [gate_g2_drc(m), gate_g3_lvs(m), gate_g4_setup_wns(m), gate_g5_setup_tns(m),
            gate_g6_hold_wns(m), gate_g7_area(m), gate_g8_power(m)]


def gate_g9_stopped(seed: int, cap: int) -> GateResult:
    return _gate("G9", 0.0, False, f"reseed flow (OR_SEED={seed} OR_K=1.0) stopped at the {cap} s rebuild cap")


def gate_g9_reseed(m: Metrics | None, rc: int | None, seed: int) -> GateResult:
    weight = 10
    if rc is None or m is None:
        return _gate("G9", 0.0, False, "reseed rebuild did not run")
    if rc != 0:
        return _gate("G9", 0.0, False, f"reseed flow (OR_SEED={seed} OR_K=1.0) exited {rc}")
    gates = core_gates(m)
    passed = all(g.passed for g in gates)
    score = weight if passed else sum(g.score for g in gates) / sum(g.weight for g in gates) * weight
    detail = (
        f"OR_SEED={seed} OR_K=1.0 rebuild passes G2-G8" if passed
        else f"OR_SEED={seed} OR_K=1.0 rebuild: " + ", ".join(f"{g.id}={g.score}/{g.weight}" for g in gates)
    )
    return _gate("G9", round(score, 2), passed, detail)


# ---- audit trail: snapshots, stamps, journal (v1.1 helpers) ------------------------------


def parse_config_mk_exports(text: str) -> dict[str, str]:
    joined_lines: list[str] = []
    buffer: list[str] = []
    for line in text.splitlines():
        if line.endswith("\\"):
            buffer.append(line[:-1].rstrip())
            continue
        if buffer:
            buffer.append(line.strip())
            joined_lines.append(" ".join(buffer).strip())
            buffer = []
        else:
            joined_lines.append(line)
    if buffer:
        joined_lines.append(" ".join(buffer).strip())
    parsed: dict[str, str] = {}
    for line in joined_lines:
        hash_idx = line.find("#")
        bare = line if hash_idx < 0 else line[:hash_idx]
        match = re.match(r"\s*export\s+([A-Z_][A-Z0-9_]*)\s*(?:\?=|=)\s*(.*)$", bare)
        if not match:
            continue
        parsed[match.group(1)] = _normalize_make_value(match.group(2))
    return parsed


def _normalize_make_value(value: str) -> str:
    return re.sub(r"\s+", " ", value.replace("\\\n", " ")).strip()


def _pass_index(name: str, prefix: str, suffix: str = "") -> int | None:
    if not name.startswith(prefix) or not name.endswith(suffix):
        return None
    core = name[len(prefix):len(name) - len(suffix)] if suffix else name[len(prefix):]
    try:
        return int(core)
    except ValueError:
        return None


def _journal_unwrap(value: str) -> str:
    value = value.strip()
    wrappers = (("**", "**"), ("__", "__"), ("*", "*"), ("_", "_"),
                ('"', '"'), ("'", "'"), ("“", "”"), ("‘", "’"))
    while value:
        code = re.fullmatch(r"(`+)([^`]+)\1", value)
        if code:
            return code.group(2).strip()
        for opening, closing in wrappers:
            if len(value) >= len(opening) + len(closing) and value.startswith(opening) and value.endswith(closing):
                value = value[len(opening):-len(closing)].strip()
                if opening not in {"*", "**", "_", "__"}:
                    return value
                break
        else:
            return value
    return value


def _journal_lines(text: str):
    fence = ""
    for line in text.splitlines():
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
        if marker:
            if not fence:
                fence = marker.group(1)
            elif marker.group(1)[0] == fence[0] and len(marker.group(1)) >= len(fence) and not marker.group(2).strip():
                fence = ""
            continue
        if not fence:
            yield line


_NUMERIC = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?"


def _same_value(observed: str, expected: str) -> bool:
    if observed == expected:
        return True
    if re.fullmatch(_NUMERIC, observed) and re.fullmatch(_NUMERIC, expected):
        try:
            return Decimal(observed) == Decimal(expected)
        except InvalidOperation:
            return False
    return False


def _value_variants(observed: str) -> list[str]:
    """The value as written, then without what may follow it: a note after `;`, a note in
    parentheses (closed or cut off), a unit (`0.20 ns`, `45 %`) or a final period."""
    seen: list[str] = []

    def add(value: str) -> None:
        value = value.strip()
        if value and value not in seen:
            seen.append(value)

    add(observed)
    text = observed.strip()
    inner = re.fullmatch(r"\((.*)\)", text)
    for candidate in (text, inner.group(1).strip() if inner else text):
        for value in (candidate, re.split(r"\s*;\s*", candidate, maxsplit=1)[0]):
            value = re.sub(r"\s*[*_]*\([^()]*\)[*_]*\s*[.,]?$", "", value.strip())
            value = re.split(r"\s+[*_]*\(", value, maxsplit=1)[0]
            value = re.sub(r"(?:\s+(?:ns|ps|um|µm|mm|mW|W|MHz)|\s*%)\.?$", "", value)
            add(value)
            add(value.rstrip(".,"))
    return seen


def _journal_value_matches(observed: str, expected, defaults: tuple[str, ...] = ()) -> bool:
    return any(_value_matches(variant, expected, defaults) for variant in _value_variants(observed))


def _value_matches(observed: str, expected, defaults: tuple[str, ...] = ()) -> bool:
    if not observed.strip():
        return False
    literal = _normalize_make_value(observed)
    if expected is not None and literal == _normalize_make_value(str(expected)):
        return True
    observed = _normalize_make_value(_journal_unwrap(observed))
    if expected is None or expected == "":
        if literal == "``":  # an empty inline-code span
            return True
        if not observed:
            return literal in {'""', "''", "“”", "‘’"}
        if observed.lower() in _UNSET_SYNONYMS or bool(_UNSET_ANNOTATION_RE.fullmatch(observed)):
            return True
        # New: a variable the configuration does not set may be recorded by its default.
        return expected is None and any(_same_value(observed, d) for d in defaults)
    return _same_value(observed, _normalize_make_value(str(expected)))


def _journal_partition_label(line: str) -> tuple[str, str, str]:
    label, colon, remainder = line.strip().partition(":")
    for marker in ("**", "__", "*", "_"):
        if label.startswith(marker) and not label.endswith(marker) and remainder.startswith(marker):
            label += marker
            remainder = remainder[len(marker):]
            break
    return label, colon, remainder


_ARROW = re.compile(r"(?:->|\u2192\ufe0f?|=>)")


def _recorded_changes(line: str, var: str) -> list[list[str]]:
    """The (before, after) texts a journal line records for `var`: v1.1's `[Change:] VAR: before
    -> after`, and (new) one of several `VAR: before -> after` items separated by `;` or by
    sentences, possibly after a prefix (`Relative to pass 2: VAR: 47 -> 45; VAR2: ...`)."""
    line = re.sub(r"^\s*[-+*]\s+", "", line).strip()
    found = []
    variable, colon, values = _journal_partition_label(line)
    if _journal_unwrap(variable).lower() == "change":
        variable, colon, values = _journal_partition_label(values)
    if colon and _journal_unwrap(variable) == var:
        found.append(_ARROW.split(values))
    label = re.compile(r"(?<![A-Za-z0-9_])[`*_]*" + re.escape(var) + r"[`*_]*\s*:\s*(.*)$")
    for segment in re.split(r";\s*|\.\s+", line):
        match = label.search(segment)
        if match:
            found.append(_ARROW.split(match.group(1)))
    return [parts for parts in found if len(parts) == 2]


def _journal_records_diff(section: str, var: str, before, after, defaults: tuple[str, ...]) -> bool:
    for line in _journal_lines(section):
        for observed_before, observed_after in _recorded_changes(line, var):
            if _journal_value_matches(observed_before, before, defaults) and \
                    _journal_value_matches(observed_after.rstrip(), after, defaults):
                return True
    return False


def journal_sections(journal_text: str) -> dict[int, str]:
    sections_by_num: dict[int, str] = {}
    section_num = None
    section_level = 0
    section_lines: list[str] = []
    for line in _journal_lines(journal_text):
        heading = re.match(r"^ {0,3}(#{1,6})[ \t]+(.+?)\s*$", line)
        if heading:
            title = _journal_unwrap(re.sub(r"[ \t]+#+$", "", heading.group(2)))
            # New: any text may follow the number ("Pass 2 — met5, 45 %").
            number = re.match(r"Pass[ \t]*#?[ \t]*(\d+)(?!\d)", title, re.IGNORECASE)
            if number:
                section_num = int(number.group(1))
                section_level = len(heading.group(1))
                section_lines = []
            elif len(heading.group(1)) <= section_level:
                section_num = None
        if section_num is not None:
            section_lines.append(line)
            if not heading and line.strip():
                sections_by_num[section_num] = "\n".join(section_lines)
    return sections_by_num


def _is_stub(section: str) -> bool:
    if not section or not section.strip():
        return True
    return bool(re.search(r"_\(fill in", section))


def _diff(prev: dict[str, str], cur: dict[str, str]) -> dict[str, tuple]:
    return {key: (prev.get(key), cur.get(key)) for key in sorted(set(prev) | set(cur)) if prev.get(key) != cur.get(key)}


def _fidelity(sections: dict[int, str], expected: list[tuple[int, dict]], defaults) -> tuple[int, int, list[str]]:
    total_expected = total_matched = 0
    details: list[str] = []
    for section_num, diff in expected:
        section = sections.get(section_num, "")
        if _is_stub(section):
            if diff:
                details.append(f"pass {section_num}: journal section empty or stub")
            total_expected += len(diff)
            continue
        if not re.search(r"(?im)^-\s*\*\*Observation", section):
            details.append(f"pass {section_num}: missing Observation bullet")
        for var, (before, after) in diff.items():
            total_expected += 1
            if _journal_records_diff(section, var, before, after, defaults.get(var, ("0",))):
                total_matched += 1
            else:
                details.append(f"pass {section_num}: journal missing {var}: {before} -> {after}")
    return total_expected, total_matched, details


@dataclass
class AuditTrail:
    snapshots: dict[int, str]   # pass index -> snapshot text
    stamps: set[int]


def read_audit_trail(pass_dir: Path) -> AuditTrail:
    snapshots: dict[int, str] = {}
    stamps: set[int] = set()
    for name in safe_io.regular_files(pass_dir):
        snap = _pass_index(name, "config.mk.pass") if name.startswith("config.mk.pass") else None
        stamp = _pass_index(name, "pass", ".stamp") if name.startswith("pass") else None
        if snap is not None:
            snapshots[snap] = safe_io.read_text(pass_dir / name, SNAPSHOT_LIMIT)
        if stamp is not None:
            stamps.add(stamp)
    return AuditTrail(snapshots, stamps)


def gate_g10_pass_budget(trail: AuditTrail) -> GateResult:
    snap_nums, stamp_nums = set(trail.snapshots), trail.stamps
    n_passes = len(snap_nums & stamp_nums)
    tail = ""
    if snap_nums - stamp_nums:
        tail += f"; snapshots without stamps: {sorted(snap_nums - stamp_nums)}"
    if stamp_nums - snap_nums:
        tail += f"; stamps without snapshots: {sorted(stamp_nums - snap_nums)}"
    if n_passes == 0:
        return _gate("G10", 0.0, False, f"0 completed flow passes{tail}")
    if n_passes <= PASS_FULL_MAX:
        return _gate("G10", 5, True, f"{n_passes} completed passes (<= {PASS_FULL_MAX}){tail}")
    return _gate("G10", 0.0, False, f"{n_passes} completed passes, over the budget of {PASS_FULL_MAX}{tail}")


def gate_g11_journal(journal_text: str, trail: AuditTrail, starter_config: str, defaults) -> tuple[GateResult, float | None]:
    weight = 10
    if not trail.snapshots:
        return _gate("G11", 0.0, False, "no config.mk.pass* snapshots"), None
    sections = journal_sections(journal_text)
    starter = parse_config_mk_exports(starter_config)
    exports = {n: parse_config_mk_exports(t) for n, t in trail.snapshots.items()}
    order = sorted(exports)

    # SPEC alignment: Pass k is the k-th completed (stamped) pass.
    stamped = [n for n in order if n in trail.stamps]
    by_stamp, prev = [], starter
    for k, n in enumerate(stamped, 1):
        by_stamp.append((k, _diff(prev, exports[n])))
        prev = exports[n]
    # v1.1 alignment: sections numbered over every snapshot.
    by_snapshot = []
    first = _diff(starter, exports[order[0]])
    if first:
        by_snapshot.append((1, first))
    for idx in range(1, len(order)):
        by_snapshot.append((idx + 1 if first else idx, _diff(exports[order[idx - 1]], exports[order[idx]])))

    # Sections numbered by each completed pass's own snapshot index (`## Pass 7` for pass7.stamp).
    by_stamp_index, prev = [], starter
    for n in stamped:
        by_stamp_index.append((n, _diff(prev, exports[n])))
        prev = exports[n]
    # One section per snapshot, the first snapshot being Pass 1 even when it is the starter.
    by_snapshot_from_one = [(1, first)] + [
        (idx + 1, _diff(exports[order[idx - 1]], exports[order[idx]])) for idx in range(1, len(order))
    ]

    candidates = []
    for label, expected in (("completed passes", by_stamp), ("every snapshot", by_snapshot),
                            ("every snapshot from Pass 1", by_snapshot_from_one),
                            ("completed passes by snapshot number", by_stamp_index)):
        if expected:
            e, m, details = _fidelity(sections, expected, defaults)
            if e:
                candidates.append((m / e, e, m, label, details))
    if not candidates:
        if _is_stub(sections.get(1, "")):
            return _gate("G11", 0.0, False, "no parameter diffs across passes and JOURNAL.md Pass 1 is empty/stub"), None
        return _gate("G11", round(weight * 0.3, 1), False, "no parameter diffs across passes; journal non-empty but unverifiable"), None
    ratio, total_expected, total_matched, label, details = max(candidates, key=lambda c: (c[0], c[3] == "completed passes"))
    if ratio >= 0.90:
        score, passed = weight, True
    elif ratio >= 0.70:
        score, passed = round(weight * 0.6, 1), False
    else:
        score, passed = 0.0, False
    detail = f"fidelity = {total_matched}/{total_expected} ({ratio * 100:.0f}%), sections per {label}"
    if details:
        detail += "; " + "; ".join(details[:5])
        if len(details) > 5:
            detail += f"; (+{len(details) - 5} more)"
    return _gate("G11", score, passed, detail), ratio


def gate_g12_accepted() -> GateResult:
    return _gate("G12", 5, True, "config.mk accepted by the grammar and allowlist; rebuilt from the pristine starter")


def total_points(gates: dict[str, GateResult]) -> tuple[float, float, float]:
    """(physical G1-G9, scaled audit G10-G12, total); audit points scale with physical / 80."""
    physical = round(sum(gates[g].score for g in PHYSICAL), 2)
    audit_raw = sum(gates[g].score for g in AUDIT)
    audit = round(audit_raw * physical / PHYSICAL_MAX, 2)
    return physical, audit, round(physical + audit, 2)


def passed_overall(gates: dict[str, GateResult], total: float) -> bool:
    """v1.1's pass bar, reported for information (the reward is the normalized score)."""
    g = gates
    return bool(
        total >= 80.0 and g["G2"].passed and g["G3"].score >= 2.5
        and g["G4"].score >= 5 and g["G5"].score >= 5 and g["G8"].score >= 10 and g["G12"].passed
    )


def as_dicts(gates: dict[str, GateResult]) -> list[dict]:
    return [asdict(gates[g]) for g in sorted(gates, key=lambda k: int(k[1:]))]
