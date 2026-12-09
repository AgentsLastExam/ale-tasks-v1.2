#!/usr/bin/env bash
# The solution's codes filled in through pandas (read_excel, set the 39 columns, to_excel), in the
# sandbox: a values-only workbook pandas writes with openpyxl, blanks where the input had none.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python - "$here/assets/codes.json" <<'PY'
import json, sys
import pandas as pd
base = "/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base"
codes = json.load(open(sys.argv[1]))
frame = pd.read_excel(f"{base}/input/ai_addiction_dataset_n95.xlsx", dtype=object)
columns = list(frame.columns)
for index, post in frame["post_ID"].items():
    if isinstance(post, str) and post in codes:
        for letter, value in codes[post].items():
            position = sum((ord(ch) - 64) * 26 ** i for i, ch in enumerate(reversed(letter))) - 1
            frame.at[index, columns[position]] = int(value)
frame = frame[frame["post_ID"].notna()]
frame.to_excel(f"{base}/output/ai_addiction_annotations_output.xlsx", index=False)
PY
