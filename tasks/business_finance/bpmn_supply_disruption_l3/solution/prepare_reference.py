"""Apply the local policy revision to output copies of the pinned reference."""

import json
import sys
from pathlib import Path


def reference_files(assets):
    xml = (assets / 'modified_process.bpmn20.xml').read_bytes()
    previous = b"${out_executive_cost_decision == 'rejected'}"
    refusal = (b"${out_financial_approval != 'approved' || "
               b"(out_executive_cost_decision != 'approved' && out_executive_cost_decision != 'approved_with_conditions')}")
    if xml.count(previous) != 1 or b'<!DOCTYPE' in xml.upper():
        raise ValueError('Unexpected reference cost decision')
    xml = xml.replace(previous, refusal)
    changes = json.loads((assets / 'structural_changes.json').read_bytes())
    entry = changes['modifications']['modification_18']
    entry['description'] += ' Either cost refusal flags a shortfall requiring adjustment and revalidation.'
    entry['elements']['rejection_flow'] = 'flow_execCost_rejected'
    rules = json.loads((assets / 'business_rules_compliance.json').read_bytes())
    rules['rules']['rule_21']['enforced_by'].append({
        'element': 'flow_execCost_rejected',
        'how': 'Finance must approve and Executive must approve outright or with conditions. Otherwise the shortfall forces adjustment.'})
    rules['rules']['rule_20']['enforced_by'].append({
        'element': 'task_mixPreValidation',
        'how': 'The Supply Chain Lead checks the SKU breakdown against the use limits and a total of 100%. An invalid proposal fails pre-validation.'})
    return {
        'modified_process.bpmn20.xml': xml,
        'structural_changes.json': json.dumps(changes, indent=2, ensure_ascii=False).encode(),
        'business_rules_compliance.json': json.dumps(rules, indent=2, ensure_ascii=False).encode(),
    }


if __name__ == '__main__':
    for filename, contents in reference_files(Path(__file__).parent / 'assets').items():
        (Path(sys.argv[1]) / filename).write_bytes(contents)
