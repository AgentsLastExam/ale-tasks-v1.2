"""Offline paired-submission checks. Run with a private key and a complete, correct report."""

import copy
import csv
import io
import json
import sys
from pathlib import Path

from score_outputs import COST_FIELDS, CSV_COLUMNS, Expected, rule_evidence, score_bundle


def check_cases(key, report):
    expected = Expected(key)
    for finding in expected.findings.values():
        if "current_type" not in finding:
            continue
        cpu, mem = finding["avg_cpu_pct"], finding["avg_memory_pct"]
        for threshold in ("below-10% CPU", "CPU below 10%", "under 10 percent CPU", "10% CPU threshold"):
            for observed, accepted in ((cpu, True), (cpu + 1, False)):
                reason = f"{observed}% CPU and {mem}% memory; {threshold}."
                assert rule_evidence(finding, {"reason": reason}) == accepted
            assert not rule_evidence(finding, {"reason": f"{mem}% memory; {threshold}."})
    records = {expected.ids[expected.canonical(row['resource_id'])]: row for row in report['recommendations']}

    def score(rows=records, portfolio=12689.65, count=35, csv_edits=None, rounded=False):
        savings = sum(row['monthly_savings'] for row in rows.values())
        summary = dict(total_current_cost=portfolio, total_projected_savings=savings,
                       savings_percentage=100*savings/portfolio, projected_cost_after_optimization=portfolio-savings,
                       total_resources_analyzed=count, resources_with_recommendations=len(rows))
        data = dict(recommendations=list(rows.values()), executive_summary=summary)
        stream = io.StringIO()
        writer = csv.DictWriter(stream, CSV_COLUMNS)
        writer.writeheader()
        for rid, row in rows.items():
            record = {field: row[field] for field in CSV_COLUMNS[:4]}
            for column, field in zip(CSV_COLUMNS[4:], COST_FIELDS):
                record[column] = round(row[field]) if rounded else row[field]
            record.update((csv_edits or {}).get(rid, {}))
            writer.writerow(record)
        return score_bundle(json.dumps(data).encode(), stream.getvalue().encode(), key)

    def change(rid, **fields):
        return score({**records, rid: dict(records[rid], **fields)})

    full = score()
    assert full['reward'] == 1, full
    assert full['supported_reasons'] == full['recognized_current_settings'] == 17
    unsupported = score({rid: dict(row, reason='Approved by finance') for rid, row in records.items()})
    assert unsupported['supported_reasons'] == unsupported['savings_hits'] == 0
    assert unsupported['partial_actions'] == 17 and unsupported['reward'] == 0.60
    empty = score({rid: dict(row, reason=' ') for rid, row in records.items()})
    assert empty['savings_hits'] == 0 and round(empty['reward'], 2) == 0.59
    assert score(rounded=True)['reward'] == 1
    assert score_bundle(None, None, key)['reward'] == 0
    assert score(count=32)['failed_completeness_checks'] == ['summary_total_resources_analyzed']
    for portfolio in (12585.65, 12911.25, 18742):
        assert score(portfolio=portfolio)['failed_completeness_checks'] == ['summary_total_current_cost']

    image = {'eip-unused-3', 'nat-gw-prod-01', 'cw-loggroup-old-processor'}
    single = score({'eip-unused-3': records['eip-unused-3']}, portfolio=12585.65)
    assert single['action_hits'] == single['savings_hits'] == 1 and round(single['reward'], 2) == 0.21
    no_image = score({rid: row for rid, row in records.items() if rid not in image})
    assert no_image['savings_hits'] == 14 and round(no_image['reward'], 2) == 0.87
    downsizes = {rid for rid, row in records.items() if row['action'] == 'downsize'}
    omitted = score({rid: row for rid, row in records.items() if rid not in downsizes})
    undersized = copy.deepcopy(records)
    for rid in downsizes:
        row = undersized[rid]
        row.update(recommended_config='t3.nano', projected_monthly_cost=5,
                   monthly_savings=row['current_monthly_cost']-5)
    partial = score(undersized)
    assert round(omitted['reward'], 2) == 0.74 and round(partial['reward'], 2) == 0.86
    assert partial['action_hits'] == partial['savings_hits'] == 11 and partial['partial_actions'] == 6
    extra = dict(records['db-legacy'], resource_id='db-cache')
    assert score({**records, 'db-cache': extra})['row_denominator'] == 18

    for rid, row in records.items():
        offset = change(rid, current_monthly_cost=row['current_monthly_cost']+20,
                        projected_monthly_cost=row['projected_monthly_cost']+20)
        assert offset['savings_hits'] == 16 and not offset['per_resource'][rid]['savings'], rid
        assert offset['action_hits'] == 17
        for fields in (dict(reason='Reviewed by finance'), dict(reason=''), dict(current_config='TBD'),
                       dict(recommended_config='TBD')):
            local = change(rid, **fields)
            assert local['action_hits'] == local['savings_hits'] == 16 and local['partial_actions'] == 1, rid
            assert local['per_resource'][rid]['action_credit'] == 0.5 and not local['per_resource'][rid]['savings']
            totals = local['summary_recomputed']
            assert round(totals['sum_of_monthly_savings'] - totals['supported_monthly_savings'], 2) == row['monthly_savings']
        wrong = change(rid, action='terminate' if row['action'] == 'downsize' else 'downsize')
        assert wrong['action_hits'] == wrong['savings_hits'] == 16 and not wrong['partial_actions']

    choices = {
        'backup-archive': ('GLACIER', 'DEEP_ARCHIVE'),
        'compliance-archive': ('Glacier Flexible Retrieval', 'GLACIER_IR'),
        'logs-2024': ({'StorageClass': 'DEEP_ARCHIVE'}, 'Glacier Flexible Retrieval'),
        'db-staging': ({'MultiAZ': False}, 'Multi-AZ'),
        'nat-gw-prod-01': ({'vpc_endpoints': ['S3', 'DynamoDB']}, 'S3 endpoint only'),
        'cw-loggroup-old-processor': ({'retentionInDays': 30}, '90 days'),
        'eip-unused-3': ('Released', 'Associate with instance'),
        'db-legacy': ('N/A', 'Keep running'),
    }
    for rid, (valid, invalid) in choices.items():
        assert change(rid, recommended_config=valid)['reward'] == 1, rid
        result = change(rid, recommended_config=invalid)
        assert result['action_hits'] == result['savings_hits'] == 16 and result['partial_actions'] == 1, rid
    logs = 'cw-loggroup-old-processor'
    assert change(logs, recommended_config='Export to S3 Glacier')['reward'] == 1
    assert change(logs, current_config='30 day retention, 450 GB')['savings_hits'] == 16
    assert change('nat-gw-prod-01', recommended_config='Keep S3 and DynamoDB on NAT')['savings_hits'] == 16
    assert change('logs-2024', recommended_config='GLACIER or DEEP_ARCHIVE')['savings_hits'] == 16
    assert score(csv_edits={logs: {'resource_id': 'cw-loggroup-/aws/lambda/old- processor'}})['reward'] == 1
    assert change('backup-archive', reason='Last accessed 12 days ago', current_config='S3 Standard')['reward'] < 1
    assert change('db-legacy', reason='10 connections, inactive 60 days', current_config='Multi-AZ')['reward'] < 1
    assert change('i-4e5f6g7h8i9j', recommended_config='Terminate but keep EBS')['savings_hits'] == 16
    assert change('i-4e5f6g7h8i9j', recommended_config={'state': 'terminated', 'DeleteOnTermination': False})['savings_hits'] == 16
    assert change('i-4e5f6g7h8i9j', current_config='Running r5.xlarge')['savings_hits'] == 16
    assert change('db-staging', current_config='db.r5.xlarge Single-AZ')['savings_hits'] == 16
    assert change('db-legacy', current_config='Multi-AZ, 0 connections')['reward'] == 1
    assert change('db-legacy', current_config={'deployment': 'Multi-AZ', 'avg_connections': 0,
                  'max_connections': 100, 'days_since_last_activity': 60, 'last_access_days': 0},
                  reason='Idle database; no connections')['reward'] == 1
    assert change('db-legacy', reason='Inactive for 30 days or more, no connections')['reward'] == 1
    assert change('db-legacy', recommended_config={'terminate': False})['savings_hits'] == 16
    assert change('db-legacy', reason='10 connections, inactive 60 days',
                  current_config={'deployment':'Multi-AZ', 'avg_connections': 0})['savings_hits'] == 16
    for inter_az, hits in ((1.2, 17), (7.3, 16)):
        assert change('nat-gw-prod-01', current_config={'monthly_data_processed_tb': 8.5,
                      'inter_az_tb': inter_az})['savings_hits'] == hits

    worker = 'i-7h8i9j0k1l2m'
    assert change(worker, recommended_config={'from': 'm5.xlarge', 'to': 't3.xlarge'},
                  projected_monthly_cost=190, monthly_savings=50)['reward'] == 1
    assert change(worker, recommended_config='t3.medium or m6i.large')['savings_hits'] == 16
    assert change(worker, recommended_config='c5.large', projected_monthly_cost=105,
                  monthly_savings=135)['savings_hits'] == 16
    assert change(worker, current_config='m5.xlarge', reason='CPU 8%, RAM 2%')['reward'] < 1
    assert change(worker, current_config={'instance_type': 'm5.xlarge', 'avg_cpu_pct': 2, 'avg_memory_pct': 8},
                  reason='Low utilization; keep double the observed capacity')['reward'] == 1
    assert change(worker, reason='Demand with headroom: 0.16 vCPU and 2.56 GiB')['reward'] == 1
    for reason in ('2% CPU 8% memory', 'CPU 2% RAM 8%', 'CPU and memory 2% and 8%, respectively'):
        assert change(worker, reason=reason)['reward'] == 1, reason
    assert change(worker, reason='CPU 80%, RAM 2%; need 0.16 vCPU and 2.56 GiB')['savings_hits'] == 16
    assert change(worker, recommended_config={'type': 't3.medium', 'memory_gb': 64})['savings_hits'] == 16
    assert change('i-1b2c3d4e5f6g', recommended_config='m5.2xlarge',
                  projected_monthly_cost=480, monthly_savings=440)['reward'] == 1

    bucket = 'backup-archive'
    assert change(bucket, current_config='18 TB S3 Standard')['savings_hits'] == 16
    for days, hits in ((90, 17), (12, 16)):
        assert change(bucket, current_config={'storage_class': 'STANDARD', 'last_access_days': 90},
                      reason=f'Last accessed {days} days ago')['savings_hits'] == hits
    assert change(bucket, action='CHANGE_storage class')['reward'] == 1
    assert score(csv_edits={bucket: {'action': 'CHANGE_storage class'}})['reward'] == 1
    action_error = score(csv_edits={bucket: {'action': 'terminate'}})
    assert (action_error['action_hits'], action_error['savings_hits']) == (16, 17)
    price_error = score(csv_edits={bucket: {'current_cost': 415.51}})
    assert (price_error['action_hits'], price_error['savings_hits']) == (17, 16)
    assert price_error['csv_disagreements'] == {bucket: ['current_cost']}
    assert score(csv_edits={bucket: {'current_cost': 415.50}})['reward'] == 1
    assert score(csv_edits={bucket: {'resource_id': 'different-bucket'}})['reward'] == 0
    print('Paired-submission regressions passed')


if __name__ == '__main__':
    check_cases(*(json.loads(Path(arg).read_text()) for arg in sys.argv[1:]))
