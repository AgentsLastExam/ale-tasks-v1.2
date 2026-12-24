"""Offline component checks. Pass a local Task asset root as the first argument."""

import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import replay
import scoring
import verify
from test_condition_claims import ConditionClaims

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'solution'))
import prepare_reference

ASSETS = Path(sys.argv.pop(1)) if __name__ == '__main__' and len(sys.argv) > 1 else ROOT
SUITE = replay.validate_manifest(scoring.read_json(ROOT / 'environment/overrides/input/starter_project/test_scenarios_L3.json'))
CASES = {case['id']: case for case in SUITE}
FIELDS = replay.group_fields(SUITE)


def fixture(name='solution'):
    folder = ASSETS / ('solution' if name == 'solution' else 'calibration/' + name) / 'assets'
    if name == 'solution':
        files = prepare_reference.reference_files(folder)
        model = scoring.Model(scoring.parse_xml(files[verify.BPMN]))
        return replay.Bindings(model, FIELDS), json.loads(files[verify.STRUCTURAL]), json.loads(files[verify.RULES])
    path = next(folder.rglob(verify.BPMN))
    xml = path.read_bytes()
    if b'<!DOCTYPE' in xml.upper():
        raise ValueError(name)
    model = scoring.Model(scoring.parse_xml(xml))
    return (replay.Bindings(model, FIELDS), scoring.read_json(path.with_name(verify.STRUCTURAL)),
            scoring.read_json(path.with_name(verify.RULES)))


def compliance(binding, modifications, rules):
    return scoring.check_compliance(binding.model, binding.discovery, modifications, rules)


def history(stages, end='endEvent'):
    tasks, snapshots = [], {}
    for index, stage in enumerate(stages):
        batch = [stage] if isinstance(stage, str) else stage
        active = {f'{name}:{index}' for name in batch}
        for name in batch:
            identity = f'{name}:{index}'
            snapshots[identity] = set(active)
            tasks.append({'id': identity, 'taskDefinitionKey': name, 'startTime': f'{index:03}',
                          'endTime': f'{index+1:03}'})
    return {'tasks': tasks, 'active_at_completion': snapshots, 'history': {'endTime': '999'},
            'ends': {end}, 'taken': set(), 'timer_fired': False}


class Regression(unittest.TestCase):
    def setUp(self):
        self.binding, self.mods, self.rules = fixture()
        self.model = self.binding.model
        self.nodes = self.binding.discovery

    def test_maps(self):
        for name, expected in [('solution', 44), ('alt_second_design', 44), ('alt_compliance_threshold_numbers', 44),
                               ('run_sol_r3', 44), ('run_opus_9dae72f9', 44), ('compliance_cite_any_anchor', 1),
                               ('compliance_thresholds_misdocumented', 43), ('compliance_cites_missing_element', 42)]:
            with self.subTest(name=name):
                self.assertEqual(compliance(*fixture(name))['passed'], expected)
        entries = self.mods['modifications']
        self.assertTrue(scoring.modification_ok(self.model, {'description': 'Gate spending.',
            'gateway': 'gw_costVariance', 'condition': '${15 lt out_cost_variance_pct}'}))
        link = {'description': 'Carry use limits to order placement.', 'producer': self.nodes['material_restriction_task'],
                'consumer': 'task_procurementExecution', 'variable': 'material_restrictions'}
        self.assertTrue(scoring.modification_ok(self.model, link))
        self.assertFalse(scoring.modification_ok(self.model, {**link, 'consumer': 'task_factoryExecution'}))
        first = entries['modification_1']
        for key, bad in [('key_output_variable', 'material_grade'), ('candidate_groups', 'quality'),
                         ('task', 'gw_supplyRisk'), ('condition', "${out_supply_status == 'available'}")]:
            self.assertFalse(scoring.modification_ok(self.model, {**first, key: bad}))
        entries['modification_2'] = {**first, 'description': 'Procurement confirms availability before planning.'}
        self.assertFalse(compliance(self.binding, self.mods, self.rules)['modifications']['modification_2'])
        self.nodes['quality_inspection_task'] = self.nodes['quality_grade_gateway'] = None
        self.assertFalse(compliance(self.binding, self.mods, self.rules)['rules']['rule_11'])

    def test_partial_credit(self):
        self.assertEqual(verify.verify(ROOT / 'missing-output')['reward'], 0)
        for section, total in [('B_scenarios', 63), ('C_compliance', 44)]:
            raw = sum(verify.WEIGHTS.values()) - verify.WEIGHTS[section] / total
            self.assertLess(raw, 1)
            self.assertEqual(round(raw, 2), 1)

    def test_condition_map_partial_credit(self):
        baseline = compliance(self.binding, self.mods, self.rules)
        elements = self.mods['modifications']['modification_2']['elements']
        gateway = elements['gateway']
        conditional = [(flow, condition) for flow, _, condition in self.model.outgoing(gateway) if condition]
        elements['conditional_flows'] = [flow for flow, _ in conditional]
        elements['conditions'] = [condition for _, condition in conditional]
        self.assertEqual(compliance(self.binding, self.mods, self.rules), baseline)
        elements['conditions'].append('${unrecorded_status == true}')
        changed = compliance(self.binding, self.mods, self.rules)
        self.assertEqual(changed['passed'], baseline['passed'] - 1)
        self.assertFalse(changed['modifications']['modification_2'])
        for key in baseline['modifications'].keys() - {'modification_2'}:
            self.assertEqual(changed['modifications'][key], baseline['modifications'][key])
        self.assertEqual(changed['rules'], baseline['rules'])
        for key in ('check_30_rule17_structural_match', 'check_32_cost_thresholds_consistent',
                    'check_33_rationale_on_overrides'):
            self.assertEqual(changed[key], baseline[key])
        weights = verify.WEIGHTS
        totals = [sum(weight * (result['score'] if section == 'C_compliance' else 1)
                      for section, weight in weights.items()) for result in (baseline, changed)]
        self.assertAlmostEqual(totals[0] - totals[1], weights['C_compliance'] / baseline['total'])
        self.assertEqual(round(totals[0], 2), round(totals[1], 2))

    def test_anchors_and_inspection(self):
        self.assertTrue(scoring.original_forms(self.model))
        self.model.properties(scoring.PLAN)[0].writable = True
        self.assertFalse(scoring.original_forms(self.model))
        self.model.types['gw_parallel_split'] = 'exclusiveGateway'
        self.assertFalse(scoring.check_structural(self.model, self.nodes, None)['original_elements_preserved'])
        before = self.nodes['quality_inspection_task']
        self.model.elements[before].set('name', 'Inspect and Grade')
        self.assertEqual(scoring.discover(self.model, FIELDS)['quality_inspection_task'], before)

    def test_directors(self):
        binding = fixture('run_deepseek_68f03643')[0]
        model, nodes = binding.model, binding.discovery
        self.assertTrue(scoring.check_role_coupling(model, nodes)['f4_lane_task_consistency'])
        runs = []
        for identity in ('S31', 'S32'):
            case = CASES[identity]
            stages = [nodes['procurement_task'], nodes['sourcing_task'], nodes['quality_inspection_task'],
                      nodes['mix_precheck_task'], [nodes['sc_director_review_task'], nodes['sales_confirmation_task']],
                      nodes['escalation_task']]
            observed = history(stages, nodes['escalation_end'])
            checks = replay.judge(binding, case, case['replay'], observed)
            self.assertTrue(all(checks.values()), checks)
            runs.append({'scenario_id': identity, 'checks': checks})
        result = scoring.check_structural(model, nodes, {'scenarios': runs})
        self.assertTrue(result['check_25_parallel_var_production'])
        self.assertFalse(result['check_17_grade_b_waiver_approval'])
        runs[0]['checks']['director_veto'] = False
        self.assertFalse(scoring.check_structural(model, nodes, {'scenarios': runs})['check_25_parallel_var_production'])

    def test_release_and_cost(self):
        case = CASES['S64']
        nodes = self.nodes
        stages = [nodes['procurement_task'], nodes['sourcing_task'], nodes['cost_variance_task'],
                  nodes['executive_cost_task'], nodes['quality_inspection_task'], scoring.CAPACITY,
                  scoring.PLAN, sorted(replay.RELEASE)]

        def checks(path):
            return replay.judge(self.binding, case, case['replay'], history(path))

        self.assertTrue(all(checks(stages).values()))
        self.assertFalse(checks(stages[:2] + stages[2:4][::-1] + stages[4:])['finance_before_executive'])
        self.assertFalse(checks(stages[:4] + [stages[4:6]] + stages[6:])['inspection_before_planning'])
        self.assertFalse(checks(stages[:-1] + stages[-1])['parallel_release_after_plan'])
        self.assertFalse(checks(stages[:-2] + stages[-2:][::-1])['parallel_release_after_plan'])
        for key, anchor in [('capacity', scoring.CAPACITY), ('plan', scoring.PLAN)]:
            attribute = f'{{{scoring.FLOWABLE_NS}}}candidateUsers'
            self.model.elements[anchor].set(attribute, '${salesLead}')
            self.assertFalse(checks(stages)['authority:' + key])
            self.model.elements[anchor].attrib.pop(attribute)
        self.model.elements[stages[3]].set('{' + scoring.FLOWABLE_NS + '}candidateUsers', '${salesLead}')
        self.assertFalse(checks(stages)['authority:' + replay.EXEC_COST])
        self.assertFalse(scoring.check_role_coupling(self.model, nodes)['f2_new_task_roles_correct'])

    def test_policy(self):
        probes = [pair for name in ('S49', 'S50', 'S63', 'S64') for pair in replay.supplemental_cases(SUITE, CASES[name])]
        self.assertEqual(len(probes), 9)
        for case, outputs in probes:
            cost = outputs['sourcing_attempt_outcome']['cost_variance_pct']
            self.assertEqual(replay.FINANCE in outputs, cost > 15)
            self.assertEqual(replay.EXEC_COST in outputs, cost > 25)
            if cost in (22, 30):
                self.assertTrue(case['replay']['revalidated'])
                self.assertIn(replay.PRECHECK, case['replay']['ran'])
        self.assertEqual(probes[-1][1][replay.FINANCE]['financial_approval'], 'rejected')
        self.assertEqual(probes[-1][1][replay.EXEC_COST]['executive_cost_decision'], 'approved_with_conditions')
        for wrong in ('>= 15', '> 16'):
            binding, mods, rules = fixture()
            for identity, (src, target, condition) in list(binding.model.flows.items()):
                if condition and '> 15' in condition:
                    binding.model.flows[identity] = (src, target, condition.replace('> 15', wrong))
            if '16' in wrong:
                rules['rules']['rule_16']['text'] = 'Above 16%'
            self.assertFalse(compliance(binding, mods, rules)['check_32_cost_thresholds_consistent'])
        case = probes[1][0]
        ignored = history([self.nodes['procurement_task'], self.nodes['sourcing_task'], self.nodes['cost_variance_task'],
                           self.nodes['quality_inspection_task'], scoring.CAPACITY, scoring.PLAN, sorted(replay.RELEASE)])
        self.assertFalse(replay.judge(self.binding, case, case['replay'], ignored)['ran:' + replay.PRECHECK])

    def test_reference_overlay(self):
        folder = ASSETS / 'solution/assets'
        files = prepare_reference.reference_files(folder)
        self.assertEqual(files, prepare_reference.reference_files(folder))
        self.assertFalse(verify.codescan.problems(files[verify.BPMN]))
        original = scoring.Model(scoring.parse_xml((folder / verify.BPMN).read_bytes()))
        different = [identity for identity in original.flows if original.flows[identity] != self.model.flows[identity]]
        self.assertEqual(different, ['flow_execCost_rejected'])
        source, target, condition = self.model.flows[different[0]]
        self.assertEqual((source, target), ('gw_executiveCostDecision', self.nodes['quality_inspection_task']))
        self.assertEqual(condition, "${out_financial_approval != 'approved' || "
                         "(out_executive_cost_decision != 'approved' && out_executive_cost_decision != 'approved_with_conditions')}")
        rejection = self.model.root.find(".//*[@id='flow_execCost_rejected']")
        listener = rejection.find(f'.//{{{scoring.FLOWABLE_NS}}}executionListener')
        self.assertEqual(listener.get('event'), 'take')
        self.assertIn("setVariable('materialShortfall', true)", listener.get('expression'))
        self.assertTrue(self.model.reachable(target, self.nodes['mix_adjustment_task']))
        self.assertTrue(self.model.reachable(self.nodes['approval_join'], scoring.CAPACITY))
        self.assertIn(different[0], scoring.rule_elements(self.rules['rules']['rule_21']))

    def test_cost_disagreement(self):
        nodes = self.nodes
        prefix = [nodes['procurement_task'], nodes['sourcing_task'], nodes['cost_variance_task'],
                  nodes['executive_cost_task'], nodes['quality_inspection_task'], scoring.CAPACITY]
        adjustment = [nodes['mix_adjustment_task'], nodes['mix_precheck_task'],
                      [nodes['sc_director_review_task'], nodes['sales_confirmation_task']], scoring.CAPACITY]
        release = [scoring.PLAN, sorted(replay.RELEASE)]
        for case, outputs in list(replay.supplemental_cases(SUITE, CASES['S64']))[1:]:
            self.assertEqual(case['task_outputs'], outputs)
            def checks(stages):
                return replay.judge(self.binding, case, case['replay'], history(stages + release))
            self.assertTrue(all(checks(prefix + adjustment).values()))
            self.assertFalse(checks(prefix)['adjustment_after_cost_refusal'])
            self.assertFalse(checks(prefix + adjustment[1:])['adjustment_after_cost_refusal'])
            self.assertFalse(checks(prefix + adjustment[:-1])['revalidated'])
            self.assertFalse(checks(prefix[:3] + prefix[4:] + adjustment)['ran:' + replay.EXEC_COST])
            self.assertFalse(checks(prefix[:2] + prefix[3:1:-1] + prefix[4:] + adjustment)['finance_before_executive'])

    def test_signers(self):
        for name in ('solution', 'alt_second_design', 'shortcut_waiver_single_signoff',
                     'shortcut_single_waiver_candidate_groups'):
            binding, modifications, rules = fixture(name)
            signers = binding.discovery['quality_waiver_tasks']
            authorized = name in ('solution', 'alt_second_design')
            self.assertEqual(scoring.check_role_coupling(binding.model, binding.discovery)['f2_new_task_roles_correct'], authorized)
            self.assertEqual(compliance(binding, modifications, rules)['rules']['rule_12'], authorized)
            case = CASES['S39']
            self.assertEqual(replay.judge(binding, case, case['replay'], history(signers))['joint_waiver'], authorized)
        owners = {self.binding.signer(task): task for task in self.nodes['quality_waiver_tasks']}
        for case, outputs in replay.veto_cases(SUITE, CASES['S39']):
            for role, owner in owners.items():
                values, fields = self.binding.submission(owner, 1, outputs)
                self.assertIn('waiver_decision', fields)
                checks = replay.judge(self.binding, case, case['replay'], history([owner]))
                self.assertEqual(checks['waiver_veto_exercised'], values['waiver_decision'] == 'rejected')
        element = self.model.elements[owners['sc']]
        for key in ('candidateGroups', 'assignee'):
            element.attrib.pop(f'{{{scoring.FLOWABLE_NS}}}{key}')
        element.set('candidateGroups', 'supplychain')
        self.assertFalse(self.model.joint_signoff(set(owners.values())))
        element.set(f'{{{scoring.FLOWABLE_NS}}}candidateGroups', 'supplychain')
        self.assertTrue(self.model.joint_signoff(set(owners.values())))
        for prop in self.model.writable(owners['sc']):
            if prop.id == 'out_waiver_decision':
                prop.writable = False
        self.assertFalse(self.model.joint_signoff(set(owners.values())))

    def test_proposal_counts_and_final_precheck(self):
        proposal, precheck = self.nodes['mix_adjustment_task'], self.nodes['mix_precheck_task']
        case = CASES['S57']
        for extra in ([], [proposal]):
            observed = history([proposal, precheck] * 3 + extra + [self.nodes['escalation_task']], self.nodes['escalation_end'])
            self.assertEqual(replay.judge(self.binding, case, case['replay'], observed)['proposal_limit'], not extra)
        case, _ = next(replay.supplemental_cases(SUITE, CASES['S59']))
        for stages, expected in [([proposal, proposal, precheck], True),
                                 ([proposal, precheck, proposal, precheck], True), ([proposal, precheck, proposal], False)]:
            self.assertEqual(replay.judge(self.binding, case, case['replay'], history(stages))['corrected_mix_prevalidated'], expected)

    def test_proposals_and_handoff(self):
        for name in ('solution', 'alt_second_design'):
            binding = fixture(name)[0]
            nodes = binding.discovery
            for case, outputs in replay.supplemental_cases(SUITE, CASES['S59']):
                evidence = replay.Evidence(binding, case, outputs)
                variables = {}
                for key in ('quality_inspection_task', 'sourcing_task'):
                    variables.update(binding.submission(nodes[key], 1, outputs)[0])
                evidence.supplement(nodes['material_restriction_task'], variables, set())
                for visit in (1, 2):
                    evidence.observe(nodes['mix_adjustment_task'], variables)
                    evidence.supplement(nodes['mix_adjustment_task'], variables, set())
                    amounts = evidence.amounts
                    self.assertEqual(sum(amounts.values()), 99 if visit == 1 and case['defect'] == 'total' else 100)
                    self.assertEqual(next(iter(amounts.values())), 10 if visit == 1 and case['defect'] == 'prohibited' else 0)
                    evidence.observe(nodes['mix_precheck_task'], variables)
                    if visit == 1:
                        early = copy.copy(evidence)
                        early.checks = {}
                        early.observe(nodes['sales_confirmation_task'], variables)
                        self.assertFalse(early.checks['corrected_before_review'])
                evidence.supplement(scoring.PLAN, variables, set())
                evidence.observe('task_procurementExecution', variables)
                self.assertTrue(all(evidence.finish({}).values()), evidence.checks)
                evidence.observe('task_procurementExecution', {})
                self.assertFalse(evidence.checks['restrictions:task_procurementExecution'])
                evidence.observe(nodes['mix_adjustment_task'], {})
                self.assertFalse(evidence.checks['mix_input:resolution_status'])
                if case['mode'] == 'manual':
                    evidence.observe(nodes['mix_precheck_task'], {'total_pct': 100})
                    self.assertFalse(evidence.checks['informed_prevalidation'])
        mix = self.nodes['mix_adjustment_task']
        scoring.shares(self.model, mix)[0].type = 'string'
        flow = scoring.check_data_flow(self.model, self.nodes)
        self.assertFalse(flow['e2_new_tasks_have_io_properties'])
        self.assertTrue(flow['e6_restriction_reaches_both_consumers'])
        scoring.shares(self.model, mix)[0].type = 'double'
        for prop in self.model.properties('task_procurementExecution'):
            if 'restriction' in prop.id:
                prop.binding = 'missing'
        flow = scoring.check_data_flow(self.model, self.nodes)
        self.assertTrue(flow['e2_new_tasks_have_io_properties'])
        self.assertFalse(flow['e6_restriction_reaches_both_consumers'])

    def test_alternative_restriction_producers(self):
        binding = fixture('run_astra_r2')[0]
        case = CASES['S42']
        evidence = replay.Evidence(binding, case, case['task_outputs'])
        values = {}
        evidence.supplement('task_documentRestrictions', values, set())
        evidence.observe(scoring.CAPACITY, values)
        self.assertTrue(evidence.checks['restrictions:' + scoring.CAPACITY])

    def test_reasons(self):
        case = CASES['S60']
        evidence = replay.Evidence(self.binding, case, case['task_outputs'])
        recorded = {}
        for owner in self.nodes['quality_waiver_tasks']:
            values, fields = self.binding.submission(owner, 1, case['task_outputs'])
            evidence.supplement(owner, values, fields)
            recorded.update(values)
            evidence.check_reason(owner, recorded)
        self.assertTrue(all(evidence.finish(recorded).values()))
        self.assertFalse(all(evidence.finish({}).values()))
        scoring.reason_output(self.model, owner, 'waiver_rationale').writable = False
        self.assertFalse(compliance(self.binding, self.mods, self.rules)['check_33_rationale_on_overrides'])

    def test_override_authority(self):
        for key, group in [('expedited_quality_task', 'expedited_quality_outcome'),
                           ('executive_waiver_task', 'executive_waiver_outcome')]:
            owner = self.nodes[key]
            observed = history([owner])
            case = CASES['S67']
            def authorized():
                return replay.judge(self.binding, case, case['replay'], observed)['authority:' + group]
            self.assertTrue(authorized())
            self.model.elements[owner].set('{' + scoring.FLOWABLE_NS + '}candidateGroups', 'procurement')
            self.assertFalse(authorized())

    def test_replay_with_scripted_history(self):
        nodes = self.nodes
        stages = [nodes['procurement_task'], nodes['sourcing_task'], nodes['cost_variance_task'],
                  nodes['executive_cost_task'], nodes['quality_inspection_task'], scoring.CAPACITY,
                  scoring.PLAN, sorted(replay.RELEASE)]
        veto, _ = list(replay.supplemental_cases(SUITE, CASES['S64']))[-1]
        adjustment = [nodes['mix_adjustment_task'], nodes['mix_precheck_task'],
                      sorted([nodes['sc_director_review_task'], nodes['sales_confirmation_task']]), scoring.CAPACITY]
        for case, path, drop, expected in [(CASES['S64'], stages, False, True), (CASES['S64'], stages, True, False),
                                           (veto, stages, False, False),
                                           (veto, stages[:-2] + adjustment + stages[-2:], False, True)]:
            observed = history(path)
            pending = list(observed['tasks'])
            values = {}

            def request(method, path, **kwargs):
                if path == 'runtime/process-instances':
                    return {'id': 'process'}
                if path.startswith('runtime/tasks/'):
                    self.assertEqual(path.split('/')[-1], pending.pop(0)['id'])
                    values.update((row['name'], row['value']) for row in kwargs['json']['variables'])
                    return {}
                if method == 'GET' and path.endswith('/variables'):
                    return [{'name': key, 'value': value} for key, value in values.items()]
                if path.startswith('history/historic-process-instances/'):
                    return observed['history']
                self.fail(path)

            def rows(path, **params):
                if path == 'runtime/tasks':
                    return [row for row in pending if row['startTime'] == pending[0]['startTime']]
                if path == 'history/historic-task-instances':
                    return observed['tasks']
                if path == 'history/historic-variable-instances':
                    return [{'variable': {'name': key, 'value': value}} for key, value in values.items()
                            if not drop or 'rationale' not in key]
                if path == 'history/historic-activity-instances':
                    return [{'activityId': 'endEvent', 'activityType': 'endEvent', 'endTime': '999'}]
                self.fail(path)

            api = object.__new__(replay.Flowable)
            api.request, api.all = request, rows
            result = replay.run_case(api, self.binding, {'process_definition_id': 'test', 'tenant_id': 'offline'},
                                     case, case['task_outputs'])
            self.assertEqual(result['pass'], expected, result.get('checks', result.get('failure')))

    def test_variant_aggregation(self):
        for passing in ('automatic', 'manual', None):
            def stub(api, binding, deployment, case, outputs, **kwargs):
                return {'scenario_id': case['id'], 'pass': not case.get('mode') or case['mode'] == passing}

            with patch.object(replay, 'Flowable'), patch.object(replay, 'run_case', side_effect=stub):
                result = replay.run_suite(b'', {'scenarios': SUITE}, self.model, api_url='')
            self.assertEqual(result['passed'], 63 if passing else 62)
            self.assertEqual(len(verify.compact(result)['probes']), 11 if passing == 'automatic' else 13)

    def test_independent_veto_credit(self):
        for failed in ('qa', 'sc', 'finance_denied_executive_approved'):
            def stub(api, binding, deployment, case, outputs, **kwargs):
                return {'scenario_id': case['id'], 'pass': failed not in (case.get('veto'), case.get('probe'))}

            with patch.object(replay, 'Flowable'), patch.object(replay, 'run_case', side_effect=stub):
                result = replay.run_suite(b'', {'scenarios': SUITE}, self.model, api_url='')
            waiver_failure = failed in ('qa', 'sc')
            self.assertEqual(result['passed'], 62)
            diagnostic, = verify.compact(result)['failed']
            self.assertEqual(diagnostic['scenario_id'], 'S39' if waiver_failure else 'S64')
            self.assertEqual(diagnostic['failed_vetoes'], [failed] if waiver_failure else None)
            structural = scoring.check_structural(self.model, self.nodes, result)
            self.assertEqual(structural['check_17_grade_b_waiver_approval'], not waiver_failure)
            self.assertTrue(structural['check_21_cost_variance_gateway'])
            self.assertTrue(scoring.check_role_coupling(self.model, self.nodes)['f2_new_task_roles_correct'])


if __name__ == '__main__':
    unittest.main()
