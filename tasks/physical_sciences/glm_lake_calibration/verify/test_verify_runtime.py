"""Exercise the verifier's temporary runtime boundary without a container."""

import importlib.util
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))


class RuntimeTest(unittest.TestCase):
    def test_private_runtime_and_original_score(self):
        checks = {}

        def capture(result):
            checks.update(result)

        fake_ale = types.SimpleNamespace(judge=object, write=capture)
        spec = importlib.util.spec_from_file_location("glm_verifier_test", HERE / "verify.py")
        module = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"ale_verify": fake_ale}):
            spec.loader.exec_module(module)

        runtimes = []

        def extract(archive, runtime, expected, executables, checksum):
            self.assertEqual(archive, Path("assets/runtime.tar"))
            runtimes.append(runtime)
            (runtime / "lib").mkdir(parents=True)
            (runtime / "python_pkgs").mkdir()

        def run(command, **kwargs):
            runtime = runtimes[-1]
            self.assertEqual(runtime.parent.stat().st_mode & 0o777, 0o700)
            self.assertEqual(kwargs["env"]["PYTHONPATH"], str(runtime / "python_pkgs"))
            self.assertEqual(kwargs["env"]["LD_LIBRARY_PATH"], str(runtime / "lib"))
            self.assertEqual(command[command.index("--reference-dir") + 1], "assets")
            self.assertEqual(kwargs["timeout"], 1750)
            return types.SimpleNamespace(returncode=0, stdout=json.dumps({"score": 1}), stderr="")

        with tempfile.TemporaryDirectory() as tmp, patch.object(module, "extract_archive", extract), \
             patch.object(module, "expected_files", return_value={}), \
             patch("subprocess.run", side_effect=run), \
             patch("tempfile.tempdir", tmp):
            module.main()

        self.assertEqual(checks, {"v1_1_score": {"score": 1.0, "raw_value": {"score": 1}}, "overall": 1.0})
        self.assertFalse(runtimes[0].exists())


if __name__ == "__main__":
    unittest.main()
