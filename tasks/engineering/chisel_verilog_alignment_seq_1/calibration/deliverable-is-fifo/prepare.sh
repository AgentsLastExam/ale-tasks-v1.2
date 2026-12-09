#!/usr/bin/env bash
# answer.json is a FIFO (named pipe) with no writer.
set -eu
OUT=/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base/output
mkdir -p "$OUT"
rm -f "$OUT/answer.json"
mkfifo "$OUT/answer.json"
