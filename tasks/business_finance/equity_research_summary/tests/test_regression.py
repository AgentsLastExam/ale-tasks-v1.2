"""Offline paired checks. Run with unittest from the verifier directory with its assets staged."""

from io import BytesIO
import json
import os
from pathlib import Path
import unittest

from openpyxl import load_workbook

from score_workbook import score_workbook_bytes


ASSETS = Path(os.environ.get('EQUITY_TEST_ASSETS', Path(__file__).parent / 'assets'))


class ReportTests(unittest.TestCase):
    def setUp(self):
        self.manifest = json.loads((ASSETS / 'reference_manifest.json').read_text())
        self.book = load_workbook(ASSETS / 'reference_workbook.xlsx')
        self.sheet = self.book.active
        self.sheet.print_area = 'A1:E47'
        self.sheet.sheet_properties.pageSetUpPr.fitToPage = True
        self.sheet.page_setup.fitToWidth = self.sheet.page_setup.fitToHeight = 1

    def score(self, **changes):
        stream = BytesIO()
        self.book.save(stream)
        result = score_workbook_bytes(stream.getvalue(), self.manifest)
        expected = dict(sheet=1, headers=6, fixed=10, formulas=14, live=12)
        expected.update(changes)
        self.assertEqual(result.groups, expected, (result.reasons, result.layout))
        self.assertEqual(result.checks_passed, sum(expected.values()))
        self.assertEqual(result.checks_total, 43)
        return result

    def test_guards_and_lookups(self):
        self.sheet['B24'] = '=IF(B21=0,0,ROUND(B23/B21,4))'
        self.sheet['B27'] = '=IF(B21>0,IFERROR(ROUND(B26/B21,4),0),0)'
        self.sheet['E6'] = '=VLOOKUP("Trailing P/E",$A:$B,2,FALSE)'
        self.sheet['E9'] = '=INDEX(B:B,MATCH("Total Debt",A:A,0))/B32'
        self.score()
        self.sheet['B24'] = '=IF(B21=0,0,ROUND(17660/B21,4))'
        self.sheet['B27'] = '=IF(B21>0,ROUND(B25/B21,4),0)'
        self.sheet['E6'] = '=VLOOKUP("Forward P/E",$A:$B,2,FALSE)'
        self.sheet['E9'] = '=INDEX(B:B,MATCH("Total Debt",A:A,0))/B33'
        self.score(formulas=10)

    def test_reversed_panel(self):
        sheet = self.sheet
        sheet.column_dimensions['D'].width = 14
        sheet.column_dimensions['E'].width = 32
        for row in range(5, 10):
            label, value = sheet[f'D{row}'], sheet[f'E{row}']
            label.value, value.value = value.value, label.value
            label._style, value._style = value._style, label._style
        sheet.unmerge_cells('A20:B20')
        sheet['C21'] = sheet['A21'].value
        sheet['A21'].value = None
        sheet.merge_cells('C21:E21')
        sheet.merge_cells('A20:E20')
        self.score()
        sheet['C6'] = sheet['D6'].value
        sheet['D6'] = 'Note'
        self.score(formulas=13)
        sheet['D6'].value = None
        self.assertEqual(self.score(formulas=13).layout['empty_neighbors'], {'E6': 'D6'})

    def test_exact_inputs_and_independent_links(self):
        self.sheet['B6'].number_format = '"$"#,##0.00'
        self.score()
        self.sheet['B6'] = '$1,548'
        self.sheet['B21'].value += 1
        self.sheet['B22'].value -= 1
        self.sheet['B25'] = '8769%'
        self.score(live=11, fixed=7)

    def test_pagination(self):
        self.assertEqual(self.score().layout['pages'], 1)
        self.sheet.sheet_properties.pageSetUpPr.fitToPage = False
        self.sheet.page_setup.scale = 125
        self.assertGreater(self.score(sheet=0).layout['pages'], 1)

    def test_visibility_on_one_page(self):
        self.sheet.column_dimensions['A'].width = 9
        self.sheet.row_dimensions[32].hidden = True
        self.sheet.row_dimensions[7].height = 2
        self.sheet['B6'].number_format = ';;;'
        self.sheet.print_area = 'A1:E42'
        layout = self.score(sheet=0).layout
        self.assertEqual(layout['pages'], 1)
        self.assertTrue({'A25', 'A32', 'B6', 'D7', 'A43'}.issubset(layout['unreadable']), layout)

    def test_over_shrunk_page(self):
        self.sheet.print_area = 'A1:X200'
        self.assertLess(self.score(sheet=0).layout['smallest_print_pt'], 6)

    def test_section_assignment(self):
        self.sheet['A4'], self.sheet['A11'] = self.sheet['A11'].value, self.sheet['A4'].value
        self.assertEqual(len(self.score(sheet=0).layout['misplaced']), 12)

    def test_support_tab_and_second_report(self):
        sources = self.book.create_sheet('Sources', 0)
        self.book.active = self.sheet
        for label, value in self.sheet.iter_rows(min_row=4, max_row=43, max_col=2):
            if label.value and value.data_type != 'f':
                sources.append([label.value, value.value, 'Yahoo Finance' if label.row < 20 else 'FY2023'])
        sources.append(['Gross Profit', f"='{self.sheet.title}'!B23", 'Check against reported figure'])
        layout = self.score().layout
        self.assertEqual((layout['tabs'], layout['pages'], layout['additional_reports']), (2, 1, {}))
        duplicate = self.book.copy_worksheet(self.sheet)
        duplicate.title = 'Notes'
        result = self.score(sheet=0)
        self.assertEqual(result.reasons, ['additional_report:see_layout'])
        self.assertEqual(list(result.layout['additional_reports']), ['Notes'])
        self.assertEqual(len(result.layout['additional_reports']['Notes']), 6)

    def test_unstyled_second_dashboard_and_statement_summary(self):
        dashboard = self.book.create_sheet('Sources')
        for row in range(5, 10):
            dashboard.append([row, self.sheet[f'D{row}'].value])
        summary = self.book.create_sheet('Notes')
        for row in (20, 21, 22, 23, 24, 31, 32, 33, 34):
            summary.append([self.sheet[f'A{row}'].value, self.sheet[f'B{row}'].value])
        result = self.score(sheet=0)
        self.assertEqual(result.layout['additional_reports'], {
            'Sources': ['Key Metrics Dashboard'], 'Notes': ['Income Statement', 'Balance Sheet'],
        })


if __name__ == '__main__':
    unittest.main()
