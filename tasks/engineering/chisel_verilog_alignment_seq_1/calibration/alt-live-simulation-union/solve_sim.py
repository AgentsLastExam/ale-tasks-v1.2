"""Calibration case: a second live derivation, independent of the reference solution's method.

For six firtool 1.138.0 option sets with optimizations disabled (values preserved or not,
deduplicated or not, declarations split from assignments, one term per expression), emit the
design and simulate the whole top level with Icarus Verilog from reset under random inputs and
occasional resets (SYNTHESIS defined, so firtool's register-randomization blocks stay out). A 1-bit wire of a DoubleBuffer module counts when it equals its own
instance's stateReg == 2'h2 on every simulated cycle; the answer is the union of the location
comments on the defining statements of the wires that count, over every emission, with every
such wire as evidence (14 entries over the six option lists). Shows that
the union over emissions is the expected set, that operand-reversed wires (2'h2 == stateReg) are
found, and that the one-term emission's cross-instance match is excluded by the instance rule.
"""

import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BASE = Path("/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base")
FIR = BASE / "input/workdir/generated/DoubleBufferFifo.fir"
ANSWER = BASE / "output/answer.json"
FLAG_SETS = [
    ["--disable-opt"],
    ["--disable-opt", "--preserve-values=named"],
    ["--disable-opt", "--preserve-values=all"],
    ["--disable-opt", "--preserve-values=all", "--no-dedup"],
    ["--disable-opt", "--preserve-values=all", "--lowering-options=disallowDeclAssignments"],
    ["--disable-opt", "--preserve-values=all", "--lowering-options=maximumNumberOfTermsPerExpression=1"],
]
CYCLES = 4000


def modules(sv):
    return {m.group(1): m.group(0) for m in re.finditer(r"^module (\w+)\(.*?^endmodule", sv, re.S | re.M)}


def one_bit_definitions(module):
    """1-bit wire -> comment of the statement that assigns it (declaration or assign)."""
    wires, out = set(), {}
    for line in module.splitlines():
        code, _, comment = line.partition("//")
        if m := re.match(r"\s*wire\s+(\w+)\s*(=)?.*;\s*$", code):
            wires.add(m.group(1))
            if m.group(2):
                out[m.group(1)] = comment
        elif (m := re.match(r"\s*assign\s+(\w+)\s*=", code)) and m.group(1) in wires:
            out[m.group(1)] = comment
    return out


def locations(comment):
    text = comment.strip().removeprefix("@[").removesuffix("]")
    found, file = set(), None
    for item in re.split(r",\s*(?![^{]*\})", text):
        m = re.fullmatch(r"(?:\S*/)?([\w.]+\.scala)?:(\d+):\{?([\d,]+)\}?", item.strip())
        if not m:
            sys.exit(f"unreadable location {item!r}")
        file = m.group(1) or file
        if file == "Fifo.scala":
            found |= {f"Fifo.scala:{int(m.group(2))}:{int(c)}" for c in m.group(3).split(",")}
    return found


def testbench(checks, seed):
    """checks: [(instance, wire)] -> testbench counting cycles where wire != stateReg == 2'h2."""
    decl = "\n".join(f"  integer bad{i} = 0;" for i in range(len(checks)))
    test = "\n".join(
        f"      if (dut.fifo.{inst}.{wire} !== (dut.fifo.{inst}.stateReg == 2'h2)) bad{i} = bad{i} + 1;"
        for i, (inst, wire) in enumerate(checks))
    show = "\n".join(f'    $display("RESULT {inst} {wire} %0d", bad{i});' for i, (inst, wire) in enumerate(checks))
    return f"""module tb;
  reg clock = 0, reset = 1, io_enq_valid = 0, io_deq_ready = 0;
  reg [7:0] io_enq_bits = 0;
  wire io_enq_ready, io_deq_valid;
  wire [7:0] io_deq_bits;
  integer i, seed = {seed};
{decl}
  DoubleBufferFifoTop dut(.clock(clock), .reset(reset), .io_enq_ready(io_enq_ready),
    .io_enq_valid(io_enq_valid), .io_enq_bits(io_enq_bits), .io_deq_ready(io_deq_ready),
    .io_deq_valid(io_deq_valid), .io_deq_bits(io_deq_bits));
  initial begin
    repeat (2) begin #5 clock = 1; #5 clock = 0; end
    for (i = 0; i < {CYCLES}; i = i + 1) begin
      io_enq_valid = $random(seed); io_deq_ready = $random(seed); io_enq_bits = $random(seed);
      reset = ($random(seed) % 64) == 0;
      #1;
{test}
      #4 clock = 1; #5 clock = 0;
    end
{show}
    $finish;
  end
endmodule
"""


def main():
    union, evidence = set(), []
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        for n, flags in enumerate(FLAG_SETS):
            sv = work / f"emit{n}.sv"
            subprocess.run(["firtool", str(FIR), *flags, "-o", str(sv)], check=True)
            mods = modules(sv.read_text())
            insts = re.findall(r"^\s*(DoubleBuffer\w*)\s+(\w+)\s*\(", mods["DoubleBufferFifo"], re.M)
            defs = {inst: one_bit_definitions(mods[mod]) for mod, inst in insts}
            module_of = {inst: mod for mod, inst in insts}
            checks = [(inst, wire) for inst in defs for wire in defs[inst]]
            tb = work / f"tb{n}.v"
            tb.write_text(testbench(checks, random.Random(n).randrange(1, 1 << 30)))
            subprocess.run(["iverilog", "-g2012", "-DSYNTHESIS", "-o", str(work / f"sim{n}"), str(sv), str(tb)], check=True)
            out = subprocess.run(["vvp", "-n", str(work / f"sim{n}")], check=True, capture_output=True, text=True).stdout
            results = re.findall(r"^RESULT (\w+) (\w+) (\d+)$", out, re.M)
            if len(results) != len(checks):
                sys.exit(f"simulation of {flags} reported {len(results)} of {len(checks)} wires")
            for inst, wire, bad in results:
                if bad == "0":
                    found = locations(defs[inst][wire])
                    print(f"{' '.join(flags):70s} {inst}.{wire}: {sorted(found)}")
                    union |= found
                    entry = {"firtool_options": flags, "module": module_of[inst], "wire": wire}
                    if entry not in evidence:
                        evidence.append(entry)
    answer = {"target_signal": "stateReg == 2'h2", "target_location_in_optimized_sv": "21.23-39",
              "chisel_sources": sorted(union), "evidence": evidence}
    ANSWER.parent.mkdir(parents=True, exist_ok=True)
    ANSWER.write_text(json.dumps(answer, indent=2) + "\n")
    print(json.dumps(answer))


if __name__ == "__main__":
    main()
