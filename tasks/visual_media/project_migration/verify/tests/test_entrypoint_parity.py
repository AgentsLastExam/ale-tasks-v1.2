"""Compare release and ALE entrypoints using synthetic evaluator receipts.

This exercises scoring control flow and the real ALE judge protocol with a
fake provider. It does not run Ardour, a model, or a complete task episode.
"""

import ast
import asyncio
import base64
import importlib.util
import io
import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from ale_verify import _llm
from PIL import Image


TASK = Path(__file__).resolve().parents[2]
VERIFY = TASK / 'verify'
SOURCE_COMMIT = 'c53bb8d57a8cb456db207377a9901bcefb364ec1'


def load_migrated():
    spec = importlib.util.spec_from_file_location('project_migration_verify', VERIFY / 'verify.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_source_entrypoint():
    checkout = os.environ.get('ALE_V11_SOURCE_REPO')
    if not checkout:
        pytest.skip('set ALE_V11_SOURCE_REPO to the frozen v1.1 checkout')
    actual = subprocess.check_output(['git', '-C', checkout, 'rev-parse', 'HEAD'], text=True).strip()
    assert actual == SOURCE_COMMIT
    source = Path(checkout) / 'tasks/visual_media/project_migration'
    assert (source / 'scripts/evaluate_remote.py').read_bytes() == (
        VERIFY / 'scripts/evaluate_remote.py'
    ).read_bytes()
    tree = ast.parse((source / 'main.py').read_text())
    entrypoint = next(node for node in tree.body if isinstance(node, ast.AsyncFunctionDef)
                      and node.name == 'evaluate')
    entrypoint.decorator_list = []
    future = ast.ImportFrom(module='__future__', names=[ast.alias(name='annotations')], level=0)
    module = ast.fix_missing_locations(ast.Module(body=[future, entrypoint], type_ignores=[]))
    namespace = {'json': json, 'shlex': __import__('shlex')}
    exec(compile(module, str(source / 'main.py'), 'exec'), namespace)
    return namespace


class Context:
    def __init__(self, **kwargs):
        self.total_score = 0.0

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_args):
        return False

    def log_evaluation(self, **kwargs):
        pass

    def finalize(self):
        pass

    def add_score(self, score):
        self.total_score += score


@pytest.mark.parametrize('gate,choice,weighted,expected', [
    (False, 'YES', 0.62, 0.0),
    (True, 'NO', 0.62, 0.0),
    (True, 'YES', 0.0, 0.0),
    (True, 'YES', 0.62, 0.62),
    (True, 'YES', 1.0, 1.0),
])
def test_scoring_entrypoints_with_synthetic_receipts(
    tmp_path, monkeypatch, gate, choice, weighted, expected,
):
    source = load_source_entrypoint()
    verify = load_migrated()
    output = tmp_path / 'output'
    output.mkdir()
    image = output / 'overview.png'
    Image.new('RGB', (2, 2), color='white').save(image)
    assessment = {'gate_passed': gate}
    scored = {'weighted_score': weighted}
    source_judge_calls = []

    async def stage(meta, session, **kwargs):
        assert kwargs == {'evaluating': True}
        return '/synthetic', '/synthetic/software'

    async def run_evaluator(session, command, evidence):
        assert '--output' in command and evidence == '/synthetic/evidence'
        return {'return_code': 0}

    class Session:
        async def read_bytes(self, path):
            if path.endswith('/assessment.json'):
                return json.dumps(assessment).encode()
            if path.endswith('/scored.json'):
                return json.dumps(scored).encode()
            if path.endswith('/overview.png'):
                return image.read_bytes()
            raise AssertionError(path)

    async def source_judge(**kwargs):
        source_judge_calls.append(kwargs)
        return {'score': 1.0 if choice == 'YES' else 0.0}

    source.update(stage=stage, run_evaluator=run_evaluator, EvaluationContext=Context,
                  llm_vision_judge=source_judge)
    task = SimpleNamespace(metadata={'variant_name': 'celeste_symphonic_suite',
        'remote_output_dir': '/synthetic/output', 'reference_stems_dir': '/synthetic/stems'})
    original = asyncio.run(source['evaluate'](task, Session()))[0]

    def native_receipt(command, **kwargs):
        evidence = Path(command[command.index('--evidence') + 1])
        (evidence / 'assessment.json').write_text(json.dumps(assessment))
        (evidence / 'scored.json').write_text(json.dumps(scored))
        return SimpleNamespace(returncode=0, stderr='')

    requests = []

    def fake_urlopen(request, timeout):
        payload = json.loads(request.data)
        rendered = json.dumps(payload['input'])
        assert 'Does this screenshot show Ardour with music tracks and plugin assignments' in rendered
        assert 'Do not require a particular theme, layout or instrument.' in rendered
        assert rendered.count('input_image') == 1
        content = payload['input'][0]['content']
        attachment = next(item['image_url'] for item in content if item['type'] == 'input_image')
        assert base64.b64decode(attachment.partition(',')[2]) == image.read_bytes()
        requests.append(payload)
        response = {'choice': choice, 'reasoning': 'Synthetic provider verdict.'}
        return io.BytesIO(json.dumps({'output_text': json.dumps(response)}).encode())

    config = tmp_path / 'verify-config.json'
    config.write_text(json.dumps({'llm': {'model': 'gpt-test', 'reasoning_effort': 'high',
        'base_url': 'https://api.openai.com', 'api_key_env': 'PROJECT_TEST_JUDGE_KEY'}}))
    monkeypatch.setenv('PROJECT_TEST_JUDGE_KEY', 'synthetic')
    monkeypatch.setenv('ALE_VERIFY_CONFIG_PATH', str(config))
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    monkeypatch.setattr(verify, 'OUTPUT', output)
    monkeypatch.setattr(verify.subprocess, 'run', native_receipt)
    monkeypatch.setattr(_llm.urllib.request, 'urlopen', fake_urlopen)
    verify.main()

    migrated = json.loads((tmp_path / 'rewards.json').read_text())['rewards']['overall']
    record = json.loads((tmp_path / 'verification.json').read_text())
    assert original == migrated == expected
    assert len(source_judge_calls) == len(requests) == int(gate)
    assert len(record['judge_invocations']) == int(gate)
    if gate:
        assert source_judge_calls[0]['image_bytes'] == image.read_bytes()
        assert source_judge_calls[0]['prompt'].replace('Answer only YES or NO. ', '') in json.dumps(requests[0]['input'])


@pytest.mark.parametrize('returncode,assessment', [
    (1, {}),
    (0, {'infrastructure_error': 'synthetic native export failure'}),
])
def test_native_infrastructure_errors_remain_errors(tmp_path, monkeypatch, returncode, assessment):
    source = load_source_entrypoint()
    verify = load_migrated()

    async def stage(meta, session, **kwargs):
        return '/synthetic', '/synthetic/software'

    async def run_evaluator(session, command, evidence):
        return {'return_code': returncode}

    class Session:
        async def read_bytes(self, path):
            assert path.endswith('/assessment.json')
            return json.dumps(assessment).encode()

    class SourceInfrastructureError(RuntimeError):
        pass

    source.update(stage=stage, run_evaluator=run_evaluator,
                  JudgeInfrastructureError=SourceInfrastructureError)
    task = SimpleNamespace(metadata={'remote_output_dir': '/synthetic/output',
        'reference_stems_dir': '/synthetic/stems'})
    with pytest.raises(SourceInfrastructureError):
        asyncio.run(source['evaluate'](task, Session()))

    def native_receipt(command, **kwargs):
        evidence = Path(command[command.index('--evidence') + 1])
        (evidence / 'assessment.json').write_text(json.dumps(assessment))
        return SimpleNamespace(returncode=returncode, stderr='synthetic failure')

    monkeypatch.setattr(verify.subprocess, 'run', native_receipt)
    monkeypatch.setenv('ALE_VERIFICATION_PATH', str(tmp_path / 'verification.json'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'rewards.json'))
    with pytest.raises(RuntimeError):
        verify.main()
    assert not (tmp_path / 'rewards.json').exists()
