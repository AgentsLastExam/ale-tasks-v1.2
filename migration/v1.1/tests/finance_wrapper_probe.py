"""Compare annual-report score composition and failure order with v1.1.

This uses synthetic scorer returns, not PowerShell, PDFs or a Windows VM. Set
ALE_V11_SOURCE_REPO to the frozen v1.1 checkout before running this probe.
"""

import ast
import asyncio
import importlib.util
import json
import logging
import os
import subprocess
import sys
import types
from pathlib import Path, PureWindowsPath
from types import SimpleNamespace

repo = Path(__file__).resolve().parents[3]
source = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")


def original_evaluator(name):
    path = source / "tasks/business_finance" / name / "main.py"
    tree = ast.parse(path.read_text())
    definitions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name in {"evaluate", "_uses_fixture_only_scoring"}
    ]
    for node in definitions:
        node.decorator_list = []
    module = ast.Module(
        body=[
            ast.ImportFrom(
                module="__future__", names=[ast.alias(name="annotations")], level=0
            ),
            *definitions,
        ],
        type_ignores=[],
    )
    ast.fix_missing_locations(module)
    logger = logging.getLogger("finance_wrapper_probe")
    logger.disabled = True
    namespace = {"logger": logger, "PureWindowsPath": PureWindowsPath}
    exec(compile(module, str(path), "exec"), namespace)  # noqa: S102
    return namespace


def migrated_evaluator(name):
    path = repo / "tasks/business_finance" / name / "verify/verify.py"
    modules = {}
    try:
        for module_name in ("ale_verify", "finance_evaluation"):
            modules[module_name] = sys.modules.get(module_name)
            sys.modules[module_name] = types.ModuleType(module_name)
        sys.modules["ale_verify"].CheckResult = object
        sys.modules["ale_verify"].Verification = object
        sys.modules["finance_evaluation"].verify_dataset_samples_remote = None
        sys.modules["finance_evaluation"].verify_files_remote = None
        spec = importlib.util.spec_from_file_location(f"{name}_verify", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for module_name, saved in modules.items():
            if saved is None:
                sys.modules.pop(module_name, None)
            else:
                sys.modules[module_name] = saved


async def check_case(name, data_score, file_score, failure):
    original = original_evaluator(name)
    migrated = migrated_evaluator(name)
    reference = r"C:\private\reference"
    output = migrated.OUTPUT
    original_trace = []
    migrated_trace = []

    def scorer(kind, trace):
        async def score(_session, output_dir, reference_dir):
            trace.append((kind, output_dir, reference_dir))
            if kind == failure:
                raise RuntimeError(f"synthetic {kind} failure")
            return data_score if kind == "data" else file_score

        return score

    original["verify_dataset_samples_remote"] = scorer("data", original_trace)
    original["verify_files_remote"] = scorer("files", original_trace)
    config = SimpleNamespace(
        metadata={"remote_output_dir": output, "reference_dir": reference}
    )
    original_score = (await original["evaluate"](config, object()))[0]

    migrated.REFERENCE = reference
    migrated.LocalSession = object
    migrated.verify_dataset_samples_remote = scorer("data", migrated_trace)
    migrated.verify_files_remote = scorer("files", migrated_trace)
    result = await migrated.evaluate()
    assert result["score"] == original_score, (name, failure, result, original_score)
    assert migrated_trace == original_trace, (
        name,
        failure,
        migrated_trace,
        original_trace,
    )
    print(
        f"{name}: data={data_score} files={file_score} failure={failure}: {original_score}"
    )


async def main():
    release_scorer = (
        source / "tasks/business_finance/_shared/finance/finance_evaluation.py"
    ).read_bytes()
    cases = (
        (0, 0, None),
        (50, 50, None),
        (45, 50, None),
        (50, 35, None),
        (12.5, 32.5, None),
        (50, 50, "data"),
        (50, 50, "files"),
    )
    for name in ("ar_full_300", "ar_full_1500"):
        task_scorer = (
            repo / "tasks/business_finance" / name / "verify/finance_evaluation.py"
        )
        if task_scorer.read_bytes() != release_scorer:
            raise ValueError(f"Finance scorer differs from the v1.1 release: {name}")
        for data_score, file_score, failure in cases:
            await check_case(name, data_score, file_score, failure)


if __name__ == "__main__":
    asyncio.run(main())
