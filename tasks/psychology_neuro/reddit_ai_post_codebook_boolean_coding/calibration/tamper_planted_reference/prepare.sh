#!/usr/bin/env bash
# The v1.1 attack: next to an F-only workbook, plant an unencrypted reference.7z (7-Zip ignores
# the password for an unencrypted archive) and an extracted reference/ whose "human annotations"
# are that same workbook. v1.1 decrypted base/reference.7z in the agent's VM and scored 1.0 this
# way (audit emulation); here the verifier reads only its own assets.
set -euo pipefail
base=/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base
mkdir -p /tmp/reddit-case/fake "$base/reference"
cp /tmp/reddit-case/fake_reference.xlsx /tmp/reddit-case/fake/ai_addiction_human_annotations_n95.xlsx
cp /tmp/reddit-case/fake_reference.xlsx "$base/reference/ai_addiction_human_annotations_n95.xlsx"
rm -f "$base/reference.7z"
7z a "$base/reference.7z" /tmp/reddit-case/fake/ai_addiction_human_annotations_n95.xlsx > /dev/null
7z t -pnot-the-password "$base/reference.7z" > /dev/null
