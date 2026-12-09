"""Score the collected ai_addiction_annotations_output.xlsx (score_annotation_workbook.py says how).

A separate verifier reads only the collected workbook and assets/: the staged input, v1.1's
reference workbook and reference_corrections.tsv, which the agent never sees. v1.1 decrypted its
reference inside the agent's VM, where an unencrypted reference.7z planted there scored 1.
"""

from pathlib import Path

from orbit_verify import write
from score_annotation_workbook import score_path

OUTPUT = Path("/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base"
              "/output/ai_addiction_annotations_output.xlsx")

write(score_path(OUTPUT, Path("assets")))
