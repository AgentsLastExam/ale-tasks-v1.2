"""One omission or incorrect field must not change any independent field."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from evaluate_metrics import REQUIRED, score_file


class ReportTests(TestCase):
    def test_field_isolation(self):
        reference = json.loads((Path(__file__).parent / "assets/reference_metrics.json").read_text())
        with TemporaryDirectory() as tmp:
            report = Path(tmp) / "metrics.json"
            for field in REQUIRED:
                for omission in (True, False):
                    with self.subTest(field=field, omission=omission):
                        data = reference.copy()
                        if omission:
                            del data[field]
                        else:
                            data[field] = "wrong type"
                        report.write_text(json.dumps(data))
                        r = score_file(report, reference)
                        self.assertAlmostEqual(r["score"], 10 / 11)
                        self.assertEqual(r["details"].get("missing_keys", []), [field] if omission else [])
                        for key in REQUIRED:
                            self.assertEqual(r["details"][key], float(key != field))

    def test_absent_unreadable_and_complete(self):
        reference = json.loads((Path(__file__).parent / "assets/reference_metrics.json").read_text())
        with TemporaryDirectory() as tmp:
            report = Path(tmp) / "metrics.json"
            self.assertEqual(score_file(report, reference)["score"], 0)
            for payload in ("{}", "[]", "{", '{"conversion_rate":NaN}'):
                report.write_text(payload)
                self.assertEqual(score_file(report, reference)["score"], 0)
            report.write_text(json.dumps(reference))
            self.assertEqual(score_file(report, reference)["score"], 1)
