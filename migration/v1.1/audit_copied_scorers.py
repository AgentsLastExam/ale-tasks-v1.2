#!/usr/bin/env python3
"""Compare directly copied Docker verifier scripts with the frozen v1.1 source.

This is a narrow source audit, not a substitute for checking wrappers, inputs,
the execution environment, or behavior. Unmatched tasks are listed explicitly.
"""

from __future__ import annotations

import argparse
import ast
import json
import subprocess
import textwrap
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "migration/v1.1/inventory.json"
SOURCE_ALIASES = {
    "tasks/engineering/power_10kv_feeder_reliability_001/verify/score.py": "tasks/engineering/power_10kv_feeder_reliability_001/scripts/verify_reliability_indices.py",
    "tasks/engineering/sumo_urban_am_peak_calibration/verify/score.py": "tasks/engineering/sumo_urban_am_peak_calibration/scripts/verify_submission.py",
    "tasks/life_sciences/idp_ensemble_scoring/verify/score_output.py": "tasks/life_sciences/idp_ensemble_scoring/scripts/verify_output.py",
    "tasks/other/aerobics_wc2026_portugal_trio_difficulty_scoring/verify/score_outputs.py": "tasks/other/aerobics_wc2026_portugal_trio_difficulty_scoring/scripts/verify_outputs.py",
}
SOURCE_ALIASES.update(
    {
        f"tasks/physical_sciences/{task}/verify/vendor/tasks/physical_sciences/_shared/materials_science/_common.py": "tasks/physical_sciences/_shared/materials_science/_common.py"
        for task in (
            "computational_materials_science",
            "mose2_bse_absorption_soc",
            "silicon_bse_absorption",
        )
    }
)
EMBEDDED_SCORERS = {
    "computing_math/recsys_cold_start_instance_1": ("score_outputs.py", 30),
    "health_medicine/wsi_tumor_localization_1": ("score.py", 6),
    "engineering/chisel_verilog_alignment_seq_1": ("score.py", 1),
}
INLINE_CONTRACT = (
    "psychology_neuro/celegans_neuron_tracking",
    "_build_contract_check_command",
    "verify/contract_check.py",
)
JUDGE_WRAPPER_TASK = "computing_math/cp_test_gen_1"


def git(repo: Path, *args: str) -> bytes:
    return subprocess.check_output(["git", "-C", str(repo), *args])


def definitions(source: bytes) -> dict[str, str]:
    """Extract top-level functions and simple assignments for a narrow AST audit."""
    result = {}
    for node in ast.parse(source).body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            entries = [(node.name, node)]
        elif isinstance(node, ast.Assign):
            entries = [
                (target.id, node.value)
                for target in node.targets
                if isinstance(target, ast.Name)
            ]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            entries = [(node.target.id, node.value)]
        else:
            continue
        for name, value in entries:
            if name in result or value is None:
                raise ValueError(f"Ambiguous definition: {name}")
            result[name] = ast.dump(value, include_attributes=False)
    return result


def inline_script(source: bytes, function: str) -> str:
    nodes = [
        node
        for node in ast.parse(source).body
        if isinstance(node, ast.FunctionDef) and node.name == function
    ]
    if len(nodes) != 1:
        raise ValueError(f"Expected one source function: {function}")
    assignments = [
        node
        for node in nodes[0].body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "script"
            for target in node.targets
        )
    ]
    if len(assignments) != 1:
        raise ValueError(f"Expected one inline script assignment: {function}")
    values = [
        node.value
        for node in ast.walk(assignments[0].value)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    ]
    if len(values) != 1:
        raise ValueError(f"Expected one inline script literal: {function}")
    return textwrap.dedent(values[0]).strip()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source-repo", type=Path, required=True, help="v1.1 source Git checkout"
    )
    args = parser.parse_args()
    inventory = json.loads(INVENTORY.read_text())
    commit = inventory["source_commit"]
    git(args.source_repo, "cat-file", "-e", f"{commit}^{{commit}}")
    source_files = set(
        git(
            args.source_repo,
            "ls-tree",
            "-r",
            "--name-only",
            "-z",
            commit,
            "--",
            "tasks",
        )
        .decode()
        .split("\0")
    )
    target_files = git(ROOT, "ls-files", "-z", "--", "tasks").decode().split("\0")
    tasks = {
        item["task_id"]
        for item in inventory["tasks"]
        if item["planned_environment"] == "docker"
    }
    statuses: Counter[str] = Counter()
    matched_tasks: set[str] = set()
    exceptions = []
    ambiguous = []
    for target in target_files:
        parts = Path(target).parts
        if len(parts) < 5 or parts[0] != "tasks" or parts[3] != "verify":
            continue
        task = "/".join(parts[1:3])
        name = parts[-1]
        if (
            task not in tasks
            or not name.endswith(".py")
            or name in {"verify.py", "__init__.py"}
            or name.startswith(("test_", "materialize_"))
            or "tests" in parts[4:-1]
            or "assets" in parts[4:-1]
        ):
            continue
        candidates = [f"tasks/{task}/scripts/{name}", f"tasks/{task}/{name}"]
        if target in SOURCE_ALIASES:
            candidates.append(SOURCE_ALIASES[target])
        matches = [candidate for candidate in candidates if candidate in source_files]
        if len(matches) > 1:
            ambiguous.append({"task": task, "target": target, "sources": matches})
            continue
        if not matches:
            continue
        source = matches[0]
        matched_tasks.add(task)
        original = git(args.source_repo, "show", f"{commit}:{source}")
        migrated = (ROOT / target).read_bytes()
        if original == migrated:
            status = "byte_identical"
        else:
            try:
                left = ast.dump(ast.parse(original), include_attributes=False)
                right = ast.dump(ast.parse(migrated), include_attributes=False)
                status = "ast_identical" if left == right else "different"
            except (SyntaxError, ValueError, UnicodeError):
                status = "parse_error"
            exceptions.append(
                {"task": task, "source": source, "target": target, "status": status}
            )
        statuses[status] += 1
    embedded = []
    for task, (filename, expected_count) in EMBEDDED_SCORERS.items():
        if task not in tasks:
            raise ValueError(
                f"Embedded scorer task absent from Docker inventory: {task}"
            )
        source_path = f"tasks/{task}/main.py"
        target_path = f"tasks/{task}/verify/{filename}"
        source_defs = definitions(
            git(args.source_repo, "show", f"{commit}:{source_path}")
        )
        target_defs = definitions((ROOT / target_path).read_bytes())
        if len(target_defs) != expected_count:
            raise ValueError(f"Unexpected number of target definitions: {target_path}")
        missing = sorted(target_defs.keys() - source_defs.keys())
        different = sorted(
            name
            for name in target_defs.keys() & source_defs.keys()
            if target_defs[name] != source_defs[name]
        )
        embedded.append(
            {
                "task": task,
                "source": source_path,
                "target": target_path,
                "definitions": len(target_defs),
                "missing": missing,
                "different": different,
            }
        )
        if not missing and not different:
            matched_tasks.add(task)

    inline_task, inline_function, inline_target = INLINE_CONTRACT
    if inline_task not in tasks:
        raise ValueError(
            f"Inline contract task absent from Docker inventory: {inline_task}"
        )
    inline_source_path = f"tasks/{inline_task}/main.py"
    inline_target_path = f"tasks/{inline_task}/{inline_target}"
    original_script = inline_script(
        git(args.source_repo, "show", f"{commit}:{inline_source_path}"), inline_function
    )
    actual_script = (ROOT / inline_target_path).read_bytes()
    inline_matches = ast.dump(
        ast.parse(original_script), include_attributes=False
    ) == ast.dump(ast.parse(actual_script), include_attributes=False)
    if inline_matches:
        matched_tasks.add(inline_task)

    if JUDGE_WRAPPER_TASK not in tasks:
        raise ValueError("Judge wrapper task absent from Docker inventory")
    judge_source_path = f"tasks/{JUDGE_WRAPPER_TASK}/scripts/run_judge_wrapper.sh"
    judge_target_path = f"tasks/{JUDGE_WRAPPER_TASK}/verify/run_judge_wrapper.sh"
    judge_matches = (
        git(args.source_repo, "show", f"{commit}:{judge_source_path}")
        == (ROOT / judge_target_path).read_bytes()
    )
    if judge_matches:
        matched_tasks.add(JUDGE_WRAPPER_TASK)

    if not matched_tasks:
        raise RuntimeError(
            "No source scripts matched; check the repository and inventory"
        )
    print(
        json.dumps(
            {
                "source_commit": commit,
                "scope": "same-task, same-basename Python files under the task root or scripts plus four renamed and three shared scorer copies, three scorers extracted from source main.py, one inline contract script, and one judge shell wrapper; excludes ALE orchestration wrappers, extracted-scorer imports, assets and runtime behavior",
                "docker_tasks": len(tasks),
                "matched_tasks": len(matched_tasks),
                "unmatched_tasks": sorted(tasks - matched_tasks),
                "matched_files": sum(statuses.values()),
                "statuses": dict(statuses),
                "non_byte_identical": exceptions,
                "ambiguous": ambiguous,
                "embedded_scorers": embedded,
                "inline_contract": {
                    "task": inline_task,
                    "source": inline_source_path,
                    "target": inline_target_path,
                    "function": inline_function,
                    "ast_identical": inline_matches,
                },
                "judge_wrapper": {
                    "task": JUDGE_WRAPPER_TASK,
                    "source": judge_source_path,
                    "target": judge_target_path,
                    "byte_identical": judge_matches,
                },
            },
            indent=2,
            sort_keys=True,
        )
    )
    return int(
        statuses["different"] > 0
        or statuses["parse_error"] > 0
        or any(item["missing"] or item["different"] for item in embedded)
        or not inline_matches
        or not judge_matches
    )


if __name__ == "__main__":
    raise SystemExit(main())
