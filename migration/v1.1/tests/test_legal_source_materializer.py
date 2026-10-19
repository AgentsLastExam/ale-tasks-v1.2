"""Exercise arbitration-fee reconstruction without the VM Python archive."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import py7zr

REPO = Path(__file__).resolve().parents[3]
MATERIALIZER = REPO / "tasks/legal/legal_dr_fees_01/image/materialize_assets.py"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class LegalSourceMaterializerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="legal-source-test-")
        root = Path(self.tmp.name)
        self.task = root / "legal_dr_fees_01"
        for folder in ("image", "verify", "oracle"):
            (self.task / folder).mkdir(parents=True)
        shutil.copyfile(MATERIALIZER, self.task / "image/materialize_assets.py")
        fixture = root / "fixture"
        fixture.mkdir()
        release_files = {}
        for name, data in {
            "input/cases.json": b"{}\n",
            "software/python3.12": b"#!/bin/sh\n",
        }.items():
            path = fixture / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            release_files[name] = sha(path)
        answer = root / "answer_key.json"
        answer.write_text(json.dumps({"cases": [{"id": "fixture", "fee": 100}]}))
        reference = fixture / "reference.7z"
        with py7zr.SevenZipFile(reference, "w", password="test-password") as archive:
            archive.write(answer, arcname="answer_key.json")
        manifest = {
            "version": 1,
            "task": self.task.name,
            "release": "gs://fixture/",
            "release_files": release_files,
            "python_runtime_sha256": "0" * 64,
            "reference_archive_sha256": sha(reference),
            "reference_files": {"answer_key.json": sha(answer)},
        }
        (self.task / "image/asset-sources.json").write_text(json.dumps(manifest))
        bin_dir = root / "bin"
        bin_dir.mkdir()
        gcloud = bin_dir / "gcloud"
        gcloud.write_text(
            "#!/usr/bin/env python3\n"
            "import os, pathlib, sys\n"
            "assert sys.argv[1:3] == ['storage', 'cat']\n"
            "prefix = 'gs://fixture/'\n"
            "assert sys.argv[3].startswith(prefix)\n"
            "sys.stdout.buffer.write((pathlib.Path(os.environ['FIXTURE']) / "
            "sys.argv[3][len(prefix):]).read_bytes())\n"
        )
        gcloud.chmod(0o755)
        self.env = dict(
            os.environ,
            PATH=f"{bin_dir}:{os.environ['PATH']}",
            FIXTURE=str(fixture),
            ALE_REFERENCE_ARCHIVE_PASSWORD="test-password",
            ALE_V11_PYTHON_RUNTIME_ARCHIVE=str(root / "absent-runtime.tar.gz"),
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def materialize(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(self.task / "image/materialize_assets.py"), *args],
            env=self.env, text=True, capture_output=True, check=False,
        )

    def test_source_mode_keeps_the_answer_out_of_the_image(self) -> None:
        result = self.materialize("--source-runtime")
        self.assertEqual(result.returncode, 0, result.stderr)
        image = self.task / "image/assets"
        verify = self.task / "verify/assets"
        oracle = self.task / "oracle/assets"
        self.assertFalse((image / "software/python3.12-vm").exists())
        self.assertFalse((image / "answer_key.json").exists())
        self.assertTrue((verify / "answer_key.json").is_file())
        self.assertEqual(
            json.loads((oracle / "arbitration_fee_results.json").read_text()),
            [{"id": "fixture", "fee": 100}],
        )
        again = self.materialize("--source-runtime")
        self.assertNotEqual(again.returncode, 0)
        self.assertIn("Refusing to overwrite", again.stderr)

    def test_default_still_requires_the_original_runtime(self) -> None:
        result = self.materialize()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("absent-runtime.tar.gz", result.stderr)
        self.assertFalse((self.task / "image/assets").exists())


if __name__ == "__main__":
    unittest.main()
