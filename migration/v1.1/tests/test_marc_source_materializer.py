"""Exercise MARC reconstruction without the archived VM Python runtime."""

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
MATERIALIZER = (
    REPO / "tasks/education_info/marc_remediation_folio_overlay/image/materialize_assets.py"
)


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class MarcSourceMaterializerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory(prefix="marc-source-test-")
        root = Path(self.tmp.name)
        self.task = root / "marc_remediation_folio_overlay"
        for folder in ("image", "verify", "oracle"):
            (self.task / folder).mkdir(parents=True)
        shutil.copyfile(MATERIALIZER, self.task / "image/materialize_assets.py")

        fixture = root / "fixture"
        fixture.mkdir()
        inputs = {
            "input/starter_project/scripts/remediate_catalog.py": b"starter\n",
            "software/python3.12": b"#!/bin/sh\n",
        }
        release_files = {}
        for name, data in inputs.items():
            path = fixture / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            release_files[name] = sha(path)

        evaluator = root / "hidden_evaluator.py"
        evaluator.write_bytes(b"private evaluator\n")
        reference = fixture / "reference.7z"
        with py7zr.SevenZipFile(reference, "w", password="test-password") as archive:
            archive.write(evaluator, arcname="evaluator/evaluate.py")
        solution = self.task / "oracle/reference_solution.py"
        solution.write_bytes(b"historical solution\n")
        manifest = {
            "version": 1,
            "task": self.task.name,
            "release": "gs://fixture/",
            "release_files": release_files,
            "python_runtime_sha256": "0" * 64,
            "reference_archive_sha256": sha(reference),
            "reference_files": {"evaluator/evaluate.py": sha(evaluator)},
            "reference_solution_sha256": sha(solution),
        }
        (self.task / "image/asset-sources.json").write_text(json.dumps(manifest))
        bin_dir = root / "bin"
        bin_dir.mkdir()
        fake_gcloud = bin_dir / "gcloud"
        fake_gcloud.write_text(
            "#!/usr/bin/env python3\n"
            "import os, pathlib, sys\n"
            "assert sys.argv[1:3] == ['storage', 'cat']\n"
            "prefix = 'gs://fixture/'\n"
            "assert sys.argv[3].startswith(prefix)\n"
            "sys.stdout.buffer.write((pathlib.Path(os.environ['FIXTURE']) / "
            "sys.argv[3][len(prefix):]).read_bytes())\n"
        )
        fake_gcloud.chmod(0o755)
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

    def test_source_mode_stages_separate_assets_without_vm_archive(self) -> None:
        result = self.materialize("--source-runtime")
        self.assertEqual(result.returncode, 0, result.stderr)
        image = self.task / "image/assets"
        verify = self.task / "verify/assets"
        oracle = self.task / "oracle/assets"
        self.assertFalse((image / "python3.12-vm").exists())
        self.assertFalse((verify / "python3.12-vm").exists())
        self.assertFalse((image / "evaluator").exists())
        self.assertEqual((verify / "evaluator/evaluate.py").read_bytes(), b"private evaluator\n")
        self.assertEqual(
            (oracle / "scripts/remediate_catalog.py").read_bytes(), b"historical solution\n"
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
