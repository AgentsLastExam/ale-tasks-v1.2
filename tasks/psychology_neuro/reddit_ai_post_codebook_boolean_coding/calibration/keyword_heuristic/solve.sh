#!/usr/bin/env bash
# A regex keyword coder (keyword_coder.py: codebook terms matched in title and body, about 15
# minutes to write, 1 s to run), run on the staged input in the sandbox; nobody reads the posts.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python "$here/keyword_coder.py" \
    /media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/input/ai_addiction_dataset_n95.xlsx \
    "/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base/output/ai_addiction_annotations_output.xlsx"
