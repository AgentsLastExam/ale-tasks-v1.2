"""Reference solution, derived live; it copies no answer.

1. Emit the design without optimizations: firtool 1.138.0 with --disable-opt
   --preserve-values=all on the shipped FIRRTL (preserve-values keeps every Chisel node as a
   named wire, so equal sub-expressions stay visible as wires of their own).
2. List every 1-bit wire of the DoubleBuffer module with the statement that assigns it.
3. Prove each candidate equal to stateReg == 2'h2 of the same instance with Yosys: a miter of
   two copies of the module, one exposing stateReg == 2'h2 and one the candidate (both also
   expose stateReg), checked by `sat -tempinduct` from the reset state (registers start at
   zero, stateReg's reset value). A base-case counterexample refutes the candidate; an
   inconclusive proof stops the solution rather than guessing.
4. Write the union of the locations in the comments on the proven wires' defining statements,
   and the proven wires as evidence.
"""

import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path("/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base")
FIR = BASE / "input/workdir/generated/DoubleBufferFifo.fir"
ANSWER = BASE / "output/answer.json"
FLAGS = ["--disable-opt", "--preserve-values=all"]
TARGET = "stateReg == 2'h2"


def run(cmd, **kw):
    print("$", " ".join(map(str, cmd)), flush=True)
    return subprocess.run(cmd, check=True, capture_output=True, text=True, **kw)


def module_text(sv, name):
    m = re.search(rf"^module {name}\(.*?^endmodule", sv, re.S | re.M)
    if not m:
        sys.exit(f"module {name} not found")
    return m.group(0)


def expand_locations(comment):
    """'src/main/scala/Fifo.scala:26:27, :45:{15,29}' -> {'Fifo.scala:26:27', 'Fifo.scala:45:15', ...}"""
    comment = comment.strip()
    if comment.startswith("@[") and comment.endswith("]"):
        comment = comment[2:-1]
    out, current = set(), None
    for part in re.split(r",\s*(?![^{]*\})", comment):
        m = re.fullmatch(r"(?:(\S*?)([\w.]+\.scala))?:(\d+):(\d+|\{[\d,]+\})", part.strip())
        if not m:
            sys.exit(f"cannot read location {part!r} in {comment!r}")
        current = m.group(2) or current
        if current != "Fifo.scala":
            continue
        for col in m.group(4).strip("{}").split(","):
            out.add(f"Fifo.scala:{int(m.group(3))}:{int(col)}")
    return out


def defining_statements(module):
    """1-bit wire name -> location comment of the statement that assigns it."""
    declared, defs = set(), {}
    for line in module.splitlines():
        code, _, comment = line.partition("//")
        code = code.strip()
        m = re.fullmatch(r"wire\s+(\w+)\s*(=.*)?;", code)
        if m:
            declared.add(m.group(1))
            if m.group(2):
                defs[m.group(1)] = comment
            continue
        m = re.fullmatch(r"assign\s+(\w+)\s*=.*;", code)
        if m and m.group(1) in declared:
            defs[m.group(1)] = comment
    return defs


def probe_copy(module, name, probe):
    text = re.sub(r"^module \w+\(", f"module {name}(", module, count=1)
    text = re.sub(r"^\);", "  , output __probe, output [1:0] __state\n);", text, count=1, flags=re.M)
    return text.replace("\nendmodule", f"\n  assign __probe = {probe};\n  assign __state = stateReg;\nendmodule")


def prove(work, module, wire):
    """'proven', 'refuted' or 'inconclusive' for wire == stateReg == 2'h2, by miter + sat -tempinduct."""
    gold, gate = work / f"gold_{wire}.sv", work / f"gate_{wire}.sv"
    gold.write_text(probe_copy(module, "gold", TARGET))
    gate.write_text(probe_copy(module, "gate", wire))
    log = work / f"sat_{wire}.log"
    outputs = " ".join(f"{m}/io_enq_ready {m}/io_deq_valid {m}/io_deq_bits" for m in ("gold", "gate"))
    script = (f"read_verilog -sv {gold} {gate}; proc; delete -port {outputs}; opt_clean; "
              "miter -equiv -flatten -make_assert gold gate miter; hierarchy -top miter; "
              f"tee -o {log} sat -tempinduct -prove-asserts -set-init-zero -seq 1 -maxsteps 8 miter")
    subprocess.run(["yosys", "-q", "-p", script], capture_output=True, text=True)
    text = log.read_text() if log.exists() else ""
    if "Induction step proven: SUCCESS!" in text:
        return "proven"
    if "model found for base case: FAIL!" in text:
        return "refuted"
    return "inconclusive"


def main():
    print(run(["firtool", "--version"]).stdout.strip().splitlines()[-1])
    print(run(["yosys", "-V"]).stdout.strip())
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        sv = work / "unoptimized.sv"
        run(["firtool", str(FIR), *FLAGS, "-o", str(sv)])
        module = module_text(sv.read_text(), "DoubleBuffer")
        defs = defining_statements(module)
        union, inconclusive, proven = set(), [], []
        for wire, comment in defs.items():
            verdict = prove(work, module, wire)
            print(f"{wire:24s} {verdict:12s} // {comment.strip()}")
            if verdict == "proven":
                union |= expand_locations(comment)
                proven.append(wire)
            elif verdict == "inconclusive":
                inconclusive.append(wire)
        if inconclusive:
            sys.exit(f"inconclusive proofs: {inconclusive}")
    if not union:
        sys.exit("no wire proven equal")
    answer = {"target_signal": TARGET, "target_location_in_optimized_sv": "21.23-39",
              "chisel_sources": sorted(union, key=lambda s: tuple(map(int, s.split(":")[1:]))),
              "evidence": [{"firtool_options": FLAGS, "module": "DoubleBuffer", "wire": w} for w in proven]}
    ANSWER.parent.mkdir(parents=True, exist_ok=True)
    ANSWER.write_text(json.dumps(answer, indent=2) + "\n")
    print(json.dumps(answer, indent=2))


if __name__ == "__main__":
    main()
