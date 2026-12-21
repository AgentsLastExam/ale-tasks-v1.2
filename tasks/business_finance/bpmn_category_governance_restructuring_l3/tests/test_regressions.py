import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

import evaluate_L3 as topology
import runtime_validation as replay
import verify


def graph(body):
    xml = (f'<definitions xmlns="{topology.BPMN_NS}" xmlns:flowable="{topology.FLOWABLE_NS}">'
           f'<process id="example">{body}</process></definitions>')
    return topology.BPMNGraph(topology.LET.fromstring(xml))


def trace(*keys):
    return [{"action": replay.TIMER} if key == replay.TIMER else
            {"action": "complete", "task_definition_key": key, "task_id": str(index), "visit": 1}
            for index, key in enumerate(keys)]


class StructuralTests(unittest.TestCase):
    def test_senior_authority(self):
        for role, valid in (("${zSeniorLead}", True), ("${mbTeamLead}", False), ("", False)):
            model = graph(f'<userTask id="{replay.SENIOR}" flowable:assignee="{role}"/>')
            self.assertEqual(not topology.assignment_issues(model, {}), valid)

    def test_bound_dimensions(self):
        model = graph(f'''<userTask id="{replay.PLAN}"><extensionElements>
          <flowable:formProperty id="inventoryOk" type="boolean"/>
          <flowable:formProperty id="marginOk" type="boolean"/>
          <flowable:formProperty id="brandRiskOk" type="boolean"/>
          <flowable:formProperty id="platformRiskOk" type="boolean" flowable:variable="out_market"/>
        </extensionElements></userTask><exclusiveGateway id="gw_multi_factor"/>
        <sequenceFlow id="go" sourceRef="gw_multi_factor" targetRef="pass">
          <conditionExpression>${{inventoryOk and marginOk and brandRiskOk and 'salesOk' != ''}}</conditionExpression>
        </sequenceFlow>''')
        gateway = 'gw_multi_factor'
        self.assertEqual(len(topology.planning_dimensions(model, gateway)), 3)
        model.outgoing_flows(gateway)[0]['condition'] = '${inventoryOk and marginOk and brandRiskOk and out_market}'
        reads = topology.extract_vars_from_gateway(model, gateway)
        self.assertEqual(len(topology.planning_dimensions(model, gateway)), 4)
        field = model.get_element(replay.PLAN)[0][0]
        for attr, value in (("type", "boolean"), ("type", "string"), ("writable", "false"), ("variable", "unused")):
            field.set(attr, value)
            errors = topology.interface_issues(model, reads)
            self.assertEqual(any(replay.PLAN in issue for issue in errors), value != "boolean")
            field.attrib.pop(attr)
            field.set('type', 'boolean')
        model.get_element(replay.PLAN)[0].remove(field)
        self.assertTrue(any(replay.PLAN in issue for issue in topology.interface_issues(model, reads)))

    def test_separate_floor_producer(self):
        fields = ['inventoryOk', 'marginOk', 'brandRiskOk', 'salesOk']
        gate = ' and '.join(fields)
        for provided in (False, True):
            forms = ''.join(f'<flowable:formProperty id="{field}" type="boolean"/>'
                            for field in fields + (['platformRiskOk'] if provided else []))
            model = graph(f'''<userTask id="{replay.PLAN}"><extensionElements>{forms}</extensionElements></userTask>
              <exclusiveGateway id="gw_multi_factor"/><exclusiveGateway id="floor"/>
              <sequenceFlow id="go" sourceRef="gw_multi_factor" targetRef="floor">
                <conditionExpression>${{{gate}}}</conditionExpression></sequenceFlow>
              <sequenceFlow id="ok" sourceRef="floor" targetRef="pass">
                <conditionExpression>${{platformRiskOk}}</conditionExpression></sequenceFlow>''')
            checks, details = topology.check_structural(model)
            self.assertTrue(checks['a09_multi_factor_gateway_has_4plus_factors'])
            self.assertEqual(any(replay.PLAN in item for item in details['interface_issues']), not provided)

    def test_duty_precedence(self):
        model = graph('')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'rules.json'
            for order, expected in (([3, 2, 29, 11, 7, 17], True), ([2, 3, 29, 11, 17, 7], True),
                                    ([3, 29, 2, 11, 7], False), ([2, 29, 11, 7], False),
                                    ([2, 3, 11, 29, 7], False)):
                chain = [f'rule_{number}' for number in order + [14, 27, 28]]
                path.write_text(json.dumps({'priority_chain': chain}))
                result = topology.check_compliance(str(path), str(path), model, {})
                self.assertEqual(result['c10_priority_chain_addresses_conflicts'], expected, order)

    def test_flow_reads_and_capacity(self):
        model = graph('''<userTask id="logistics_capacity_confirmation"><extensionElements>
          <flowable:formProperty id="out_capacity_ok" variable="out_supply" type="boolean"/>
        </extensionElements></userTask><exclusiveGateway id="gate"/>
        <sequenceFlow id="yes" sourceRef="gate" targetRef="end">
          <conditionExpression>${ok and execution.getVariable('out_supply') and out_unknown}</conditionExpression>
        </sequenceFlow>''')
        checks, details = topology.check_structural(model)
        self.assertEqual(details['a51_ungrounded_condition_vars'], ['out_unknown'])
        self.assertFalse(checks['a52_logistics_informational'])
        model.outgoing_flows('gate')[0]['condition'] = '${ok and out_unknown}'
        checks, _ = topology.check_structural(model, [{'task_outputs': {'source': {'out_unknown': True}}}])
        self.assertTrue(checks['a52_logistics_informational'] and checks['a51_data_flow_closure'])

    def test_peer_forms_and_reversed_behavior(self):
        for guard in ('peerOwnerAvailable', 'peerOwnerAvailable == true', 'not peerOwnerAvailable'):
            model = graph(f'''<exclusiveGateway id="gw_peer_available"/><parallelGateway id="gw_parallel_review_split"/>
              <sequenceFlow id="go" sourceRef="gw_peer_available" targetRef="gw_parallel_review_split">
                <conditionExpression>${{{guard}}}</conditionExpression></sequenceFlow>
              <laneSet><lane id="peer"><flowNodeRef>work</flowNodeRef></lane></laneSet>
              <userTask id="work" name="Ad-ratio, A/B test, Free-trial, new merchant, review_based_promotion"/>''')
            checks, _ = topology.check_structural(model)
            self.assertTrue(checks['a49_peer_available_true_branch_to_split'])
            self.assertEqual(topology.review_topics(model, 'work'), set(topology.PEER_TOPICS))
            for available in (True, False):
                inputs = {'peerOwnerAvailable': available}
                self.assertEqual(replay.peer_work(model, trace('work', replay.CHAIR), inputs), available)
                self.assertNotEqual(replay.peer_work(model, trace(replay.CHAIR), inputs), available)

    def test_audit_forms(self):
        sections = topology.design_decision_sections('## modification_1\n## 2. Guard\n### Modification 3\n### 4. Plan\nChosen approach: retry')
        self.assertEqual(set(sections), set(topology.REQUIRED_MODIFICATIONS[:4]))
        for items in (['1. Defer. 2. Waive.'], ['Defer; Waive'], ['- Defer', '- Waive']):
            self.assertEqual(topology.distinct_alternatives(items, 'retry'), {'defer', 'waive'})
        self.assertEqual(topology.distinct_alternatives(['1) Defer 2) DEFER; Retry'], 'retry'), {'defer'})

    def test_branch_and_merge(self):
        model = graph('''<exclusiveGateway id="merge" default="single"/>
          <sequenceFlow id="single" sourceRef="merge" targetRef="gate"/>
          <exclusiveGateway id="gate" default="no"/>
          <sequenceFlow id="yes" sourceRef="gate" targetRef="pass">
            <conditionExpression>${flag}</conditionExpression></sequenceFlow>
          <sequenceFlow id="no" sourceRef="gate" targetRef="fail"/>''')
        key = 'a41_default_flow_exclusivity'
        self.assertTrue(topology.check_structural(model)[0][key])
        model.outgoing_flows('gate')[1]['condition'] = '${not flag}'
        self.assertFalse(topology.check_structural(model)[0][key])


class ReplayTests(unittest.TestCase):
    def test_deployed_bytes(self):
        api = Mock(url='local/', timeout_s=1)
        api.all.return_value = [{'key': topology.MODIFIED_PROCESS_KEY, 'tenantId': 'test',
                                 'resource': 'metadata', 'id': 'def'}]
        api.request.return_value = {'id': 'deployment', 'contentUrl': 'resource'}
        xml = b'<model/>'
        api.session.get.return_value.content = xml
        result = replay.Flowable.deploy(api, xml, 'test')
        self.assertEqual(result['bpmn_sha256'], hashlib.sha256(xml).hexdigest())
        api.session.get.return_value.content += b' '
        with self.assertRaisesRegex(replay.EvaluationError, 'hash differs'):
            replay.Flowable.deploy(api, xml, 'test')

    def test_active_identity_and_unbound_field(self):
        model = graph('''<userTask id="work" flowable:assignee="${mbTeamLead}"><extensionElements>
          <flowable:formProperty id="out_check" type="boolean"/></extensionElements></userTask>
          <sequenceFlow id="go" sourceRef="work" targetRef="gate"/><exclusiveGateway id="gate"/>
          <sequenceFlow id="pass" sourceRef="gate" targetRef="end">
            <conditionExpression>${out_check}</conditionExpression></sequenceFlow>''')
        binding = replay.Bindings(topology.LET.tostring(model.root))
        scenario = {'id': 'sample', 'category': 'normal'}
        api = Mock()
        api.request.return_value = {'id': 'example'}
        api.variables.return_value = set()
        for role, error in (('mbBusinessAnalyst', 'assignee'), ('mbTeamLead', 'No scenario value')):
            api.all.return_value = [{'id': '1', 'taskDefinitionKey': 'work', 'assignee': role}]
            result = replay.run_case(api, binding, {'process_definition_id': 'def', 'tenant_id': 'test'}, scenario)
            self.assertFalse(result['pass'])
            self.assertIn(error, result['failure'])
            self.assertNotIn('evaluation_error', result)

    def test_timeout_after_rejection(self):
        plan, chair, senior, execute = replay.PLAN, replay.CHAIR, replay.SENIOR, replay.EXECUTE
        tasks = ['team_drafts_initial_plan', replay.LOGISTICS_TASK, plan, chair, plan, chair, senior, execute]
        model = graph(''.join(f'<userTask id="{key}" flowable:assignee="${{role_{key}}}"/>'
                              for key in dict.fromkeys(tasks)))
        binding = replay.Bindings(topology.LET.tostring(model.root))
        binding.decision_timer = 'boundary'
        binding.properties[chair] = [{'id': 'out_tier', 'variable': 'escalationTier'}]
        scenario = replay.rejection_scenarios({'input_variables': {'peerOwnerAvailable': False},
                                             'task_outputs': {plan: {}, chair: {}},
                                             'expected_end_event': 'main_end'}, model)[2]
        history = [{'id': str(index), 'taskDefinitionKey': task, 'assignee': 'role_' + task,
                    'startTime': str(index), 'endTime': str(index + 1)} for index, task in enumerate(tasks)]
        history[5]['deleteReason'] = 'interrupted'
        api = Mock()
        api.request.return_value = {'id': 'instance', 'endTime': '9', 'processDefinitionId': 'def'}
        api.all.side_effect = [[row] for row in history] + [[], [
            {'activityType': 'endEvent', 'activityId': 'main_end', 'endTime': '9'}], history]
        api.accelerate_timer.return_value = {'boundary': 'boundary'}
        result = replay.run_case(api, binding, {'process_definition_id': 'def', 'tenant_id': 'test'}, scenario)
        self.assertTrue(result['pass'], result)
        writes = [call.kwargs['json'] for call in api.request.call_args_list if call.args[0] == 'PUT']
        self.assertEqual(writes, [[{'name': 'escalationTier', 'value': 'critical'},
                                   {'name': 'out_tier', 'value': 'critical'}]])
        self.assertEqual(result['completed_tasks'][chair], 1)

    def test_milestones(self):
        plan, chair, execute, senior, timer = replay.PLAN, replay.CHAIR, replay.EXECUTE, replay.SENIOR, replay.TIMER
        extra = json.loads(verify.EXTRA_SCENARIOS.read_text())['scenarios']
        normal = {'input_variables': {}, 'task_outputs': {plan: {}, chair: {'out_unified_decision': 'approved'}},
                  'expected_end_event': 'main_end'}
        model = graph(f'''<userTask id="{chair}"><extensionElements>
            <flowable:formProperty id="out_unified_decision" type="string"/>
            </extensionElements></userTask>''')
        cases = extra + replay.rejection_scenarios(normal, model) + replay.floor_scenarios(normal)
        paths = [[plan, chair, execute] * 2, [plan, chair, execute] * 3,
                 [plan, timer, senior], [plan, chair, plan, chair, execute], [plan, chair] * 3,
                 [plan, chair, plan, timer, senior, execute], [plan, chair, plan, chair, execute],
                 [plan, plan, chair, execute], [plan, plan, chair, execute]]
        for scenario, steps in zip(cases, paths, strict=True):
            with self.subTest(scenario=scenario['id']):
                self.assertTrue(replay.decision_milestones(scenario, trace(*steps, 'logistics')))
                self.assertFalse(replay.decision_milestones(scenario, trace(*steps[1:])))
                self.assertFalse(replay.decision_milestones(scenario, trace(*steps, execute)))
        self.assertTrue(replay.decision_milestones(extra[2], trace(plan, timer, senior, plan, plan)))
        self.assertTrue(replay.decision_milestones(extra[2], trace(plan, timer, senior, plan, chair, plan, chair)))
        self.assertFalse(replay.decision_milestones(extra[2], trace(plan, timer, senior, plan)))
        self.assertFalse(replay.decision_milestones(extra[2], trace(plan, timer, plan, plan)))
        self.assertFalse(replay.decision_milestones(cases[3], trace(plan, chair, execute, plan, chair)))
        self.assertTrue(replay.decision_milestones(cases[6], trace(plan, chair, chair, execute)))
        self.assertFalse(replay.decision_milestones(cases[6], trace(plan, chair, senior, execute)))
        prop = model.get_element(chair)[0][0]
        prop.set('type', 'enum')
        for decision in ('approved', 'rejected'):
            topology.LET.SubElement(prop, f'{{{topology.FLOWABLE_NS}}}value', id=decision)
        self.assertNotIn('V07', {case['id'] for case in replay.rejection_scenarios(normal, model)})

    def test_execution_start(self):
        tasks = [{'id': '0', 'taskDefinitionKey': replay.CHAIR, 'endTime': '2'},
                 {'id': '1', 'taskDefinitionKey': replay.EXECUTE, 'startTime': '2'}]
        scenario = {'task_outputs': {replay.CHAIR: {'out_unified_decision': 'approved'}}}
        actions = trace(replay.CHAIR, replay.EXECUTE)
        self.assertTrue(replay.authorized_execution(tasks, actions, scenario))
        tasks[1]['startTime'] = '1'
        self.assertFalse(replay.authorized_execution(tasks, actions, scenario))

    def test_unresolved_crisis(self):
        operations = ['emergency_delist_task', 'brand_risk_reassessment_task']
        tasks = [{'taskDefinitionKey': key, 'startTime': '1', 'endTime': '3'} for key in operations]
        activities = [{'activityId': 'cycle', 'startTime': '1', 'endTime': '4'}]
        found = {'compliance_subprocess': 'cycle'}
        self.assertTrue(replay.crisis_precedes_decisions(tasks, activities, found))
        self.assertFalse(replay.crisis_precedes_decisions(tasks[:1], activities, found))
        replan = {'taskDefinitionKey': replay.PLAN, 'startTime': '5', 'endTime': '6'}
        self.assertTrue(replay.crisis_precedes_decisions(tasks + [replan], activities, found))
        self.assertFalse(replay.crisis_precedes_decisions(tasks + [replan], activities, found, False))
        scenario = {'input_variables': {'complianceCrisisDetected': True}, 'task_outputs': {
            replay.PLAN: {}, operations[0]: {'out_delisted': True}, operations[1]: {'brandRiskReassessed': False}}}
        steps = [replay.PLAN, 'compliance_signal_check', *operations]
        self.assertTrue(replay.decision_milestones(scenario, trace(*steps)))
        self.assertFalse(replay.decision_milestones(scenario, trace(*steps, replay.PLAN)))

    def test_report(self):
        rows = [{'id': 'case', 'category': 'normal'}]
        payload = {'total_scenarios': 1, 'passed_scenarios': 0, 'pass_rate': 0,
                   'scenarios_summary': {'normal': {'total': 1, 'passed': 0}},
                   'scenarios': [{'scenario_id': 'case', 'category': 'normal', 'pass': False}]}

        def validate(data):
            return verify.validate_test_results(Mock(read_text=lambda **kwargs: json.dumps(data)), rows)

        report = validate(payload)
        for actual in (True, False):
            runtime = {'scenarios': [{'scenario_id': 'private', 'pass': True}, {'scenario_id': 'case', 'pass': actual}]}
            self.assertEqual(verify.reconcile(report, runtime), ['case'] if actual else [])
        for changes in ({'pass_rate': float('nan')}, {'passed_scenarios': False}, {'scenarios_summary': None},
                        {'scenarios': rows}, {'scenarios': [{**rows[0], 'pass': 0}]}):
            with self.assertRaises(verify.Rejected):
                validate({**payload, **changes})

    def test_partial_handoff(self):
        rows = [{'id': name, 'category': 'normal'} for name in ('first', 'second')]
        payload = {'total_scenarios': 2, 'passed_scenarios': 0, 'pass_rate': None,
                   'scenarios_summary': {'normal': {'total': 2, 'passed': 0}},
                   'scenarios': [{**row, 'pass': None} for row in rows]}
        with tempfile.TemporaryDirectory() as directory:
            xml = Path(directory) / verify.BPMN
            xml.write_bytes(b'<model/>')
            path = Path(directory) / verify.RESULTS

            def validate():
                path.write_text(json.dumps(payload))
                return verify.validate_test_results(path, rows)

            self.assertEqual(validate()['untested'], 2)
            payload['scenarios'][0]['pass'] = True
            with self.assertRaises(verify.Rejected):
                validate()
            payload.update(passed_scenarios=1, pass_rate=1, bpmn_sha256=hashlib.sha256(xml.read_bytes()).hexdigest())
            payload['scenarios_summary']['normal']['passed'] = 1
            report = validate()
            self.assertEqual(report['claimed_tested'], 1)
            actual = {'scenarios': [{'scenario_id': row['id'], 'pass': False} for row in rows]}
            self.assertEqual(verify.reconcile(report, actual), ['first'])
            xml.write_bytes(b'<new/>')
            with self.assertRaisesRegex(verify.Rejected, 'sha256'):
                validate()


if __name__ == '__main__':
    unittest.main()
