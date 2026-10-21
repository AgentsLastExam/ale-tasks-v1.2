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

    def test_io_pressure_blocks_request_until_pressure_drops(self):
        pressure = [
            "full avg10=18.00 avg60=0 avg300=0 total=0\n",
            "full avg10=17.99 avg60=0 avg300=0 total=0\n",
        ]
        budget = recovery.Budget(1, 1024, 0, guard_io=True)
        with (
            patch.object(Path, "read_text", side_effect=pressure),
            patch.object(recovery.urllib.request, "urlopen", return_value=Response(self.body)) as request,
            patch.object(recovery.time, "sleep") as sleep,
        ):
            sleep.side_effect = lambda _: self.assertEqual(request.call_count, 0)
            budget.open("https://pdf.dfcfw.com/report.pdf")
            sleep.assert_called_once_with(15)
            request.assert_called_once()

    def test_gate_runs_after_delay_and_exhaustion_does_not_wait(self):
        budget = recovery.Budget(1, 1024, 1, guard_io=True)
        events = []
        with (
            patch.object(recovery.time, "sleep", side_effect=lambda _: events.append("delay")),
            patch.object(budget, "gate", side_effect=lambda: events.append("gate")),
            patch.object(recovery.urllib.request, "urlopen", side_effect=lambda *a, **k: events.append("request")),
        ):
            budget.open("https://pdf.dfcfw.com/report.pdf")
            self.assertEqual(events, ["delay", "gate", "request"])
            with self.assertRaisesRegex(RuntimeError, "budget exhausted"):
                budget.open("https://pdf.dfcfw.com/report.pdf")
            self.assertEqual(events, ["delay", "gate", "request"])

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

    def test_alternative_sources_verify_bytes_and_restrict_redirects(self):
        target = self.root / self.name
        url = recovery.ALTERNATES["a0630前未上市_禾元生物_招股说明书.pdf"]
        with (
            patch.object(self.budget, "open", return_value=Response(self.body)),
            self.assertRaises(ValueError),
        ):
            recovery.download_url(url, target, self.entry, self.budget)
        with (
            patch.object(
                self.budget,
                "open",
                return_value=Response(b"%PDF-1.7\nwrong!!", "static.sse.com.cn"),
            ),
        ):
            self.assertFalse(
                recovery.download_url(url, target, self.entry, self.budget)
            )
        self.assertFalse(target.exists())
        with patch.object(
            self.budget, "open", return_value=Response(self.body, "static.sse.com.cn")
        ):
            self.assertTrue(recovery.download_url(url, target, self.entry, self.budget))
        self.assertTrue(recovery.existing_matches(target, self.entry, self.budget))
        with self.assertRaises(ValueError):
            recovery.download_url(
                "http://static.sse.com.cn/report.pdf", target, self.entry, self.budget
            )
        with self.assertRaises(ValueError):
            recovery.download_url(
                "https://example.com/report.pdf", target, self.entry, self.budget
            )

    def test_known_alternative_is_used_before_catalog_search(self):
        name = "a0630前未上市_蚂蚁科技_招股说明书.pdf"
        arguments = [
            "recover_finance_reports.py",
            "--file-list",
            "list",
            "--file-list-sha256",
            "ignored",
            "--manifest",
            "manifest",
            "--manifest-sha256",
            "ignored",
            "--output",
            str(self.root),
            "--only",
            name,
            "--max-files",
            "1",
            "--memory-smoke",
            "--delay-seconds",
            "0",
        ]
        with (
            patch("sys.argv", arguments),
            patch.object(
                recovery, "read_inventory", return_value=([name], {name: self.entry})
            ),
            patch.object(
                recovery.Budget,
                "open",
                return_value=Response(self.body, "file.finance.sina.com.cn"),
            ),
            patch.object(recovery, "candidates") as search,
        ):
            self.assertEqual(recovery.main(), 0)
        search.assert_not_called()
        self.assertEqual((self.root / name).read_bytes(), self.body)

    def test_nonmatching_alternative_falls_back_to_catalog(self):
        name = "a0630前未上市_禾元生物_招股说明书.pdf"
        arguments = [
            "recover_finance_reports.py",
            "--file-list",
            "list",
            "--file-list-sha256",
            "ignored",
            "--manifest",
            "manifest",
            "--manifest-sha256",
            "ignored",
            "--output",
            str(self.root),
            "--only",
            name,
            "--max-files",
            "1",
            "--memory-smoke",
            "--delay-seconds",
            "0",
        ]
        replies = [
            Response(b"%PDF-1.7\nwrong!!", "static.sse.com.cn"),
            Response(self.body),
        ]
        with (
            patch("sys.argv", arguments),
            patch.object(
                recovery, "read_inventory", return_value=([name], {name: self.entry})
            ),
            patch.object(recovery.Budget, "open", side_effect=replies),
            patch.object(
                recovery, "candidates", return_value=["AN202004291378937964"]
            ) as search,
        ):
            self.assertEqual(recovery.main(), 0)
        search.assert_called_once()
        self.assertEqual((self.root / name).read_bytes(), self.body)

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
