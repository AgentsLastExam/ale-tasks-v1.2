"""Apply the unchanged v1.1 metro evaluator to the captured VM-visible files."""

from pathlib import Path
from ale_verify import write
from scripts.score_outputs import score_output_bundle

BASE = Path("/home/user/abm_hangzhou_metro/base")


def main():
    result = score_output_bundle(output_dir=BASE / "output", input_dir=BASE / "input")
    verification = {}
    verification["v1_1_score"] = {"score": result.score, "raw_value": result.to_dict()}
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
