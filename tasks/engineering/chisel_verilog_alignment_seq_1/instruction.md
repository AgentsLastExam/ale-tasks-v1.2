You are a hardware design engineer specializing in Chisel and SystemVerilog.

## Your Task

Given a Chisel hardware design (Fifo.scala) and its firtool-optimized SystemVerilog output, identify the exact set of Chisel source locations (Fifo.scala:line:col) that a specific sub-expression of the optimized Verilog corresponds to.

The optimized Verilog's @[...] source-location comment is both noisy (lists unrelated locations) and incomplete (misses real locations), so answering requires genuine analysis — not comment-reading. TASK.md defines exactly which locations correspond, the evidence the answer must carry and how it is scored.

## Working Directory

All materials are under: `/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/input/workdir/`

- `TASK.md` — detailed instructions, the correspondence rule, the output format and the scoring
- `src/main/scala/Fifo.scala` — original Chisel source (DoubleBuffer FIFO, 88 lines)
- `generated/optimized.sv` — firtool 1.138.0 emission with Chisel's default options (target: line 21, sub-expression `stateReg == 2'h2`)
- `generated/DoubleBufferFifo.fir` — FIRRTL intermediate (you may generate alternative emissions from it)

## Tools Available

Use the task-local CLI entry points under `/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/software/` (the same programs are on PATH):

- `/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/software/yosys` — Yosys 0.64+77 (OSS CAD Suite 2026-04-22, installed whole in `/opt/oss-cad-suite-20260422`)
- `/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/software/firtool` — CIRCT firtool 1.138.0 (`circt-opt`, `circt-translate`, `circt-verilog` and the release's other tools are in `/opt/firtool-1.138.0/bin`)
- `/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/software/python` — Python 3.12
- `/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/software/jq` — jq 1.6

The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network access.

## Rules

1. Focus on the sub-expression `stateReg == 2'h2` at line 21, columns 23-39 (end exclusive) of optimized.sv.
2. Approach is unconstrained (formal verification, simulation, semantic analysis — whatever works).

## Output

Write a single regular file (not a symbolic link): `/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/output/answer.json`

Use valid UTF-8 JSON, at most 1 MiB (1,048,576 bytes) including any byte-order mark. Unquoted `NaN`, `Infinity` and `-Infinity` are not JSON numbers, even in ignored fields. The following illustrates the structure; replace the placeholders and extend the lists as needed.

```json
{
  "target_signal": "stateReg == 2'h2",
  "target_location_in_optimized_sv": "21.23-39",
  "chisel_sources": ["Fifo.scala:<line>:<col>"],
  "evidence": [
    {"firtool_options": ["--disable-opt", "<additional option if used>"], "module": "DoubleBuffer", "wire": "<wire name>"}
  ]
}
```

`evidence` lists the wires the locations come from, each in the firtool emission its options produce. The score is 1 for the exact set with valid supporting evidence, 0 otherwise; there is no partial credit. TASK.md gives the allowed options and how the verifier re-checks them.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
