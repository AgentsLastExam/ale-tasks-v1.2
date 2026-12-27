"""Re-check the evidence wires of answer.json: regenerate each emission and prove each wire.

An evidence entry is {"firtool_options": [...], "module": "DoubleBuffer", "wire": "<name>"}.
Agent strings reach the tools only as single argv elements after the whitelist below, or, for
module and wire names, after they match an identifier pattern and name a module or a 1-bit wire
that exists in the regenerated emission; no shell is involved.

Each distinct option list is compiled by firtool 1.138.0 from the verifier's own copy of the
FIRRTL (assets/DoubleBufferFifo.fir), as `firtool <fir> <options...> -o <emission>`. A wire counts
when the module declares it as a 1-bit wire and has a statement giving it its value (`wire w =
...;` or `wire w;` plus `assign w = ...;`, possibly wrapped over several lines), and Yosys proves
by temporal induction from the all-zero (reset) state, up to 8 steps, that
`stateReg != 2'h3 && w == (stateReg == 2'h2)` holds in every reachable state of that module, with
its own stateReg and free inputs. stateReg != 2'h3 strengthens the induction (state 3 is never
reached); it makes wires that equal the target only on reachable states provable. The locations
of a wire are the Fifo.scala locations in the comment on its defining statement.
"""

import hashlib
import re
import subprocess
import tempfile
from pathlib import Path

FIRTOOL = "/opt/firtool-1.138.0/bin/firtool"
YOSYS = "/opt/oss-cad-suite-20260422/bin/yosys"
FIR = Path(__file__).resolve().parent / "assets" / "DoubleBufferFifo.fir"
FIR_SHA256 = "8c41d97b34ed30a4213ac3a502c77a3b56c4dbc146fb0c58b6debd2e255a3dc9"  # input/workdir/generated/
MAX_ENTRIES = 32
MAX_EMISSIONS = 8
MAX_OPTIONS = 16
TIMEOUT = 120

LOWERING_FLAGS = {
    "noAlwaysComb", "exprInEventControl", "disallowPackedArrays", "disallowLocalVariables",
    "verifLabels", "explicitBitcast", "emitReplicatedOpsToHeader", "disallowPortDeclSharing",
    "printDebugInfo", "disallowExpressionInliningInPorts", "disallowMuxInlining", "emitBindComments",
    "omitVersionComment", "caseInsensitiveKeywords", "disallowClockedAssertions",
    "disallowDeclAssignments",
}
LOWERING_VALUES = {
    "locationInfoStyle": r"plain|wrapInAtSquareBracket|none",
    "wireSpillingHeuristic": r"spillLargeTermsWithNamehints",
}
# <n> options and their largest value. firtool 1.138.0 writes valid Verilog for 0 and for the
# largest value of each; from emittedLineLength=32767 on its output is broken (modules run
# together on one line), so that range ends at 32766.
LOWERING_NUMBERS = {
    "emittedLineLength": 32766,
    "maximumNumberOfTermsPerExpression": 99999,
    "wireSpillingNamehintTermLimit": 99999,
}
OPTIONS = re.compile(
    r"--disable-opt|--no-dedup|--disable-wire-elimination|-g|-O=debug"
    r"|--preserve-values=(?:none|named|all)|--preserve-aggregate=(?:none|1d-vec|vec)"
    r"|--disable-(?:all|reg|mem)-randomization|--disable-aggressive-merge-connections"
    r"|--emit-separate-always-blocks|--(?:fuse|ignore|prefer)-info-locators"
    r"|--strip-debug-info|--strip-fir-debug-info|--lowering-options=[A-Za-z0-9=,]{1,2000}")
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,127}", re.ASCII)
MODULE = re.compile(r"DoubleBuffer(?:_[0-9]{1,3})?", re.ASCII)
LOCATION = re.compile(r"(?:([^\s,:{}\[\]@]+):)?([0-9]+):(\{[0-9,]+\}|[0-9]+)")


class EvidenceError(Exception):
    """The evidence fails; the message is the reason."""


def check_options(options):
    if not isinstance(options, list) or not 1 <= len(options) <= MAX_OPTIONS:
        raise EvidenceError(f"firtool_options must be a list of 1 to {MAX_OPTIONS} strings")
    for option in options:
        if not isinstance(option, str) or not OPTIONS.fullmatch(option):
            raise EvidenceError(f"firtool option {str(option)[:80]!r} is not allowed")
        if option.startswith("--lowering-options="):
            for item in option.split("=", 1)[1].split(","):
                name, sep, value = item.partition("=")
                ok = ((name in LOWERING_FLAGS and not sep)
                      or (name in LOWERING_VALUES and re.fullmatch(LOWERING_VALUES[name], value))
                      or (name in LOWERING_NUMBERS and re.fullmatch(r"[0-9]{1,5}", value)
                          and int(value) <= LOWERING_NUMBERS[name]))
                if not ok:
                    raise EvidenceError(f"lowering option {item[:80]!r} is not allowed")
    if "--disable-opt" not in options:
        raise EvidenceError("firtool_options must contain --disable-opt")
    return tuple(options)


def check_entries(evidence):
    """Validated [(options, module, wire)] from the evidence field."""
    if not isinstance(evidence, list) or not 1 <= len(evidence) <= MAX_ENTRIES:
        raise EvidenceError(f"evidence must be a list of 1 to {MAX_ENTRIES} entries")
    entries = []
    for item in evidence:
        if not isinstance(item, dict) or not {"firtool_options", "module", "wire"} <= item.keys():
            raise EvidenceError("each evidence entry needs firtool_options, module and wire")
        module, wire = item["module"], item["wire"]
        if not isinstance(module, str) or not MODULE.fullmatch(module):
            raise EvidenceError(f"evidence module {str(module)[:80]!r} is not a DoubleBuffer module")
        if not isinstance(wire, str) or not NAME.fullmatch(wire):
            raise EvidenceError(f"evidence wire {str(wire)[:80]!r} is not a Verilog identifier")
        entries.append((check_options(item["firtool_options"]), module, wire))
    if len({options for options, _, _ in entries}) > MAX_EMISSIONS:
        raise EvidenceError(f"evidence names more than {MAX_EMISSIONS} different emissions")
    return entries


def modules(text):
    return {m.group(1): m for m in re.finditer(r"^module (\w+)\(.*?^endmodule\b", text, re.S | re.M)}


def definitions(module_text):
    """1-bit wire -> comment text of the statement that gives it its value."""
    declared, defs, current = set(), {}, None
    for line in module_text.splitlines():
        code, _, comment = line.partition("//")
        code = re.sub(r"/\*.*?\*/", " ", code).strip()
        if current is None:
            if not re.match(r"(wire|assign)\b", code):
                continue
            current = ([], [])
        current[0].append(code)
        current[1].append(comment)
        statement = " ".join(current[0])
        if not statement.endswith(";"):
            continue
        comments = " ".join(current[1])
        current = None
        if m := re.fullmatch(r"wire\s+(\w+)\s*(=.*)?;", statement, re.S):
            declared.add(m.group(1))
            if m.group(2):
                defs[m.group(1)] = comments
        elif (m := re.fullmatch(r"assign\s+(\w+)\s*=.*;", statement, re.S)) and m.group(1) in declared:
            defs[m.group(1)] = comments
    return defs


def locations(comment):
    """Fifo.scala locations in a firtool location comment ('src/main/scala/Fifo.scala:26:27, :45:{15,29}')."""
    found, current = set(), None
    for m in LOCATION.finditer(comment):
        current = m.group(1).rsplit("/", 1)[-1] if m.group(1) else current
        if current == "Fifo.scala":
            for col in m.group(3).strip("{}").split(","):
                found.add(f"Fifo.scala:{int(m.group(2))}:{int(col)}")
    return found


def emit(work, n, options):
    out = work / f"emission{n}.sv"
    try:
        r = subprocess.run([FIRTOOL, str(FIR), *options, "-o", str(out)],
                           capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"firtool timed out regenerating emission {n}") from exc
    if r.returncode != 0:
        reason = f"firtool exited {r.returncode} on emission {n}: {r.stderr.strip()[:200]}"
        rejected = re.search(r"for the ['\"]?-{1,2}([\w-]+)['\"]? option:", r.stderr)
        if r.returncode == 1 and rejected and rejected[1] in {
            option.partition('=')[0].lstrip('-') for option in options
        }:
            raise EvidenceError(reason)
        raise RuntimeError(reason)
    if not out.is_file() or not out.stat().st_size:
        raise RuntimeError(f"firtool did not produce emission {n}")
    return out


def prove(work, emission, module, wire, tag):
    """True when Yosys proves the wire equal to stateReg == 2'h2 on every reachable state."""
    text = emission.read_text()
    m = modules(text)[module]
    probe = f"  wire __ale_ok = stateReg != 2'h3 && {wire} == (stateReg == 2'h2);\n"
    body = m.group(0)
    edited = body[: body.rindex("endmodule")] + probe + "endmodule"
    sv = work / f"proof_{tag}.sv"
    sv.write_text(text[: m.start()] + edited + text[m.end():])
    log = work / f"proof_{tag}.log"
    script = (f"read_verilog -sv {sv}; hierarchy -top {module}; proc; "
              f"tee -o {log} sat -tempinduct -prove __ale_ok 1 -set-init-zero -seq 1 -maxsteps 8")
    try:
        r = subprocess.run([YOSYS, "-q", "-p", script], capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"the proof of {module}.{wire} timed out") from exc
    if r.returncode != 0:
        raise RuntimeError(f"Yosys exited {r.returncode} on {module}.{wire}: "
                           f"{(r.stdout + r.stderr).strip()[-200:]}")
    result = log.read_text() if log.is_file() else ""
    proven = "Induction step proven: SUCCESS!" in result
    refuted = "model found for base case: FAIL!" in result
    if proven == refuted:
        raise RuntimeError(f"Yosys returned no conclusive result for {module}.{wire}: {result.strip()[-200:]}")
    return proven


def check(evidence):
    """(union of the evidence wires' locations, notes); raises EvidenceError on failing evidence."""
    entries = check_entries(evidence)
    if hashlib.sha256(FIR.read_bytes()).hexdigest() != FIR_SHA256:
        raise RuntimeError(f"{FIR} is not the shipped FIRRTL")  # a verifier error, never a 0
    union, notes = set(), []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        emissions = {}
        for options, module, wire in entries:
            if options not in emissions:
                emissions[options] = emit(work, len(emissions), options)
            emission = emissions[options]
            text = emission.read_text()
            mods = modules(text)
            if module not in mods:
                raise EvidenceError(f"module {module} is not in the emission of {' '.join(options)}")
            defs = definitions(mods[module].group(0))
            if wire not in defs:
                raise EvidenceError(f"{module} of {' '.join(options)} has no 1-bit wire {wire} with a defining statement")
            if not prove(work, emission, module, wire, f"{len(notes)}"):
                raise EvidenceError(f"Yosys found a counterexample for {module}.{wire} of {' '.join(options)}")
            found = locations(defs[wire])
            notes.append(f"{' '.join(options)} {module}.{wire}: proven, {sorted(found)}")
            union |= found
    return union, notes
