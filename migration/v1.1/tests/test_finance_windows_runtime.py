import hashlib
import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch


MODULE = Path(__file__).resolve().parents[1] / "runtime" / "build_finance_windows_runtime.py"
spec = importlib.util.spec_from_file_location("finance_windows_runtime", MODULE)
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class FinanceRuntimeTest(unittest.TestCase):
    def test_deterministic_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wheel = root / "example.whl"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("pkg/__init__.py", "value = 1\n")
            expected = hashlib.sha256(wheel.read_bytes()).hexdigest()
            with patch.object(runtime, "WHEELS", {wheel.name: expected}):
                first, second = root / "one.zip", root / "two.zip"
                self.assertEqual(runtime.build(root, first), runtime.build(root, second))
                with zipfile.ZipFile(first) as output:
                    self.assertEqual(output.namelist(), ["python_pkgs/pkg/__init__.py"])
                    self.assertEqual(output.read(output.namelist()[0]), b"value = 1\n")
                with self.assertRaises(FileExistsError):
                    runtime.build(root, first)
                self.assertEqual(first.read_bytes(), second.read_bytes())

    def test_bad_digest_and_unsafe_path_leave_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wheel, output = root / "example.whl", root / "out.zip"
            with zipfile.ZipFile(wheel, "w") as archive:
                archive.writestr("../escape", "bad")
            with patch.object(runtime, "WHEELS", {wheel.name: "0" * 64}):
                with self.assertRaisesRegex(ValueError, "SHA-256 mismatch"):
                    runtime.build(root, output)
            with patch.object(runtime, "WHEELS", {wheel.name: hashlib.sha256(wheel.read_bytes()).hexdigest()}):
                with self.assertRaisesRegex(ValueError, "unsafe wheel member"):
                    runtime.build(root, output)
            self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
