"""Check the ALE response against the unchanged release visual validator."""

import importlib.util
import io
import json
import sys
import types
import unittest
from pathlib import Path
from unittest.mock import patch

VERIFY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(VERIFY))
from ale_verify import Verification, _llm
from ale_verify._io import sanitize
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
    transport = {**payload, 'label_matches': [payload['label_matches'][label] for label in LABELS]}
    decoded = decode_visual_judgment(score, json.dumps(transport), LABELS, CHECKS)
    with (patch.object(original, '_render_umap_reference', return_value=b'reference'),
          patch.object(original, '_render_umap_orientations', return_value=b'orientations'),
          patch.object(original, 'llm_vision_json_judge_sync', return_value=decoded)):
        return original._verify_umap_semantics(b'candidate', [(0, 0), (1, 1)], LABELS)


class VisualJudgmentTest(unittest.TestCase):
    def test_long_valid_labels_survive_bounded_transport(self):
        # The source scorer requires seven nonempty labels but imposes no length
        # bound. A valid structured answer can therefore exceed ALE's sanitized
        # reasoning limit even with a one-character explanation.
        labels = [f'{index}' + 'x' * 300 for index in range(7)]
        label_csv = 'barcode,predicted_label\n' + ''.join(
            f'cell{index},{label}\n' for index, label in enumerate(labels)
        )
        rows = original._parse_csv(label_csv, expected_header=original.LABEL_HEADER, label='labels')
        self.assertEqual({row['predicted_label'] for row in rows}, set(labels))
        payload = {'reason': 'x', 'label_matches': dict.fromkeys(labels, True),
                   **dict.fromkeys(CHECKS, True)}
        reasoning = json.dumps(payload)
        self.assertGreater(len(reasoning), 2000)
        with (patch.object(original, '_render_umap_reference', return_value=b'reference'),
              patch.object(original, '_render_umap_orientations', return_value=b'orientations'),
              patch.object(original, 'llm_vision_json_judge_sync', return_value=payload)):
            self.assertTrue(original._verify_umap_semantics(b'candidate', [(0, 0)] * 7, labels)['passed'])
        transport = {**payload, 'label_matches': [True] * len(labels)}
        response = sanitize(json.dumps(transport))
        self.assertEqual(decode_visual_judgment(1, response, labels, CHECKS), payload)

    def test_compact_long_label_response_through_sdk(self):
        labels = [f'{index}' + 'x' * 300 for index in range(7)]
        transport = {'reason': 'Compared all labels.', 'label_matches': [True] * 7,
                     **dict.fromkeys(CHECKS, True)}
        outer = json.dumps({'choice': 'YES', 'reasoning': json.dumps(transport)})

        class Response:
            def __enter__(self):
                return io.BytesIO(json.dumps({'output_text': outer}).encode())

            def __exit__(self, *_args):
                return None

        with unittest.mock.patch.dict('os.environ', {'JUDGE_KEY': 'test-secret'}), \
             unittest.mock.patch.object(_llm.urllib.request, 'urlopen', return_value=Response()), \
             unittest.mock.patch('ale_verify.load_config', return_value={'llm': {
                 'model': 'gpt-5-mini', 'reasoning_effort': 'medium',
                 'base_url': 'https://api.openai.com', 'api_key_env': 'JUDGE_KEY'}}), \
             unittest.mock.patch('ale_verify.Verification._persist'):
            verification = Verification()
            score = verification.judge('llm', 'visual_contract', prompt='Compare labels',
                                       rubric={'YES': {'score': 1, 'description': 'Pass'},
                                               'NO': {'score': 0, 'description': 'Fail'}})
        decoded = decode_visual_judgment(score, verification._criteria['visual_contract'].reasoning,
                                         labels, CHECKS)
        self.assertEqual(decoded['label_matches'], dict.fromkeys(labels, True))
        with (patch.object(original, '_render_umap_reference', return_value=b'reference'),
              patch.object(original, '_render_umap_orientations', return_value=b'orientations'),
              patch.object(original, 'llm_vision_json_judge_sync', return_value=decoded)):
            self.assertTrue(original._verify_umap_semantics(b'candidate', [(0, 0)] * 7, labels)['passed'])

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
        missing_label['label_matches'] = [True] * 6
        examples.append((0, json.dumps(missing_label)))
        wrong_type = answer()
        wrong_type['label_matches'] = [True] * 6 + [1]
        examples.append((1, json.dumps(wrong_type)))
        contradiction = answer()
        contradiction['label_matches'] = [True] * 6 + [False]
        examples.append((0, json.dumps(contradiction)))
        missing_reason = answer()
        missing_reason['label_matches'] = [True] * 7
        missing_reason['reason'] = ' '
        examples.append((1, json.dumps(missing_reason)))
        wrong_score = answer()
        wrong_score['label_matches'] = [True] * 7
        examples.append((0, json.dumps(wrong_score)))
        examples.append((1, json.dumps(wrong_score)[:-1]))
        for score, response in examples:
            with self.subTest(response=response), self.assertRaises(RuntimeError):
                decode_visual_judgment(score, response, LABELS, CHECKS)


if __name__ == '__main__':
    unittest.main()
