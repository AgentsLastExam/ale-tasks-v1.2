"""Replay a prior 300,000-shot result through both evaluators and ALE capture.

This is an offline scorer/capture check, not a new simulation or container run.
The result is deliberately pinned so a different fixture cannot masquerade as it.
"""

import asyncio
import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from types import SimpleNamespace

import qec_capture_probe as probe
import yaml

RUN_ID = "validate-38db2b96"
FIXTURE_SHA256 = "228740c5f619f5e22b721b3f730976bc6d292c1a4231b7485be027e4f26f2864"
run = Path(os.environ["ALE_QEC_VALIDATION_RUN"]).resolve(strict=True)
record = json.loads((run / "validation.json").read_text())
assert record["run_id"] == RUN_ID
assert len(record["tasks"]) == 1
result = record["tasks"][0]
assert result["name"] == "clustered-cyclic-code-circuit-level-simulation"
assert result["passed"] is True and result["oracle"]["rewards"]["overall"] == 1.0
fixture = run / result["oracle"]["episode_id"] / "artifacts/output"
manifest = yaml.safe_load((probe.task / "task.yaml").read_text())
includes = tuple(manifest["artifact_include_files"])
assert len(includes) == 63 and all(name.startswith("output/") for name in includes)
digest = hashlib.sha256()
for include in sorted(includes):
    name = include.removeprefix("output/")
    data = (fixture / name).read_bytes()
    digest.update(name.encode() + b"\0" + hashlib.sha256(data).digest())
assert digest.hexdigest() == FIXTURE_SHA256
signatures = probe.task / "verify/circuit_signatures.json"
assert signatures.read_bytes() == (probe.source / "scripts/circuit_signatures.json").read_bytes()


async def check_case(corrupt_circuit):
    with tempfile.TemporaryDirectory(prefix="qec-historical-", dir="/dev/shm") as directory:
        temp = Path(directory)
        base, reference = temp / "base", temp / "reference"
        for include in includes:
            dst = base / include
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(fixture / include.removeprefix("output/"), dst)
        reference.mkdir()
        for name in ("logical_error_rates_3codes.csv", "stage1_manifest.json"):
            shutil.copyfile(probe.task / "verify/assets" / name, reference / name)
        if corrupt_circuit:
            (base / "output/circuits/row_000.stim").write_text("invalid circuit\n")
        (base / "output/unrelated").write_text("must not be collected\n")
        probe.namespace["SCRIPTS_DIR"] = signatures.parent
        cfg = SimpleNamespace(
            metadata={
                "variant_name": "base",
                "output_csv": str(base / "output/logical_error_rates_3codes.csv"),
                "reference_csv": str(reference / "logical_error_rates_3codes.csv"),
                "remote_output_dir": str(base / "output"),
            }
        )
        sandbox = probe.Sandbox()
        original = (await probe.namespace["evaluate"](cfg, sandbox))[0]
        sink = probe._Artifacts(temp / "run")
        await sink.collect(
            sandbox, str(base), "base", includes=includes, preserve_file_directories=True
        )
        shutil.rmtree(base)
        (base / "stale").mkdir(parents=True)
        await sink.restore(sandbox)
        assert not (base / "stale").exists() and not (base / "output/unrelated").exists()
        probe.verify.ROOT = base
        probe.verify.REFERENCE = reference
        probe.verify.SIGNATURES = signatures
        migrated = probe.verify.evaluate()
        expected = 0.0 if corrupt_circuit else 1.0
        assert original == migrated == expected, (original, migrated, expected)
        label = "corrupt real circuit" if corrupt_circuit else "real 300,000-shot result"
        print(f"{label}: original and ALE score {expected}", flush=True)


async def main():
    await check_case(False)
    await check_case(True)


if __name__ == "__main__":
    asyncio.run(main())
