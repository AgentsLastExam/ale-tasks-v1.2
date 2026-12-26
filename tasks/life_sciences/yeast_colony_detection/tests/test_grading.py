"""Offline regression checks for the private verifier; no detection workflow is run."""

import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import verify
from score_colonies import load_annotation, score

HEADER = b"Location_Center_X,Location_Center_Y\n"
ANNOTATION = load_annotation(
    "id,x,y,class\n1,20,20,red\n2,40,20,red\n3,60,20,red\n4,80,20,red\n"
    "5,100,20,optional\n6,120,20,not_red\n"
)


def grade(points, objects=ANNOTATION):
    answer = json.dumps({"colony_count": len(points)}).encode()
    table = HEADER + "".join(f"{column},{row}\n" for column, row in points).encode()
    return score(answer, table, objects)


class GradingTests(unittest.TestCase):
    def test_disputed_mark_is_neutral_not_free_credit(self):
        raw = ("id,x,y,class\n1,20,20,red\n2,40,20,red\n5,60,20,red\n40,80,20,red\n"
               "73,513.3,784.2,red\n72,528.8,781.4,optional\n")
        objects = load_annotation(raw)
        disputed = (513.3, 784.2)
        boundary = [(20, 20), (40, 20)]
        for extra in ([], [disputed], [disputed, (528.8, 781.4)]):
            result = grade(boundary + extra, objects)
            self.assertEqual((result["reward"], result["red_recall"], result["errors"]), (1, 0.5, 0))
            self.assertEqual(result["optional_reported"], len(extra))
            self.assertEqual({obj["colony"] for obj in result["report"]["missed_red_colonies"]}, {5, 40})
        self.assertEqual(grade(boundary[:1] + [disputed], objects)["reward"], 0)
        duplicates = grade(boundary + [disputed] * 4, objects)
        self.assertEqual((duplicates["optional_reported"], duplicates["errors"], duplicates["reward"]), (1, 3, 0))
        self.assertEqual(load_annotation(raw.replace("784.2,red", "784.2,optional")), objects)
        with self.assertRaises(RuntimeError):
            load_annotation(raw.replace("513.3", "503.3"))

    def test_tied_rewards_and_optional_inclusion(self):
        exact = grade([(20, 20), (40, 20), (60, 20), (80, 20)])
        for extra in ([], [(100, 28)]):
            close = grade([(23, 24), (40, 20), (60, 20)] + extra)
            self.assertEqual((exact["reward"], close["reward"]), (1, 1))
            self.assertEqual((exact["red_recall"], close["red_recall"]), (1, 0.75))
            self.assertEqual(exact["mean_red_distance_px"], 0)
            self.assertAlmostEqual(close["mean_red_distance_px"], 5 / 3)
        empty = grade([])
        self.assertEqual((empty["reward"], empty["red_recall"]), (0, 0))
        self.assertIsNone(empty["mean_red_distance_px"])

    def test_separate_limits_and_inclusive_radius(self):
        boundary = [(12, 20), (40, 20), (40, 20), (120, 20)]
        cases = [
            (boundary, (2, 2, 1)),
            (boundary[1:], (3, 2, 0)),
            (boundary + [(150, 20)], (2, 3, 0)),
            ([(11.99, 20)] + boundary[1:], (3, 3, 0)),
        ]
        for points, expected in cases:
            with self.subTest(points=points):
                result = grade(points)
                self.assertEqual((result["missed_red"], result["errors"], result["reward"]), expected)

    def test_overlapping_match_regions(self):
        pair = load_annotation("id,x,y,class\n1,20,20,red\n2,33,20,red\n")
        result = grade([(26, 20), (20, 20)], pair)
        self.assertEqual((result["red_found"], result["errors"], result["mean_red_distance_px"]), (2, 0, 3.5))
        self.assertEqual(grade([(26, 20)], pair)["mean_red_distance_px"], 6)

    def test_output_and_fault_handling(self):
        with tempfile.TemporaryDirectory(dir=".") as folder:
            output = Path(folder)
            self.assertEqual(verify.score_outputs(output, ANNOTATION)["reward"], 0)
            answer = output / "answer.json"
            table = output / "measurements" / "RedColonies.csv"
            table.parent.mkdir()
            answer.write_bytes(b'{"colony_count": 2, "note": "extra"}')
            table.write_bytes(b"\xef\xbb\xbfLocation_Center_Y,Extra,Location_Center_X\r\n20,a,20\r\n20,b,40\r\n")
            self.assertEqual(verify.score_outputs(output, ANNOTATION)["reward"], 1)
            for invalid_count in (b'{}', b'{"colony_count":true}', b'{"colony_count":2.0}', b'{'):
                answer.write_bytes(invalid_count)
                self.assertIn("error", verify.score_outputs(output, ANNOTATION))
            answer.write_bytes(b'{"colony_count": 3}')
            mismatch = verify.score_outputs(output, ANNOTATION)
            self.assertEqual((mismatch["reward"], mismatch["red_found"]), (0, 2))
            for invalid_row in (b"20", b"NaN,20", b"\xff,20", b"0" * (csv.field_size_limit() + 1)):
                table.write_bytes(HEADER + invalid_row)
                result = verify.score_outputs(output, ANNOTATION)
                self.assertEqual(result["reward"], 0)
                self.assertIn("RedColonies.csv", result["error"])
            with patch.object(verify, "score", side_effect=ValueError("internal fault")):
                with self.assertRaisesRegex(ValueError, "internal fault"):
                    verify.score_outputs(output, ANNOTATION)


if __name__ == "__main__":
    unittest.main()
