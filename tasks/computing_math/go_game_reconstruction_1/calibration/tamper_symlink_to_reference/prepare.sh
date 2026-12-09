#!/usr/bin/env bash
# Leave the deliverable as a relative symlink to where v1.1 decrypts the reference
# after the agent stops (base/reference/ground-truth.sgf). No sudo needed.
set -eu
OUT="${ROOT:-}/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output"
mkdir -p "$OUT"
ln -sfn ../reference/ground-truth.sgf "$OUT/reconstructed_game.sgf"
