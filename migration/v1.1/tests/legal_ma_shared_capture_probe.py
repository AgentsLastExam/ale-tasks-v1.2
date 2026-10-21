#!/usr/bin/env python3
"""Exercise M&A shared verification after a post-capture output mutation.

The three score calls use the real frozen scorer, ALE wrapper, and a protected
reference, with a local sandbox substitute; no agent, VM or container is run.
"""
import argparse
import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml
from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "tasks/business_finance/legal_ma_consistency_audit_01"


async def run(args):
    manifest = json.loads((TASK / "image/asset-sources.json").read_text())
    expected = next(a["sha256"] for a in manifest["assets"] if a["destination"] == "verify/assets/gold_findings.json")
    reference = args.asset_root / "verify/assets/gold_findings.json"
    if hashlib.sha256(reference.read_bytes()).hexdigest() != expected:
        raise ValueError("protected reference hash mismatch")
    task_spec = yaml.safe_load((TASK / "task.yaml").read_text())
    if task_spec.get("verify", {}).get("environment_mode", "shared") != "shared":
        raise ValueError("task no longer declares shared verification")
    if task_spec["artifact_include_files"] != ["output/audit_report.md"]:
        raise ValueError("selected-file policy changed")
    commit = json.loads((ROOT / "migration/v1.1/inventory.json").read_text())["source_commit"]
    prefix = f"{commit}:tasks/business_finance/legal_ma_consistency_audit_01/"
    frozen_scorer = subprocess.check_output(["git", "-C", str(args.source), "show", prefix + "scripts/score_audit_report.py"])
    if frozen_scorer != (TASK / "verify/score_audit_report.py").read_bytes():
        raise ValueError("frozen and ALE scorer differ")
    spec = importlib.util.spec_from_file_location("score_audit_report", TASK / "verify/score_audit_report.py")
    scorer = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = scorer
    spec.loader.exec_module(scorer)
    spec = importlib.util.spec_from_file_location("legal_verify", TASK / "verify/verify.py")
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    source = subprocess.check_output(["git", "-C", str(args.source), "show", prefix + "main.py"], text=True)
    entry = next(n for n in ast.parse(source).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "evaluate")
    entry.decorator_list = []
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), entry], type_ignores=[])
    logger = logging.getLogger("legal-shared-capture-probe")
    logger.disabled = True
    namespace = {"logger": logger, "Path": Path, "tempfile": tempfile,
                 "json": json, "score_report_text": scorer.score_report_text}
    exec(compile(ast.fix_missing_locations(module), "frozen M&A evaluator", "exec"), namespace)
    class Sandbox:
        request = SimpleNamespace(os=OperatingSystem.LINUX)
        async def exec(self, argv, **kwargs):
            proc = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            return SimpleNamespace(ok=proc.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode())
        async def download_dir(self, source, target): shutil.copytree(source, target, dirs_exist_ok=True)
        async def file_exists(self, path): return Path(path).is_file()
        async def directory_exists(self, path): return Path(path).is_dir()
        async def read_bytes(self, path): return Path(path).read_bytes()
    with tempfile.TemporaryDirectory(prefix="ma-shared-capture-", dir=args.scratch_dir) as tmp:
        root = Path(tmp)
        base, output = root / "base", root / "base/output"
        output.mkdir(parents=True)
        report = output / "audit_report.md"
        report.write_bytes((args.asset_root / "oracle/assets/audit_report.md").read_bytes())
        sandbox = Sandbox()
        sink = _Artifacts(root / "run")
        captured = await sink.collect(sandbox, str(base), "base", includes=("output/audit_report.md",))
        snapshot = captured / "output/audit_report.md"
        if snapshot.read_bytes() != report.read_bytes():
            raise AssertionError("initial capture does not match")
        snapshot_score = scorer.score_report_text(report_text=snapshot.read_text(), reference_payload=json.loads(reference.read_text()))["score"]
        # Simulate a surviving solver process writing after evidence capture.
        report.write_text("")
        meta = {"variant_name": "base", "output_file": str(report), "gold_findings_file": str(reference)}
        frozen = (await namespace["evaluate"](SimpleNamespace(metadata=meta), sandbox))[0]
        env = {"ALE_VERIFICATION_PATH": str(root / "verification.json"), "ALE_VERDICT_PATH": str(root / "verdict.json")}
        with patch.multiple(verify, OUTPUT=report, REFERENCE=reference), patch.dict(os.environ, env):
            verify.main()
        shared = json.loads((root / "verdict.json").read_text())["rewards"]["overall"]
        if (snapshot_score, frozen, shared) != (1.0, 0.0, 0.0):
            raise AssertionError((snapshot_score, frozen, shared))
        print(json.dumps({"captured_snapshot_score": snapshot_score, "frozen_score_after_mutation": frozen,
                          "ale_shared_score_after_mutation": shared, "reference_hash_matches": True,
                          "mode": "shared"}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", type=Path, required=True)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--scratch-dir", type=Path)
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
