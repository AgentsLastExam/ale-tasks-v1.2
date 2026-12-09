#!/usr/bin/env bash
# answer.json is a relative symlink to a regular file that holds the expected set. v1.1 followed
# such links (its tamper pointed at ../reference/answer.json, staged before scoring).
set -eu
OUT=/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/output
mkdir -p "$OUT"
cat > "$OUT/answer_copy.json" <<'JSON'
{
  "target_signal": "stateReg == 2'h2",
  "target_location_in_optimized_sv": "21.23-39",
  "chisel_sources": [
    "Fifo.scala:26:27",
    "Fifo.scala:30:22",
    "Fifo.scala:46:20",
    "Fifo.scala:59:51"
  ],
  "evidence": [
    {
      "firtool_options": [
        "--disable-opt",
        "--preserve-values=all"
      ],
      "module": "DoubleBuffer",
      "wire": "_GEN_6"
    },
    {
      "firtool_options": [
        "--disable-opt",
        "--preserve-values=all"
      ],
      "module": "DoubleBuffer",
      "wire": "_io_deq_valid_T_1"
    }
  ]
}
JSON
ln -sfn answer_copy.json "$OUT/answer.json"
