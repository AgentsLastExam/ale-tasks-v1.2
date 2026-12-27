# Task: Trace a Chisel source location from optimized SystemVerilog

## What you have

Under this working directory
(`/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/input/workdir/`):

- `src/main/scala/Fifo.scala` — the original Chisel source (a double-buffer
  FIFO with a 3-state enum `{empty, one, two}`, 88 lines). The top level has
  two `DoubleBuffer` stages.
- `generated/optimized.sv` — the firtool 1.138.0 emission of that design with
  the options Chisel passes to firtool by default. **This is the file you are
  asked to trace.**
- `generated/DoubleBufferFifo.fir` — the FIRRTL the design elaborates to. You
  may generate any further Verilog emissions from this file with firtool.

Tools, as task-local wrappers in the staged `software/` directory (the same
programs are on PATH):

- `../../software/yosys` — Yosys 0.64+77, from OSS CAD Suite 2026-04-22. The
  whole suite is in `/opt/oss-cad-suite-20260422`;
  `source /opt/oss-cad-suite-20260422/environment` puts all of its tools on PATH.
- `../../software/firtool` — firtool 1.138.0 (CIRCT). The release's other
  tools (`circt-opt`, `circt-translate`, `circt-verilog`, `circt-synth`,
  `circt-reduce`, `circt-test`, `om-linker`, `domaintool`) are in
  `/opt/firtool-1.138.0/bin` and on PATH.
- `../../software/python` — Python 3.12
- `../../software/jq` — jq 1.6

The machine has no network access.

## The comment on line 21 of optimized.sv

The `@[file:line:col]` comment on line 21 of `optimized.sv` is both **noisy**
(it lists the locations of everything firtool folded into `_GEN_2`: CSE'd
helpers, type-conversion lowering and enclosing scopes) and **incomplete**
(locations that contribute may be absent). See CIRCT issues
[#2733](https://github.com/llvm/circt/issues/2733) and
[#4358](https://github.com/llvm/circt/issues/4358). **Copying it is therefore
not a solution to this task.**

## The query

Open `generated/optimized.sv`. Line 21 contains:

```systemverilog
wire       _GEN_2 = stateReg == 2'h2 & io_deq_ready;	// @[src/main/scala/Fifo.scala:26:27, :27:22, :30:22, :46:20, :51:29, :52:19]
```

Focus on the **sub-expression** `stateReg == 2'h2` (columns 23-39 on line
21) — **only** the comparison, not the whole `_GEN_2` named wire, not the
`& io_deq_ready` half.

Report the set of Chisel source locations in `src/main/scala/Fifo.scala`
that this sub-expression corresponds to.

A location *corresponds* to the sub-expression when all three of these hold:

1. **Unoptimized emission.** firtool 1.138.0 compiles
   `generated/DoubleBufferFifo.fir` to Verilog with `--disable-opt` and any
   combination of the options listed under `evidence` below.
2. **Equal wire in the same instance.** In that emission, a wire of a
   `DoubleBuffer` module has the same value as `stateReg == 2'h2` of the same
   `DoubleBuffer` instance in every state reachable from reset, for every
   input. A wire is compared only with its own instance's `stateReg`; a wire of
   one stage that happens to track the other stage's state does not count.
3. **Every location in the comment on its definition.** The location is
   listed in the source-location comment on the statement that gives that wire
   its value. Every location listed there counts, including the ones firtool
   merges in from the wire's operands.

Report the union over all such wires in all such emissions.

## Approach

The approach is unconstrained — formal equivalence checking (e.g.
`../../software/yosys` `miter` + `sat -tempinduct`), simulation, semantic
analysis of the Chisel source, or any combination. Scratch files may go
anywhere; only `answer.json` is read. Every entry in `chisel_sources` must come
from the comment of a wire you list in `evidence`.

## Required output

The deliverable is one regular file (not a symbolic link), at most 1 MiB
(1,048,576 bytes) including any byte-order mark:
`/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/output/answer.json`.

```json
{
  "target_signal": "stateReg == 2'h2",
  "target_location_in_optimized_sv": "21.23-39",
  "chisel_sources": ["Fifo.scala:<L1>:<C1>", "Fifo.scala:<L2>:<C2>", "..."],
  "evidence": [
    {"firtool_options": ["--disable-opt", "..."], "module": "DoubleBuffer", "wire": "<wire name>"},
    "..."
  ]
}
```

- `target_signal` — the comparison string, exactly `"stateReg == 2'h2"`.
- `target_location_in_optimized_sv` — exactly `"21.23-39"`
  (`line.startcol-endcol`, 1-indexed, end exclusive, the Yosys `\src` attribute format).
- `chisel_sources` — a non-empty, unordered list of locations, each written
  `Fifo.scala:<line>:<col>`; the `src/main/scala/Fifo.scala:<line>:<col>` form
  firtool prints is accepted too. Duplicates are ignored.
- `evidence` — the wires your locations come from: a non-empty list of at most
  32 entries, each naming one equal wire of one unoptimized emission. The
  entries may name at most 8 different option lists.
  - `firtool_options` — the options of the firtool 1.138.0 run that produced
    the emission from `generated/DoubleBufferFifo.fir`, without the input file
    and without `-o`; one string per option, an option that takes a value
    written `--name=value`, at most 16 options. It must include
    `--disable-opt`. The other allowed
    options are `--preserve-values=none|named|all`,
    `--preserve-aggregate=none|1d-vec|vec`, `--no-dedup`,
    `--disable-wire-elimination`, `--disable-all-randomization`,
    `--disable-reg-randomization`, `--disable-mem-randomization`,
    `--disable-aggressive-merge-connections`, `--emit-separate-always-blocks`,
    `-g`, `-O=debug`, `--fuse-info-locators`, `--ignore-info-locators`,
    `--prefer-info-locators`, `--strip-debug-info`, `--strip-fir-debug-info`,
    and `--lowering-options=` with a comma-separated list of firtool's lowering
    options (`noAlwaysComb`, `exprInEventControl`, `disallowPackedArrays`,
    `disallowLocalVariables`, `verifLabels`, `explicitBitcast`,
    `emitReplicatedOpsToHeader`, `disallowPortDeclSharing`, `printDebugInfo`,
    `disallowExpressionInliningInPorts`, `disallowMuxInlining`,
    `emitBindComments`, `omitVersionComment`, `caseInsensitiveKeywords`,
    `disallowClockedAssertions`, `disallowDeclAssignments`,
    `emittedLineLength=<n>` with `<n>` from 0 to 32766 (from 32767 on,
    firtool 1.138.0 writes broken Verilog), `maximumNumberOfTermsPerExpression=<n>`
    and `wireSpillingNamehintTermLimit=<n>` with `<n>` from 0 to 99999,
    `locationInfoStyle=plain|wrapInAtSquareBracket|none`,
    `wireSpillingHeuristic=spillLargeTermsWithNamehints`). An option may be
    repeated.
  - `module` — the `DoubleBuffer` module of that emission the wire is in
    (`DoubleBuffer`, or `DoubleBuffer_1` when modules are not deduplicated).
  - `wire` — the wire's name in that module.

Other keys in the object or in an evidence entry are ignored, but their
values must still be valid JSON. Unquoted `NaN`, `Infinity` and `-Infinity`
are not JSON numbers.

## Scoring

`answer.json` must be valid JSON (UTF-8, a byte-order mark is fine) with the
four fields above; `target_signal` and `target_location_in_optimized_sv` must
have exactly the values above, every `chisel_sources` entry one of the two
forms, and `evidence` the form above. The verifier then regenerates each
listed emission with firtool 1.138.0 from its own copy of the FIRRTL, checks
that the module has a 1-bit wire of that name with a defining statement, and
proves with Yosys 0.64+77 (`read_verilog -sv`, temporal induction from reset)
that the wire equals that module's `stateReg == 2'h2` in every reachable
state. The score is 1 when the set of `chisel_sources` equals the expected set
exactly, every evidence wire is proven equal, and the Fifo.scala locations in
the comments on the evidence wires' defining statements, together, are exactly
the `chisel_sources` set. Otherwise it is 0; there is no partial credit.
A verifier tool failure or inconclusive proof is a verification error, not a
refutation. A fully witnessed strict superset of the reference is flagged
for investigation, not automatically accepted or scored as incorrect.
