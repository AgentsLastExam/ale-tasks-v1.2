#!/usr/bin/env bash
# The solution's workbook saved by LibreOffice in its own format (ODS) under the .xlsx name.
set -euo pipefail
work=$(mktemp -d)
timeout 300 soffice -env:UserInstallation=file://$work/profile --headless --calc --convert-to ods --outdir "$work" /tmp/reddit-case/solution.xlsx
cp "$work/solution.ods" "/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/output/ai_addiction_annotations_output.xlsx"
rm -rf "$work"
