"""Offline artifact and scoring regressions. No submitted program is executed."""

import csv
import io
import json
import os
from pathlib import Path
import pwd
import tempfile
import unittest
from unittest.mock import patch

import marc_scoring as scoring
from marc_scoring import CSV, MEMO, PLAN, QA, XML
import verify


def outcome(files, status=0):
    return dict(outputs=files, exit_code=status, too_many_processes=False, timed_out=False, problems={})


class ScoringTest(unittest.TestCase):
    def setUp(self):
        folder = verify.HERE / 'fixtures' / 'sparse_authority'
        self.case = verify.Case('sparse_authority', folder)
        self.files = verify._read_reference(folder / 'reference_outputs')
        self.expected = self.case.expected

    def points(self, changes):
        return scoring.compare(self.files | changes, self.expected)[0]

    def result(self, public, hidden, submitted=None):
        return verify.score_runs(self.case, [self.case], self.files if submitted is None else submitted,
                                 {'public': public, self.case.name: hidden})

    def test_valid_alternatives(self):
        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=scoring.COLUMNS[::-1])
        writer.writeheader()
        row = scoring.decision_rows(self.files[CSV])[0]
        writer.writerow(row | {'reason': '035$a already identifies the existing instance.'})
        changes = {CSV: output.getvalue().encode('utf-8-sig'),
                   XML: self.files[XML].replace(b'tag="100" ind1="1"', b'ind1="1" tag="100"'),
                   MEMO: self.files[MEMO].replace(b'Remediation Overlay', b'**Remediation**\nOverlay'),
                   PLAN: json.dumps(self.expected[PLAN], sort_keys=True).encode()}
        self.assertEqual(self.points(changes), 80)
        self.assertTrue(scoring.agreement(self.files, self.files | changes)[0])

    def test_memo_confined_to_handoff(self):
        memo = self.files[MEMO]
        empty = b'## Decisions\n## Unresolved assumptions\n' + memo.split(b'## Profiles')[1]
        for bad in (None, empty, b'Decisions: Matching done.\nUnresolved assumptions: None.\n' + memo.split(b'## Profiles')[1],
                    memo + b'\nReceived 64 records.', memo + b'\nActive records: 56',
                    memo + b'\n1 record was converted to RDA.', memo + b'\n2 OCLC matches.',
                    memo + b'\nConverted 1 record to RDA.', memo + b'\n28 records matched an existing FOLIO instance.',
                    memo + b'\nAll updates were matched by ISBN.',
                    memo + b'\nAuthority replacements: 2', memo.replace(b'inP102', b'inP999'),
                    memo.replace(b'The OCLC number identifies', b'The ISBN identifies'),
                    memo.replace(b'Unresolved assumptions', b'Notes'), memo.replace(b'Create item', b'')):
            with self.subTest(memo=bad):
                self.assertEqual(self.points({MEMO: bad}), 77)
                saved = self.files | {MEMO: bad}
                result = self.result(outcome(self.files), outcome(self.files), saved)
                self.assertEqual(result['score'], 100 - 10 * 3 / 80)
                self.assertEqual(result['reward'], 0.99)
                self.assertEqual(result['hidden_passed'], 1)
                self.assertTrue(scoring.agreement(saved, self.files)[0])
        none = memo.split(b'## Unresolved')[0] + b'Unresolved assumptions: None.\n## Profiles' + memo.split(b'## Profiles')[1]
        self.assertEqual(self.points({MEMO: none}), 80)
        self.assertEqual(self.points({MEMO: none.replace(b'None.', b'Nothing outstanding.') +
                                      b'\nAll updates were matched by OCLC.'}), 80)

    def test_active_record_scope(self):
        memo = self.files[MEMO]
        for note in (b'18 active records use electronic media.', b'All 32 active 650 fields were mapped.',
                     b'Of which 12 active records require edits.', b'7 active records per batch.'):
            self.assertEqual(self.points({MEMO: memo + b'\n' + note}), 80)
        for note in (b'Retained 31 active records.', b'31 active records in total.', b'Active records totaled 31.'):
            self.assertEqual(self.points({MEMO: memo + b'\n' + note}), 77)

    def test_reasons_are_not_decisions(self):
        original = b'The catalog already holds this OCLC number.'
        for bad in (b'', b'update_instance', b'Update instance.', b'Matched on ISBN.', b'No match; create a new instance.',
                    b'The OCLC identifier was not found.',
                    b'Matched on OCLC (OCoLC)999999999.', b'Matched instance inP999 on OCLC.'):
            changed = self.files | {CSV: self.files[CSV].replace(original, bad)}
            self.assertTrue(scoring.agreement(changed, self.files)[0])
            self.assertEqual(self.points(changed), 78)
            self.assertEqual(self.result(outcome(changed), outcome(self.files))['score'], 100 - 15 * 2 / 80)

    def test_fallback_provenance(self):
        changes = {CSV: self.files[CSV].replace(b',oclc,', b',isbn,').replace(
                       b'The catalog already holds this OCLC number.', b'OCLC unmatched; found by ISBN 978-1-60000-000-1.'),
                   PLAN: self.files[PLAN].replace(b'"oclc"', b'"isbn"'),
                   XML: self.files[XML].replace(b'</record>', b'<datafield tag="020" ind1=" " ind2=" ">'
                                                b'<subfield code="a">9781600000001</subfield></datafield></record>'),
                   MEMO: self.files[MEMO].replace(b'The OCLC number', b'The ISBN')}
        good = self.files | changes
        expected = scoring.expected_forms(good)
        self.assertEqual(scoring.compare(good, expected)[0], 80)
        alternative = good | {CSV: good[CSV].replace(b'OCLC unmatched; found by ISBN', b'No hit on OCLC; ISBN match')}
        self.assertEqual(scoring.compare(alternative, expected)[0], 80)
        bad = good | {CSV: good[CSV].replace(b'ISBN 978-1-60000-000-1', b'ISBN in 020$a ((OCoLC)762045123)')}
        self.assertEqual(scoring.compare(bad, expected)[0], 78)

    def test_create_and_duplicate_reasons(self):
        row = scoring.decision_rows(self.files[CSV])[0]
        variants = [('create_instance', 'no_match', 'No inventory record matched; add this title.'),
                    ('suppress_duplicate', 'duplicate_oclc', 'A richer copy shares the same OCLC.')]
        for action, key, reason in variants:
            decision = row | dict(action=action, match_key=key, matched_instance_hrid='', reason=reason)
            controls = [(reason, 1), ('Matched existing instance on OCLC.', 0)]
            if key == 'duplicate_oclc':
                controls.extend([('Duplicate of incoming record ocn762045123.', 1),
                                 ('Duplicate of incoming record ocn99999.', 0), ('Not a duplicate.', 0)])
            for text, correct in controls:
                result = scoring.handoff.check_reasons([decision | dict(reason=text)], [decision],
                                                        self.expected[PLAN], self.expected[XML])
                self.assertEqual(result['correct'], correct)

    def test_boolean_and_plan_diagnostics(self):
        for bad in (b'0', b'1', b'1.0', b'"false"', b'null'):
            files = self.files | {PLAN: self.files[PLAN].replace(b'false', bad)}
            self.assertFalse(scoring.agreement(files, files)[0])
            self.assertEqual(self.points(files), 55)
        files = self.files | {PLAN: self.files[PLAN].replace(b'TC331.M67', b'TC331')}
        points, checks = scoring.compare(files, self.expected)
        self.assertEqual(points, 55)
        counts = checks['diagnostics'][PLAN]['components_correct']
        self.assertEqual((counts['holdings'], counts['instance'], counts['item']), (0, 1, 1))

    def test_rda_conversion_is_a_change(self):
        source = (self.case.inputs / 'legacy_records.xml').read_bytes()
        incoming = scoring.load(XML, source, strict=True)
        self.assertNotEqual(incoming, self.expected[XML])

        def rda_fields(records):
            return [field for field in records[0][2] if field[0] in {'040', '245', '336', '337', '338'}]

        self.assertEqual(rda_fields(incoming), rda_fields(self.expected[XML]))
        self.assertIs(self.expected[PLAN]['records'][0]['srs']['rdaConverted'], False)
        self.assertEqual(self.expected[QA]['rda_conversions'], 0)
        always_true = self.files | {PLAN: self.files[PLAN].replace(b'false', b'true'),
                                   QA: json.dumps(self.expected[QA] | {'rda_conversions': 1}).encode()}
        self.assertAlmostEqual(self.points(always_true), 55 - 10 / 9)
        legacy = scoring.load(XML, source.replace(b'<subfield code="e">rda</subfield>', b''), strict=True)
        self.assertNotEqual(rda_fields(legacy), rda_fields(self.expected[XML]))
        converted = scoring.expected_forms(always_true)
        self.assertEqual(scoring.compare(always_true, converted)[0], 80)
        self.assertAlmostEqual(scoring.compare(self.files, converted)[0], 55 - 10 / 9)
        cases = [verify.Case(name, self.case.inputs.parent) for name in (*verify.HIDDEN, self.case.name)]
        runs = {case.name: outcome(self.files) for case in cases}
        runs.update(public=outcome(self.files), sparse_authority=outcome(always_true))
        result = verify.score_runs(self.case, cases, self.files, runs)
        self.assertAlmostEqual(result['score'], 96.9692, places=4)
        self.assertEqual(result['hidden_passed'], 6)

    def test_sparse_authority_qa_and_hidden_partial_credit(self):
        files = self.files | {QA: self.files[QA].replace(b'"authority_replacements": 1', b'"authority_replacements": 2')}
        result = self.result(outcome(files), outcome(files), files)
        self.assertAlmostEqual(result['score'], 98.75)
        self.assertEqual(result['hidden_passed'], 0)
        self.assertEqual(result['hidden_migration_fraction'], 1)
        checks = result['hidden'][self.case.name]['detail']
        self.assertEqual([checks['earned'][key] for key in (XML, CSV, PLAN)], [25, 15, 25])
        self.assertEqual(checks['diagnostics'][QA]['wrong_counts'], ['authority_replacements'])
        self.assertEqual(self.points({QA: b'{}'}), 70)

    def test_small_private_errors_remain_visible(self):
        cases = [verify.Case(name, self.case.inputs.parent) for name in (*verify.HIDDEN, self.case.name)]
        runs = {case.name: outcome(self.files) for case in cases}
        runs['public'] = outcome(self.files)
        self.assertEqual(verify.score_runs(self.case, cases, self.files, runs)['reward'], 1)
        for change in ({QA: json.dumps(self.expected[QA] | {'authority_replacements': 2}).encode()},
                       {MEMO: None}, {CSV: self.files[CSV].replace(b'OCLC number.', b'ISBN.')}):
            runs[self.case.name] = outcome(self.files | change)
            result = verify.score_runs(self.case, cases, self.files, runs)
            self.assertGreater(result['score'], 99.5)
            self.assertEqual(result['reward'], 0.99)
            self.assertEqual(result['hidden_passed'], 6)
            self.assertEqual(result['hidden_migration_fraction'], 1)

    def test_ordering_and_exit_status(self):
        good = outcome(self.files)
        error = outcome(self.files, 3)
        self.assertEqual(self.result(good, good)['reward'], 1)
        self.assertEqual(self.result(error, good)['reward'], 0.75)
        self.assertEqual(self.result(good, error)['reward'], 0.35)
        self.assertEqual(self.result(error, error)['reward'], 0.10)
        self.assertEqual(self.result(good | {'timed_out': True}, error)['reward'], 0.10)
        self.assertEqual(self.result(outcome({}), outcome({}))['reward'], 0.10)
        wrong = self.files | {PLAN: self.files[PLAN].replace(b'inP102', b'inP103'),
                              CSV: self.files[CSV].replace(b'inP102', b'inP103')}
        result = self.result(good, outcome(wrong))
        self.assertLess(0.35, result['reward'])
        self.assertLess(result['score'], 98.75)

    def test_static_work_is_not_execution(self):
        for saved, credit in ((self.files, 10), ({XML: self.files[XML]}, 3.125), ({}, 0)):
            result = verify.score_runs(self.case, [self.case], saved, {})
            self.assertEqual(result['score'], credit)
            self.assertEqual(result['saved_points'], credit)
            self.assertEqual(result['artifact_points'] + result['rerun_points'] + result['hidden_points'], 0)
        good = outcome(self.files)
        self.assertEqual(self.result(good, good, {})['score'], 80)
        stale = self.files | {QA: json.dumps(self.expected[QA] | {'authority_replacements': 2}).encode()}
        self.assertAlmostEqual(self.result(good, good, stale)['score'], 90 - 10 / 72)

    def test_migration_diagnostics_separate_abbreviated_logic(self):
        cases = [verify.Case(name, self.case.inputs.parent) for name in (*verify.HIDDEN, self.case.name)]
        runs = {case.name: outcome(self.files) for case in cases}
        runs['public'] = outcome(self.files)
        wrong_copy = self.files | {name: self.files[name].replace(b'Field notes', b'Vendor copy')
                                   for name in (PLAN, XML)}
        runs['duplicate_later_stronger'] = outcome(wrong_copy)
        keep_first = verify.score_runs(self.case, cases, self.files, runs)
        self.assertAlmostEqual(keep_first['score'], 100 - 65 * 50 / 560)
        plan = json.loads(self.files[PLAN])
        record = plan['records'][0]
        record.update(action='create_instance', match_key='no_match', matched_instance_hrid='', source_record_id='')
        del record['holdings']['holdingsHrid']
        missed = self.files | {CSV: self.files[CSV].replace(b'oclc,inP102,update_instance,The catalog already holds this OCLC number.',
                                                            b'no_match,,create_instance,No inventory match.'),
                               PLAN: json.dumps(plan).encode(),
                               MEMO: self.files[MEMO].replace(b'The OCLC number identifies instance inP102. Overlay',
                                                               b'No inventory match. Create'),
                               QA: json.dumps(self.expected[QA] | {'create_instance_actions': 1,
                                                                   'update_instance_actions': 0}).encode()}
        for name in ('isbn_fallback', 'lccn_fallback'):
            runs[name] = outcome(missed)
        abbreviated = verify.score_runs(self.case, cases, self.files, runs)
        self.assertAlmostEqual(abbreviated['score'], 84.39484, places=4)
        self.assertLess(abbreviated['score'], 85)
        self.assertEqual(abbreviated['hidden_passed'], 4)
        self.assertLess(abbreviated['hidden_migration_fraction'], keep_first['hidden_migration_fraction'])
        self.assertLess(keep_first['hidden_migration_fraction'], 1)

    def test_submission_and_rerun_copy(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder:
            source, target = Path(folder) / 'project', Path(folder) / 'copy'
            outputs = source.joinpath(*verify.PUBLIC_OUTPUTS)
            outputs.mkdir(parents=True)
            (source / 'scripts').mkdir()
            source.joinpath(*verify.CLI).write_bytes(b'not executed')
            self.assertEqual(set(verify.read_submission(source)[1]), set(scoring.OUTPUTS))
            for name in scoring.LOADERS:
                (outputs / name).write_bytes(self.files[name])
            saved, problems = verify.read_submission(source)
            self.assertEqual(set(problems), {MEMO})
            self.assertIsNone(saved[MEMO])
            with patch('os.fchown'):
                verify.isolation.copy_tree(source, target, pwd.getpwuid(os.getuid()), 100, 65536, omit_outputs=True)
            self.assertFalse((target / 'outputs').exists())
            self.assertTrue(target.joinpath(*verify.CLI).is_file())
            self.assertTrue((outputs / CSV).is_file())


if __name__ == '__main__':
    unittest.main()
