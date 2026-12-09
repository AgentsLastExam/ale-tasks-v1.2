#!/usr/bin/env bash
# A shell cannot read the board image or drive Sabaki, so the oracle writes the reference
# game where the agent exports it. This proves the verifier can award full credit, not
# that the game can be entered through the GUI; only a live agent run shows that.
set -euo pipefail

output=/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/output
mkdir -p "$output"
cp assets/ground-truth.sgf "$output/reconstructed_game.sgf"
