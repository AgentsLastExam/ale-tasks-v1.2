import io
import unittest
import zipfile
from xml.etree import ElementTree

from openpyxl import Workbook

from score_annotation_workbook import CODE_COLUMNS, apply_local_review, score_bytes


class WorkbookScoring(unittest.TestCase):
    def setUp(self):
        self.book = Workbook()
        self.sheet = self.book.active
        self.sheet.append([f"header {index}" for index in range(44)])
        reference_codes = {}
        for row in range(2, 97):
            positive = {"G"} if row == 3 else {"F", "I", "J", "AN", "AP"}
            codes = {column: int(column in positive) for column in CODE_COLUMNS}
            reference_codes[row] = codes
            self.sheet.append([row, None, None, None, None, *codes.values()])
        reference_codes[2]["AR"] = 1
        self.reference = {"staged": list(self.sheet.values), "codes": reference_codes,
                          "unscored": {(4, "J")}}

    def data(self):
        buffer = io.BytesIO()
        self.book.save(buffer)
        return buffer.getvalue()

    def score(self, **changes):
        for cell, value in changes.items():
            self.sheet[cell] = value
        return score_bytes(self.data(), self.reference)

    def test_literal_and_mixed_constants(self):
        literal = self.score()
        self.assertEqual(literal["reward"], 1)
        self.assertEqual(self.score(F2="=TRUE()", AP2="=true", J2="=1", H2=None,
                                    G2="=FALSE()", J3="=0", J4="yes"), literal)
        self.sheet["AP2"].data_type = "s"
        self.assertEqual(self.score()["gate"], "not_boolean")

    def test_expressions_require_a_cache(self):
        result = self.score(J2="=I2")
        self.assertEqual(result["reward"], 0)
        self.assertIn("J2: formula has no stored boolean result", result["error"])
        cached = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(self.data())) as source, zipfile.ZipFile(cached, "w") as dest:
            for part in source.namelist():
                data = source.read(part)
                if part == "xl/worksheets/sheet1.xml":
                    sheet = ElementTree.fromstring(data)
                    sheet.find(".//{*}c[@r='J2']/{*}v").text = "1"
                    data = ElementTree.tostring(sheet)
                dest.writestr(part, data)
        self.assertEqual(score_bytes(cached.getvalue(), self.reference)["reward"], 1)

    def test_parent_implication_without_reverse_or_am_credit(self):
        self.assertEqual(self.score(U2=1, AM2=1)["reward"], 1)
        result = self.score(I2=0, I4=0, I25=0)
        self.assertEqual(result["wrong_cells"], 0)
        self.assertEqual(result["structure"]["missing_parents"], 3)
        self.assertEqual(result["total_errors"], 3)
        self.assertLess(result["unrounded_reward"], 1)
        self.assertGreater(result["reward"], 0)
        self.assertEqual(self.score(I2=1, J4=0, I25=1)["reward"], 1)

    def test_exclusive_purpose_and_conditional_advice(self):
        self.assertEqual(self.score()["total_errors"], 0)
        self.assertEqual(self.score(AP2=0)["total_errors"], 1)
        self.assertEqual(self.score(AN2=0, AR2=1)["total_errors"], 0)
        self.assertEqual(self.score(AP2=1)["total_errors"], 1)
        self.assertEqual(self.score(AN2=1)["total_errors"], 3)
        self.assertEqual(self.score(AR2=0, AR5=1)["total_errors"], 1)
        self.assertEqual(self.score(AR5=0, AN2=0, AP2=0)["total_errors"], 3)
        self.reference["codes"][2].update(AN=0, AP=0, AR=0)
        self.assertEqual(self.score()["total_errors"], 0)
        self.assertEqual(self.score(AR2=1, AQ2=1, AO2=1)["total_errors"], 2)

    def test_skipped_row_without_double_charge(self):
        self.assertEqual(self.score(I3=1)["total_errors"], 1)
        result = self.score(I3=0, J3=1)
        self.assertEqual(result["structure"]["skipped_rows_with_codes"], 1)
        self.assertEqual(result["total_errors"], 1)
        self.assertEqual(self.score(H25=1)["gate"], "focus_not_exactly_one")

    def test_local_review_scope_and_drift(self):
        codes = self.reference["codes"]
        codes[69]["AP"] = 0
        codes[49].update(O=1, AE=1)
        for row in (29, 49, 69, 94):
            self.sheet[f"A{row}"] = f"AIA{row - 1:03}"
        self.reference["staged"] = list(self.sheet.values)
        excluded = self.reference["unscored"]
        apply_local_review(self.reference["staged"], codes, excluded)
        self.assertEqual(excluded, {(4, "J"), (49, "O"), (49, "AE"), (94, "J")})
        self.assertEqual(self.score(AO29=1, AP29=0, J94=0)["total_errors"], 0)
        self.assertEqual(self.score(O49=1, AE49=1, AA49=1, J94=1)["total_errors"], 0)
        self.assertEqual(self.score(AO29=0, AP29=1, AP69=0, T94=1)["wrong_cells"], 4)
        with self.assertRaisesRegex(ValueError, "AO29"):
            apply_local_review(self.reference["staged"], codes, excluded)

    def test_mental_health_subcodes_require_u_not_x(self):
        self.reference["codes"][2].update(Y=1, Z=1)
        self.assertEqual(self.score(Y2=1, Z2=1, U2=1)["total_errors"], 0)
        self.assertEqual(self.score(U2=0)["structure"]["missing_parents"], 1)
        self.assertEqual(self.score(U2=1, X2=1)["wrong_cells"], 1)

    def test_alternative_branch_diagnostic(self):
        seeking = self.score(J5=0)
        venting = self.score(AN2=0, AP2=0, AR2=1)
        self.assertEqual(seeking["conditional_cells"], 2)
        self.assertEqual(venting["conditional_cells"], 0)
        self.assertEqual(seeking["fixed_denominator_diagnostic"],
                         venting["fixed_denominator_diagnostic"])
        self.assertGreater(seeking["unrounded_reward"], venting["unrounded_reward"])


if __name__ == "__main__":
    unittest.main()
