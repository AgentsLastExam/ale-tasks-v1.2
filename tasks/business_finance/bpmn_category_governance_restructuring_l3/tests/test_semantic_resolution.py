import copy
import unittest
from unittest.mock import patch

import documents_judge
import evaluate_L3 as topology
from test_regressions import graph


def workflow(owner="mbMerchantOpsLead", label="Merchant readiness and campaign cadence", identity="work"):
    return graph(f'''<userTask id="team_drafts_initial_plan" flowable:assignee="${{mbTeamLead}}">
        <documentation>Draft merchant readiness and campaign cadence inputs for coordination.</documentation>
      </userTask>
      <userTask id="{topology.PLAN_TASK}" flowable:assignee="${{mbBusinessAnalyst}}"/>
      <userTask id="{topology.CHAIR_TASK}" flowable:assignee="${{interimCommitteeChair}}"/>
      <userTask id="{topology.EXECUTE_TASK}" flowable:assignee="${{mbTeamLead}}"/>
      <userTask id="{identity}" name="{label}" flowable:assignee="${{{owner}}}">
        <documentation>Coordinate merchant readiness and campaign cadence before approval.</documentation>
      </userTask>
      <userTask id="campaign_cadence_closeout" flowable:assignee="${{mbMerchantOpsLead}}"/>
      <endEvent id="main_end"/>
      <sequenceFlow id="draft" sourceRef="team_drafts_initial_plan" targetRef="{topology.PLAN_TASK}"/>
      <sequenceFlow id="prepare" sourceRef="{topology.PLAN_TASK}" targetRef="{identity}"/>
      <sequenceFlow id="coordinate" sourceRef="{identity}" targetRef="{topology.CHAIR_TASK}"/>
      <sequenceFlow id="decide" sourceRef="{topology.CHAIR_TASK}" targetRef="{topology.EXECUTE_TASK}"/>
      <sequenceFlow id="execute" sourceRef="{topology.EXECUTE_TASK}" targetRef="campaign_cadence_closeout"/>
      <sequenceFlow id="done" sourceRef="campaign_cadence_closeout" targetRef="main_end"/>
      <sequenceFlow id="feedback" sourceRef="campaign_cadence_closeout" targetRef="{topology.PLAN_TASK}"/>''')


class ResolutionTests(unittest.TestCase):
    def test_equivalent_names_order_and_documentation(self):
        for label, identity in (("Merchant-readiness and Campaign_cadence", "merged"),
                                ("Merchant validation and readiness; campaign timing and cadence", "combined"),
                                ("Coordinate operations", "opaque"),
                                ("", "merchant_readiness_coordination")):
            model = workflow(label=label, identity=identity)
            for reverse in (False, True):
                if reverse:
                    model.process_element[:] = list(reversed(model.process_element[:]))
                    model = topology.BPMNGraph(model.root)
                duties = topology.coordination_candidates(model)
                self.assertEqual(list(duties.values()), [[identity], [identity]])
                self.assertEqual(topology.assignment_issues(model, topology.discover_nodes(model)), {})

    def test_actual_owner_not_selected_for_correctness(self):
        for owner in ("mbTeamLead", "interimCommitteeChair", "zSeniorLead", ""):
            model = workflow(owner=owner)
            discovered = topology.discover_nodes(model)
            self.assertEqual(discovered['merchant_coordination_task'], 'work')
            self.assertIn('work', topology.assignment_issues(model, discovered))
            if owner in ('mbTeamLead', 'interimCommitteeChair'):
                self.assertFalse(topology.check_anti_gaming(model, discovered)['d01_single_role_absorption'])

    def test_cross_references_and_closeout_do_not_supply_missing_duties(self):
        model = workflow(label='Merchant readiness')
        model.get_element('work')[0].text = 'Coordinate merchant readiness before approval.'
        duties = topology.coordination_candidates(model)
        self.assertEqual(duties['merchant_coordination_task'], ['work'])
        self.assertEqual(duties['campaign_coordination_task'], [])
        model.get_element('work').set('name', 'Preliminary research')
        model.get_element('work')[0].text = 'Collect market observations.'
        self.assertTrue(all(not tasks for tasks in topology.coordination_candidates(model).values()))

    def test_separate_duties_and_wrong_second_owner(self):
        model = workflow(label='Merchant readiness')
        model.get_element('work')[0].text = 'Coordinate merchant readiness.'
        task = topology.LET.SubElement(model.process_element, topology._qn('userTask'),
                                       id='schedule', name='Campaign cadence')
        task.set(topology._fqn('assignee'), '${mbMerchantOpsLead}')
        for element in model.root.iter(topology._qn('sequenceFlow')):
            if element.get('id') == 'coordinate':
                element.set('targetRef', 'schedule')
        topology.LET.SubElement(model.process_element, topology._qn('sequenceFlow'),
                               id='schedule_done', sourceRef='schedule', targetRef=topology.CHAIR_TASK)
        model = topology.BPMNGraph(model.root)
        self.assertEqual(list(topology.coordination_candidates(model).values()), [['work'], ['schedule']])
        self.assertFalse(topology.assignment_issues(model, topology.discover_nodes(model)))
        task.set(topology._fqn('assignee'), '${mbTeamLead}')
        self.assertIn('schedule', topology.assignment_issues(model, topology.discover_nodes(model)))

    def test_detached_canonical_name_does_not_override_actual_role(self):
        model = workflow()
        task = topology.LET.SubElement(model.process_element, topology._qn('userTask'),
                                       id='merchant_readiness_coordination', name='Campaign cadence')
        task.set(topology._fqn('assignee'), '${mbTeamLead}')
        model = topology.BPMNGraph(model.root)
        self.assertEqual(list(topology.coordination_candidates(model).values()), [['work'], ['work']])

    def test_second_documented_coordinator_is_not_hidden_by_named_one(self):
        model = workflow()
        task = topology.LET.SubElement(model.process_element, topology._qn('userTask'), id='fallback')
        task.set(topology._fqn('assignee'), '${mbMerchantOpsLead}')
        topology.LET.SubElement(task, topology._qn('documentation')).text = (
            'Perform merchant readiness and campaign cadence coordination when the peer is unavailable.'
        )
        for identity, source, target in (('alternative', topology.PLAN_TASK, 'fallback'),
                                         ('converge', 'fallback', topology.CHAIR_TASK)):
            topology.LET.SubElement(model.process_element, topology._qn('sequenceFlow'),
                                   id=identity, sourceRef=source, targetRef=target)
        model = topology.BPMNGraph(model.root)
        self.assertEqual(list(topology.coordination_candidates(model).values()), [['fallback', 'work']] * 2)
        self.assertFalse(topology.assignment_issues(model, topology.discover_nodes(model)))
        task.set(topology._fqn('assignee'), '${mbTeamLead}')
        self.assertIn('fallback', topology.assignment_issues(model, topology.discover_nodes(model)))

    def test_enum_values_are_not_display_labels(self):
        for correct in (True, False):
            options = ''.join(f'<flowable:value id="{value if correct else "choice_" + value}" name="{value}"/>'
                              for value in ('approved', 'rejected'))
            model = graph(f'''<userTask id="{topology.SENIOR_TASK}"><extensionElements>
              <flowable:formProperty id="out_expedited_decision" type="enum">{options}</flowable:formProperty>
              </extensionElements></userTask>''')
            issues = topology.interface_issues(model, {'out_expedited_decision'})
            self.assertEqual(any(topology.SENIOR_TASK in issue for issue in issues), not correct)
            for value in model.get_element(topology.SENIOR_TASK).iter(topology._fqn('value')):
                value.set('name', 'A different display label')
            self.assertEqual(topology.interface_issues(model, {'out_expedited_decision'}), issues)


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.sections = {
            'A_structural': {'checks': {'a32_documentation_on_new_tasks': True, 'a53_authorized_tasks': True},
                             'details': {'a32_documentation_tasks': [str(index) for index in range(20)]}},
            'B_scenarios': {'meets_threshold': True},
            'C_compliance': {'structural_coverage': 1.0, 'rules_coverage': 1.0,
                             'c09_rule_priority_declared': True, 'c13_documents_not_placeholders': True},
            'D_anti_gaming': {'checks': {'d01_single_role_absorption': True}},
            'E_fingerprint': {'e06_fingerprint_has_committee_form': True, 'e07_fingerprint_loop_topology': True},
        }

    def test_local_partial_and_widespread_omission(self):
        self.assertEqual(topology.grade_readiness(self.sections)['reward'], 1)
        for count, expected in ((1, .99), (2, .98), (4, .96), (5, 0)):
            self.sections['A_structural']['checks']['a32_documentation_on_new_tasks'] = False
            self.sections['A_structural']['details']['a32_missing_documentation'] = [str(index) for index in range(count)]
            self.assertEqual(topology.grade_readiness(self.sections)['reward'], expected)

    def test_priority_labels_deduplicate_and_bound(self):
        self.sections['C_compliance']['c09_rule_priority_declared'] = False
        for count, expected in ((1, .99), (2, .98), (8, .95), (9, 0)):
            self.sections['C_compliance']['c09_missing_priority'] = topology.REQUIRED_RULES[:count] * 2
            self.assertEqual(topology.grade_readiness(self.sections)['reward'], expected)

    def test_critical_failures_still_zero(self):
        for section, key in (('B_scenarios', 'meets_threshold'),
                             ('C_compliance', 'c13_documents_not_placeholders'),
                             ('E_fingerprint', 'e06_fingerprint_has_committee_form')):
            changed = copy.deepcopy(self.sections)
            changed[section][key] = False
            self.assertEqual(topology.grade_readiness(changed)['reward'], 0)
        for key in ('a53_authorized_tasks', 'a54_task_outputs', 'a44_no_mixed_parallel_gateways'):
            changed = copy.deepcopy(self.sections)
            changed['A_structural']['checks'][key] = False
            self.assertEqual(topology.grade_readiness(changed)['reward'], 0)
        del self.sections['C_compliance']['c13_documents_not_placeholders']
        self.assertEqual(topology.grade_readiness(self.sections)['reward'], 0)

    def test_substantive_document_threshold_unchanged(self):
        entries = {name: 'Decision text' for name in topology.REQUIRED_MODIFICATIONS}
        entries['modification_1'] = 'x' * 4000 + 'EXCLUDED_SUFFIX'
        for count, expected in ((4, True), (5, False)):
            def judge(name, prompt, schema):
                self.assertNotIn('EXCLUDED_SUFFIX', prompt)
                return {'entries': {key: {'specific': index >= count, 'note': 'control'}
                                    for index, key in enumerate(entries)}}

            with patch.object(documents_judge, 'documents', return_value={'design_decisions.md': entries}):
                result = documents_judge.review(None, judge)
            self.assertEqual(result['pass'], expected)
            self.assertEqual(result['documents']['design_decisions.md']['truncated_entries'], ['modification_1'])


if __name__ == '__main__':
    unittest.main()
