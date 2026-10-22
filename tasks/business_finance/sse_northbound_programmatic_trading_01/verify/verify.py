"""Evaluate SSE research answers using the unchanged v1.1 scorer."""

import json
from pathlib import Path
from ale_verify import write
from score_research_answers import score_submission

BASE = Path("/home/user/sse_northbound_programmatic_trading_01/base")
OUTPUT = BASE / "output/research_answers.json"
MANIFEST = BASE / "input/document_manifest.json"
REFERENCE = Path("assets")


def read_json(path: Path):
    return json.loads(path.read_bytes().decode("utf-8", errors="replace"))


def main() -> None:
    verification = {}
    if not OUTPUT.exists():
        verification["v1_1_score"] = {"score": 0.0}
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
        verification["v1_1_score"] = {"score": float(result.get("score", 0.0))}
        for key, detail in result.get("question_scores", {}).items():
            verification.setdefault("measurements", {})[key] = detail["score"]
    verification["overall"] = verification["v1_1_score"]["score"]
    write(verification)


if __name__ == "__main__":
    main()
