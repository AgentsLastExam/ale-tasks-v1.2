"""Offline checks of the verifier, independent of gated assets and Orbit."""

import hashlib
import json
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest.mock import patch

from openpyxl import Workbook

from ar_score import COLUMNS, COVERAGE, cell_matches, filing_years, sample_group, score_files, score_workbook


class RegressionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(dir=".")
        self.addCleanup(temporary.cleanup)
        self.folder = Path(temporary.name)
        self.book = self.folder / "final_dataset.xlsx"
        self.reference = {
            "samples": [{"row_id": "炬芯科技周正宇", "column": "姓名", "value": "周正宇"}],
            "negatives": [],
        }

    def evaluate(self, rows, columns=COLUMNS):
        book = Workbook()
        book.active.append(columns)
        for row in rows:
            book.active.append([row.get(column) for column in columns])
        book.save(self.book)
        book.close()
        return score_workbook(self.book, self.reference)

    def chair(self, name="周正宇"):
        return {"识别码": "炬芯科技" + name, "股票简称": "炬芯科技", "姓名": name}

    def panels(self):
        config = tomllib.loads((Path(__file__).resolve().parents[1] / "task.toml").read_text())
        fixture = json.loads(config["solution"]["env"]["AR_FIXTURE_ROWS"])
        rows = [self.chair()]
        self.reference["files"] = {}
        for code, stock, name, values in fixture:
            self.reference["files"][f"{code}_{stock}_招股说明书.pdf"] = {}
            rows.append({"识别码": stock + name, "股票简称": stock, "姓名": name, **values})
        return rows

    def test_cross_filing_identity(self):
        for name in ("周正宇", "zhou zhenyu", "ZHOU ZHENYU（周正宇）", "周正宇(ZHOUZHENYU)",
                     "周正宇ZHOU ZHENYU", "ZHOUZHENYU周正宇"):
            with self.subTest(name=name):
                self.assertEqual(self.evaluate([self.chair(name)])['data_score'], 50)
        split = self.evaluate([self.chair("ZHOU ZHENYU"), self.chair()])
        self.assertEqual((split['samples_wrong'], split['duplicate_rows'], split['data_score']), (0, 1, 45))
        self.assertEqual(self.evaluate([self.chair("ZHOU ZHEN")])['samples_wrong'], 1)
        self.assertEqual(self.evaluate([self.chair(), {"识别码": "别家ZHOUZHENYU"}])['duplicate_rows'], 0)

    def test_filing_variants_and_distinct_people(self):
        self.reference['samples'] = [
            {'row_id': '南微医学奚杰锋', 'column': '姓名', 'value': '奚杰锋'},
            {'row_id': '南微医学奚杰锋', 'column': '简历', 'person_name': '奚杰锋', 'versions': ['Career']},
        ]
        scientist = {'识别码': '南微医学奚杰峰', '姓名': 'Jiefeng Xi（奚杰锋）',
                     '简历': '奚杰峰（JIEFENG XI）: Career'}
        separate = [scientist, {'识别码': '南微医学李常青'}, {'识别码': '成大生物孙述学'},
                    {'识别码': '成大生物孙韦强'}, {'识别码': '天合光能冯志强'}, {'识别码': '聚辰股份汤浩'}]
        self.assertEqual(self.evaluate(separate)['data_errors'], 0)
        repeated = ['南微医学JIEFENG XI', '南微医学奚杰锋', '南微医学Li Changqing',
                    '南微医学Changqing Li', '成大生物WEIQIANG SUN', '天合光能FENGZHIQIANG冯志强',
                    '聚辰股份Tang Hao']
        result = self.evaluate([*separate, *({'识别码': key} for key in repeated)])
        self.assertEqual((result['samples_wrong'], result['duplicate_rows'], result['data_score']), (0, 7, 15))

    def test_whole_issuer_omission(self):
        rows = self.panels()
        self.assertEqual(self.evaluate(rows)['roster_issuers_missing'], 0)
        without = [row for row in rows if row['股票简称'] != '禾元生物']
        result = self.evaluate(without)
        self.assertEqual((result['roster_issuers_missing'], result['roster_missing'], result['samples_wrong'],
                          result['roster_omission_errors'], result['data_score']), (1, 6, 2, 4, 20))
        padded = self.evaluate([*without, {'股票简称': '禾元生物', '识别码': '禾元生物Other'}])
        self.assertEqual((padded['issuers_represented'], padded['roster_issuers_missing'],
                          padded['roster_extra'], padded['data_score']), (7, 1, 1, 15))

    def test_panel_precision_and_recall(self):
        rows = self.panels()
        valid = self.evaluate(rows, list(reversed(COLUMNS)))
        self.assertEqual((valid['roster_found'], valid['samples_matched'], valid['data_score']), (49, 28, 50))
        for person in ("禾元生物余文卉", "芯原股份杨海"):
            result = self.evaluate([row for row in rows if row['识别码'] != person])
            self.assertEqual((result['roster_omission_errors'], result['data_score']), (1, 45))
        self.reference["negatives"] = [{"row_id": "博汇科技李娜"}]
        result = self.evaluate([*rows, {"识别码": "博汇科技李娜"}, {"识别码": "中科蓝讯李斌"}])
        self.assertEqual((result['extra_people'], result['data_errors']), (2, 2))
        sparse = self.evaluate(rows[:1])
        self.assertEqual((sparse['roster_missing'], sparse['samples_wrong'], sparse['data_score']), (49, 27, 0))
        cells_only = self.evaluate([rows[0], *(row for row in rows[1:] if len(row) > 3)])
        self.assertEqual((cells_only['samples_wrong'], cells_only['roster_omission_errors'],
                          cells_only['data_score']), (0, 25, 0))

    def test_panel_identity_and_overlap(self):
        rows = self.panels()
        chair = next(row for row in rows if row['识别码'] == '芯原股份戴伟民')
        chair['识别码'] = '芯原股份Wayne Wei-Ming Dai（戴伟民）'
        self.assertEqual(self.evaluate(rows)['data_score'], 50)
        chair['姓名'] = '戴伟进'
        result = self.evaluate([*rows, {}, {'姓名': 'missing identifier'}])
        self.assertEqual((result['identity_errors'], result['unkeyed_rows'], result['data_errors']), (1, 1, 2))
        chair['姓名'] = '戴伟民'
        self.reference['samples'].append({'row_id': '中科通达任明', 'column': '2020薪酬', 'value': 34.44})
        result = self.evaluate([row for row in rows if row['识别码'] != '中科通达任明'])
        self.assertEqual((result['roster_missing'], result['roster_omission_errors'], result['samples_wrong']), (1, 0, 2))
        result = self.evaluate(rows, [column for column in COLUMNS if column != '2019薪酬'])
        self.assertEqual((result['samples_wrong'], result['data_errors']), (9, 10))

    def test_financial_sources_and_floor(self):
        rows = self.panels()
        missing = score_workbook(self.book, self.reference)
        self.assertEqual((missing['data_score'], missing['sample_match_rate']), (0, 0))
        without_pay = [{col: val for col, val in row.items() if not col.endswith('薪酬')} for row in rows]
        result = self.evaluate(without_pay)
        self.assertEqual((result['data_score'], result['samples_wrong'], result['samples_matched']), (0, 23, 5))
        self.assertEqual(result['sample_groups']['prospectus_pay:2020薪酬'], {'checked': 7, 'matched': 0})
        keyed = {row['识别码']: row for row in rows}
        keyed['芯原股份张慧明']['2021持股'] = 222754
        keyed['博汇科技纪军']['2020持股'] = None
        keyed['中科通达任明']['2019薪酬'] = 0
        self.assertEqual(self.evaluate(rows)['data_score'], 35)
        keyed['中科通达任明']['2019薪酬'] = 'NaN'
        self.assertEqual(self.evaluate(rows)['data_score'], 40)

    def test_imported_source_diagnostics(self):
        years = filing_years(['688049_炬芯科技_2021年年报.pdf'])
        sample = {'row_id': '炬芯科技周正宇', 'person_name': '周正宇', 'column': '2021薪酬'}
        self.assertEqual(sample_group(sample, years), 'annual_pay:2021薪酬')
        sample['column'] = '2020薪酬'
        self.assertEqual(sample_group(sample, years), 'prospectus_pay:2020薪酬')

    def test_numeric_and_literal_codes(self):
        for code in ('A23062', 'A21557'):
            sample = {'column': '证券代码', 'value': code}
            self.assertTrue(cell_matches(sample, code))
            self.assertFalse(cell_matches(sample, code[1:]))
        self.assertTrue(cell_matches({'column': '证券代码', 'value': '688049'}, 688049))
        sample = {'column': '2019薪酬', 'value': 48.89}
        self.assertTrue(cell_matches(sample, '48.899'))
        for value in (48.90, '48.88', '48.901', None):
            self.assertFalse(cell_matches(sample, value))

    def test_file_exception_is_local_and_exact(self):
        def edition(data):
            return {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}

        name, = COVERAGE['additional_files']
        files = {name: edition(b'one'), 'other.pdf': edition(b'one')}
        with patch.dict(COVERAGE['additional_files'], {name: edition(b'two')}):
            (self.folder / 'other.pdf').write_bytes(b'two')
            for data, expected in ((b'one', 45), (b'two', 45), (b'bad', 40), (b'summary', 40)):
                (self.folder / name).write_bytes(data)
                self.assertEqual(score_files(self.folder, files)['file_score'], expected)
        files = {f'{index}.pdf': edition(b'one') for index in range(11)}
        (self.folder / '0.pdf').write_bytes(b'one')
        result = score_files(self.folder, files)
        self.assertEqual((result['file_score'], result['files_matched'], result['file_errors']), (0, 1, 10))
        (self.folder / '1.pdf').write_bytes(b'one')
        self.assertEqual(score_files(self.folder, files)['file_score'], 5)


if __name__ == "__main__":
    unittest.main()
