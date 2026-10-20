"""Offline safety and integrity checks for annual-report reconstruction."""

import hashlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "runtime/recover_finance_reports.py"
spec = importlib.util.spec_from_file_location("recover_finance_reports", SCRIPT)
recovery = importlib.util.module_from_spec(spec)
spec.loader.exec_module(recovery)


class Response(io.BytesIO):
    def __init__(self, data, host="pdf.dfcfw.com"):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}
        self.url = f"https://{host}/report.pdf"

    def geturl(self):
        return self.url


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir="/dev/shm")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.name = "688005_容百科技_2019年年报.pdf"
        self.body = b"%PDF-1.7\nexample"
        self.entry = {
            "size": len(self.body),
            "hash": hashlib.md5(self.body).hexdigest(),
        }
        self.budget = recovery.Budget(10, 1024, 0, guard_io=False)

    def test_inventory_is_pinned_and_exact(self):
        listing = self.root / "list"
        manifest = self.root / "manifest"
        listing.write_text(self.name + "\n", encoding="utf-8")
        manifest.write_text(json.dumps({self.name: self.entry}), encoding="utf-8")
        sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        names, entries = recovery.read_inventory(
            listing, sha(listing), manifest, sha(manifest)
        )
        self.assertEqual(names, [self.name])
        self.assertEqual(entries[self.name], self.entry)
        with self.assertRaises(ValueError):
            recovery.read_inventory(listing, "0" * 64, manifest, sha(manifest))
        listing.write_text(self.name + "\n" + self.name + "\n", encoding="utf-8")
        with self.assertRaises(ValueError):
            recovery.read_inventory(listing, sha(listing), manifest, sha(manifest))

    def test_only_exact_pdf_is_installed_and_existing_file_is_not_replaced(self):
        target = self.root / self.name
        wrong = b"%PDF-1.7\nwrong!!"
        self.assertEqual(len(wrong), len(self.body))
        with patch.object(self.budget, "open", return_value=Response(wrong)):
            self.assertFalse(
                recovery.download(
                    "AN202004291378937964", target, self.entry, self.budget
                )
            )
        self.assertFalse(target.exists())
        self.assertEqual(list(self.root.iterdir()), [])
        with patch.object(self.budget, "open", return_value=Response(self.body)):
            self.assertTrue(
                recovery.download(
                    "AN202004291378937964", target, self.entry, self.budget
                )
            )
        self.assertTrue(recovery.existing_matches(target, self.entry, self.budget))
        with (
            patch.object(self.budget, "open", return_value=Response(self.body)),
            self.assertRaises(FileExistsError),
        ):
            recovery.download("AN202004291378937964", target, self.entry, self.budget)
        self.assertEqual(target.read_bytes(), self.body)
        self.assertEqual(list(self.root.iterdir()), [target])

    def test_rejects_redirect_symlink_and_exhausted_budget(self):
        target = self.root / self.name
        with (
            patch.object(
                self.budget, "open", return_value=Response(self.body, "example.com")
            ),
            self.assertRaises(ValueError),
        ):
            recovery.download("AN202004291378937964", target, self.entry, self.budget)
        target.symlink_to(self.root / "elsewhere")
        with self.assertRaises(ValueError):
            recovery.existing_matches(target, self.entry, self.budget)
        target.unlink()
        self.budget.bytes = len(self.body) - 1
        with self.assertRaises(RuntimeError):
            recovery.download("AN202004291378937964", target, self.entry, self.budget)
        self.assertFalse(target.exists())

    def test_candidate_filter_restricts_report_and_article(self):
        rows = [
            {"title": "2019年年度报告摘要", "art_code": "AN202004291378937963"},
            {"title": "2019年年度报告", "art_code": "AN202004291378937964"},
            {"title": "2019年年度报告", "art_code": "../../escape"},
        ]
        with patch.object(recovery, "catalog", return_value=rows):
            result = list(recovery.candidates(self.name, self.budget, 1))
        self.assertEqual(result, ["AN202004291378937964"])

    def test_1500_manifest_names_with_release_prefixes(self):
        examples = {
            "a_688086_退市紫金_2019年年报.pdf": ("688086", "2019"),
            "a0630前未上市_688729_屹唐股份_招股说明书.pdf": ("688729", None),
        }
        for name, expected in examples.items():
            self.assertEqual(recovery.FILENAME.fullmatch(name).groups(), expected)
        self.assertIsNotNone(
            recovery.NO_CODE.fullmatch("a0630前未上市_蚂蚁科技_招股说明书.pdf")
        )
        self.assertIsNone(
            recovery.NO_CODE.fullmatch("a0630前未上市_../x_招股说明书.pdf")
        )

    def test_unlisted_candidates_require_matching_company_and_valid_article(self):
        rows = [
            {"title": "<em>凯普林</em>招股说明书", "code": "AN202406171636515717"},
            {"title": "其他公司招股说明书", "code": "AN202406171636515718"},
            {"title": "凯普林招股说明书摘要", "code": "AN202406171636515719"},
            {"title": "凯普林招股说明书", "code": "../../escape"},
        ]
        with patch.object(recovery, "search_unlisted", return_value=rows):
            result = list(
                recovery.candidates(
                    "a0630前未上市_凯普林_招股说明书.pdf", self.budget, 1
                )
            )
        self.assertEqual(result, ["AN202406171636515717"])


if __name__ == "__main__":
    unittest.main()
