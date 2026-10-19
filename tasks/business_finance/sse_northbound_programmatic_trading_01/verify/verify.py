"""Evaluate SSE research answers using the unchanged v1.1 scorer."""

import json
from pathlib import Path

from ale_verify import CheckResult, Verification
from score_research_answers import score_submission

BASE = Path("/home/user/sse_northbound_programmatic_trading_01/base")
OUTPUT = BASE / "output/research_answers.json"
MANIFEST = BASE / "input/document_manifest.json"
REFERENCE = Path("assets")


def read_json(path: Path):
    return json.loads(path.read_bytes().decode("utf-8", errors="replace"))


def main() -> None:
    verification = Verification()
    if not OUTPUT.exists():
        verification.check("v1_1_score", CheckResult(0.0))
    else:
        required = (REFERENCE / "answer_key.json", REFERENCE / "evaluator_documents.json", MANIFEST)
        missing = [str(path) for path in required if not path.exists()]
        if missing:
            raise RuntimeError(f"missing evaluator inputs: {', '.join(missing)}")
        result = score_submission(
            submission_payload=read_json(OUTPUT),
            answer_key=read_json(required[0]),
            evaluator_documents=read_json(required[1]),
            document_manifest=read_json(MANIFEST),
        )
        verification.check("v1_1_score", CheckResult(float(result.get("score", 0.0))))
        for key, detail in result.get("question_scores", {}).items():
            verification.stat(key, detail["score"])
    verification.aggregate("overall", inputs=["v1_1_score"])
    verification.write()


if __name__ == "__main__":
    main()
