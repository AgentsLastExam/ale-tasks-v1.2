"""Check that the original criterion can use ALE's distinct Judge protocol."""

import ast
import io
import json
import os
from pathlib import Path
import subprocess

import pytest

from ale_verify import Verification, _llm


VERIFY = Path(__file__).resolve().parents[1]
CRITERION = VERIFY / 'criterion.txt'
SOURCE_COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'
SOURCE_FILE = 'tasks/health_medicine/ltmle_targeted_bootstrap_simulation_study/report_check.py'


def test_scientific_criterion_matches_release():
    source_repo = os.environ.get('ALE_V11_SOURCE_REPO')
    if not source_repo:
        pytest.skip('set ALE_V11_SOURCE_REPO to check the frozen source criterion')
    source = subprocess.check_output(
        ['git', '-C', source_repo, 'show', f'{SOURCE_COMMIT}:{SOURCE_FILE}'], text=True
    )
    tree = ast.parse(source)
    assignment = next(
        node for node in tree.body
        if isinstance(node, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == 'CRITERION'
                for target in node.targets)
    )
    original = ast.literal_eval(assignment.value)
    scientific, separator, output_schema = original.partition(
        '\n\nReturn JSON with exactly these fields:'
    )
    assert separator and 'passed (boolean)' in output_schema
    evidence_instruction = (
        'In your reasoning, explain the verdict and quote a relevant passage or describe\n'
        'what is missing.'
    )
    assert CRITERION.read_text().strip() == scientific.strip() + '\n\n' + evidence_instruction


@pytest.mark.parametrize(('choice', 'score'), [('pass', 1.0), ('fail', 0.0)])
def test_ale_judge_request_and_score(monkeypatch, tmp_path, choice, score):
    config = tmp_path / 'judge.json'
    config.write_text(json.dumps({'llm': {
        'model': 'gpt-test', 'reasoning_effort': 'high',
        'base_url': 'https://api.openai.com', 'api_key_env': 'LTMLE_TEST_KEY',
    }}))
    evidence = tmp_path / 'report.txt'
    evidence.write_text('Finite Monte Carlo precision requires caution.\n')
    monkeypatch.setenv('ALE_VERIFY_CONFIG_PATH', str(config))
    monkeypatch.setenv('LTMLE_TEST_KEY', 'test-only')
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'verdict.json'))
    captured = []

    def fake_urlopen(request, timeout):
        captured.append(json.loads(request.data))
        response = {'output_text': json.dumps({'choice': choice, 'reasoning': 'Test verdict.'})}
        return io.BytesIO(json.dumps(response).encode())

    monkeypatch.setattr(_llm.urllib.request, 'urlopen', fake_urlopen)
    verification = Verification()
    actual = verification.judge(
        'llm', 'v1_1_score', prompt=CRITERION.read_text(), files=[str(evidence)],
        rubric={
            'fail': {'score': 0.0, 'description': 'The report fails the stated precision criterion.'},
            'pass': {'score': 1.0, 'description': 'The report passes the stated precision criterion.'},
        },
    )
    verification.aggregate('overall', inputs=['v1_1_score'])
    verification.write()
    assert actual == score
    assert len(captured) == 1
    request_prompt = captured[0]['input']
    assert '"choice":"fail|pass"' in request_prompt
    assert 'Return JSON with exactly these fields: passed' not in request_prompt
    assert evidence.read_text().strip() in request_prompt
    record = json.loads((tmp_path / 'verification.json').read_text())
    assert record['criteria'][0]['score'] == score
    assert record['judge_invocations'][0]['status'] == 'completed'
