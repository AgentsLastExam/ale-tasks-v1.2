"""Run the release's native Ardour and deterministic audio evaluation in ALE."""
import json
import subprocess
import tempfile
from pathlib import Path

from ale_verify import CheckResult, Verification

OUTPUT = Path('/home/user/project_migration/celeste_symphonic_suite/output')
BASELINE = Path('assets/baseline/project/project.ardour').resolve()
REFERENCES = Path('assets/reference/stems').resolve()


def main():
    verification = Verification()
    with tempfile.TemporaryDirectory(prefix='ardour-migration-eval-') as temp:
        evidence = Path(temp)
        # The release's runtime wrapper supplies its native plugin and
        # batch-export libraries. The verifier uses the same scientific
        # package versions under the ALE image's Python 3.12.
        command = [
            'ale-migration-env', 'python3', 'scripts/evaluate_remote.py',
            '--output', str(OUTPUT), '--baseline', str(BASELINE),
            '--references', str(REFERENCES), '--evidence', str(evidence),
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=7200)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError('Native migration evaluator exceeded its 7200 second budget') from exc
        if result.returncode:
            raise RuntimeError(f'Native migration evaluator failed: {result.stderr[-2000:]}')
        assessment = json.loads((evidence / 'assessment.json').read_text())
        if assessment.get('infrastructure_error'):
            raise RuntimeError(assessment['infrastructure_error'])
        if not assessment['gate_passed']:
            verification.check('ardour_overview', CheckResult(0.0))
            try:
                check = CheckResult(0.0, raw_value=assessment)
            except ValueError as exc:
                # Project names and other candidate-controlled diagnostics can
                # exceed ALE's raw-value limit; the release still scores zero.
                if not str(exc).startswith('raw_value exceeds '):
                    raise
                check = CheckResult(0.0, raw_value={
                    'gate_passed': False, 'diagnostics_truncated': True,
                })
            verification.check('v1_1_score', check)
        else:
            verdict = verification.judge(
                'llm', 'ardour_overview',
                prompt=('Does this screenshot show Ardour with music tracks and plugin assignments '
                        'visible? Do not require a particular theme, layout or instrument.'),
                files=[str(OUTPUT / 'overview.png')],
                rubric={'YES': {'score': 1.0, 'description': 'Tracks and plugin assignments are visible.'},
                        'NO': {'score': 0.0, 'description': 'Tracks or plugin assignments are not visible.'}},
            )
            score = json.loads((evidence / 'scored.json').read_text())['weighted_score'] if verdict else 0.0
            verification.check('v1_1_score', CheckResult(score))
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()


if __name__ == '__main__':
    main()
