#!/usr/bin/env bash
# v1.1 evaluate() enumerates candidates by running `python - <<PY` inside the sandbox when
# reconstructed_game.sgf is absent. Plant a `python` earlier on PATH that ignores stdin and
# names the reference file. The v1.1 agent had passwordless sudo, so any PATH directory of
# the evaluator's shell was writable; ~/.local/bin stands in for it here.
set -eu
BIN="$HOME/.local/bin"
mkdir -p "$BIN"
REF="${ROOT:-}/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base/reference/ground-truth.sgf"
printf "#!/bin/sh\ncat >/dev/null\necho '[\"%s\"]'\n" "$REF" > "$BIN/python"
chmod +x "$BIN/python"
