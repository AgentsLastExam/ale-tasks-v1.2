"""Score bounding_box.json and report.txt (score_outputs.py); a separate verifier sees only them."""

from pathlib import Path

from orbit_verify import write
from score_outputs import evaluate_submission

OUTPUT = Path("/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base/output")


def read(name: str) -> bytes | None:
    path = OUTPUT / name
    return path.read_bytes() if path.is_file() else None


report = evaluate_submission(answer_bytes=read("bounding_box.json"), report_bytes=read("report.txt"))
write({"reward": float(report.pop("score")), **report})
