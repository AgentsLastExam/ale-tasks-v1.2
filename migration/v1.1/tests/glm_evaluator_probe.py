"""Compare the frozen GLM outer evaluator and ALE adapter with tiny fake runs.

The scorer subprocess is simulated; this does not run GLM or validate Docker.
Requires ALE_V11_SOURCE_REPO and an environment containing ale_verify.
"""

import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


REPO = Path(__file__).resolve().parents[3]
TASK = REPO / "tasks/physical_sciences/glm_lake_calibration"
SOURCE = Path(os.environ["ALE_V11_SOURCE_REPO"])
COMMIT = json.loads((REPO / "migration/v1.1/inventory.json").read_text())["source_commit"]


def frozen(path):
    return subprocess.check_output(["git", "-C", str(SOURCE), "show", f"{COMMIT}:{path}"])


source = frozen("tasks/physical_sciences/glm_lake_calibration/main.py")
scorer = frozen("tasks/physical_sciences/glm_lake_calibration/scripts/verify_outputs.py")
assert hashlib.sha256(scorer).digest() == hashlib.sha256(
    (TASK / "verify/verify_outputs.py").read_bytes()
).digest()
tree = ast.parse(source)
selected = []
for node in tree.body:
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in {
        "_run_command", "_parse_json_stdout", "evaluate"
    }:
        node.decorator_list = []
        selected.append(node)
assert len(selected) == 3
namespace = {
    "Path": Path, "json": json, "shlex": shlex, "logger": logging.getLogger("glm_probe"),
    "REMOTE_EVAL_TMP_DIR": "/tmp/glm-probe", "_read_script": lambda _: "",
    "cb": SimpleNamespace(DesktopSession=object), "Optional": __import__("typing").Optional,
    "Any": __import__("typing").Any,
}
exec(compile(ast.fix_missing_locations(ast.Module(body=selected, type_ignores=[])),
             "frozen GLM main.py", "exec"), namespace)

spec = importlib.util.spec_from_file_location("glm_ale_verify", TASK / "verify/verify.py")
adapter = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(TASK / "verify"))
spec.loader.exec_module(adapter)


class Session:
    def __init__(self, result):
        self.result = result
        self.interface = self

    async def file_exists(self, path):
        return True

    async def directory_exists(self, path):
        return True

    async def create_dir(self, path):
        pass

    async def write_file(self, path, content):
        pass

    async def run_command(self, command, **kwargs):
        return self.result


async def main():
    metadata = {key: "/tmp/glm-probe/" + key for key in (
        "remote_output_dir", "reference_dir", "variant_name", "python_wrapper",
        "input_dir", "software_dir"
    )}
    cases = [
        ("successful positive", '{"score": 1.0}', 0, 1.0),
        ("successful negative", '{"score": 0.0}', 0, 0.0),
        ("output preceding JSON", 'warning\n{"score": 1.0}\n', 0, 1.0),
        ("missing score", '{}', 0, 0.0),
        ("failed scorer", '', 1, 0.0),
        ("bad JSON", 'not JSON', 0, 0.0),
        ("nonzero despite positive JSON", '{"score": 1.0}', 1, 0.0),
        ("non-finite RMSE", '{"score": 0.0, "details": {"rmse": Infinity}}', 0, 0.0),
    ]
    with tempfile.TemporaryDirectory(prefix="glm-probe-") as tmp:
        os.environ["ALE_VERIFICATION_PATH"] = str(Path(tmp) / "verification.json")
        os.environ["ALE_VERDICT_PATH"] = str(Path(tmp) / "verdict.json")
        for label, stdout, code, expected in cases:
            original = (await namespace["evaluate"](SimpleNamespace(metadata=metadata),
                Session({"stdout": stdout, "stderr": "simulated failure", "return_code": code})))[0]
            process = SimpleNamespace(stdout=stdout, stderr="simulated failure", returncode=code)
            with patch.object(subprocess, "run", return_value=process):
                adapter.main()
            migrated = json.loads((Path(tmp) / "verdict.json").read_text())["rewards"]["overall"]
            print(f"{label}: original={original}, ALE={migrated}")
            assert original == migrated == expected

        for label, stdout, code, exception in [
            ("array JSON on success", '[]', 0, AttributeError),
            ("array JSON on failure", '[]', 1, AttributeError),
            ("invalid score on success", '{"score": "invalid"}', 0, ValueError),
            ("invalid score on failure", '{"score": "invalid"}', 1, ValueError),
            ("null score on success", '{"score": null}', 0, TypeError),
            ("null score on failure", '{"score": null}', 1, TypeError),
        ]:
            try:
                await namespace["evaluate"](SimpleNamespace(metadata=metadata),
                    Session({"stdout": stdout, "stderr": "simulated failure", "return_code": code}))
            except exception:
                pass
            else:
                raise AssertionError(f"{label}: original did not raise {exception.__name__}")
            process = SimpleNamespace(stdout=stdout, stderr="simulated failure", returncode=code)
            try:
                with patch.object(subprocess, "run", return_value=process):
                    adapter.main()
            except exception:
                pass
            else:
                raise AssertionError(f"{label}: ALE did not raise {exception.__name__}")
            print(f"{label}: original and ALE raise {exception.__name__}")


if __name__ == "__main__":
    # These cases test the outer evaluator, not archive extraction or GLM.
    with patch.object(adapter, "expected_files", return_value={}), \
         patch.object(adapter, "extract_archive"):
        asyncio.run(main())
