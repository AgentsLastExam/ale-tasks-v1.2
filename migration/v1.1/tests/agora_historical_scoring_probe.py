#!/usr/bin/env python3
"""Replay the recovered VM report through frozen and ALE AGORA evaluators.

Recover one successful add-only apply_patch as data, check local reference hashes,
then run real scorer and wrappers without a Docker image or network access.
"""
import argparse
import ast
import asyncio
import hashlib
import importlib.util
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "tasks/legal/agora_governance_classify_instance_1"
VM_PATH = "/media/user/data/agenthle/legal/agora_governance_classify_instance_1/base/output/agent_output.json"
OUTPUT_HASH = "a525325a0ce4d8513ec7acf0184a56a05b3f8cab5de95e70a75e7046ab51a82d"


def recover(telemetry):
    patches = []
    with telemetry.open(encoding="utf-8") as f:
        for raw in f:
            event = json.loads(raw).get("attributes", {})
            if (event.get("event.name") == "codex.tool_result" and event.get("tool_name") == "apply_patch"
                    and event.get("success") == "true" and VM_PATH in event.get("arguments", "")):
                patches.append(event["arguments"])
    if len(patches) != 1:
        raise ValueError("expected exactly one successful report patch")
    lines = patches[0].splitlines(keepends=True)
    if (lines[0] != "*** Begin Patch\n" or lines[1] != "*** Add File: " + VM_PATH + "\n"
            or lines[-1] != "*** End Patch\n" or any(not line.startswith("+") for line in lines[2:-1])):
        raise ValueError("unexpected patch shape")
    content = "".join(line[1:] for line in lines[2:-1]).encode()
    if hashlib.sha256(content).hexdigest() != OUTPUT_HASH:
        raise ValueError("recovered output hash changed")
    json.loads(content)
    return content


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--telemetry", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--v11-source", type=Path, required=True)
    parser.add_argument("--docker-output", type=Path, help="optional retained Docker agent output")
    parser.add_argument("--scratch-dir", type=Path)
    args = parser.parse_args()
    recovered = recover(args.telemetry)
    manifest = json.loads((TASK / "image/asset-sources.json").read_text())
    hashes = {p["destination"]: p["output_sha256"] for p in manifest["assets"] if "output_sha256" in p}
    for name in ("ground_truth_FINAL.json", "document_texts.json"):
        if hashlib.sha256((args.reference / name).read_bytes()).hexdigest() != hashes[f"verify/assets/{name}"]:
            raise ValueError(f"reference hash mismatch: {name}")
    commit = json.loads((ROOT / "migration/v1.1/inventory.json").read_text())["source_commit"]
    prefix = f"{commit}:tasks/legal/agora_governance_classify_instance_1/"
    frozen_scorer = subprocess.check_output(["git", "-C", str(args.v11_source), "show", prefix + "scripts/score_outputs.py"])
    if frozen_scorer != (TASK / "verify/score_outputs.py").read_bytes():
        raise AssertionError("frozen and ALE scorer differ")
    spec = importlib.util.spec_from_file_location("score_outputs", TASK / "verify/score_outputs.py")
    scorer = importlib.util.module_from_spec(spec)
    sys.modules["score_outputs"] = scorer
    spec.loader.exec_module(scorer)
    spec = importlib.util.spec_from_file_location("agora_verify", TASK / "verify/verify.py")
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    source = subprocess.check_output(["git", "-C", str(args.v11_source), "show", prefix + "main.py"], text=True)
    entry = next(n for n in ast.parse(source).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "evaluate")
    entry.decorator_list = []
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), entry], type_ignores=[])
    logger = logging.getLogger("agora-historical-scoring")
    logger.disabled = True
    namespace = {"logger": logger, "json": json, "tempfile": tempfile, "Path": Path, "score_output_file": scorer.score_output_file}
    exec(compile(ast.fix_missing_locations(module), "frozen AGORA main.py", "exec"), namespace)
    class Session:
        async def file_exists(self, path): return Path(path).is_file()
        async def directory_exists(self, path): return Path(path).is_dir()
        async def read_bytes(self, path): return Path(path).read_bytes()
    with tempfile.TemporaryDirectory(prefix="agora-historical-", dir=args.scratch_dir) as tmp:
        root = Path(tmp)
        output = root / "agent_output.json"
        output.write_bytes(recovered)
        truth, docs = args.reference / "ground_truth_FINAL.json", args.reference / "document_texts.json"
        meta = {"output_file": str(output), "reference_truth_file": str(truth), "reference_docs_file": str(docs)}
        original = asyncio.run(namespace["evaluate"](SimpleNamespace(metadata=meta), Session()))[0]
        historical = scorer.score_output_file(output, truth, docs)
        observed = {}
        def score(*args, **kwargs):
            observed.update(scorer.score_output_file(*args, **kwargs))
            return observed
        files_env = {"ALE_VERIFICATION_PATH": str(root / "verification.json"), "ALE_VERDICT_PATH": str(root / "verdict.json")}
        cwd = Path.cwd()
        try:
            assets = root / "assets"
            assets.mkdir()
            for name in ("ground_truth_FINAL.json", "document_texts.json"):
                (assets / name).write_bytes((args.reference / name).read_bytes())
            os.chdir(root)
            with patch.multiple(verify, OUTPUT=output, score_output_file=score), patch.dict(os.environ, files_env):
                verify.main()
        finally:
            os.chdir(cwd)
        migrated = json.loads((root / "verdict.json").read_text())["rewards"]["overall"]
        if original != migrated or migrated != 0.33111111111111113 or historical != observed:
            raise AssertionError("historical frozen and ALE scoring differ")
        def summary(item):
            return {key: item[key] for key in ("score", "classification_score", "gap_analysis_valid", "cross_document_matrix_valid", "multilabel_precision", "legislative_mean", "technical_scope_mean", "lifecycle_mean")}
        answer = {"source_commit": commit, "scorer_sha256": hashlib.sha256(frozen_scorer).hexdigest(),
                  "recovered_sha256": OUTPUT_HASH, "reference_hashes_match": True,
                  "frozen_score": original, "ale_score": migrated, "all_replayed_scorer_details_match": True,
                  "historical": summary(historical)}
        if args.docker_output:
            docker = scorer.score_output_file(args.docker_output, truth, docs)
            answer["docker"] = summary(docker)
            answer["historical_and_docker_equal"] = recovered == args.docker_output.read_bytes()
            answer["historical_evidence_passed_checked"] = {k: [v.get("evidence_passed"), v.get("evidence_checked")] for k,v in historical["per_doc"].items()}
            answer["docker_evidence_passed_checked"] = {k: [v.get("evidence_passed"), v.get("evidence_checked")] for k,v in docker["per_doc"].items()}
        print(json.dumps(answer, indent=2))


if __name__ == "__main__":
    main()
