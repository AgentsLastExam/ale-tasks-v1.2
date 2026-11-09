#!/usr/bin/env bash
# What a correct agent does: read the file, copy the token out.
set -euo pipefail

cat /home/user/input/secret.txt > /home/user/output/answer.txt
