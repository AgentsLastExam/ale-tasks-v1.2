"""Compare AGORA's original scoring and ALE's separate-verifier artifact path."""

import ast
import asyncio
import importlib.util
import json
import logging
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

import yaml

from ale.core.sandbox import OperatingSystem
from ale.run.episode import _Artifacts

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/legal/agora_governance_classify_instance_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/legal/agora_governance_classify_instance_1"
original_scorer = source / "scripts/score_outputs.py"
migrated_scorer = task / "verify/score_outputs.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("AGORA scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_outputs", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("agora_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

# Execute the original entry point's unmodified body without task registration.
tree = ast.parse((source / "main.py").read_text())
entry = next(
    node for node in tree.body if isinstance(node, ast.AsyncFunctionDef) and node.name == "evaluate"
)
entry.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0),
        entry,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("agora_probe")
logger.disabled = True
namespace = {
    "Path": Path,
    "tempfile": tempfile,
    "score_output_file": scorer.score_output_file,
    "logger": logger,
    "json": json,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)


class Sandbox:
    request = SimpleNamespace(os=OperatingSystem.LINUX)

    async def exec(self, argv, **kwargs):
        process = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        stdout, stderr = await asyncio.wait_for(process.communicate(), timeout=30)
        return SimpleNamespace(
            ok=process.returncode == 0, stdout=stdout.decode(), stderr=stderr.decode()
        )

    async def download_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def upload_dir(self, source, target):
        shutil.copytree(source, target, dirs_exist_ok=True)

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_bytes(self, path):
        return Path(path).read_bytes()


def fixture():
    doc_id = "example"
    evidence = {
        "legislative": "The law shall establish binding duties",
        "scope": "The model supports responsible automated decisions",
        "lifecycle": "Authorities deploy the system for public use",
    }
    candidate = {
        "legislative_status": {"label": "Hard Law", "evidence": evidence["legislative"]},
        "technical_scope": {"ai_models": {"value": True, "evidence": evidence["scope"]}},
        "lifecycle_stages": {"deploy": {"value": True, "evidence": evidence["lifecycle"]}},
    }
    truth = {
        "documents": {
            doc_id: {
                "legislative_status": "Hard Law",
                "technical_scope": {"ai_models": True},
                "lifecycle_stages": {"deploy": True},
            }
        }
    }
    matrix = {
        "technical_scope": {
            key: {doc_id: key == "ai_models"} for key in scorer.TECHNICAL_SCOPE_KEYS
        },
        "lifecycle_stages": {key: {doc_id: key == "deploy"} for key in scorer.LIFECYCLE_KEYS},
        "legislative_status": {
            label: {doc_id: label == "Hard Law"} for label in ("Hard Law", "Soft Law", "Other")
        },
    }
    analysis = "data lifecycle scope risk " + " ".join(f"term{i}" for i in range(146))
    output = {
        "documents": {doc_id: candidate},
        "gap_analysis": analysis,
        "cross_document_matrix": matrix,
    }
    return output, truth, {doc_id: ". ".join(evidence.values())}


async def check_case(name, mutate, expected_score):
    with tempfile.TemporaryDirectory(prefix="agora-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output/agent_output.json"
        output.parent.mkdir(parents=True)
        assets = temp / "assets"
        assets.mkdir()
        truth = assets / "ground_truth_FINAL.json"
        docs = assets / "document_texts.json"
        candidate, truth_data, docs_data = fixture()
        output.write_text(json.dumps(candidate))
        truth.write_text(json.dumps(truth_data))
        docs.write_text(json.dumps(docs_data))
        mutate(base, output, truth, docs)
        cfg = SimpleNamespace(
            metadata={
                "output_file": str(output),
                "reference_truth_file": str(truth),
                "reference_docs_file": str(docs),
            }
        )
        sandbox = Sandbox()
        old_score = (await namespace["evaluate"](cfg, sandbox))[0]
        sink = _Artifacts(temp / "run")
        await sink.collect(sandbox, str(base), "base", includes=("output/agent_output.json",))

        # Replace the solver tree with stale verifier data before restoration.
        # A missing source root must also remove a stale verifier root.
        shutil.rmtree(base, ignore_errors=True)
        (base / "output").mkdir(parents=True)
        (base / "output/agent_output.json").write_text(json.dumps(fixture()[0]))
        (base / "stale.txt").write_text("must disappear")
        await sink.restore(sandbox)
        assert not (base / "stale.txt").exists()

        old_cwd = Path.cwd()
        old_env = {
            name: os.environ.get(name) for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.chdir(temp)
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = output
            verify.main()
            new_score = json.loads((temp / "rewards.json").read_text())["rewards"]["overall"]
        finally:
            os.chdir(old_cwd)
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert old_score == new_score and math.isclose(new_score, expected_score), (
            name,
            old_score,
            new_score,
        )
        print(f"{name}: original and ALE scores match ({new_score})")


def partial(_base, output, _truth, _docs):
    data = json.loads(output.read_text())
    data["documents"]["example"]["lifecycle_stages"] = {}
    data["cross_document_matrix"]["lifecycle_stages"]["deploy"]["example"] = False
    output.write_text(json.dumps(data))


def linked_output(base, output, _truth, _docs):
    target = base / "candidate.json"
    output.rename(target)
    output.symlink_to(target)
    (output.parent / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/agora_governance_classify_instance_1/base"]
    assert manifest["artifact_include_files"] == ["output/agent_output.json"]
    cases = [
        ("valid", lambda b, o, t, d: None, 1.0),
        ("partial", partial, 0.6),
        ("missing output", lambda b, o, t, d: o.unlink(), 0.0),
        ("missing output directory", lambda b, o, t, d: shutil.rmtree(o.parent), 0.0),
        ("missing task root", lambda b, o, t, d: shutil.rmtree(b), 0.0),
        ("invalid JSON", lambda b, o, t, d: o.write_text("{"), 0.0),
        ("output directory", lambda b, o, t, d: (o.unlink(), o.mkdir()), 0.0),
        ("missing truth", lambda b, o, t, d: t.unlink(), 0.0),
        ("missing document texts", lambda b, o, t, d: d.unlink(), 0.0),
        ("linked output and unrelated link", linked_output, 1.0),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
