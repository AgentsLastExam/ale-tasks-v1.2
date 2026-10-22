"""Apply the release scorer to one structured ALE Judge response."""

import asyncio
from pathlib import Path
from ale_verify import judge as ale_judge, write
import v11_eval

ROOT = Path("C:\\Users\\User\\video_storyboard_001\\base")
verification = {}
judged = False


async def structured_judge(*, content, model, max_tokens, temperature):
    global judged
    judged = True
    payload = ale_judge("llm", "document_answers", prompt=content[0]["text"],
        output_schema={"type": "object"})
    assessed = v11_eval._normalize_judge_payload(payload)
    verification["document_answers"] = {
        "score": assessed["score"],
        "answers": assessed["answers"],
        "correct": assessed["correct"],
    }
    return payload


v11_eval.llm_multimodal_json = structured_judge
v11_eval.resolve_llm_judge_model = lambda **kwargs: None
try:
    storyboard = (ROOT / "output" / "storyboard.docx").read_bytes()
    questions = (ROOT / "input" / "video_storyboard_qa_set.docx").read_bytes()
except OSError:
    result = {"score": 0.0}
else:
    result = asyncio.run(
        v11_eval.score_storyboard_docx(storyboard_docx=storyboard, question_docx=questions)
    )
if not judged:
    verification["document_answers"] = {"score": 0}
verification["v1_1_score"] = {"score": float(result.get("score", 0.0))}
verification["overall"] = verification["v1_1_score"]["score"]
write(verification)
