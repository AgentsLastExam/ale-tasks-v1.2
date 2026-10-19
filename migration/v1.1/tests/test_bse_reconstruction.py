"""Reconstruct both BSE tasks from small local release-like fixtures."""

from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

try:
    import py7zr
except ImportError:
    py7zr = None

ROOT = Path(__file__).resolve().parents[3]
TASKS = ("mose2_bse_absorption_soc", "silicon_bse_absorption")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@unittest.skipUnless(py7zr and shutil.which("dpkg-deb"), "requires py7zr and dpkg-deb")
class BseReconstructionTest(unittest.TestCase):
    def test_rebuild_both_tasks_from_verified_shared_sources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cache = root / "cache"
            wheel = root / "sample.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("sample/__init__.py", "value = 1\n")
            deb_dir = root / "deb"
            (deb_dir / "DEBIAN").mkdir(parents=True)
            (deb_dir / "DEBIAN/control").write_text(
                "Package: ale-sample\nVersion: 1\nArchitecture: all\n"
                "Maintainer: ALE <ale@example.test>\nDescription: test\n"
            )
            deb_python = deb_dir / "usr/lib/python3/dist-packages"
            deb_python.mkdir(parents=True)
            (deb_python / "deb_sample.py").write_text("value = 2\n")
            deb = root / "sample.deb"
            subprocess.run(
                ["dpkg-deb", "--build", str(deb_dir), str(deb)],
                check=True,
                capture_output=True,
            )
            reference_file = root / "ref.bin"
            reference_file.write_bytes(b"private reference")
            reference = root / "reference.7z"
            with py7zr.SevenZipFile(
                reference, "w", password="test-password"
            ) as archive:
                archive.write(reference_file, "ref.bin")

            qe_url = (
                "https://github.com/rdi-berkeley/agents-last-exam/releases/download/"
                "runtime-qe-bgw-6.7.0-4.0/qe-bgw-6.7.0-4.0-linux-x86_64.tar.zst"
            )
            wheel_url = "https://files.pythonhosted.org/packages/sample.whl"
            deb_url = "https://launchpad.net/ubuntu/+archive/primary/+files/sample.deb"
            downloads = {
                qe_url: b"public runtime",
                wheel_url: wheel.read_bytes(),
                deb_url: deb.read_bytes(),
            }
            release_files = {
                "input/sample.in": b"public input",
                "software/bootstrap_remote_software.sh": b"#!/bin/sh\n",
                "software/install_software.sh": b"#!/bin/sh\n",
                "reference.7z": reference.read_bytes(),
            }
            calls = []
            real_run = subprocess.run

            def open_url(url, **_kwargs):
                calls.append(url)
                return io.BytesIO(downloads[url])

            def run(args, **kwargs):
                if args[:3] == ["gcloud", "storage", "cat"]:
                    relative = args[3].split("/base/", 1)[1]
                    kwargs["stdout"].write(release_files[relative])
                    return subprocess.CompletedProcess(args, 0)
                return real_run(args, **kwargs)

            for task in TASKS:
                image = root / task / "image"
                image.mkdir(parents=True)
                (root / task / "verify").mkdir()
                (root / task / "oracle").mkdir()
                script = image / "materialize_assets.py"
                shutil.copyfile(
                    ROOT
                    / "tasks/physical_sciences"
                    / task
                    / "image/materialize_assets.py",
                    script,
                )
                manifest = {
                    "version": 1,
                    "task": task,
                    "inputs": {"sample.in": sha(release_files["input/sample.in"])},
                    "software": {
                        name.removeprefix("software/"): sha(data)
                        for name, data in release_files.items()
                        if name.startswith("software/")
                    },
                    "qe_bgw_sha256": sha(downloads[qe_url]),
                    "wheels": [
                        {
                            "filename": "sample.whl",
                            "url": wheel_url,
                            "sha256": sha(downloads[wheel_url]),
                        }
                    ],
                    "debs": [
                        {
                            "filename": "sample.deb",
                            "url": deb_url,
                            "sha256": sha(downloads[deb_url]),
                        }
                    ],
                    "python_files": {
                        "sample/__init__.py": sha(b"value = 1\n"),
                        "deb_sample.py": sha(b"value = 2\n"),
                    },
                    "reference_archive_sha256": sha(release_files["reference.7z"]),
                    "reference_files": {"ref.bin": sha(b"private reference")},
                }
                (image / "asset-sources.json").write_text(json.dumps(manifest))
                spec = importlib.util.spec_from_file_location(task, script)
                assert spec and spec.loader
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                with (
                    mock.patch.dict(
                        os.environ,
                        {
                            "ALE_V11_BSE_CACHE_DIR": str(cache),
                            "ALE_REFERENCE_ARCHIVE_PASSWORD": "test-password",
                        },
                    ),
                    mock.patch("urllib.request.urlopen", side_effect=open_url),
                    mock.patch("subprocess.run", side_effect=run),
                ):
                    module.main()
                    with self.assertRaisesRegex(FileExistsError, "overwrite"):
                        module.main()
                task_root = root / task
                self.assertEqual(
                    (task_root / "verify/assets/reference/ref.bin").read_bytes(),
                    b"private reference",
                )
                self.assertEqual(
                    (task_root / "oracle/assets/output/ref.bin").read_bytes(),
                    b"private reference",
                )
                self.assertFalse((image / "assets/reference").exists())
                self.assertEqual(
                    (image / "assets/vm-python310/deb_sample.py").read_text(),
                    "value = 2\n",
                )
            self.assertCountEqual(calls, downloads)
            runtime_paths = [
                root / task / "image/assets/qe-bgw-6.7.0-4.0-linux-x86_64.tar.zst"
                for task in TASKS
            ]
            self.assertEqual(
                runtime_paths[0].stat().st_ino, runtime_paths[1].stat().st_ino
            )


if __name__ == "__main__":
    unittest.main()
