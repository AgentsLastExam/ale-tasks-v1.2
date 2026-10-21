"""Synthetic local-release tests; no network or real release files."""

import hashlib
import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.modules.setdefault("py7zr", types.ModuleType("py7zr"))
spec = importlib.util.spec_from_file_location("glm_materializer", Path(__file__).with_name("materialize_assets.py"))
materializer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(materializer)


class LocalReleaseTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source, self.dest = self.root / "source", self.root / "destination"
        self.source.mkdir()
        self.dest.mkdir()
        self.names = set(materializer.EXECUTABLES) | {"input/data.csv", "software/lib/library.dat"}
        for name in self.names:
            p = self.source / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(name.encode())
            p.chmod(0o600)
        self.expected = {name: hashlib.sha256(name.encode()).hexdigest() for name in self.names}

    def test_copy_preserves_source_inode_and_modes(self):
        materializer.materialize_release(self.source, self.dest, self.expected, hardlink=False)
        for name in self.names:
            self.assertNotEqual((self.source / name).stat().st_ino, (self.dest / name).stat().st_ino)
            self.assertEqual((self.source / name).stat().st_mode & 0o777, 0o600)
        for name in materializer.EXECUTABLES:
            self.assertEqual((self.dest / name).stat().st_mode & 0o777, 0o755)

    def test_hardlink_leaves_executables_separate(self):
        materializer.materialize_release(self.source, self.dest, self.expected, hardlink=True)
        for name in self.names:
            same = os.path.samestat((self.source / name).stat(), (self.dest / name).stat())
            self.assertEqual(same, name not in materializer.EXECUTABLES)
            self.assertEqual((self.source / name).stat().st_mode & 0o777, 0o600)

    def test_corrupt_or_extra_file_is_rejected_before_copy(self):
        (self.source / "input/data.csv").write_text("corrupt")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            materializer.materialize_release(self.source, self.dest, self.expected, hardlink=False)
        self.assertEqual(list(self.dest.iterdir()), [])
        (self.source / "input/data.csv").write_bytes(b"input/data.csv")
        (self.source / "input/extra").write_text("extra")
        with self.assertRaisesRegex(ValueError, "unexpected"):
            materializer.materialize_release(self.source, self.dest, self.expected, hardlink=False)

    def test_hardlink_failure_does_not_fallback_to_copy(self):
        with patch.object(materializer.os, "link", side_effect=OSError("cross-device link")):
            with self.assertRaisesRegex(OSError, "cross-device"):
                materializer.materialize_release(self.source, self.dest, self.expected, hardlink=True)

    def test_copy_corruption_is_detected_after_copy(self):
        original = materializer.shutil.copy2

        def corrupt(source, target):
            original(source, target)
            Path(target).write_bytes(b"damaged")

        with patch.object(materializer.shutil, "copy2", side_effect=corrupt):
            with self.assertRaisesRegex(ValueError, "after materializing"):
                materializer.materialize_release(self.source, self.dest, self.expected, hardlink=False)

    def test_local_archive_is_verified_and_does_not_overwrite(self):
        source, target = self.root / "archive", self.root / "staged"
        source.write_bytes(b"release archive")
        expected = hashlib.sha256(source.read_bytes()).hexdigest()
        materializer.copy_verified(source, target, expected)
        self.assertEqual(target.read_bytes(), source.read_bytes())
        with self.assertRaises(FileExistsError):
            materializer.copy_verified(source, target, expected)
        self.assertEqual(target.read_bytes(), source.read_bytes())

    def test_local_archive_rejects_corruption_and_symlink(self):
        source, target = self.root / "archive", self.root / "staged"
        source.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "SHA-256"):
            materializer.copy_verified(source, target, hashlib.sha256(b"expected").hexdigest())
        self.assertFalse(target.exists())
        link = self.root / "link"
        link.symlink_to(source)
        with self.assertRaisesRegex(ValueError, "non-symlink"):
            materializer.copy_verified(link, target, hashlib.sha256(b"corrupt").hexdigest())
        self.assertFalse(target.exists())

    def test_main_uses_local_archives_without_network(self):
        task = self.root / "task"
        image = task / "image"
        image.mkdir(parents=True)
        for stage in ("verify", "oracle"):
            (task / stage).mkdir()
        (image / "release-file-sha256.json").write_text(
            json.dumps({f"input/{i}": "unused" for i in range(5327)})
        )
        package, reference = self.root / "original.deb", self.root / "original.7z"
        package.write_bytes(b"package")
        reference.write_bytes(b"archive")
        entries = {"fixture_metrics.json": b"metrics", "reference_glm3.nml": b"namelist"}

        def fake_release(source, destination, expected, *, hardlink):
            (destination / "input").mkdir()
            for name in ("lib", "python_pkgs"):
                (destination / "software" / name).mkdir(parents=True)

        def fake_extract(command, check):
            self.assertEqual(command[:2], ["dpkg-deb", "--extract"])
            target = Path(command[-1]) / "usr/lib/x86_64-linux-gnu/libgfortran.so.5.0.0"
            target.parent.mkdir(parents=True)
            target.write_bytes(b"library")

        class Archive:
            def __init__(self, path, password):
                self.path = path

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def getnames(self):
                return list(entries)

            def extract(self, path, targets):
                path.mkdir()
                for name in targets:
                    (path / name).write_bytes(entries[name])

        argv = ["materialize_assets.py", "--release-tree", str(self.source),
                "--libgfortran-package", str(package), "--reference-archive", str(reference)]
        hashes = {
            "GFORTRAN_PACKAGE_SHA256": hashlib.sha256(b"package").hexdigest(),
            "GFORTRAN_SHA256": hashlib.sha256(b"library").hexdigest(),
            "REFERENCE_SHA256": hashlib.sha256(b"archive").hexdigest(),
            "METRICS_SHA256": hashlib.sha256(b"metrics").hexdigest(),
            "ORACLE_SHA256": hashlib.sha256(b"namelist").hexdigest(),
        }
        with (patch.object(materializer, "__file__", str(image / "materialize_assets.py")),
              patch.object(materializer, "materialize_release", fake_release),
              patch.object(materializer, "make_archive", side_effect=lambda root, dst, *a, **kw: dst.write_bytes(b"archive")),
              patch.object(materializer.subprocess, "run", side_effect=fake_extract),
              patch.object(materializer.urllib.request, "urlopen", side_effect=AssertionError("network access")),
              patch.object(materializer.py7zr, "SevenZipFile", Archive, create=True),
              patch.multiple(materializer, **hashes), patch.object(sys, "argv", argv),
              patch.dict(os.environ, {"ALE_REFERENCE_ARCHIVE_PASSWORD": "test"})):
            materializer.main()
        self.assertEqual((task / "image/assets/libgfortran.so.5").read_bytes(), b"library")
        self.assertEqual((task / "verify/assets/fixture_metrics.json").read_bytes(), b"metrics")
        self.assertEqual((task / "oracle/assets/reference_glm3.nml").read_bytes(), b"namelist")


if __name__ == "__main__":
    unittest.main()
