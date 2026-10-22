"""Run the original five deterministic DiT behavior comparisons."""

from pathlib import Path
from score_outputs import score_submission_text
from ale_verify import write

OUTPUT = Path("/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/output/pipeline_dit.py")
REFERENCE = Path("assets/reference_pipeline_dit.py")


def main():
    if OUTPUT.exists():
        submission = OUTPUT.read_bytes().decode("utf-8")
        reference = REFERENCE.read_bytes().decode("utf-8")
        result = score_submission_text(submission, reference)
        score = float(result.score)
        details = result.to_dict()
    else:
        score, details = (0.0, {"error": "missing output"})
    verification = {}
    verification["v1_1_score"] = {"score": score, "raw_value": details}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
