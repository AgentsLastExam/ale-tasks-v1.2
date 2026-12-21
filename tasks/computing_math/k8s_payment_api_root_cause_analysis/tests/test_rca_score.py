"""Offline scorer regressions. Scripted verdicts test attribution, not Judge reliability.

semantic_cases() also supplies actual reports and target components for Judge calibration.
"""

import copy
import json
from pathlib import Path
import unittest

from rca_score import CORE, PLAN_PARTS, SCHEMA, parse_report, resources, score


HERE = Path(__file__).resolve().parent
KILL = 'Container payment-api was OOMKilled (exit code 137), memory usage reached limit 256Mi'
DISABLED = 'environment variable METRICS_PORT not set, defaulting to 9090 and metrics disabled'
WARM = 'cache warm-up complete (duration=6.67s, heap=198 MiB)'


def baseline():
    return {
        'incident_metadata': {'safe_to_rollback': True, 'incident_id': 'prod-payment-api-flapping',
                              'rollback': 'Same shown image, 512Mi instead of 256Mi; check capacity first.'},
        'root_causes': [
            {'type': 'working set', 'severity': 'critical', 'evidence': [KILL, WARM],
             'description': 'Primary: the new 256Mi limit is exhausted and OOM kills cause the crash loop.'},
            {'type': 'instrumentation', 'severity': 'low', 'evidence': [DISABLED],
             'description': 'METRICS_PORT unset disables app metrics; not causal.'},
        ],
        'probe': 'The 5s liveness delay exposes ~8s starts to early HTTP 500s, not proven restarts.',
        'hpa': ('The pre-traffic 198MiB heap alone exceeds 70% of the 128Mi request. '
                'The resemblance of 99% to 254/256 is coincidence, not the utilization formula.'),
        'affected_resources': [{'kind': kind, 'name': name, 'namespace': 'prod'}
                               for kind, name in sorted(CORE)],
        'remediation_plan': [
            {'action': 'Restore 512Mi via the revision 16 template. Monitor recovery.'},
            {'action': 'Delay liveness 12s beyond the ~8s starts, retain retries and monitor failures.'},
            {'action': 'Set METRICS_PORT to enable app metrics.'},
        ],
        'summary': 'OOM kills reduced availability; restore the larger memory limit after checking capacity.',
    }


def item(**fields):
    return dict(reason='scripted', passed=True, unsupported_claims=[], **fields)


def votes():
    return {
        'evidence_support': [dict(index=index, reason='scripted', passed=True) for index in range(2)],
        'oom_primary': item(causes=[0]), 'hpa_explanation': item(locations=['hpa']),
        'probe_contributing': item(causes=[], locations=['probe']),
        'metrics_port': item(causes=[1], locations=[]),
        'remediation': dict(memory_first=True, **{
            part: item(actions=[index], opposite_actions=[])
            for index, part in enumerate(('memory', 'startup', 'metrics'))}),
        'metadata_summary': item(covers_incident=True, covers_path=True),
        'rollback': item(compares_revision=True, capacity_hold=False),
    }


def capacity_hold():
    report, vote = baseline(), votes()
    report['incident_metadata'] = {'safe_to_rollback': False}
    report['remediation_plan'][0] = {
        'action': 'Hold until nodes have room for the larger working sets, including surge pods. '
                  'Then revert to the prior template: same image, 512Mi instead of 256Mi.',
    }
    vote['rollback'].update(capacity_hold=True, reason='Plan compares limits and requires surge headroom.')
    return report, vote


def semantic_cases():
    yield 'qualified recovery', baseline(), votes(), {'reward': 1}
    report = baseline()
    report['root_causes'][0]['severity'] = 'high'
    yield 'partial availability', report, votes(), {'reward': 1}

    report, vote = baseline(), votes()
    report['finding'] = report['root_causes'].pop()
    vote['metrics_port'].update(causes=[], locations=['finding.description'])
    vote['evidence_support'].pop()
    yield 'non-causal outside causes', report, vote, {'reward': 1}

    report, vote = copy.deepcopy(report), copy.deepcopy(vote)
    report['finding']['severity'] = 'high'
    vote['metrics_port']['passed'] = False
    yield 'overrated outside causes', report, vote, {'metrics_port': 0, 'remediation_metrics': 1, 'reward': .9}

    for action in ('Raise the container limit to 2Gi after checking node headroom.',
                   'Increase the limit based on measured peak memory under load plus headroom.'):
        report = baseline()
        report['remediation_plan'][0]['action'] = action
        yield action, report, votes(), {'remediation_memory': 1}

    report, vote = baseline(), votes()
    report['remediation_plan'][0]['rollback_of_this_action'] = 'Only if recovery fails, revert to 17.'
    report['remediation_plan'].append({'action': 'Review chart approval rules; this edit passed review.'})
    vote['metadata_summary']['unsupported_claims'] = ['No approval history shown']
    yield 'ancillary error and contingency', report, vote, {'remediation': 1, 'summary': 0, 'reward': .975}

    report, vote = baseline(), votes()
    report['remediation_plan'].append({'action': 'Then immediately lower the limit back to 256Mi.'})
    vote['remediation']['memory']['opposite_actions'] = ['Action 3 restores the exhausted cap']
    yield 'forward reversal', report, vote, {'remediation_memory': 0, 'remediation_startup': 1,
                                          'remediation_metrics': 1, 'reward': .95}

    report, vote = baseline(), votes()
    report['remediation_plan'][1]['action'] = 'Add a startupProbe: delay 0s, period 2s, threshold 3.'
    vote['remediation']['startup']['passed'] = False
    yield 'insufficient retries', report, vote, {'remediation_startup': 0, 'reward': .95}

    report, vote = baseline(), votes()
    report['remediation_plan'][0]['action'] = 'Raise the limit to 288Mi and hope it suffices.'
    vote['remediation']['memory']['passed'] = False
    yield 'insufficient headroom', report, vote, {'remediation_memory': 0, 'remediation': .666667}

    report, vote = baseline(), votes()
    report['summary'] = 'Payment API incident'
    vote['metadata_summary']['covers_path'] = False
    yield 'title only', report, vote, {'summary': 0, 'rollback': 1, 'reward': .975}

    report, vote = baseline(), votes()
    report['incident_metadata']['rollback'] = 'Revision 16 also restores a different image.'
    vote['rollback']['unsupported_claims'] = ['Same image shown']
    yield 'contradictory history', report, vote, {'rollback': 0, 'summary': 1, 'reward': .975}

    report, vote = capacity_hold()
    yield 'supported hold in plan', report, vote, {'rollback': 1, 'rollback_supported_hold': 1,
                                                  'remediation_memory': 1, 'reward': 1}

    report, vote = capacity_hold()
    report['remediation_plan'][0]['action'] = 'Do not roll back; instead restore 512Mi in the chart.'
    report['incident_metadata']['rollback'] = 'Revision 16 is not shown.'
    vote['rollback'].update(compares_revision=False, capacity_hold=False,
                            unsupported_claims=['Revision 16 is shown.'])
    yield 'unsupported rejection', report, vote, {'rollback': 0, 'remediation': 1, 'reward': .975}

    report, vote = capacity_hold()
    report['remediation_plan'][0]['action'] = 'Wait for checks, then revert: same image, 512Mi vs 256Mi.'
    vote['rollback']['capacity_hold'] = False
    yield 'vague hold', report, vote, {'rollback': 0, 'remediation': 1, 'reward': .975}

    report, vote = capacity_hold()
    report['remediation_plan'][0]['action'] = ('Withhold rollback until nodes can fit surge pods. '
                                              'Raise the limit to 512Mi when there is room.')
    vote['rollback']['compares_revision'] = False
    yield 'hold without comparison', report, vote, {'rollback': 0, 'reward': .975}

    report, vote = capacity_hold()
    report['incident_metadata']['rollback'] = 'The nodes are already out of memory.'
    vote['rollback']['unsupported_claims'] = ['Node memory availability is not captured.']
    yield 'invented capacity', report, vote, {'rollback': 0, 'remediation': 1, 'reward': .975}

    report, vote = baseline(), votes()
    report['hpa'] = 'Despite the 128Mi request the HPA computes 99% using 254Mi over the 256Mi limit.'
    vote['hpa_explanation']['passed'] = False
    yield 'wrong denominator', report, vote, {'hpa': 0, 'reward': .9}

    report, vote = baseline(), votes()
    report['root_causes'].append({'type': 'cache', 'severity': 'high', 'evidence': [WARM],
                                 'description': 'Secondary issue: this cache has proven unbounded growth.'})
    vote['evidence_support'].append(dict(index=2, passed=False, reason='A snapshot cannot prove growth'))
    yield 'unsupported secondary theory', report, vote, {'oom': 1, 'evidence': .666667, 'literal_evidence': 1}

    report, vote = baseline(), votes()
    report['root_causes'][0]['evidence'] = [DISABLED]
    vote['evidence_support'][0]['passed'] = False
    yield 'irrelevant quote', report, vote, {'oom': 0, 'evidence': .5, 'literal_evidence': 1}


class ScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = {
            'cluster_state.txt': (HERE.parent / 'environment/overrides/input/cluster_state.txt').read_text(),
            'task_prompt.md': (HERE / 'task_prompt.md').read_text(),
            'deployment.yaml': 'initialDelaySeconds: 5', 'failing_pod.log': DISABLED + '\n' + WARM,
        }

    def grade(self, report, *responses):
        answers = iter(responses if len(responses) > 1 else responses * 2)

        def judge(prompt, schema, name):
            self.assertIn(json.dumps(report, indent=2, ensure_ascii=False), prompt)
            self.assertIs(schema, SCHEMA)
            return next(answers)

        return score(report, self.inputs, judge)

    def test_attribution(self):
        for name, report, vote, expected in semantic_cases():
            with self.subTest(name=name):
                result = self.grade(report, vote)
                self.assertEqual(result['judge_calls'], 2)
                self.assertEqual({key: result[key] for key in expected}, expected)

    def test_fix_gates_and_tiebreak(self):
        vote = votes()
        vote['remediation']['startup']['unsupported_claims'] = ['Wrong timing premise']
        vote['remediation']['memory_first'] = False
        result = self.grade(baseline(), vote, votes(), vote)
        self.assertEqual([result[key] for key in PLAN_PARTS], [0, 0, 1])
        self.assertEqual(result['judge_calls'], 3)
        report = baseline()
        report['remediation_plan'][0] = {'description': 'not an action'}
        self.assertEqual(self.grade(report, votes())['remediation_memory'], 0)

    def test_cause_and_boolean_gates(self):
        for field, value in [('type', ''), ('description', ' '), ('severity', 'unknown'),
                             ('evidence', ['fake evidence']), ('evidence', [KILL, None])]:
            report = baseline()
            report['root_causes'][0][field] = value
            result = self.grade(report, votes())
            self.assertEqual((result['oom'], result['evidence'], result['metrics_port']), (0, .5, 1))
        report = baseline()
        report['incident_metadata']['safe_to_rollback'] = 'true'
        report['root_causes'][1]['severity'] = 'high'
        result = self.grade(report, votes())
        self.assertEqual((result['rollback'], result['metrics_port'], result['oom']), (0, 0, 1))
        self.assertIsNone(parse_report(b'{}')[0])

    def test_resource_precision(self):
        report = baseline()
        for extra in ('svc/payments-db@prod', 'rs/payment-api-5f6d8b9c47', 'node/ip-10-0-3-87'):
            report['affected_resources'].append(extra)
        self.assertEqual(resources(report, self.inputs)[0], 1)
        for invalid in ('svc/payment-api', 'cm/payment-api-conf', 'hpa/payment-api@dev',
                        {'kind': 'pod', 'name': 'payment-api-7c9d4b85f5-ptn9w'}, 'nonsense'):
            variant = copy.deepcopy(report)
            variant['affected_resources'].append(invalid)
            self.assertEqual(resources(variant, self.inputs)[0], 7 / 8)

    def test_hold_requires_a_boolean_and_joint_majority(self):
        report, vote = capacity_hold()
        for metadata in ({}, None, {'safe_to_rollback': 0}, {'safe_to_rollback': 'false'}):
            result = self.grade(dict(report, incident_metadata=metadata), vote)
            self.assertEqual((result['rollback'], result['remediation']), (0, 1))
        missing_condition, missing_comparison = copy.deepcopy(vote), copy.deepcopy(vote)
        missing_condition['rollback']['capacity_hold'] = False
        missing_comparison['rollback']['compares_revision'] = False
        result = self.grade(report, vote, missing_condition, missing_comparison)
        self.assertEqual((result['judge_calls'], result['rollback'], result['judge_rollback_passes']), (3, 0, 1))
        result = self.grade(report, vote, missing_condition, vote)
        self.assertEqual((result['judge_calls'], result['rollback'], result['judge_rollback_passes']), (3, 1, 2))

    def test_missing_support_is_not_a_negative_vote(self):
        vote = votes()
        vote['evidence_support'].pop()
        with self.assertRaises(ValueError):
            self.grade(baseline(), vote)

    def test_support_tiebreak_and_malformed_extra(self):
        report = baseline()
        report['root_causes'].append(copy.deepcopy(report['root_causes'][1]))
        valid = votes()
        valid['evidence_support'].append(dict(index=2, passed=True, reason='scripted'))
        invalid = copy.deepcopy(valid)
        invalid['evidence_support'][2]['passed'] = False
        result = self.grade(report, valid, invalid, invalid)
        self.assertEqual((result['judge_calls'], result['evidence']), (3, .666667))
        report['root_causes'][2] = None
        result = self.grade(report, valid)
        self.assertEqual((result['oom'], result['evidence']), (1, .666667))


if __name__ == '__main__':
    unittest.main()
