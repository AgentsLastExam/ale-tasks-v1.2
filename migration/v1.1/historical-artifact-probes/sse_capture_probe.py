"""Compare SSE's original evaluator with ALE's shared-verifier capture path."""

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
task = repo / "tasks/business_finance/sse_northbound_programmatic_trading_01"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())["source_commit"]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/business_finance/sse_northbound_programmatic_trading_01"
original_scorer = source / "scripts/score_research_answers.py"
migrated_scorer = task / "verify/score_research_answers.py"
if original_scorer.read_bytes() != migrated_scorer.read_bytes():
    raise ValueError("SSE scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location("score_research_answers", migrated_scorer)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("sse_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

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
logger = logging.getLogger("sse_probe")
logger.disabled = True
namespace = {
    "Path": Path,
    "tempfile": tempfile,
    "score_submission": scorer.score_submission,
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

    async def file_exists(self, path):
        return Path(path).is_file()

    async def directory_exists(self, path):
        return Path(path).is_dir()

    async def read_bytes(self, path):
        return Path(path).read_bytes()


def fixture():
    text = "The rules impose duties on the financial participant"
    spec = {
        "expected_conclusion": "yes",
        "accepted_citations": ["Document A"],
        "accepted_doc_ids": ["a"],
        "evidence_anchors": ["duties"],
    }
    answer = {
        "conclusion": "yes",
        "citation_document": "Document A",
        "evidence_snippet": text,
        "answer_text": "The document establishes relevant duties for participants.",
    }
    return (
        {"q1": answer, "q2": dict(answer)},
        {"q1": spec, "q2": dict(spec)},
        {"a": text},
        [{"doc_id": "a", "citation_aliases": ["Document A"]}],
    )


async def check_case(name, mutate, expected):
    with tempfile.TemporaryDirectory(prefix="sse-case-") as directory:
        temp = Path(directory)
        base = temp / "base"
        output = base / "output/research_answers.json"
        manifest = base / "input/document_manifest.json"
        output.parent.mkdir(parents=True)
        manifest.parent.mkdir()
        assets = temp / "assets"
        assets.mkdir()
        key = assets / "answer_key.json"
        documents = assets / "evaluator_documents.json"
        output_data, key_data, documents_data, manifest_data = fixture()
        output.write_text(json.dumps(output_data))
        key.write_text(json.dumps(key_data))
        documents.write_text(json.dumps(documents_data))
        manifest.write_text(json.dumps(manifest_data))
        mutate(base, output, manifest, key, documents)
        cfg = SimpleNamespace(
            metadata={
                "variant_name": "base",
                "output_file": str(output),
                "answer_key_file": str(key),
                "evaluator_documents_file": str(documents),
                "document_manifest_file": str(manifest),
            }
        )
        sandbox = Sandbox()
        try:
            original = ("score", (await namespace["evaluate"](cfg, sandbox))[0])
        except Exception as exc:
            original = ("error", type(exc).__name__)
        sink = _Artifacts(temp / "run")
        await sink.collect(
            sandbox,
            str(base),
            "base",
            includes=("output/research_answers.json", "input/document_manifest.json"),
            preserve_file_directories=True,
        )

        # SSE verifies in the solver sandbox; the snapshot supplies run evidence.
        old_env = {
            name: os.environ.get(name) for name in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.OUTPUT = output
            verify.MANIFEST = manifest
            verify.REFERENCE = assets
            try:
                verify.main()
                migrated = (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"]["overall"],
                )
            except Exception as exc:
                migrated = ("error", type(exc).__name__)
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        matches = original == migrated == expected
        if expected[0] == "score":
            matches = (
                original[0] == migrated[0] == "score"
                and math.isclose(original[1], expected[1])
                and math.isclose(migrated[1], expected[1])
            )
        assert matches, (name, original, migrated)
        print(f"{name}: original and ALE match ({migrated})")


def partial(_base, output, _manifest, _key, _docs):
    data = json.loads(output.read_text())
    data["q2"]["conclusion"] = "no"
    output.write_text(json.dumps(data))


def linked(base, output, manifest, _key, _docs):
    for path in (output, manifest):
        target = base / ("saved-" + path.name)
        path.rename(target)
        path.symlink_to(target)
    (output.parent / "unrelated-link").symlink_to("missing")


async def main():
    manifest = yaml.safe_load((task / "task.yaml").read_text())
    assert manifest["artifacts"] == ["/home/user/sse_northbound_programmatic_trading_01/base"]
    assert manifest["artifact_include_files"] == [
        "output/research_answers.json",
        "input/document_manifest.json",
    ]
    assert manifest["artifact_preserve_file_directories"] is True
    cases = [
        ("valid", lambda b, o, m, k, d: None, ("score", 1.0)),
        ("partial", partial, ("score", 0.5)),
        ("missing output", lambda b, o, m, k, d: o.unlink(), ("score", 0.0)),
        ("missing output directory", lambda b, o, m, k, d: shutil.rmtree(o.parent), ("score", 0.0)),
        ("missing task root", lambda b, o, m, k, d: shutil.rmtree(b), ("score", 0.0)),
        (
            "invalid output JSON",
            lambda b, o, m, k, d: o.write_text("{"),
            ("error", "JSONDecodeError"),
        ),
        ("missing manifest", lambda b, o, m, k, d: m.unlink(), ("error", "RuntimeError")),
        (
            "invalid manifest JSON",
            lambda b, o, m, k, d: m.write_text("{"),
            ("error", "JSONDecodeError"),
        ),
        ("missing reference", lambda b, o, m, k, d: k.unlink(), ("error", "RuntimeError")),
        (
            "output is directory",
            lambda b, o, m, k, d: (o.unlink(), o.mkdir()),
            ("error", "IsADirectoryError"),
        ),
        (
            "manifest is directory",
            lambda b, o, m, k, d: (m.unlink(), m.mkdir()),
            ("error", "IsADirectoryError"),
        ),
        ("linked output and manifest", linked, ("score", 1.0)),
    ]
    for case in cases:
        await check_case(*case)


asyncio.run(main())
