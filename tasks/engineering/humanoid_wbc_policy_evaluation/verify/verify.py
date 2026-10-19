"""Run the release structural, video and semantic evidence scoring gates."""
import json
import os
import sys
import types
from pathlib import Path

from ale_verify import CheckResult, Verification

# The original scorer imports a v1.1 judge at module load. Its deterministic
# gates remain byte-for-byte unchanged; ALE supplies the judge protocol below.
tasks = types.ModuleType('tasks')
utils = types.ModuleType('tasks.utils')
evaluation = types.ModuleType('tasks.utils.evaluation')
evaluation.llm_multimodal_binary_questions_sync = None
sys.modules.update({'tasks': tasks, 'tasks.utils': utils, 'tasks.utils.evaluation': evaluation})
import score_outputs as original

OUTPUT = Path('/home/user/humanoid_wbc_policy_evaluation/base/output')
REFERENCE = Path('assets/expected_verdicts.json')
RUBRIC = {
    'NO': {'score': 0, 'description': 'The decisive behaviors do not match.'},
    'YES': {'score': 1, 'description': 'The decisive behaviors match.'},
}


def main():
    verification = Verification()
    judge_index = 0

    def judge(*, prompt_context, questions, content, model, max_tokens, temperature):
        nonlocal judge_index
        if len(questions) != 1 or content:
            raise RuntimeError('Unexpected original evidence judge request')
        judge_index += 1
        # ALE requires a structured rubric response instead of bare YES/NO.
        context = prompt_context.replace('Respond with ONLY YES or NO.', 'Choose YES or NO.')
        score = verification.judge('llm', f'evidence_vote_{judge_index}',
                                   prompt=context + '\n\n' + questions[0], rubric=RUBRIC)
        return {'results': [{'result': 'YES' if score == 1 else 'NO'}]}

    # Three votes per case are part of the released score contract. The old
    # evaluator allowed an out-of-band override that ALE does not stage.
    os.environ['WBC_EVIDENCE_JUDGE_REPEATS'] = '3'
    original.llm_multimodal_binary_questions_sync = judge
    result = original.score_report(OUTPUT / 'policy_evaluation_report.json', REFERENCE, OUTPUT)
    # Keep the reward schema stable when an early structural or video gate
    # rejects a submission before the semantic judge is called.
    for index in range(judge_index + 1, 25):
        verification.check(f'evidence_vote_{index}', CheckResult(0.0))
    verification.check('v1_1_score', CheckResult(result.score, raw_value={'diagnostics': result.diagnostics}))
    # Individual judge votes are diagnostic criteria; only the original
    # majority-vote 70/30 score is an aggregate reward.
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
