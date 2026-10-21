#!/usr/bin/env python3
"""Compare frozen ETL evaluator and selected-file capture with a live SQLite WAL.

Uses the real reference/scorer, a single active SQLite writer, local sandbox
substitutes and tmpfs. Does not execute the actual separate Docker verifier.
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
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

ROOT = Path(__file__).resolve().parents[3]
TASK = ROOT / "tasks/computing_math/data_pipeline_etl_instance_1"
FILES = ("warehouse.db", "data_quality_report.json", "warehouse_summary.json")


async def run(args):
    commit = json.loads((ROOT / "migration/v1.1/inventory.json").read_text())["source_commit"]
    frozen_scorer = subprocess.check_output(["git", "-C", str(args.source), "show", f"{commit}:tasks/computing_math/data_pipeline_etl_instance_1/scripts/score_outputs.py"])
    if frozen_scorer != (TASK / "verify/score_outputs.py").read_bytes():
        raise ValueError("scorer differs from frozen release")
    manifest = json.loads((TASK / "image/asset-sources.json").read_text())
    expected = {entry["destination"]: entry["output_sha256"] for entry in manifest["assets"] if "output_sha256" in entry}
    for category, name in [("oracle", x) for x in FILES] + [("verify", "warehouse.db")]:
        path = args.asset_root / category / "assets" / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected[f"{category}/assets/{name}"]:
            raise ValueError(f"reference hash mismatch: {category}/{name}")
    spec = importlib.util.spec_from_file_location("score_outputs", TASK / "verify/score_outputs.py")
    scorer = importlib.util.module_from_spec(spec)
    sys.modules["score_outputs"] = scorer
    spec.loader.exec_module(scorer)
    spec = importlib.util.spec_from_file_location("etl_verify", TASK / "verify/verify.py")
    verify = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verify)
    source = subprocess.check_output(["git", "-C", str(args.source), "show", f"{commit}:tasks/computing_math/data_pipeline_etl_instance_1/main.py"], text=True)
    entry = next(n for n in ast.parse(source).body if isinstance(n, ast.AsyncFunctionDef) and n.name == "evaluate")
    entry.decorator_list = []
    module = ast.Module(body=[ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0), entry], type_ignores=[])
    logger = logging.getLogger("etl-wal-probe")
    logger.disabled = True
    namespace = {"logger": logger, "json": json, "tempfile": tempfile, "Path": Path, "score_output_bundle": scorer.score_output_bundle}
    exec(compile(ast.fix_missing_locations(module), "frozen ETL main.py", "exec"), namespace)

    class Sandbox:
        request = SimpleNamespace(os=OperatingSystem.LINUX)
        async def exec(self, argv, **kwargs):
            proc = await asyncio.create_subprocess_exec(*argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)
            return SimpleNamespace(ok=proc.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode())
        async def read_bytes(self, path): return Path(path).read_bytes()
        async def file_exists(self, path): return Path(path).is_file()
        async def directory_exists(self, path): return Path(path).is_dir()
        async def download_dir(self, source, target): shutil.copytree(source, target, dirs_exist_ok=True)
        async def upload_dir(self, source, target): shutil.copytree(source, target, dirs_exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="etl-wal-", dir=args.scratch_dir) as tmp:
        root = Path(tmp)
        base, reference = root / "base", root / "assets"
        output = base / "output"
        output.mkdir(parents=True)
        reference.mkdir()
        for name in FILES:
            shutil.copyfile(args.asset_root / "oracle/assets" / name, output / name)
        shutil.copyfile(args.asset_root / "verify/assets/warehouse.db", reference / "warehouse.db")
        db = output / "warehouse.db"
        connection = sqlite3.connect(db)
        try:
            assert connection.execute("PRAGMA journal_mode=WAL").fetchone()[0].lower() == "wal"
            connection.execute("UPDATE fact_transactions SET total_amount = total_amount * 2")
            connection.commit()
            assert (output / "warehouse.db-wal").is_file()
            metadata = {"output_db": str(db), "output_report": str(output / FILES[1]),
                        "output_summary": str(output / FILES[2]), "reference_db": str(reference / "warehouse.db")}
            sandbox = Sandbox()
            original = (await namespace["evaluate"](SimpleNamespace(metadata=metadata), sandbox))[0]
            direct = scorer.score_output_bundle(output_dir=output, reference_db_path=reference / "warehouse.db")["score"]
            sink = _Artifacts(root / "run")
            captured = await sink.collect(sandbox, str(base), "base", includes=tuple("output/" + name for name in FILES))
            included = {str(p.relative_to(captured)) for p in captured.rglob("*") if p.is_file()}
            if included != {"output/" + name for name in FILES}:
                raise AssertionError(f"unexpected captured files: {included}")
            # Keep the writer open through capture, then close it before replacing
            # the solver root with the restored separate-verifier artifact.
            connection.close()
            connection = None
            shutil.rmtree(base)
            await sink.restore(sandbox)
            if (output / "warehouse.db-wal").exists():
                raise AssertionError("WAL leaked into selected-file restore")
            env = {"ALE_VERIFICATION_PATH": str(root / "verification.json"), "ALE_VERDICT_PATH": str(root / "verdict.json")}
            cwd = Path.cwd()
            try:
                os.chdir(root)
                with patch.object(verify, "OUTPUT", output), patch.dict(os.environ, env):
                    verify.main()
            finally:
                os.chdir(cwd)
            migrated = json.loads((root / "verdict.json").read_text())["rewards"]["overall"]
            if (original, direct, migrated) != (1.0, 0.5, 1.0):
                raise AssertionError((original, direct, migrated))
            print(json.dumps({"frozen_score": original, "direct_with_wal": direct,
                              "ale_after_selected_capture": migrated,
                              "captured_wal": False, "reference_hashes_match": True}, indent=2))
        finally:
            if connection is not None:
                connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--asset-root", required=True, type=Path)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--scratch-dir", type=Path)
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
