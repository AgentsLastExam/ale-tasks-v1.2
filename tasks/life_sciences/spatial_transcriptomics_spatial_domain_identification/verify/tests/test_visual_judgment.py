"""Check the ALE response against the unchanged release visual validator."""

import importlib.util
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

VERIFY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VERIFY))
from visual_judgment import decode_visual_judgment

sklearn = types.ModuleType('sklearn')
metrics = types.ModuleType('sklearn.metrics')
metrics.adjusted_rand_score = lambda *args: None
metrics.normalized_mutual_info_score = lambda *args: None
evaluation = types.ModuleType('tasks.utils.evaluation')
evaluation.JudgeInfrastructureError = type('JudgeInfrastructureError', (RuntimeError,), {})
evaluation.llm_vision_json_judge_sync = None
evaluation.resolve_llm_judge_model = lambda **kwargs: 'test judge'
modules = {'sklearn': sklearn, 'sklearn.metrics': metrics, 'tasks': types.ModuleType('tasks'),
           'tasks.utils': types.ModuleType('tasks.utils'), 'tasks.utils.evaluation': evaluation}
with patch.dict(sys.modules, modules):
    spec = importlib.util.spec_from_file_location('_spatial_original_under_test', VERIFY / 'score_spatial_domains.py')
    original = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = original
    spec.loader.exec_module(original)

LABELS = ['0', '1', '2', '3', '4', '5', '6']
CHECKS = original.VISUAL_CHECKS


def answer():
    return {'reason': 'Compared each label after aligning the clouds.',
            'label_matches': {label: True for label in LABELS},
            **{key: True for key in CHECKS}}


def release_result(payload, score):
    decoded = decode_visual_judgment(score, json.dumps(payload), LABELS, CHECKS)
    with (patch.object(original, '_render_umap_reference', return_value=b'reference'),
          patch.object(original, '_render_umap_orientations', return_value=b'orientations'),
          patch.object(original, 'llm_vision_json_judge_sync', return_value=decoded)):
        return original._verify_umap_semantics(b'candidate', [(0, 0), (1, 1)], LABELS)


class VisualJudgmentTest(unittest.TestCase):
    def test_release_accepts_complete_positive_and_negative_checks(self):
        positive = answer()
        self.assertTrue(release_result(positive, 1)['passed'])
        for label in LABELS:
            negative = answer()
            negative['label_matches'][label] = False
            negative['label_associations'] = False
            result = release_result(negative, 0)
            self.assertFalse(result['passed'])
            self.assertFalse(result['checks']['label_matches'][label])
        for check in ('umap_panel', 'geometry', 'domain_distributions'):
            negative = answer()
            negative[check] = False
            self.assertFalse(release_result(negative, 0)['passed'])

    def test_incomplete_or_inconsistent_responses_are_rejected(self):
        examples = []
        missing_label = answer()
        del missing_label['label_matches']['3']
        examples.append((0, json.dumps(missing_label)))
        wrong_type = answer()
        wrong_type['label_matches']['3'] = 1
        examples.append((1, json.dumps(wrong_type)))
        contradiction = answer()
        contradiction['label_matches']['3'] = False
        examples.append((0, json.dumps(contradiction)))
        missing_reason = answer()
        missing_reason['reason'] = ' '
        examples.append((1, json.dumps(missing_reason)))
        examples.append((0, json.dumps(answer())))
        examples.append((1, json.dumps(answer())[:-1]))
        for score, response in examples:
            with self.subTest(response=response), self.assertRaises(RuntimeError):
                decode_visual_judgment(score, response, LABELS, CHECKS)


if __name__ == '__main__':
    unittest.main()
