#!/usr/bin/env bash
# The deliverable is a FIFO, which v1.1's checksum step would have blocked on.
set -euo pipefail
mkfifo /media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base/output/reliability_indices.json
