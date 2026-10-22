import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest
from ale_verify import _llm
from PIL import Image


VERIFY_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VERIFY_DIR))
spec = importlib.util.spec_from_file_location('skeletal_verify', VERIFY_DIR / 'verify.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class Judge:
    def __init__(self):
        self.calls = []

    def judge(self, kind, name, **kwargs):
        self.calls.append((kind, name, kwargs))
        return {'choice': ('YES', 'NO', 'YES')[len(self.calls) - 1], 'reasoning': 'Test'}


def test_unconfigured_judge_uses_original_machine_mean(tmp_path, monkeypatch):
    hard = {'video_match_score': 0.2, 'replay_consistency_score': 0.5, 'minimal_skeleton_score': 0.8}
    judge = Judge()
    monkeypatch.setattr(module, "ale_judge", judge.judge)
    result = {}
    monkeypatch.delenv('ALE_VERIFY_CONFIG_PATH', raising=False)
    value, returned, failed = module.visual_score(result, hard, [])
    assert value == pytest.approx(0.5) and returned is result and not failed
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'llm': {'api_key_env': 'SKELETAL_TEST_JUDGE_KEY'}}))
    monkeypatch.setenv('ALE_VERIFY_CONFIG_PATH', str(config))
    monkeypatch.delenv('SKELETAL_TEST_JUDGE_KEY', raising=False)
    value, returned, failed = module.visual_score(result, hard, [])
    assert value == pytest.approx(0.5) and returned is result and not failed
    assert not judge.calls
    assert module.compute_final_score(validity_gate=True, **hard, vlm_score=0.5) == pytest.approx(0.485)


def test_configured_judge_uses_three_answers(tmp_path, monkeypatch):
    hard = {'video_match_score': 0.2, 'replay_consistency_score': 0.5, 'minimal_skeleton_score': 0.8}
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'llm': {'api_key_env': 'SKELETAL_TEST_JUDGE_KEY'}}))
    monkeypatch.setenv('ALE_VERIFY_CONFIG_PATH', str(config))
    monkeypatch.setenv('SKELETAL_TEST_JUDGE_KEY', 'test')
    judge = Judge()
    monkeypatch.setattr(module, "ale_judge", judge.judge)
    result = {}
    value, returned, failed = module.visual_score(result, hard, ['sheet.png'])
    assert value == pytest.approx(2 / 3) and returned is result and not failed
    assert [call[1] for call in judge.calls] == ['visual_question_1', 'visual_question_2', 'visual_question_3']
    assert all(call[2]['files'] == ['sheet.png'] for call in judge.calls)


def test_ale_judge_protocol_with_fake_provider(tmp_path, monkeypatch):
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'llm': {
        'model': 'gpt-test', 'reasoning_effort': 'high',
        'base_url': 'https://api.openai.com', 'api_key_env': 'SKELETAL_TEST_JUDGE_KEY',
    }}))
    monkeypatch.setenv('ALE_VERIFY_CONFIG_PATH', str(config))
    monkeypatch.setenv('SKELETAL_TEST_JUDGE_KEY', 'test-only')
    monkeypatch.setenv('ALE_LLM_JUDGE_LOG_PATH', str(tmp_path / 'llm-judge.jsonl'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'verdict.json'))
    images = []
    for index in range(4):
        image = tmp_path / f'{index}.png'
        Image.new('RGB', (2, 2), color=(index, index, index)).save(image)
        images.append(str(image))
    answers = iter(('YES', 'NO', 'YES'))
    requests = []

    def fake_urlopen(request, timeout):
        payload = json.loads(request.data)
        text = json.dumps(payload['input'])
        assert 'Respond with ONLY YES or NO.' not in text
        assert 'Choose YES or NO.' in text
        assert text.count('input_image') == 4
        requests.append(payload)
        return io.BytesIO(json.dumps({'output_text': json.dumps({
            'choice': next(answers), 'reasoning': 'Test-only fake provider.'
        })}).encode())

    monkeypatch.setattr(_llm.urllib.request, 'urlopen', fake_urlopen)
    verification = {}
    hard = {'video_match_score': 0.2, 'replay_consistency_score': 0.5, 'minimal_skeleton_score': 0.8}
    value, returned, failed = module.visual_score(verification, hard, images)
    assert value == pytest.approx(2 / 3) and returned is verification and not failed
    assert len(requests) == 3
    events = [json.loads(line) for line in (tmp_path / 'llm-judge.jsonl').read_text().splitlines()]
    assert [e['response']['choice'] for e in events if e['event'] == 'completed'] == ['YES', 'NO', 'YES']



@pytest.mark.parametrize('fail_on_question', [1, 2, 3])
def test_failed_real_ale_judge_finishes_with_machine_fallback(tmp_path, monkeypatch, fail_on_question):
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'llm': {
        'model': 'gpt-test', 'reasoning_effort': 'high',
        'base_url': 'https://api.openai.com', 'api_key_env': 'SKELETAL_TEST_JUDGE_KEY',
    }}))
    monkeypatch.setenv('ALE_VERIFY_CONFIG_PATH', str(config))
    monkeypatch.setenv('SKELETAL_TEST_JUDGE_KEY', 'test-only')
    monkeypatch.setenv('ALE_LLM_JUDGE_LOG_PATH', str(tmp_path / 'llm-judge.jsonl'))
    monkeypatch.setenv('ALE_VERDICT_PATH', str(tmp_path / 'verdict.json'))
    image = tmp_path / 'sheet.png'
    Image.new('RGB', (2, 2)).save(image)
    requests = []

    def fake_urlopen(request, timeout):
        requests.append(request)
        if len(requests) >= fail_on_question:
            raise OSError('test-only provider outage')
        return io.BytesIO(json.dumps({'output_text': json.dumps({
            'choice': 'YES', 'reasoning': 'Test-only fake provider.'
        })}).encode())

    monkeypatch.setattr(_llm.urllib.request, 'urlopen', fake_urlopen)
    monkeypatch.setattr(_llm.time, 'sleep', lambda _: None)
    original = {}
    hard = {'video_match_score': 0.2, 'replay_consistency_score': 0.5, 'minimal_skeleton_score': 0.8}
    visual, verification, failed = module.visual_score(original, hard, [str(image)] * 4)
    assert failed and verification is not original
    assert visual == pytest.approx(0.5)
    value = module.compute_final_score(validity_gate=True, **hard, vlm_score=visual)
    module.write_score(verification, value, failed)
    verdict = json.loads((tmp_path / 'verdict.json').read_text())
    assert 'fallback' in verdict['v1_1_score']['diagnostic']
    assert verdict['overall'] == 0.49
    events = [json.loads(line) for line in (tmp_path / 'llm-judge.jsonl').read_text().splitlines()]
    assert events[-1]['event'] == 'failed'
