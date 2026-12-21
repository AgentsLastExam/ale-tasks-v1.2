"""Offline export regressions. SEGMENT_FIXTURE can point to a local copy of tests/assets."""

import csv
import io
import json
import os
import unittest
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from unittest.mock import patch

import score_segmentation as grader


def table(rows, delimiter):
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter=delimiter)
    writer.writeheader()
    writer.writerows(rows)
    return stream.getvalue()


def rounded(result):
    return float(Decimal(str(result['score'])).quantize(Decimal('0.01'), ROUND_HALF_UP))


class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets = Path(os.environ.get('SEGMENT_FIXTURE', Path(__file__).with_name('assets')))
        cls.ref = grader.load_reference(cls.assets)

    def setUp(self):
        self.seg = json.loads((self.assets / 'segment_definition.json').read_text())
        self.rows = list(csv.DictReader(io.StringIO((self.assets / 'audience_roster.csv').read_text())))
        self.overlap = list(csv.DictReader(io.StringIO((self.assets / 'overlap_report.tsv').read_text()), delimiter='\t'))
        self.seg['activation_channels'] = {
            'sms': {'eligibility_field': 'sms_eligible', 'required_value': 1},
            'push': {'eligibility_field': 'push_eligible', 'required_value': 1}}
        self.seg['suppression_rules'] = [
            {'field': 'support_tickets_90d', 'operator': '>=', 'value': 1, 'reason': 'Open ticket'}]

    def grade(self):
        files = {'segment_definition.json': json.dumps(self.seg), 'audience_roster.csv': table(self.rows, ','),
                 'overlap_report.tsv': table(self.overlap, '\t')}
        with patch.object(grader, '_read', side_effect=lambda path: files[path.name]):
            result = grader.score(self.assets, self.ref)
        json.dumps(result, allow_nan=False)
        return result

    def test_reference_and_reordered_subset(self):
        self.assertEqual(grader.score(self.assets, self.ref)['score'], 1)
        fields = (*grader.FLAG_FIELDS, 'engagement_score', 'total_purchases', 'customer_id')
        self.rows = [{key: row[key] for key in fields} for row in reversed(self.rows)]
        self.rows[0]['total_purchases'] += '.0'
        self.overlap.reverse()
        self.seg['high_overlap_threshold_pct'] = 10
        for row in self.overlap:
            row['flag_high_overlap'] = float(row['overlap_pct']) >= 10
        self.assertEqual(self.grade()['score'], 1)

    def test_duplicate_append_and_conflicting_consent(self):
        self.rows += [row.copy() for row in self.rows]
        doubled = self.grade()
        self.assertEqual(doubled['roster_ids'], 0.5)
        self.assertEqual(rounded(doubled), 0.83)
        self.rows[0]['sms_eligible'] = 1 - int(self.rows[0]['sms_eligible'])
        conflict = self.grade()
        self.assertLess(conflict['roster_eligibility'], 1)
        self.rows.reverse()
        self.assertEqual(self.grade(), conflict)

    def test_distinct_minimum_and_keys(self):
        self.rows = self.rows[:50]
        self.assertGreater(self.grade()['score'], 0)
        for key in ('', 'unknown', self.rows[0]['customer_id']):
            self.rows[-1]['customer_id'] = key
            self.assertEqual(self.grade()['score'], 0)

    def test_profile_linkage(self):
        first = self.rows[0]
        other = next(row for row in self.rows if row['ltv'] != first['ltv'])
        first['ltv'], other['ltv'] = other['ltv'], first['ltv']
        result = self.grade()
        self.assertEqual(result['roster']['profile_mismatches'], {'ltv': 2})
        self.assertEqual(rounded(result), 0.99)
        self.rows = [{key: row[key] for key in ('customer_id', *grader.FLAG_FIELDS)} for row in self.rows]
        self.assertEqual(rounded(self.grade()), 0.90)

    def test_optional_source_and_missing_group(self):
        for row in self.rows:
            row['loyalty_tier_y'] = row['loyalty_tier']
        self.assertEqual(self.grade()['score'], 1)
        self.rows[0]['loyalty_tier_y'] = ''
        self.assertEqual(self.grade()['roster']['profile_mismatches'], {'loyalty_tier_y': 1})
        for row in self.rows:
            for name in grader.ENGAGEMENT_FIELDS:
                row.pop(name)
        self.assertFalse(self.grade()['roster']['profile_coverage'])

    def test_privacy(self):
        for name in (' STATE ', 'city_x'):
            self.rows[0][name] = 'restricted'
            self.assertEqual(self.grade()['score'], 0)
            del self.rows[0][name]

    def test_filter_stages_and_both_email_clauses(self):
        predicates = self.seg['filter_predicates']
        predicates.append({'field': 'support_tickets_90d', 'operator': '=', 'value': 0})
        self.assertEqual(self.grade()['score'], 1)
        for item in list(predicates):
            if 'email' in item['field']:
                predicates.remove(item)
                self.assertEqual(self.grade()['segment_definition'], 0.75)
                predicates.append(item)
        self.seg['suppression_rules'][0].update(operator='=', value=0)
        self.assertEqual(self.grade()['segment_definition'], 0.75)

    def test_mapping_and_scope(self):
        push = self.seg['activation_channels']['push']
        for field, value in [('sms_eligible', 1), ('push_eligible', 0), ('push_opt_in', 1)]:
            push.update(eligibility_field=field, required_value=value)
            result = self.grade()
            self.assertEqual(result['segment_definition'], 0.75)
            self.assertEqual(result['roster_eligibility'], 1)
            self.assertEqual(rounded(result), 0.96)
            self.assertGreater(result['definition_checks']['recipients']['push']['ineligible_mapped'], 0)
        self.assertEqual(result['definition_checks']['recipients']['push']['ineligible_mapped'], 3)
        rule = {'scope': 'push', 'field': 'email_opt_out', 'operator': '=', 'value': 1, 'reason': 'Consent'}
        self.seg['suppression_rules'].append(rule)
        result = self.grade()
        self.assertEqual(result['score'], 1)
        self.assertEqual(result['definition_checks']['recipients']['push']['ineligible_mapped'], 0)
        for scope in ('global', 'sms'):
            rule['scope'] = scope
            self.assertLess(self.grade()['segment_definition'], 1)
        self.seg['suppression_rules'].pop()
        push['additional_conditions'] = [{'field': 'email_opt_out', 'operator': '=', 'value': 0}]
        self.assertEqual(self.grade()['score'], 1)

    def test_raw_mapping_on_delivered_customers(self):
        profiles = self.ref['profiles']
        cid = next(cid for cid in profiles.ids if cid not in self.ref['target'] and
                   cid not in self.ref['tickets'] and profiles.value(cid, 'sms_opt_in') == 1)
        self.rows.append({name: 0 if name in grader.FLAG_FIELDS else profiles.value(cid, name)
                          for name in self.rows[0]})
        safe = self.grade()
        self.assertTrue(safe['definition_checks']['channel_checks']['sms'])
        self.seg['activation_channels']['sms']['eligibility_field'] = 'sms_opt_in'
        unsafe = self.grade()
        self.assertFalse(unsafe['definition_checks']['channel_checks']['sms'])
        sms = unsafe['definition_checks']['recipients']['sms']
        self.assertEqual(sms['ineligible_mapped'], 1)
        self.assertEqual(sms['flag_disagreements'], 1)
        self.assertEqual(unsafe['roster'], safe['roster'])
        self.assertAlmostEqual(safe['weighted_score'] - unsafe['weighted_score'], grader.W_SEG_STRUCTURE / 4)
        self.rows.pop()
        self.assertEqual(self.grade()['score'], 1)

    def test_declarations_and_stats(self):
        self.seg['audience_stats']['pct_of_total_profiles'] = 7.51
        self.assertEqual(rounded(self.grade()), 0.98)
        self.seg['governance_applied']['opt_out_compliance'] = 'true'
        self.assertFalse(self.grade()['definition_checks']['governance'])
        self.seg['governance_applied']['opt_out_compliance'] = True
        self.seg['governance_applied']['pii_fields_removed'].remove('state')
        self.seg['created_date'] = 'not a date'
        self.seg['suppression_rules'][0]['reason'] = ''
        result = self.grade()['definition_checks']
        self.assertFalse(result['governance'] or result['metadata'] or result['suppression_rules_include_support_tickets'])

    def test_stale_or_consistently_wrong_push(self):
        for row in self.rows:
            if row['push_opt_in'] == row['email_opt_out'] == '1':
                row['push_eligible'] = row['any_channel_eligible'] = 1
        for push, either in ((101, 193), (104, 196)):
            self.seg['audience_stats'].update(push_eligible=push, any_channel_eligible=either)
            result = self.grade()
            self.assertEqual(result['roster']['eligibility']['push_eligible']['false_positives'], 3)
            push_mapping = result['definition_checks']['recipients']['push']
            self.assertEqual(push_mapping['ineligible_mapped'], 3)
            self.assertEqual(push_mapping['flag_disagreements'], 0)
            self.assertEqual(result['audience_stats'], 0.5)
            self.assertEqual(rounded(result), 0.88)
        self.seg['activation_channels']['push']['additional_conditions'] = [
            {'field': 'email_opt_out', 'operator': '=', 'value': 0}]
        corrected_mapping = self.grade()
        push_mapping = corrected_mapping['definition_checks']['recipients']['push']
        self.assertEqual(push_mapping['ineligible_mapped'], 0)
        self.assertEqual(push_mapping['flag_disagreements'], 3)
        self.assertEqual(corrected_mapping['roster'], result['roster'])
        self.assertFalse(corrected_mapping['definition_checks']['channel_checks']['push'])

    def test_recipient_swap_and_zero_baseline(self):
        selected = next(row for row in self.rows if row['sms_eligible'] == '1' and row['push_eligible'] == '0')
        other = next(row for row in self.rows if row['any_channel_eligible'] == '0')
        for key in grader.FLAG_FIELDS:
            selected[key], other[key] = other[key], selected[key]
        result = self.grade()
        self.assertEqual(result['audience_stats'], 1)
        self.assertEqual(result['roster_ids'], 1)
        self.assertEqual(result['definition_checks']['recipients']['sms']['ineligible_mapped'], 1)
        self.assertEqual(result['definition_checks']['recipients']['sms']['eligible_missed'], 1)
        self.assertLess(rounded(result), 0.95)
        for key in grader.FLAG_FIELDS:
            self.seg['audience_stats'][key] = 0
            for row in self.rows:
                row[key] = 0
        self.assertEqual(self.grade()['roster_eligibility'], 0.25)
        self.assertEqual(rounded(self.grade()), 0.74)

    def test_report_keys_and_metadata(self):
        for key in ('AUD-001', 'AUD-007', ''):
            self.overlap.append(dict(self.overlap[0], existing_audience_id=key))
            self.assertLess(self.grade()['overlap_counts'], 1)
            self.overlap.pop()
        removed = self.overlap.pop()
        self.assertLess(self.grade()['overlap_counts'], 1)
        self.overlap.append(removed)
        for key, value in [('existing_audience_name', 'incorrect'), ('flag_high_overlap', 'yes')]:
            previous = self.overlap[0][key]
            self.overlap[0][key] = value
            self.assertEqual(rounded(self.grade()), 0.99)
            self.overlap[0][key] = previous

    def test_overlap_rounding_and_threshold_boundary(self):
        self.seg['high_overlap_threshold_pct'] = 3
        for row in self.overlap:
            pct = round(float(row['overlap_pct']))
            row.update(overlap_pct=pct, flag_high_overlap=pct >= 3)
        result = self.grade()
        self.assertEqual(result['score'], 1)
        small = result['overlaps']['AUD-004']
        self.assertEqual(small['pct'], 0)
        self.assertAlmostEqual(small['roster_pct_error_pp'], -100 * small['roster_count'] / len(self.rows))
        boundary = next(row for row in self.overlap if row['overlap_pct'] == 3)
        boundary['flag_high_overlap'] = False
        self.assertEqual(rounded(self.grade()), 0.99)
        self.seg['high_overlap_threshold_pct'] = 0
        self.assertEqual(self.grade()['overlap_pct'], 0)

    def test_report_linkage_and_legacy_counts(self):
        removed = next(row for row in self.rows if row['loyalty_tier'] == 'platinum')
        self.rows.remove(removed)
        self.assertFalse(self.grade()['overlaps']['AUD-006']['count_match'])
        self.rows.append(removed)
        for row in self.overlap:
            if row['existing_audience_id'] == 'AUD-001':
                row.update(overlap_count=1, overlap_pct=0.22)
            if row['existing_audience_id'] == 'AUD-002':
                row.update(overlap_count=17, overlap_pct=3.79)
        result = self.grade()
        self.assertEqual(result['overlap_counts'], 0.6667)
        self.assertEqual(result['overlap_pct'], 0.8333)


if __name__ == '__main__':
    unittest.main()
