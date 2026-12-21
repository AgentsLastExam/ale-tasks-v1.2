"""Offline, standard-library regression checks; no submission programs are run."""

import copy
import json
import random
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import replay
import verify


class Records(unittest.TestCase):
    def setUp(self):
        self.financials = dict.fromkeys(verify.FINANCIAL_FIELDS)
        self.financials.update(total_assets=273720000000, total_liabilities=174801000000,
                               stockholders_equity=94421000000, eps_basic=5.10)
        self.record = dict(ticker="UNH", company_name="UnitedHealth", cik="0000731766",
                           fiscal_year_end="2023-12-31", filing_date="2024-02-28",
                           financials=self.financials.copy())

    def test_printed_balance_not_identity(self):
        self.record["financials"]["total_assets"] = 273720000000.0
        self.assertTrue(verify.schema_valid(self.record))
        hits = verify.financial_correct(self.record, self.financials)
        self.assertTrue(all(hits.values()))
        self.assertFalse(verify.field_correct("stockholders_equity", 89014000000, 89288000000))
        self.assertFalse(verify.field_correct("revenue", 94692000000, 94471000000))
        self.assertFalse(verify.field_correct("net_income", -123000001, -123000000))
        self.assertFalse(verify.field_correct("eps_basic", 5.11, 5.10))

    def test_required_null(self):
        self.financials["total_liabilities"] = None
        self.record["financials"]["total_liabilities"] = None
        self.assertTrue(all(verify.financial_correct(self.record, self.financials).values()))
        del self.record["financials"]["total_liabilities"]
        hits = verify.financial_correct(self.record, self.financials)
        self.assertEqual(sum(hits.values()), 9)
        self.assertFalse(all(hits[field] for field in verify.BALANCE_FIELDS))

    def test_rerun_is_record_agreement_not_proof_of_execution(self):
        rerun = json.loads(json.dumps(self.record, sort_keys=True))
        self.assertTrue(verify.passes_agree(self.record, rerun))
        rerun["financials"]["eps_basic"] = 5.11
        self.assertFalse(verify.passes_agree(self.record, rerun))
        self.record["financials"]["revenue"] = 1
        rerun = copy.deepcopy(self.record)
        rerun["financials"]["revenue"] = True
        self.assertFalse(verify.passes_agree(self.record, rerun))
        self.record["financials"] = dict.fromkeys(verify.FINANCIAL_FIELDS, 0)
        self.assertFalse(verify.passes_agree(self.record, self.record))
        self.record["financials"]["eps_basic"] = 5.10
        self.assertTrue(verify.passes_agree(self.record, self.record))

    def test_dates(self):
        for value in ("", "2023-02-29", "20240101"):
            self.record["fiscal_year_end"] = value
            self.assertFalse(verify.schema_valid(self.record))
        self.record["fiscal_year_end"] = "2024-02-29"
        self.assertTrue(verify.schema_valid(self.record))

    def test_gate_not_order_controls_structured_credit(self):
        stem = "UNH_10K_2023"
        qa = {"Q3": {"ranking": sorted(verify.TICKERS)},
              "Q1": {"ticker": "UNH", "pct_increase": 10},
              "Q2": {"ticker": "UNH", "fiscal_year": 2023, "operating_margin_pct": 5}}
        index = verify.FilingIndex()
        key = {stem: self.record}, {stem: [self.record["company_name"]]}, qa, index
        with patch.object(verify, "load_key", return_value=key), \
             patch.object(verify, "read_regular", return_value=b"text"), \
             patch.object(verify, "VALIDATION_STEMS", [stem]), \
             patch.object(verify, "load_json", side_effect=lambda path: qa if path.name == "qa_answers.json"
                          else self.record), patch.object(index, "coverage") as coverage:
            coverage.return_value = 0.01, 0.006
            observed = {stem: ('observed', json.loads(json.dumps(self.record, sort_keys=True)))}
            partial = verify.score(observed)
            self.assertEqual(partial["second_pass"], 1)
            self.assertEqual(partial["identifiable_raw_share"], 0.01)
            self.assertAlmostEqual(partial["weighted_score_before_rounding"], 0.9006)
            different = copy.deepcopy(self.record)
            different['financials']['eps_basic'] = 22.1
            for evidence in ({}, {stem: ('observed', different)}, {stem: ('timeout', self.record)}):
                failed = verify.score(evidence)
                self.assertEqual(failed['second_pass'], 0)
                self.assertAlmostEqual(failed['weighted_score_before_rounding'], 0.8006)
                for name in verify.WEIGHTS.keys() - {'second_pass'}:
                    self.assertEqual(partial[name], failed[name])
            canned = verify.score({stem: ('unchanged without statements', None)})
            self.assertEqual(canned['unchanged_without_statements'], 1)
            self.assertEqual(canned['second_pass'], 0)
            key[0][stem] = different
            imperfect = verify.score(observed)
            self.assertEqual(imperfect['second_pass'], 1)
            self.assertEqual(imperfect['financial_accuracy'], 0.9)
            coverage.return_value = 0.009, 0.006
            gated = verify.score(observed)
            self.assertEqual(gated["second_pass"], 0)
            self.assertEqual(gated["financial_accuracy"], 0)
            self.assertAlmostEqual(gated["reward"], 0.2506)

    def test_replay_and_withheld_statements(self):
        with tempfile.TemporaryDirectory(dir=Path.cwd()) as folder, \
             patch.object(tempfile, 'tempdir', folder), \
             patch.object(replay.os, 'environ', {'ORBIT_STAGE_DIR': '/opt/orbit/tests'}), \
             patch.object(replay.os, 'geteuid', return_value=0), \
             patch.object(subprocess, 'run') as process:
            base = Path(folder)
            stems = ['responsive', 'canned', 'fails', 'slow', 'rejects_missing']
            self.assertEqual(replay.observe(base, stems), {})
            process.assert_not_called()
            workflow = base / 'output/workflow'
            workflow.mkdir(parents=True)
            (workflow / 'run.sh').touch()
            manifest = base / 'input/filings/manifest.json'
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps([{'local_path': stem + '.pdf'} for stem in stems]))

            def simulate(args, **options):
                if args[0] == '/usr/bin/pdfseparate':
                    Path(args[-1]).touch()
                    return
                self.assertEqual((options['user'], options['group'], options['extra_groups']),
                                 (65534, 65534, []))
                for required in ('--no-new-privs', '--unshare-net', '--unshare-pid', '--cap-drop'):
                    self.assertIn(required, args)
                self.assertNotIn('ORBIT_STAGE_DIR', options['env'])
                mounts = {args[pos+2]: Path(args[pos+1]) for pos, item in enumerate(args)
                          if item in ('--ro-bind', '--ro-bind-try')}
                self.assertEqual(set(mounts), {'/bin', '/usr', '/lib', '/lib64', '/opt/python',
                                               '/etc/fonts', '/etc/ld.so.cache', '/input/schema',
                                               '/workflow', args[-2], '/input/entry.json'})
                self.assertNotEqual(mounts['/workflow'], workflow)
                self.assertTrue((mounts['/workflow'] / 'run.sh').is_file())
                pdf = mounts[args[-2]]
                self.assertEqual(json.loads(mounts['/input/entry.json'].read_text()),
                                 {'local_path': pdf.name})
                control = pdf.parent != base / 'input/validation'
                if pdf.stem == 'slow' and control:
                    raise subprocess.TimeoutExpired(args, options['timeout'])
                record = self.record
                if control:
                    record = (dict(self.record, company_name='changed') if pdf.stem == 'canned'
                              else {'financials': dict.fromkeys(verify.FINANCIAL_FIELDS)})
                failed = pdf.stem == 'fails' or (control and pdf.stem == 'rejects_missing')
                options['stdout'].write(b'ready\n' + json.dumps(record).encode())
                return subprocess.CompletedProcess(args, int(failed))

            process.side_effect = simulate
            results = replay.observe(base, stems)
            self.assertEqual([results[stem][0] for stem in stems],
                             ['observed', 'unchanged without statements', 'nonzero exit',
                              'control timeout', 'observed'])
            self.assertTrue(verify.passes_agree(self.record, results['responsive'][1]))
            process.side_effect = None
            with self.assertRaisesRegex(RuntimeError, 'no unrestricted fallback'):
                replay.observe(base, stems)


class Questions(unittest.TestCase):
    def test_precision_types_and_independence(self):
        key = {"Q1": {"ticker": "MSFT", "pct_increase": 161.9},
               "Q2": {"ticker": "WMT", "fiscal_year": 2023, "operating_margin_pct": 3.37},
               "Q3": {"ranking": sorted(verify.TICKERS)}}
        correct = copy.deepcopy(key)
        correct["Q2"].update(fiscal_year=2023.0, operating_margin_pct=round(100 * 20428 / 605881, 2))
        self.assertEqual(sum(verify.qa_scores(correct, key).values()), 3)
        for question, field, wrong in (
            ("Q1", "pct_increase", 161.8), ("Q1", "pct_increase", 162.0),
            ("Q1", "pct_increase", "161.9"), ("Q2", "fiscal_year", "2023"),
            ("Q2", "operating_margin_pct", round(100 * 20428 / 611289, 2)),
            ("Q2", "operating_margin_pct", "3.37"), ("Q2", "operating_margin_pct", 3.374),
            ("Q3", "ranking", ["AAPL", "BAC"]),
        ):
            with self.subTest(question=question, wrong=wrong):
                answers = copy.deepcopy(correct)
                answers[question][field] = wrong
                scores = verify.qa_scores(answers, key)
                self.assertEqual(scores[question], 0)
                self.assertEqual(sum(scores.values()), 2)


class RawText(unittest.TestCase):
    def test_order_identity_and_valid_alternatives(self):
        index = verify.FilingIndex()
        randomizer = random.Random(19)
        common = [" ".join(str(randomizer.randrange(100000)) for _ in range(100))
                  for _ in range(20)]
        documents = {}
        for year in (2015, 2016):
            stem = f"WMT_10K_{year}"
            pages = [f"For the fiscal year ended January 31, {year}\n{table}\n"
                     + " ".join(str(randomizer.randrange(100000)) for _ in range(25))
                     for table in common]
            pages[0] = "United States Securities and Exchange Commission Washington\n" + pages[0]
            documents[year] = pages
            index.add(stem, "\n".join(f"{page}\nfile:///test.html {number}/20\n"
                                      for number, page in enumerate(pages, 1)))
        ordered = "\n".join(documents[2016])
        exhibit = "\nEXHIBIT 13\n" + "annual report " * 2000
        valid = "Source: WMT_10K_2016\n" + ordered.replace(" ", "  \n") + exhibit
        self.assertGreater(index.coverage(stem, valid)[1], 0.98)
        self.assertLess(index.coverage(stem, exhibit + "\n" + ordered)[1], 0.6)
        self.assertLess(index.coverage(stem, "\n".join(documents[2015]))[0], verify.NEARLY_EMPTY)
        self.assertEqual(index.coverage(stem, "the of and to in " * 500), (0, 0))
        self.assertTrue(0.05 < index.coverage(stem, "\n".join(pages[4:8]))[1] < 0.3)
        randomizer.shuffle(pages)
        attributable, score = index.coverage(stem, "\n".join(pages))
        self.assertGreater(attributable, 0.95)
        self.assertLess(score, 0.6)


if __name__ == "__main__":
    unittest.main()
