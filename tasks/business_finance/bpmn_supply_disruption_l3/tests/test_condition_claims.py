"""Offline condition-citation regressions; no submitted programs or engine required."""

import copy
import unittest

import scoring


class ConditionClaims(unittest.TestCase):
    def setUp(self):
        self.model = scoring.Model(scoring.parse_xml(f'''<definitions xmlns="{scoring.BPMN_NS}">
          <process id="{scoring.MODIFIED_PROCESS_KEY}">
            <exclusiveGateway id="decision" default="fallback"/>
            <exclusiveGateway id="other_decision" default="other_fallback"/>
            <userTask id="review"/>
            <endEvent id="done"/>
            <sequenceFlow id="accepted" sourceRef="decision" targetRef="review">
              <conditionExpression>${{status == 'accepted'}}</conditionExpression>
            </sequenceFlow>
            <sequenceFlow id="large" sourceRef="decision" targetRef="review">
              <conditionExpression>${{amount > 10}}</conditionExpression>
            </sequenceFlow>
            <sequenceFlow id="fallback" sourceRef="decision" targetRef="done"/>
            <sequenceFlow id="review_done" sourceRef="review" targetRef="done"/>
            <sequenceFlow id="other_branch" sourceRef="other_decision" targetRef="done">
              <conditionExpression>${{priority == 'high'}}</conditionExpression>
            </sequenceFlow>
            <sequenceFlow id="other_fallback" sourceRef="other_decision" targetRef="done"/>
          </process>
        </definitions>'''.encode()))
        self.conditions = ["${status == 'accepted'}", '${amount > 10}']

    def matches(self, **elements):
        return scoring.modification_ok(self.model, {
            'description': 'Route requests according to status and amount.', 'elements': elements})

    def test_default_references_do_not_hide_gateway_conditions(self):
        base = {'gateway': 'decision', 'conditions': self.conditions}
        self.assertTrue(self.matches(**base))
        for default in ('fallback', ['fallback']):
            for conditional in ([], ['accepted', 'large']):
                with self.subTest(default=default, conditional=conditional):
                    self.assertTrue(self.matches(**base, default_flow=default,
                        trigger_flow='fallback', conditional_flows=conditional))
        self.assertTrue(self.matches(gateway='decision', default_flow='fallback',
            conditional_flows=['large', 'accepted'], conditions=self.conditions[::-1]))

    def test_scalar_list_and_expression_representation_invariance(self):
        for cited in ('large', ['large']):
            for condition in ('${amount > 10}', '${ amount gt 10 }', '#{10 lt amount}', 'amount > 10'):
                with self.subTest(cited=cited, condition=condition):
                    self.assertTrue(self.matches(gateway='decision', default_flow='fallback',
                        conditional_flows=cited, condition=condition))
        self.assertTrue(self.matches(gateway='decision', default_flow='fallback',
            conditional_flows=['accepted'], condition='${"accepted" eq status}'))

    def test_false_conditions_still_fail(self):
        for wrong in ('${amount >= 10}', '${amount < 10}', "${status == 'rejected'}",
                      '${quantity > 10}', '${false}', "${priority == 'high'}"):
            with self.subTest(wrong=wrong):
                self.assertFalse(self.matches(gateway='decision', default_flow='fallback',
                    conditional_flows=['accepted', 'large'], conditions=[self.conditions[0], wrong]))
        self.assertFalse(self.matches(gateway='decision', default_flow='fallback',
            condition="${priority == 'high'}"))

    def test_explicit_flow_claim_cannot_borrow_another_condition(self):
        for key in ('flow', 'flow_id', 'sequence_flow', 'flows'):
            for flow in ('accepted', 'fallback', 'review_done'):
                with self.subTest(key=key, flow=flow):
                    self.assertFalse(self.matches(gateway='decision', **{key: [flow]}, condition='${amount > 10}'))
                    self.assertFalse(self.matches(gateway='decision', **{key: flow}, condition='${amount > 10}'))
            self.assertTrue(self.matches(**{key: ['large']}, condition='${amount > 10}'))
        for defaults in ({}, {'default_flow': 'fallback'}):
            self.assertFalse(self.matches(gateway='decision', **defaults,
                conditional_flows=['accepted'], condition='${amount > 10}'))
        self.assertFalse(self.matches(default_flow='fallback', condition='${amount > 10}'))
        self.assertTrue(self.matches(flow='large', condition='${amount > 10}'))

    def test_identifiers_do_not_determine_credit(self):
        names = {identity: 'renamed_' + identity for identity in self.model.all_ids
                 if identity != scoring.MODIFIED_PROCESS_KEY}
        for element in self.model.root.iter():
            for attribute in ('id', 'sourceRef', 'targetRef', 'default'):
                if element.get(attribute) in names:
                    element.set(attribute, names[element.get(attribute)])
        self.model = scoring.Model(self.model.root)
        self.assertTrue(self.matches(gateway=names['decision'], default_flow=names['fallback'],
            conditional_flows=[names['large'], names['accepted']], conditions=self.conditions))
        self.assertFalse(self.matches(gateway=names['decision'], default_flow=names['fallback'],
            conditional_flows=[names['large']], condition='${amount >= 10}'))

    def test_nested_edge_claims_keep_their_scope(self):
        branches = [{'flow': 'accepted', 'condition': self.conditions[0]},
                    {'flow': 'large', 'condition': self.conditions[1]}]
        self.assertTrue(self.matches(gateway='decision', default_flow='fallback', branches=branches))
        wrong = copy.deepcopy(branches)
        wrong[1]['condition'] = self.conditions[0]
        self.assertFalse(self.matches(gateway='decision', default_flow='fallback', branches=wrong))

    def test_invalid_references_are_not_hidden_by_a_matching_condition(self):
        for flows in (['accepted', 'missing'], ['accepted', 'decision']):
            with self.subTest(flows=flows):
                self.assertFalse(self.matches(gateway='decision', default_flow='fallback',
                    conditional_flows=flows, condition=self.conditions[0]))

    def test_changed_model_requires_changed_documentation(self):
        source, target, _ = self.model.flows['large']
        self.model.flows['large'] = (source, target, '${amount <= 10}')
        self.assertFalse(self.matches(gateway='decision', default_flow='fallback',
            conditional_flows=['large'], condition=self.conditions[1]))
        self.assertTrue(self.matches(gateway='decision', default_flow='fallback',
            conditional_flows=['large'], condition='${amount le 10}'))

    def test_default_expression_is_not_a_conditional_edge(self):
        source, target, _ = self.model.flows['fallback']
        self.model.flows['fallback'] = (source, target, "${status == 'rejected'}")
        self.assertFalse(self.matches(gateway='decision', default_flow='fallback',
            condition="${status == 'rejected'}"))
        self.assertTrue(self.matches(gateway='decision', default_flow='fallback',
            conditional_flows=['accepted'], condition=self.conditions[0]))


if __name__ == '__main__':
    unittest.main()
