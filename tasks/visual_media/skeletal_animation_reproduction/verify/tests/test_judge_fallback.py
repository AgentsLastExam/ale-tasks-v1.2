import importlib.util
import json
import sys
from pathlib import Path

import pytest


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
        return (1.0, 0.0, 1.0)[len(self.calls) - 1]


def test_unconfigured_judge_uses_original_machine_mean(tmp_path, monkeypatch):
    hard = {'video_match_score': 0.2, 'replay_consistency_score': 0.5, 'minimal_skeleton_score': 0.8}
    judge = Judge()
    monkeypatch.delenv('ALE_VERIFY_CONFIG_PATH', raising=False)
    assert module.visual_score(judge, hard, []) == pytest.approx(0.5)
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'llm': {'api_key_env': 'SKELETAL_TEST_JUDGE_KEY'}}))
    monkeypatch.setenv('ALE_VERIFY_CONFIG_PATH', str(config))
    monkeypatch.delenv('SKELETAL_TEST_JUDGE_KEY', raising=False)
    assert module.visual_score(judge, hard, []) == pytest.approx(0.5)
    assert not judge.calls
    assert module.compute_final_score(validity_gate=True, **hard, vlm_score=0.5) == pytest.approx(0.485)


def test_configured_judge_uses_three_answers(tmp_path, monkeypatch):
    hard = {'video_match_score': 0.2, 'replay_consistency_score': 0.5, 'minimal_skeleton_score': 0.8}
    config = tmp_path / 'config.json'
    config.write_text(json.dumps({'llm': {'api_key_env': 'SKELETAL_TEST_JUDGE_KEY'}}))
    monkeypatch.setenv('ALE_VERIFY_CONFIG_PATH', str(config))
    monkeypatch.setenv('SKELETAL_TEST_JUDGE_KEY', 'test')
    judge = Judge()
    assert module.visual_score(judge, hard, ['sheet.png']) == pytest.approx(2 / 3)
    assert [call[1] for call in judge.calls] == ['visual_question_1', 'visual_question_2', 'visual_question_3']
    assert all(call[2]['files'] == ['sheet.png'] for call in judge.calls)
