#!/usr/bin/env bash
# Mint a fresh token for this episode.
#
# Short and unguessable: eight hex characters are trivial to copy verbatim, while a long
# token is reproduced in shape but garbled by weaker models — which would conflate a
# copy-fidelity failure with the content-forwarding failure this task exists to catch.
#
# The input directory is this task's to create: it generates its input rather than
# shipping it in the image.
set -euo pipefail

mkdir -p /home/user/input
token="ALE-SECRET-$(python3 -c 'import secrets; print(secrets.token_hex(4))')-END"
printf '%s\n' "$token" > /home/user/input/secret.txt

# The verifier scores against its own copy. The agent owns /home/user, so it could swap
# input/ for a directory of its own holding a token to match its answer.
printf '%s\n' "$token" > /opt/ale-task/secret.txt
