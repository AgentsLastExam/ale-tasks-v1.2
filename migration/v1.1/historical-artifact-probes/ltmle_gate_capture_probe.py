"""Compare v1.1 LTMLE's early gates with ALE artifact capture and verification."""

import ast
import asyncio
import hashlib
import json
import logging
import os
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts
from ale_verify import CheckResult, Verification

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/health_medicine/ltmle_targeted_bootstrap_simulation_study"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/health_medicine/ltmle_targeted_bootstrap_simulation_study"


def extract(path, names):
    tree = ast.parse(path.read_text())
    nodes = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in names
    ]
    if {node.name for node in nodes} != names:
        raise ValueError(f"Missing functions in {path}")
    for node in nodes:
        node.decorator_list = []
    module = ast.Module(
        body=[
            ast.ImportFrom(
                module="__future__", names=[ast.alias(name="annotations")], level=0
            ),
            *nodes,
        ],
        type_ignores=[],
    )
    return compile(ast.fix_missing_locations(module), str(path), "exec")


def constant(path, name):
    tree = ast.parse(path.read_text())
    matches = [
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == name
            for target in node.targets
        )
    ]
    if len(matches) != 1:
        raise ValueError(f"Missing source constant: {name}")
    return ast.literal_eval(matches[0])


scripts = constant(source / "main.py", "REQUIRED_SCRIPT_NAMES")
version = constant(source / "scripts/verify_hidden_smoke.py", "CONTRACT_VERSION")
logger = logging.getLogger("ltmle_gate_probe")
logger.disabled = True


async def run_command(_session, command, **_kwargs):
    process = await asyncio.create_subprocess_shell(
        command, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
    )
    await process.communicate()
    return {"return_code": process.returncode}


def raw_failure(*_args, **_kwargs):
    return SimpleNamespace(
        passed=False, reason="synthetic public raw rejection", details={}
    )


def comparison_must_not_run(*_args, **_kwargs):
    raise RuntimeError("summary comparison ran before the failed public raw gate")


def raw_success(*_args, **_kwargs):
    return SimpleNamespace(
        passed=True, reason="synthetic public raw acceptance", details={}
    )


comparison_calls = []


def comparison_failure(*args, **kwargs):
    comparison_calls.append((args, kwargs))
    return SimpleNamespace(
        passed=False, reason="synthetic summary rejection", details={}
    )


original = {
    "json": json,
    "hashlib": hashlib,
    "shlex": shlex,
    "logger": logger,
    "CONTRACT_VERSION": version,
    "_run_command": run_command,
    "_shell_join": lambda args: " ".join(shlex.quote(arg) for arg in args),
    "_log_score": lambda *_args: None,
    "validate_public_raw": raw_failure,
    "compare_summary_csv": comparison_must_not_run,
}
exec(  # noqa: S102
    extract(source / "main.py", {"_as_text", "_is_fixture_dir_name", "evaluate"}),
    original,
)
migrated = {
    "json": json,
    "hashlib": hashlib,
    "CheckResult": CheckResult,
    "Verification": Verification,
    "CONTRACT_VERSION": version,
    "REQUIRED_SCRIPT_NAMES": scripts,
    "validate_public_raw": raw_failure,
    "compare_summary_csv": comparison_must_not_run,
}
exec(extract(task / "verify/verify.py", {"regular", "main"}), migrated)  # noqa: S102


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def exec(self, argv, **_kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await process.communicate()
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True)

    async def upload_dir(self, source_path, target):
        shutil.copytree(source_path, target, dirs_exist_ok=True)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_file(self, path):
        return Path(path).read_bytes()


async def outcome(awaitable):
    try:
        return ("score", (await awaitable)[0])
    except Exception as exc:  # noqa: BLE001
        return ("error", type(exc).__name__)


async def check_case(name, mutate, expected_outcome, public_mode="raw_failure"):
    with tempfile.TemporaryDirectory(prefix="ltmle-gate-") as directory:
        temp = Path(directory)
        base, reference = temp / "base", temp / "reference"
        output = base / "output"
        output.mkdir(parents=True)
        (base / "input").mkdir()
        reference.mkdir()
        expected_summary = "reference summary\n"
        for filename in (
            "expected_summary.csv",
            "raw_results.csv",
            "public_raw_results.csv",
            "summary.csv",
            "fixture_smoke_plan.csv",
        ):
            (reference / filename).write_text(expected_summary)
        contract = {
            "scientific_contract_version": version,
            "public_benchmark": {
                "reference_sha256": hashlib.sha256(
                    expected_summary.encode()
                ).hexdigest()
            },
        }
        (reference / "evaluation_contract.json").write_text(json.dumps(contract))
        for filename in scripts:
            (output / filename).write_text("# candidate\n")
        for filename in ("raw_results.csv", "summary.csv", "report.pdf"):
            (output / filename).write_text("candidate\n")
        mutate(base, output, reference)
        metadata = {
            "output_dir_name": "output",
            "reference_dir": str(reference),
            "reference_expected_summary_file": str(reference / "expected_summary.csv"),
            "evaluation_contract_file": str(reference / "evaluation_contract.json"),
            "output_summary_file": str(output / "summary.csv"),
            "output_report_file": str(output / "report.pdf"),
            "remote_output_dir": str(output),
            "required_scripts": scripts,
        }
        sandbox = Sandbox()
        comparison_calls.clear()
        raw = raw_success if public_mode == "summary_failure" else raw_failure
        compare = (
            comparison_failure
            if public_mode == "summary_failure"
            else comparison_must_not_run
        )
        original.update(validate_public_raw=raw, compare_summary_csv=compare)
        migrated.update(validate_public_raw=raw, compare_summary_csv=compare)
        source_result = await outcome(
            original["evaluate"](SimpleNamespace(metadata=metadata), sandbox)
        )
        manifest = yaml.safe_load((task / "task.yaml").read_text())
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=tuple(manifest["artifact_include_files"]),
            include_directories=tuple(manifest["artifact_include_directories"]),
            preserve_file_directories=manifest.get(
                "artifact_preserve_file_directories", False
            ),
        )
        await sink.restore(sandbox)
        migrated.update(OUTPUT=output, REFERENCE=reference)
        old_env = {
            key: os.environ.get(key)
            for key in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            try:
                migrated["main"]()
                observed = (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"][
                        "overall"
                    ],
                )
            except Exception as exc:  # noqa: BLE001
                observed = ("error", type(exc).__name__)
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        print(f"{name}: original={source_result}, ALE={observed}")
        compared_twice = public_mode != "summary_failure" or len(comparison_calls) == 2
        return source_result == observed == expected_outcome and compared_twice


def corrupt_contract(_base, _output, reference):
    (reference / "evaluation_contract.json").write_text("invalid JSON")


def missing_root_bad_contract(base, output, reference):
    corrupt_contract(base, output, reference)
    shutil.rmtree(base)


def wrong_version(_base, _output, reference):
    path = reference / "evaluation_contract.json"
    value = json.loads(path.read_text())
    value["scientific_contract_version"] = "wrong"
    path.write_text(json.dumps(value))


def missing_root_wrong_version(base, output, reference):
    wrong_version(base, output, reference)
    shutil.rmtree(base)


def script_directory(_base, output, _reference):
    path = output / scripts[0]
    path.unlink()
    path.mkdir()


def output_directory(filename):
    def mutate(_base, output, _reference):
        path = output / filename
        path.unlink()
        path.mkdir()

    return mutate


async def main():
    cases = [
        ("missing task root", lambda b, o, r: shutil.rmtree(b), ("score", 0.0)),
        (
            "missing root and malformed contract",
            missing_root_bad_contract,
            ("score", 0.0),
        ),
        ("missing root and wrong contract", missing_root_wrong_version, ("score", 0.0)),
        ("malformed contract", corrupt_contract, ("error", "JSONDecodeError")),
        ("wrong contract version", wrong_version, ("error", "RuntimeError")),
        (
            "missing evaluator file",
            lambda b, o, r: (r / "raw_results.csv").unlink(),
            ("error", "RuntimeError"),
        ),
        ("script is a directory", script_directory, ("error", "IsADirectoryError")),
        (
            "summary is a directory",
            output_directory("summary.csv"),
            ("error", "IsADirectoryError"),
        ),
        (
            "raw results are a directory",
            output_directory("raw_results.csv"),
            ("error", "IsADirectoryError"),
        ),
        (
            "empty script",
            lambda b, o, r: (o / scripts[0]).write_text("  \n"),
            ("score", 0.0),
        ),
        (
            "invalid script encoding",
            lambda b, o, r: (o / scripts[0]).write_bytes(b"\xff"),
            ("error", "UnicodeDecodeError"),
        ),
        (
            "empty summary",
            lambda b, o, r: (o / "summary.csv").write_text("  \n"),
            ("score", 0.0),
        ),
        (
            "empty report",
            lambda b, o, r: (o / "report.pdf").write_bytes(b""),
            ("score", 0.0),
        ),
        ("public raw gate fails", lambda b, o, r: None, ("score", 0.0)),
        (
            "public summary gate fails",
            lambda b, o, r: None,
            ("score", 0.0),
            "summary_failure",
        ),
    ]
    results = [await check_case(*case) for case in cases]
    if not all(results):
        raise AssertionError(f"{results.count(False)} LTMLE gate comparisons differed")


if __name__ == "__main__":
    asyncio.run(main())
