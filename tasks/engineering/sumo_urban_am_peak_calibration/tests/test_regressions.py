import copy
import json
import math
import statistics
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

import evaluate


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.seeds = [1, 2, 3]
        self.ids = [f'det{index}' for index in range(12)]
        self.paths = {'ns': ['first', 'second'], 'ew': ['third']}
        self.gt = {
            'public_ids': self.ids, 'public_lanes': {det: det + '_0' for det in self.ids},
            'public_counts': {(det, start, start + 900): 25 for det in self.ids for start in range(0, 3600, 900)},
            'bluetooth_means': {cid: [100, 101] for cid in self.paths},
            'corridor_tt': {cid: {'edges': edges, 'bluetooth_tt_mean_s': 100} for cid, edges in self.paths.items()},
            'holdout_ids': {'private'}, 'observed_counts': {'private|0|900': 25},
        }
        self.times = [97, 100, 103]
        self.rr = {'seeds_completed': self.seeds, 'per_seed': {
            seed: {'public_detectors': {key: {'n': 25} for key in self.gt['public_counts']},
                   'holdout_detectors': {('private', 0, 900): {'n': 26 + seed}},
                   'corridor_edges': {(edge, 0, 3600): duration / len(edges)
                                      for edges in self.paths.values() for edge in edges}}
            for seed, duration in zip(self.seeds, self.times)}}
        self.parameters = {'car.tau': 2, 'truck.accel': 2, 'car.accel': 2}
        self.report = {
            'schema_version': '1.0', 'calibration_method': 'other', 'calibration_method_detail': 'Fit counts',
            'runtime_seconds': 1, 'agent_seeds': self.seeds, 'summary': dict.fromkeys(evaluate.SUMMARY_KEYS, 1),
            'detectors_public': [dict(detector_id=det, edge=det, lane=0, observed_flow_vph=100,
                                      simulated_flow_vph_mean=100, simulated_flow_vph_std=0,
                                      geh_statistic=0, rel_error_pct=0) for det in self.ids],
            'corridors': [dict(corridor_id=cid, edges=edges[:], bluetooth_tt_mean_s=100,
                               simulated_tt_mean_s=100, simulated_tt_std_s=3,
                               tt_rmse_s=math.sqrt(6), tt_rmse_pct=math.sqrt(6)) for cid, edges in self.paths.items()],
            'tls': [dict(intersection_id=str(index), atspm_cycle_s=10, simulated_cycle_s=10, cycle_delta_s=0,
                         per_phase_split_delta_s=[0], phase_state_sequence_match=True, phase_states=['G'])
                    for index in range(4)],
            'sensitivity': [dict(parameter=param, values_tested=[1, 2, 3],
                                 metric='geh_lt5_fraction_public_detectors', metric_values=[1, 1, 1])
                            for param in self.parameters],
        }

    def schema(self):
        return evaluate.gate_12_schema(self.report, '').passed

    def test_schema(self):
        self.assertTrue(self.schema())
        for table, field in [('detectors_public', 'edge'), ('detectors_public', 'lane'), ('corridors', 'edges'),
                             ('detectors_public', 'simulated_flow_vph_mean'), ('tls', 'phase_states')]:
            report = copy.deepcopy(self.report)
            del report[table][0][field]
            self.assertFalse(evaluate.gate_12_schema(report, '').passed)
        self.report['agent_seeds'] = [1, 2, 1]
        self.assertFalse(self.schema())
        self.report['agent_seeds'] = self.seeds
        row = self.report['sensitivity'][0]
        for change in [dict(metric='other'), dict(metric_values=[1, -1, 1]), dict(metric_values=[1, 2, 1]),
                       dict(metric_values=[1, 1, 1, 1]), dict(parameter=[]), dict(seeds=[4]),
                       dict(values_tested=[1, 1, 1]), dict(parameter='truck.accel')]:
            self.report['sensitivity'][0] = dict(row, **change)
            self.assertFalse(self.schema(), change)

    def test_spatial_joins(self):
        rows = self.report['detectors_public']
        rows.reverse()
        rows[0].update(lane='0', extra=True)
        rows[1]['lane'] = rows[1]['edge'] + '_0'
        self.assertTrue(self.schema())
        self.assertTrue(evaluate.gate_10_report_detectors(self.report, self.rr, self.gt)[0].passed)
        rows[0]['lane'] = 1
        self.assertFalse(evaluate.gate_10_report_detectors(self.report, self.rr, self.gt)[0].passed)
        rows[0]['lane'] = 0
        rows[0]['edge'], rows[2]['edge'] = rows[2]['edge'], rows[0]['edge']
        self.assertTrue(self.schema())
        self.assertFalse(evaluate.gate_10_report_detectors(self.report, self.rr, self.gt)[0].passed)
        self.report['corridors'].reverse()
        self.assertTrue(evaluate.gate_11_report_corridors(self.report, self.rr, self.gt).passed)
        self.report['corridors'][1]['edges'].reverse()
        self.assertFalse(evaluate.gate_11_report_corridors(self.report, self.rr, self.gt).passed)

    def test_corridor_statistics(self):
        row = self.report['corridors'][0]
        row.update(bluetooth_tt_mean_s=101, simulated_tt_std_s=statistics.pstdev(self.times),
                   tt_rmse_s=math.sqrt(7), tt_rmse_pct=100 * math.sqrt(7) / 101)
        self.assertTrue(evaluate.gate_11_report_corridors(self.report, self.rr, self.gt).passed)
        for field, wrong in [('tt_rmse_s', 1), ('tt_rmse_pct', 100 / 101), ('bluetooth_tt_mean_s', 100.5)]:
            with patch.dict(row, {field: wrong}):
                self.assertFalse(evaluate.gate_11_report_corridors(self.report, self.rr, self.gt).passed)
        self.assertTrue(evaluate.gate_7_corridor_tt_rmse(self.rr, self.gt).passed)
        self.rr['per_seed'][1]['corridor_edges'].clear()
        self.assertFalse(evaluate.gate_7_corridor_tt_rmse(self.rr, self.gt).passed)

    def test_sweeps(self):
        row = self.report['sensitivity'][0]
        stable = dict.fromkeys(self.ids, 100)
        changed = dict(stable, det0=0, det1=0)

        def check(first):
            def sample(param, value, seeds):
                return (first if param == row['parameter'] and value == 1 else stable), ''
            return evaluate.sensitivity(self.report, self.rr, self.gt, self.parameters, sample)[1]

        self.assertFalse(check(stable))
        self.assertTrue(check(changed))
        row['metric_values'][0] = 0.8333
        self.assertFalse(check(changed))
        row['metric_values'][1] = 0
        self.assertTrue(check(changed))
        row['metric_values'] = [0, 0, 0]
        self.assertTrue(check(stable))
        row.update(parameter='demand_scale', values_tested=[0.7, 1, 1.3], baseline_value=1,
                   metric_values=[0.8333, 1, 1], seeds=[1, 2], hourly_flows=[changed, stable, stable])
        self.assertTrue(self.schema())
        self.assertFalse(check(stable))
        row['hourly_flows'][0] = dict(changed, det0=0.2)
        self.assertTrue(check(stable))
        row['hourly_flows'][0] = changed
        row['hourly_flows'][1] = dict(stable, det0=101)
        self.assertTrue(check(stable))
        del row['hourly_flows']
        self.assertTrue(check(stable))

    def test_bounded_replay_checks_interior_change(self):
        self.parameters['truck.tau'] = 2
        rows = self.report['sensitivity']
        rows.append(dict(rows[0], parameter='truck.tau', values_tested=[1, 2, 3, 4, 5],
                         metric_values=[1, 1, 1, 0.92, 1]))
        plan = evaluate.replay_plan(self.report, self.parameters)
        self.assertEqual(len(plan), 3)
        self.assertIn(4, plan['truck.tau'])
        self.assertTrue(all(len(points) <= 3 and 2 not in points for points in plan.values()))
        rows.reverse()
        self.assertEqual(evaluate.replay_plan(self.report, self.parameters), plan)
        self.report['agent_seeds'] = list(range(1, 10))
        for seed in range(4, 10):
            self.rr['per_seed'][seed] = self.rr['per_seed'][1]
        self.assertTrue(self.schema())
        stable = dict.fromkeys(self.ids, 100)

        def sample(param, value, seeds):
            self.assertEqual(seeds, self.report['agent_seeds'])
            return (dict(stable, det0=0) if (param, value) == ('truck.tau', 4) else stable), ''

        checks, error = evaluate.sensitivity(self.report, self.rr, self.gt, self.parameters, sample)
        self.assertFalse(error)
        self.assertTrue(all(check['baseline_checked'] for check in checks))
        self.assertEqual(checks[0]['replayed'], [4])
        self.assertEqual(sum(len(check['replayed']) for check in checks), 3)
        self.assertIn('expected GEH', evaluate.sensitivity(self.report, self.rr, self.gt, self.parameters,
                                                           lambda *args: (stable, ''))[1])

    def test_reported_counts_near_geh_cutoff(self):
        for key in self.gt['public_counts']:
            if key[0] == 'det0':
                self.gt['public_counts'][key] = 72
                for result in self.rr['per_seed'].values():
                    result['public_detectors'][key]['n'] = 72
        baseline = dict(dict.fromkeys(self.ids, 100), det0=288)
        self.assertLess(evaluate.geh(379.33, 288), 5)
        self.assertGreater(evaluate.geh(1138 / 3, 288), 5)
        rows = self.report['sensitivity']
        rows[0].update(parameter='demand_scale', baseline_value=2, metric_values=[1, 1, 0.92],
                       hourly_flows=[baseline, baseline, dict(baseline, det0=379.33)])
        rows[1]['hourly_flows'] = [baseline, baseline, baseline]
        self.assertTrue(self.schema())

        def check():
            return evaluate.sensitivity(self.report, self.rr, self.gt, self.parameters, lambda *args: (baseline, ''))

        checks, error = check()
        self.assertFalse(error)
        self.assertEqual(checks[0]['reported_flows_only'], [1, 3])
        self.assertEqual(checks[0]['replayed'], [])
        self.assertTrue(checks[0]['baseline_checked'])
        rows[0]['metric_values'][2] = 1
        self.assertIn('expected GEH', check()[1])
        rows[0]['metric_values'][2] = 0.92
        rows[1]['hourly_flows'][0] = dict(baseline, det0=289)
        self.assertIn('flows differ from rerun', check()[1])

    def test_holdout_boundary(self):
        gate = evaluate.gate_6_flow_rmse_holdout(self.rr, self.gt)
        self.assertTrue(gate.passed)
        self.assertEqual(gate.metric['margin_percentage_points'], 0)
        self.assertEqual(gate.metric['single_seed_ratio_range'], [0.08, 0.16])
        self.rr['per_seed'][1]['holdout_detectors'][('private', 0, 900)]['n'] += 1
        gate = evaluate.gate_6_flow_rmse_holdout(self.rr, self.gt)
        self.assertFalse(gate.passed)
        self.assertLess(gate.metric['margin_percentage_points'], 0)

    def test_loaded_network_and_classes(self):
        network = ET.fromstring('<net><edge id="a" from="A" to="B"><lane id="a_0" index="0"/></edge>'
                                '<connection from="a" to="b" fromLane="0" toLane="0"/><tlLogic id="B"/></net>')
        baseline = evaluate.topology(network)
        network.find('tlLogic').set('offset', '3')
        self.assertEqual(evaluate.topology(network), baseline)
        network.find('connection').set('toLane', '1')
        self.assertNotEqual(evaluate.topology(network), baseline)
        types = ET.fromstring('<additional><vType id="car"/><vType id="heavy" vClass="truck"/></additional>')
        self.assertTrue(evaluate.has_vehicle_classes(types))
        types[1].set('vClass', 'passenger')
        self.assertFalse(evaluate.has_vehicle_classes(types))

    def test_perturbation_wiring(self):
        with tempfile.TemporaryDirectory() as folder:
            scratch = Path(folder)
            types = scratch / 'original.xml'
            saved = scratch / 'saved.sumocfg'
            types.write_text('<additional><vType id="car" tau="2"/></additional>')
            for tag in ('route-files', 'additional-files'):
                saved.write_text(f'<configuration><input><{tag} value="{types},other.xml"/></input>'
                                 '<processing><step-length value="0.5"/></processing></configuration>')

                def sample(args):
                    config = ET.parse(args[1])
                    files = evaluate.split_files(config.find('.//' + tag).get('value'))
                    self.assertEqual(ET.parse(files[0]).find('vType').get('tau'), '3')
                    self.assertEqual(files[1].name, 'other.xml')
                    self.assertEqual(config.find('.//step-length').get('value'), '0.5')
                    prefix = args[args.index('--output-prefix') + 1]
                    (scratch / (prefix + 'ale_public.out.xml')).write_text(
                        '<detector><interval id="ale_pub_d" begin="0" end="900" nVehContrib="21"/></detector>')
                    return 0, ''

                runner = unittest.mock.Mock(scratch=scratch, run=sample)
                flows, _ = evaluate.sweep_flows(runner, saved, types, 'car.tau', 3, [1, 2], {('d', 0, 900): 25})
                self.assertEqual(flows, {'d': 21})
                self.assertEqual(ET.parse(types).find('vType').get('tau'), '2')

    def test_binary_result(self):
        signals = [dict(intersection_id=str(index), cycle_s=10, phase_states=['G'], phase_splits_s=[10])
                   for index in range(4)]
        programs = {row['intersection_id']: row for row in signals}
        self.gt.update(signals_reference=signals, public_signals=signals, topology={}, public_control=1,
                       control_totals={'am_peak_trip_total': 1})
        for result in self.rr['per_seed'].values():
            result['trips'] = 1
        self.report['summary'].update(flow_rmse_vph=0, flow_rmse_pct_of_mean=0, am_peak_trip_rel_error_pct=0)
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            for name in evaluate.REQUIRED_TREE:
                path = output / name
                path.parent.mkdir(exist_ok=True)
                path.write_text('<root/>')
            (output / 'DECISIONS.md').write_text('Kept observed splits; tested type settings all met GEH.')
            (output / 'additionals/vtypes.add.xml').write_text('<additional><vType id="car" tau="2" accel="2"/>'
                                                              '<vType id="truck" vClass="truck" accel="2"/></additional>')
            (output / 'additionals/bus_stops.add.xml').write_text('<additional><busStop lane="road_0"/></additional>')
            net = output / 'network.net.xml'
            net.write_text('<net><edge id="road" from="A" to="B"><lane id="road_0" index="0"/></edge></net>')
            self.gt['topology'] = evaluate.topology(ET.parse(net))
            options = {'net-file': str(net), 'route-files': str(output / 'demand/routes.rou.xml'),
                       'additional-files': ','.join(map(str, (output / 'additionals').glob('*.xml')))}

            def grade():
                (output / 'calibration_report.json').write_text(json.dumps(self.report))
                return evaluate.evaluate(output, output)

            with patch.multiple(evaluate, HIDDEN_SEEDS=[], Runner=lambda scratch: None,
                                load_ground_truth=lambda assets: self.gt, prepare_permissions=lambda *args: None,
                                effective_config=lambda *args: (options, None, ''),
                                load_tls_programs=lambda *args: (programs, ''), rerun=lambda *args: self.rr,
                                sweep_flows=lambda *args: (dict.fromkeys(self.ids, 100), '')):
                positive = grade()
                self.assertEqual(positive['reward'], 1)
                self.assertFalse(positive['gates'][0]['metric']['rationale_quality_scored'])
                for table, change, gate in [('detectors_public', {'lane': 1}, '10_report_flow_consistency'),
                                            ('corridors', {'tt_rmse_pct': 0}, '11_report_corridor_consistency'),
                                            ('sensitivity', {'metric_values': [0, 0, 0]}, '12_report_schema')]:
                    with patch.dict(self.report[table][0], change):
                        result = grade()
                        self.assertEqual(result['reward'], 0)
                        self.assertEqual(result['failed_gates'], [gate])
                (output / 'DECISIONS.md').write_text('# Modeling decisions\nTODO')
                self.assertEqual(grade()['failed_gates'], ['1_tree_present'])

    def test_public_copies(self):
        task = Path(__file__).resolve().parents[1]
        public = task / 'environment/overrides/input'
        self.assertEqual(json.loads((public / 'calibration_report.schema.json').read_text()), evaluate.REPORT_SCHEMA)
        contract = json.loads((public / 'output_contract.json').read_text())['reporting_contract']
        for path in [task / 'instruction.md', public / 'task_prompt.md']:
            self.assertIn(contract, path.read_text())


if __name__ == '__main__':
    unittest.main()
