"""Synthetic local-release tests; no network or real release files."""

import hashlib
import importlib.util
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


if __name__ == "__main__":
    unittest.main()
