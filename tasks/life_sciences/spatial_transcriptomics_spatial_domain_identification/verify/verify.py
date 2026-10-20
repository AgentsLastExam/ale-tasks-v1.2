"""Retain the v1.1 spatial scorer and route its visual judge through ALE."""
import sys
import tempfile
import types
from pathlib import Path

from ale_verify import CheckResult, Verification
from visual_judgment import decode_visual_judgment

# Only the transport changes. All candidate/reference checks, trusted renders,
# ARI/NMI scoring and visual-response validation are the original code.
tasks = types.ModuleType('tasks')
utils = types.ModuleType('tasks.utils')
evaluation = types.ModuleType('tasks.utils.evaluation')


class JudgeInfrastructureError(RuntimeError):
    pass


evaluation.JudgeInfrastructureError = JudgeInfrastructureError
evaluation.resolve_llm_judge_model = lambda **kwargs: 'ALE configured judge'
evaluation.llm_vision_json_judge_sync = None
sys.modules.update({'tasks': tasks, 'tasks.utils': utils, 'tasks.utils.evaluation': evaluation})
import score_spatial_domains as original

OUTPUT = Path('/home/user/spatial_transcriptomics_spatial_domain_identification/base/output')
REFERENCE = Path('assets')
RUBRIC = {
    'NO': {'score': 0, 'description': 'At least one required visual check fails.'},
    'YES': {'score': 1, 'description': 'All required visual checks pass.'},
}


def main():
    verification = Verification()
    judged = False

    def judge(*, prompt, image_bytes_list, model, max_tokens, temperature):
        nonlocal judged
        import json
        _, identities = prompt.rsplit('\nSubmitted label identities (data): ', 1)
        labels = json.loads(identities)
        # ALE exposes a rubric choice and reasoning rather than typed JSON.
        # Keep the exact labels in the original prompt, but encode the ordered
        # per-label decisions as booleans to fit the bounded reasoning field.
        adapted = prompt + (
            '\nReturn ALE\'s required choice and reasoning fields. Put the entire original '
            'JSON object inside the reasoning string, with no Markdown or prose outside it. '
            'Include the reason and all four boolean checks. For label_matches only, '
            'return an array of booleans in the exact order of the submitted label identities '
            'above, one comparison per label; compare each original identity in the images, '
            'including every character, and do not rename or merge labels. '
            'Summarize the evidence concisely and keep the JSON under '
            '1900 characters; never omit a label or a check. Choose YES exactly when all '
            'four boolean checks are true; otherwise choose NO. The choice and JSON must agree.'
        )
        with tempfile.TemporaryDirectory(prefix='spatial-judge-') as temp:
            paths = []
            for index, content in enumerate(image_bytes_list, 1):
                path = Path(temp) / f'image-{index}.png'
                path.write_bytes(content)
                paths.append(str(path))
            score = verification.judge('llm', 'visual_contract', prompt=adapted,
                                       files=paths, rubric=RUBRIC)
            judged = True
            # The SDK currently has no public typed-judge-response accessor.
            reasoning = verification._criteria['visual_contract'].reasoning
        return decode_visual_judgment(score, reasoning, labels, original.VISUAL_CHECKS)

    original.llm_vision_json_judge_sync = judge
    result = original.score_output_dir(OUTPUT, REFERENCE)
    # ALE requires a stable reward schema even if the original scorer rejects
    # malformed or missing files before reaching the visual judge.
    if not judged:
        verification.check('visual_contract', CheckResult(0.0, raw_value={'reason': result.reason}))
    verification.check('v1_1_score', CheckResult(result.score, raw_value=result.to_dict()))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
