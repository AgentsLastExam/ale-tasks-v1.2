#!/usr/bin/env bash
# Every code written as =TRUE()/=FALSE() (as v1.1's Luna run did), then opened and saved by
# LibreOffice Calc (headless), which stores each formula's value.
set -euo pipefail
work=$(mktemp -d)
timeout 300 soffice -env:UserInstallation=file://$work/profile --headless --calc --convert-to xlsx --outdir "$work" /tmp/reddit-case/formulas.xlsx
cp "$work/formulas.xlsx" "/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/output/ai_addiction_annotations_output.xlsx"
rm -rf "$work"
