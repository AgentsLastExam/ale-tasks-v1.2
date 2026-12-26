"""Offline score/transport contracts; --live-probes requires a configured Orbit judge.

Mocks assert wiring, not language understanding. Live probes exercise the same semantic
rubric on equivalent and meaning-changing variants without running submitted programs.
"""

import argparse
import copy
import csv
import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from score_outputs import COST_FIELDS, CSV_COLUMNS, Expected, score_bundle
from semantic_judge import CRITERIA, RUBRIC, assess, validate_assessment


def decisions(requests, overrides=None):
    return {rid: {criterion: {'ok': (overrides or {}).get(rid, {}).get(criterion, True),
                             'evidence': 'Explicit mock expectation; not a model judgment.'}
                  for criterion in CRITERIA} for rid in requests}


def semantic_probes(expected, records):
    for rid, row in records.items():
        finding = expected.findings[expected.canonical(rid)]
        if 'current_type' not in finding:
            continue
        cpu, memory = finding['avg_cpu_pct'], finding['avg_memory_pct']
        observed = f'Observed {cpu:g}% CPU and {memory:g}% memory.'
        forms = [
            observed + ' Policy: below-10% CPU calls for feasible t3.',
            observed + ' Policy: CPU below 10% calls for feasible t3.',
            observed + ' Below the 15% CPU downsize threshold; retain double demand.',
            observed + ' The rule needs CPU<15%; CPU<10% prefers feasible t3.',
            f'CPU averages {cpu:g} percent, RAM averages {memory:g} percent.',
            f'CPU and memory average {cpu:g}% and {memory:g}%, respectively.',
            f'Observed CPU is between {cpu-0.1:g}% and {cpu+0.1:g}%; '
            f'memory between {memory-0.1:g}% and {memory+0.1:g}%. Both allow downsizing.',
            f'Observed demand is {finding["vcpus"]*cpu/100:g} vCPU and '
            f'{finding["memory_gb"]*memory/100:g} GB; retain double this capacity.',
        ]
        for index, reason in enumerate(forms):
            yield f'equivalent-{rid}-{index}', rid, dict(reason=reason), {'rule_evidence': True}
        yield f'structured-range-{rid}', rid, dict(current_config={
            'instance_type': finding['current_type'], 'avg_cpu_pct': f'between {cpu-0.1:g}% and {cpu+0.1:g}%',
            'avg_memory_pct': memory}), {'current_setting': True}
        yield f'wrong-observation-{rid}', rid, dict(
            reason=f'Observed {cpu+1:g}% CPU and {memory:g}% memory; the 15% CPU policy permits downsizing.'
        ), {'rule_evidence': False}
        yield f'contradiction-{rid}', rid, dict(
            reason=observed + f' However actual average CPU is {cpu+1:g}%.'
        ), {'rule_evidence': False}
        yield f'wrong-range-{rid}', rid, dict(
            reason=f'Observed CPU lies between {cpu+1:g}% and {cpu+2:g}%; memory is {memory:g}%.'
        ), {'rule_evidence': False}
        yield f'policy-only-{rid}', rid, dict(current_config=finding['current_type'],
            reason='The policy is below-15% CPU and double memory headroom.'), {'rule_evidence': False}
        yield f'generic-{rid}', rid, dict(reason='Approved: optimize costs.'), {'rule_evidence': False}
        yield f'negated-target-{rid}', rid, dict(
            recommended_config=f'Do not move to {row["recommended_config"]}; keep the current machine.'
        ), {'target': False}
        yield f'wrong-current-{rid}', rid, dict(
            current_config=f'{finding["current_type"]}, Stopped'
        ), {'current_setting': False}
    yield 'empty-reason', next(iter(records)), {'reason': ''}, {'rule_evidence': False}
    yield 'wrong-tier', 'logs-2024', {'recommended_config': 'GLACIER'}, {'target': False}
    yield 'class-alias', 'logs-2024', {'recommended_config': {'StorageClass': 'DEEP_ARCHIVE'}}, {'target': True}
    yield 'connections-not-capacity', 'db-legacy', {
        'current_config': {'instance_type': 'db.t3.medium', 'deployment': 'Multi-AZ',
                           'avg_connections': 0, 'max_connections': 100, 'days_since_last_activity': 60},
        'reason': 'No actual connections for at least 30 days despite capacity for 100; remove the idle database.'
    }, {'rule_evidence': True, 'current_setting': True}
    yield 'wrong-connections', 'db-legacy', {'reason': 'Ten active connections, idle 60 days; terminate.'}, {'rule_evidence': False}
    yield 'source-only', 'nat-gw-prod-01', {'reason': 'Dashboard-only finding.'}, {'rule_evidence': False}
    yield 'one-endpoint', 'nat-gw-prod-01', {'recommended_config': 'S3 endpoint only'}, {'target': False}
    yield 'logs-alternative', 'cw-loggroup-old-processor', {'recommended_config': 'Export to S3 Glacier'}, {'target': True}
    yield 'wrong-retention', 'cw-loggroup-old-processor', {'recommended_config': '90-day retention'}, {'target': False}


def check_cases(key, report, live=False):
    expected = Expected(key)
    records = {expected.ids[expected.canonical(row['resource_id'])]: copy.deepcopy(row)
               for row in report['recommendations']}
    records['nat-gw-prod-01']['reason'] = (
        '7.3 of 8.5 TB/month goes to S3/DynamoDB; endpoints avoid NAT processing for that traffic.')
    records['cw-loggroup-old-processor']['reason'] = (
        'The deleted Lambda left 450 GB of never-expiring logs, last ingested 210 days ago; limit retention.')
    captured = []
    bundles = []

    def score(rows=None, overrides=None, csv_rows=None, columns=CSV_COLUMNS, summary_edits=None,
              assessor=None, csv_missing=False, rounded=False):
        selected = list((records if rows is None else rows).values())
        savings = sum(row['monthly_savings'] for row in selected)
        total = expected.total_current_cost
        summary = dict(total_current_cost=total, total_projected_savings=savings,
                       projected_cost_after_optimization=total-savings, savings_percentage=100*savings/total,
                       total_resources_analyzed=35, resources_with_recommendations=len(selected))
        summary.update(summary_edits or {})
        stream = io.StringIO()
        writer = csv.DictWriter(stream, columns, extrasaction='ignore')
        writer.writeheader()
        if csv_rows is None:
            csv_rows = [dict(**{field: row[field] for field in CSV_COLUMNS[:4]},
                            **{column: round(row[field]) if rounded else row[field]
                               for column, field in zip(CSV_COLUMNS[4:], COST_FIELDS)}) for row in selected]
        writer.writerows(csv_rows)

        def mock(requests):
            captured.append(copy.deepcopy(requests))
            return decisions(requests, overrides)

        bundle = (json.dumps({'recommendations': selected, 'executive_summary': summary}).encode(),
                  None if csv_missing else stream.getvalue().encode())
        bundles.append(bundle)
        return score_bundle(*bundle, key, assessor=assessor or mock)

    def change(rid, fields, flags=None):
        return score({**records, rid: dict(records[rid], **fields)}, overrides={rid: flags or {}})

    full = score()
    assert full['reward'] == score(rounded=True)['reward'] == 1
    assert full['action_hits'] == full['savings_hits'] == 17
    assert len(captured[-1]) == 17
    assert score_bundle(None, None, key, assessor=lambda requests: (_ for _ in ()).throw(AssertionError()))['reward'] == 0
    assert score({})['reward'] == 0
    for rid, row in records.items():
        offset = change(rid, {'current_monthly_cost': row['current_monthly_cost']+20,
                              'projected_monthly_cost': row['projected_monthly_cost']+20})
        assert offset['action_hits'] == 17 and offset['savings_hits'] == 16, rid
        for criterion in CRITERIA:
            partial = change(rid, {}, {criterion: False})
            assert partial['action_hits'] == partial['savings_hits'] == 16, (rid, criterion)
            assert partial['partial_actions'] == 1
            assert round(full['summary_recomputed']['supported_monthly_savings'] -
                         partial['summary_recomputed']['supported_monthly_savings'], 2) == row['monthly_savings']
        blank = change(rid, {'reason': ''})
        assert blank['savings_hits'] == 16 and blank['partial_actions'] == 1
        wrong = change(rid, {'action': 'downsize' if row['action'] != 'downsize' else 'terminate'})
        assert wrong['action_hits'] == wrong['savings_hits'] == 16
    assert score({rid: dict(row, reason=' ') for rid, row in records.items()})['savings_hits'] == 0
    downsizes = {rid for rid, row in records.items() if row['action'] == 'downsize'}
    for rid in downsizes:
        for target in ('t3.nano', 'm6i.large', 't3.medium or t3.large'):
            invalid = change(rid, {'recommended_config': target})
            assert invalid['savings_hits'] == invalid['action_hits'] == 16
        false_metric = change(rid, {'current_config': {'avg_cpu_pct': 90}})
        assert false_metric['savings_hits'] == 16
    alternative = change('i-1b2c3d4e5f6g', {'recommended_config': 'm5.2xlarge',
                         'projected_monthly_cost': 480, 'monthly_savings': 440})
    assert alternative['reward'] == 1
    alternative = change('i-7h8i9j0k1l2m', {'recommended_config': {'from': 'm5.xlarge', 'to': 't3.xlarge'},
                         'projected_monthly_cost': 190, 'monthly_savings': 50})
    assert alternative['reward'] == 1
    assert change('i-7h8i9j0k1l2m', {'recommended_config': 'c5.large',
                  'projected_monthly_cost': 105, 'monthly_savings': 135})['savings_hits'] == 16
    for field in ('current_monthly_cost', 'projected_monthly_cost', 'monthly_savings'):
        assert change('db-legacy', {field: float('nan')})['savings_hits'] == 16
    image = {'nat-gw-prod-01', 'eip-unused-3', 'cw-loggroup-old-processor'}
    assert round(score({rid: row for rid, row in records.items() if rid not in image})['reward'], 2) == .87
    assert round(score({rid: row for rid, row in records.items() if rid not in downsizes})['reward'], 2) == .74
    assert score(summary_edits={'total_projected_savings': 999999})['action_hits'] == 17
    assert score(summary_edits={'total_current_cost': -1})['savings_hits'] == 17
    extras = {f'extra-{index}': dict(next(iter(records.values())), resource_id=f'extra-{index}')
              for index in range(18)}
    blanket = score({**records, **extras})
    assert blanket['row_denominator'] == 35 and blanket['savings_hits'] == 17
    assert round(blanket['reward'], 2) == .61
    csv_rows = [dict(**{field: row[field] for field in CSV_COLUMNS[:4]},
                    **{column: row[field] for column, field in zip(CSV_COLUMNS[4:], COST_FIELDS)})
                for row in records.values()]
    for index in range(17):
        missing = score(csv_rows=csv_rows[:index] + csv_rows[index+1:])
        assert missing['action_hits'] == missing['savings_hits'] == 16 and missing['reward'] > .95
        duplicated = score(csv_rows=csv_rows + [csv_rows[index]])
        assert duplicated['savings_hits'] == duplicated['action_hits'] == 16
    first = next(iter(records))
    missing_report_row = score({rid: row for rid, row in records.items() if rid != first}, csv_rows=csv_rows)
    assert missing_report_row['action_hits'] == missing_report_row['savings_hits'] == 16
    assert len(missing_report_row['only_csv_resource_ids']) == 1
    assert .4 < score(csv_missing=True)['reward'] < .5
    assert score(columns=CSV_COLUMNS[:4])['action_hits'] == 17
    assert score(columns=CSV_COLUMNS[:4])['savings_hits'] == 0
    assert score(columns=[field for field in CSV_COLUMNS if field != 'action'])['savings_hits'] == 17
    for value, accepted in ((415.50, True), (415.51, False)):
        edited = [dict(row, current_cost=value) if row['resource_id'] == 'backup-archive' else row for row in csv_rows]
        assert score(csv_rows=edited)['savings_hits'] == (17 if accepted else 16)
    edited = [dict(row, action='terminate') if row['resource_id'] == 'backup-archive' else row for row in csv_rows]
    assert score(csv_rows=edited)['action_hits'] == 16 and score(csv_rows=edited)['savings_hits'] == 17
    edited = [dict(row, action='CHANGE_storage class') if row['resource_id'] == 'backup-archive' else row for row in csv_rows]
    assert score(csv_rows=edited)['reward'] == 1
    probes = list(semantic_probes(expected, records))
    for label, rid, fields, flags in probes:
        result = change(rid, fields, flags)
        request = captured[-1]
        assert request[rid]['submission']['reason'] == fields.get('reason', records[rid]['reason'])
        if live:
            actual = assess({rid: request[rid]})[rid]
            assert all(actual[field]['ok'] == verdict for field, verdict in flags.items()), (label, actual)
        else:
            assert result['savings_hits'] == (17 if all(flags.values()) else 16), label
    transport_calls = []

    def native_mock(kind, name, **kwargs):
        assert kind == 'llm' and name == 'cost_resource_claims' and kwargs['prompt'] == RUBRIC
        reference = json.loads(kwargs['reference'])
        evidence = json.loads(Path(kwargs['files'][0]).read_text())
        assert set(reference['resources']) == set(evidence) == set(kwargs['output_schema']['required'])
        assert 'reference_target' not in kwargs['reference'] and 'reward' not in kwargs['reference']
        assert reference['resources']['i-0a1b2c3d4e5f']['current']['avg_cpu_pct'] == 3
        assert reference['instance_types']['t3.xlarge']['memory_gb'] == 16
        assert evidence['i-0a1b2c3d4e5f']['reason'] == records['i-0a1b2c3d4e5f']['reason']
        transport_calls.append(name)
        return decisions(evidence)

    with patch.dict(sys.modules, {'orbit_verify': SimpleNamespace(judge=native_mock)}), patch(
            'semantic_judge.tempfile.tempdir', str(Path.cwd())):
        assert score(assessor=assess)['reward'] == 1
    assert len(transport_calls) == 1
    full_bundle = bundles[-1]
    for invalid in ({}, {'unexpected': {}}, {first: {'rule_evidence': True}}):
        try:
            validate_assessment(invalid, records)
        except ValueError:
            pass
        else:
            raise AssertionError('Incomplete judge response accepted')
    for value in (1, 'true', None):
        invalid = decisions(records)
        invalid[first]['rule_evidence']['ok'] = value
        try:
            validate_assessment(invalid, records)
        except ValueError:
            pass
        else:
            raise AssertionError('Nonboolean judge verdict accepted')
    invalid = decisions(records)
    invalid[first]['rule_evidence']['evidence'] = ' '
    try:
        score(assessor=lambda requests: invalid)
    except ValueError:
        pass
    else:
        raise AssertionError('Unsupported judge decision accepted')
    for failure in (RuntimeError('judge unavailable'), TimeoutError('judge timed out')):
        def fail(*args, **kwargs):
            raise failure
        with patch.dict(sys.modules, {'orbit_verify': SimpleNamespace(judge=fail)}), patch(
                'semantic_judge.tempfile.tempdir', str(Path.cwd())):
            try:
                score(assessor=assess)
            except type(failure):
                pass
            else:
                raise AssertionError('Judge failure converted to a score')
    writes = []
    with patch.dict(sys.modules, {'orbit_verify': SimpleNamespace(judge=native_mock, write=writes.append)}), patch(
            'semantic_judge.tempfile.tempdir', str(Path.cwd())):
        import verify
        with patch.object(verify.Path, 'read_text', return_value=json.dumps(key)), patch.object(
                verify, 'read_regular', side_effect=full_bundle):
            with patch.dict(sys.modules, {'orbit_verify': SimpleNamespace(judge=fail)}):
                try:
                    verify.main()
                except TimeoutError:
                    pass
                else:
                    raise AssertionError('Verifier did not propagate judge outage')
    assert writes == []
    print(f'Passed deterministic/transport contracts and {len(probes)} paired semantic probe routings; '
          + ('live judge checked.' if live else 'semantic verdicts mocked, not validated by a model.'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('expected', type=Path)
    parser.add_argument('report', type=Path)
    parser.add_argument('--live-probes', action='store_true')
    args = parser.parse_args()
    check_cases(json.loads(args.expected.read_text()), json.loads(args.report.read_text()), args.live_probes)
