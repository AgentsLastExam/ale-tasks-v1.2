"""Compare each submitted floor with the corresponding v1.1 reference frame."""
from pathlib import Path

from ale_verify import CheckResult, Verification

OUTPUT = Path(r'C:\Users\User\mota_exploration\mota_24_ez\output')
REFERENCES = Path('assets/reference').resolve()
RUBRIC = {
    'NO': {'score': 0.0, 'description': 'The player has not reached the reference state.'},
    'YES': {'score': 1.0, 'description': 'The player has reached the reference state.'},
}


def main():
    verification = Verification()
    # v1.1 scores matching filenames only and divides by every file in the
    # reference directory, so a missing floor contributes zero.
    try:
        references = {path.name: path for path in REFERENCES.iterdir()}
        submissions = {path.name: path for path in OUTPUT.iterdir()} if OUTPUT.is_dir() else {}
    except OSError:
        # v1.1 catches directory enumeration errors at the task boundary.
        references = {}
        submissions = {}
    score = 0.0
    for name, reference in sorted(references.items()):
        submission = submissions.get(name)
        floor = reference.stem
        criterion = f'floor_{floor}'
        if submission is None or not submission.is_file() or not reference.is_file():
            verification.check(criterion, CheckResult(0.0))
            continue
        prompt = f'''You are evaluating a game screenshot.

Compare these two images:
1. First image: A screenshot from the agent's playthrough
2. Second image: A reference screenshot showing the correct state (floor {floor})

Question: Does the first image show that the player has successfully reached the same state as the reference image for floor {floor}?

Please analyze:
- Is the player on the same floor number?

Choose YES or NO.'''
        score += verification.judge(
            'llm', criterion, prompt=prompt,
            files=[str(submission), str(reference)], rubric=RUBRIC,
        ) / len(references)
    verification.check('v1_1_score', CheckResult(score))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
