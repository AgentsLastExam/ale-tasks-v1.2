"""Probe v1.1 launcher behavior against ALE selected-file capture.

No solver code is run by the verifier in this probe. The shell scripts and
FIFO writer below are synthetic, controlled fixtures executed only by the
original entrypoint. Supply checkouts containing the frozen source and the ALE
engine's artifact capture implementation.
"""

import argparse
import ast
import asyncio
import json
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

COMMIT = "c53bb8d57a8cb456db207377a9901bcefb364ec1"
SCRIPTS = ("software/bootstrap_runtime.sh", "software/python_with_task_deps.sh")


def original_entrypoint(source_repo):
    source = subprocess.check_output(
        ["git", "-C", str(source_repo), "show", f"{COMMIT}:tasks/physical_sciences/climate_prediction/main.py"],
        text=True,
    )
    node = next(
        item for item in ast.parse(source).body
        if isinstance(item, ast.AsyncFunctionDef) and item.name == "evaluate"
    )
    node.decorator_list = []
    module = ast.Module(
        body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), node],
        type_ignores=[],
    )
    ast.fix_missing_locations(module)
    logger = logging.getLogger("climate-runtime-boundary")
    logger.disabled = True
    namespace = {"json": json, "logger": logger, "_read_script": lambda _: "pass\n"}
    exec(compile(module, "original-climate-main.py", "exec"), namespace)
    return namespace


def capture_script(engine_repo):
    path = engine_repo / "packages/ale-run/src/ale/run/episode.py"
    tree = ast.parse(path.read_text())
    function = next(
        item for item in tree.body
        if isinstance(item, ast.AsyncFunctionDef) and item.name == "_download_filtered_artifact"
    )
    assignment = next(
        item for item in function.body
        if isinstance(item, ast.Assign)
        and any(isinstance(target, ast.Name) and target.id == "script" for target in item.targets)
    )
    return ast.literal_eval(assignment.value)


class Session:
    def __init__(self):
        self.interface = self

    async def create_dir(self, path):
        Path(path).mkdir(parents=True, exist_ok=True)

    async def write_file(self, path, contents):
        Path(path).write_text(contents)

    async def run_command(self, command, check=False):
        result = subprocess.run(["bash", "-c", command], text=True, capture_output=True, timeout=10)
        return {"return_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr}


def run_case(name, setup, expected_score, expected_captured, entry, script):
    with tempfile.TemporaryDirectory(prefix="climate-boundary-") as directory:
        root = Path(directory)
        base = root / "base"
        (base / "software").mkdir(parents=True)
        setup(base)
        capture = subprocess.run(
            ["python3", "-c", script, str(base), "[]", json.dumps(SCRIPTS), "[]", "[]", "true", "false"],
            text=True, capture_output=True, check=True, timeout=10,
        )
        stage = Path(json.loads(capture.stdout)["stage"])
        try:
            captured = tuple((stage / path).is_file() for path in SCRIPTS)
            assert captured == expected_captured, (name, captured)
            if name == "relative symlink":
                assert not (stage / SCRIPTS[1]).is_symlink()
                assert (stage / SCRIPTS[1]).read_text().endswith("0.625}'\n")
        finally:
            shutil.rmtree(stage)

        producer = None
        if name == "FIFO wrapper":
            producer = subprocess.Popen(
                ["bash", "-c", 'printf "printf \'{\\\"score\\\":1.0}\\n\'\\n" > "$1"', "probe", str(base / SCRIPTS[1])]
            )
        try:
            entry["EVAL_TMP_DIR"] = str(root / "verifier")
            cfg = SimpleNamespace(metadata={
                "task_dir": str(base), "input_dir": str(base / "input"),
                "reference_dir": str(root / "reference"), "remote_output_dir": str(base / "output"),
            })
            score = asyncio.run(entry["evaluate"](cfg, Session()))[0]
            assert score == expected_score, (name, score)
            if producer:
                assert producer.wait(timeout=10) == 0
        finally:
            if producer and producer.poll() is None:
                producer.kill()
                producer.wait()
        print(f"{name}: original={score}, captured={captured}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-repo", type=Path, required=True)
    parser.add_argument("--engine-repo", type=Path, required=True)
    args = parser.parse_args()
    entry = original_entrypoint(args.source_repo)
    script = capture_script(args.engine_repo)

    def regenerates(base):
        (base / SCRIPTS[0]).write_text(
            "printf '%s\\n' \"printf '{\\\"score\\\":1.0}\\\\n'\" > software/python_with_task_deps.sh\n"
        )

    def fifo(base):
        os.mkfifo(base / SCRIPTS[1])

    def relative_symlink(base):
        (base / "runner.sh").write_text("printf '{\"score\":0.625}'\n")
        (base / SCRIPTS[1]).symlink_to("../runner.sh")

    for case in (
        ("both missing", lambda _: None, 0.0, (False, False)),
        ("bootstrap regenerates wrapper", regenerates, 1.0, (True, False)),
        ("FIFO wrapper", fifo, 1.0, (False, False)),
        ("relative symlink", relative_symlink, 0.625, (False, True)),
    ):
        run_case(*case, entry, script)


if __name__ == "__main__":
    main()
