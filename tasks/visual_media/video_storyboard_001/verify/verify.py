"""Apply the release scorer to one structured ALE Judge response."""
import asyncio
from pathlib import Path

from ale_verify import CheckResult, Verification
import v11_eval

ROOT = Path(r'C:\Users\User\video_storyboard_001\base')
verification = Verification()
judged = False


async def structured_judge(*, content, model, max_tokens, temperature):
    global judged
    judged = True

    def score(payload):
        result = v11_eval._normalize_judge_payload(payload)
        return CheckResult(result['score'], raw_value={
            'answers': result['answers'], 'correct': result['correct'],
        })

    return verification.judge_json('document_answers', prompt=content[0]['text'], score=score)


v11_eval.llm_multimodal_json = structured_judge
v11_eval.resolve_llm_judge_model = lambda **kwargs: None
try:
    storyboard = (ROOT / 'output' / 'storyboard.docx').read_bytes()
    questions = (ROOT / 'input' / 'video_storyboard_qa_set.docx').read_bytes()
except OSError:
    result = {'score': 0.0}
else:
    result = asyncio.run(v11_eval.score_storyboard_docx(
        storyboard_docx=storyboard, question_docx=questions,
    ))
if not judged:
    verification.check('document_answers', CheckResult(0))
verification.check('v1_1_score', CheckResult(float(result.get('score', 0.0))))
verification.aggregate('overall', inputs=['v1_1_score'])
verification.write()
