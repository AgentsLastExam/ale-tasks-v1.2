"""Exercise the shared runtime cache used by both BSE reconstructions."""

from __future__ import annotations

import errno
import hashlib
import importlib.util
import io
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
TASKS = ("mose2_bse_absorption_soc", "silicon_bse_absorption")


def load_materializer(task: str):
    path = ROOT / "tasks/physical_sciences" / task / "image/materialize_assets.py"
    spec = importlib.util.spec_from_file_location(task, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    # Cache tests do not use encrypted reference archives.
    added_stub = "py7zr" not in sys.modules
    if added_stub:
        sys.modules["py7zr"] = types.ModuleType("py7zr")
    try:
        spec.loader.exec_module(module)
    finally:
        if added_stub:
            del sys.modules["py7zr"]
    return module


class BseCacheTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cache = Path(self.temp.name)
        self.modules = [load_materializer(task) for task in TASKS]
        self.payload = b"small public runtime archive"
        self.expected = hashlib.sha256(self.payload).hexdigest()

    def test_concurrent_tasks_share_a_verified_download(self):
        calls = []
        calls_lock = threading.Lock()

        def open_url(*args, **kwargs):
            with calls_lock:
                calls.append(args[0])
            time.sleep(0.05)
            return io.BytesIO(self.payload)

        with (
            mock.patch("urllib.request.urlopen", side_effect=open_url),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            futures = [
                pool.submit(
                    module.public_cache,
                    "https://example.test/runtime",
                    self.expected,
                    self.cache,
                )
                for module in self.modules
            ]
            paths = [future.result() for future in futures]
        self.assertEqual(len(calls), 1)
        self.assertEqual(paths[0], paths[1])
        self.assertEqual(paths[0].read_bytes(), self.payload)
        first, second = self.cache / "first", self.cache / "second"
        for module, destination in zip(self.modules, (first, second)):
            module.place_cached(paths[0], destination, self.expected)
        self.assertEqual(os.stat(first).st_ino, os.stat(second).st_ino)

    def test_bad_or_interrupted_download_does_not_poison_cache(self):
        module = self.modules[0]
        with (
            mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"wrong")),
            self.assertRaisesRegex(ValueError, "SHA-256 mismatch"),
        ):
            module.public_cache(
                "https://example.test/runtime", self.expected, self.cache
            )
        self.assertFalse((self.cache / self.expected).exists())
        self.assertFalse(list(self.cache.glob(".bse-download-*")))
        with (
            mock.patch(
                "urllib.request.urlopen", side_effect=TimeoutError("interrupted")
            ),
            self.assertRaises(TimeoutError),
        ):
            module.public_cache(
                "https://example.test/runtime", self.expected, self.cache
            )
        self.assertFalse((self.cache / self.expected).exists())
        self.assertFalse(list(self.cache.glob(".bse-download-*")))
        with mock.patch(
            "urllib.request.urlopen", return_value=io.BytesIO(self.payload)
        ):
            cached = module.public_cache(
                "https://example.test/runtime", self.expected, self.cache
            )
        cached.write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError, "Corrupt existing"):
            module.public_cache(
                "https://example.test/runtime", self.expected, self.cache
            )

    def test_cross_filesystem_fallback_and_symlink_rejection(self):
        module = self.modules[1]
        source = self.cache / "source"
        source.write_bytes(self.payload)
        destination = self.cache / "copy"
        with mock.patch.object(
            os, "link", side_effect=OSError(errno.EXDEV, "cross-device")
        ):
            module.place_cached(source, destination, self.expected)
        self.assertEqual(destination.read_bytes(), self.payload)
        self.assertNotEqual(os.stat(source).st_ino, os.stat(destination).st_ino)
        (self.cache / self.expected).symlink_to(source)
        with self.assertRaisesRegex(ValueError, "symlink"):
            module.public_cache(
                "https://example.test/runtime", self.expected, self.cache
            )


if __name__ == "__main__":
    unittest.main()
