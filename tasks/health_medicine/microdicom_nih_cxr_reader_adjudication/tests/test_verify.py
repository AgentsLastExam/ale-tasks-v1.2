"""Offline regressions using synthetic tables, not cohort answers."""

import csv
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import verify


def write_table(path, columns, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t")
        writer.writerow(columns)
        writer.writerows(rows)


class AdjudicationTests(unittest.TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.output = root / "output"
        reference = root / "reference"
        self.enterContext(patch.multiple(verify, OUTPUT_DIR=self.output, REFERENCE_DIR=reference))
        self.boxes = [[f"study_{index}", "reader_a", 0, 0, 10, 10] for index in range(12)]
        self.log = [[row[0], row[1], "box_disagreement", "image_review"] for row in self.boxes]
        impressions = [[row[0], "Atelectasis", "positive_for_atelectasis"] for row in self.boxes]
        for folder in (reference, self.output):
            folder.mkdir()
            write_table(folder / verify.BOXES, verify.BOX_COLUMNS, self.boxes)
            write_table(folder / verify.LOG, verify.LOG_COLUMNS, self.log)
            write_table(folder / verify.IMPRESSIONS, verify.IMPRESSION_COLUMNS, impressions)

    def check(self, reward, matched):
        write_table(self.output / verify.BOXES, verify.BOX_COLUMNS, self.boxes)
        write_table(self.output / verify.LOG, verify.LOG_COLUMNS, self.log)
        result = verify.verify()
        self.assertEqual(result["reward"], reward)
        self.assertEqual(result["reader_box_diagnostic"], {
            "matched": matched, "total": 12, "accuracy": None if matched is None else matched / 12,
        })
        return result

    def test_reusable_label_and_observation(self):
        for row in self.log:
            row[-1] = "opacity alignment"
        self.log[0][-1] = 'The selected box covers the linear opacity, unlike the adjacent box.'
        self.log[1][-1] = 'Reader A selected: better anatomic fit'
        self.log[2][-1] = 'No matching opacity in the other box'
        self.log[3][-1] = 'Overlay'
        self.log.reverse()
        self.assertTrue(self.check(1, 12)[verify.LOG]["passed"])

    def test_one_unpopulated_or_placeholder_basis_costs_only_log(self):
        for basis in (None, "", "  \t ", "--", "0", " N/a ", "Not provided", "reader_a",
                      "box_disagreement", "study_0", "No reason given", "Not documented", "test",
                      "Reader A selected", "study_0: reader_a, box_disagreement", "Atelectasis",
                      "positive_for_atelectasis", "see above"):
            with self.subTest(basis=basis):
                self.log[0][3:] = [] if basis is None else [basis]
                result = self.check(2 / 3, 12)
                self.assertEqual(result[verify.LOG]["invalid_basis_cases"], ["study_0"])
                self.assertTrue(result[verify.IMPRESSIONS]["counted"])

    def test_every_basis_blank(self):
        for row in self.log:
            row[-1] = ""
        result = self.check(2 / 3, 12)
        self.assertEqual(result[verify.LOG]["invalid_basis_cases"], sorted(row[0] for row in self.log))

    def test_consistent_reader_misses_are_diagnostic_only(self):
        for missed in (1, 7):
            for index in range(missed):
                self.boxes[index][1] = self.log[index][1] = "reader_b"
            result = self.check(0, 12 - missed)
            self.assertTrue(result[verify.IMPRESSIONS]["passed"])
            self.assertFalse(result[verify.IMPRESSIONS]["counted"])

    def test_iou_cutoff_uses_unrounded_overlap(self):
        self.boxes[0][4] = 5
        self.check(1, 12)
        self.boxes[0][4] = "4.9999"
        result = self.check(1 / 3, 11)
        self.assertFalse(result[verify.BOXES]["cases"]["study_0"]["box_ok"])

    def test_incomplete_table_has_no_accuracy(self):
        self.boxes.pop()
        self.assertIn("error", self.check(1 / 3, None)[verify.BOXES])


if __name__ == "__main__":
    unittest.main()
