"""Compare Yi's frozen evaluator with the migrated verifier on local files.

This checks scoring and read failures, not Windows artifact capture or VM setup.
"""

import ast
import asyncio
import importlib.util
import json
import logging
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace

repo = Path(__file__).resolve().parents[3]
task = repo / "tasks/education_info/yi_manuscript_translation_1"
source_repo = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source_repo), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
source = source_repo / "tasks/education_info/yi_manuscript_translation_1"
if (source / "scripts/score_outputs.py").read_bytes() != (
    task / "verify/score_outputs.py"
).read_bytes():
    raise ValueError("Yi scorer differs from the frozen release")

spec = importlib.util.spec_from_file_location(
    "score_outputs", task / "verify/score_outputs.py"
)
scorer = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = scorer
spec.loader.exec_module(scorer)
spec = importlib.util.spec_from_file_location("yi_verify", task / "verify/verify.py")
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

tree = ast.parse((source / "main.py").read_text())
evaluate = next(
    n for n in tree.body if isinstance(n, ast.AsyncFunctionDef) and n.name == "evaluate"
)
evaluate.decorator_list = []
module = ast.Module(
    body=[
        ast.ImportFrom(
            module="__future__", names=[ast.alias(name="annotations")], level=0
        ),
        evaluate,
    ],
    type_ignores=[],
)
ast.fix_missing_locations(module)
logger = logging.getLogger("yi_scoring_probe")
logger.disabled = True
namespace = {
    "logger": logger,
    "json": json,
    "evaluate_submission": scorer.evaluate_submission,
}
exec(compile(module, str(source / "main.py"), "exec"), namespace)  # noqa: S102


class Session:
    async def read_bytes(self, path):
        return Path(path).read_bytes()


async def run_case(name, mutate, expected_result):
    with tempfile.TemporaryDirectory(
        prefix="yi-score-probe-", dir="/dev/shm"
    ) as directory:
        temp = Path(directory)
        output = temp / "base/output"
        reference = temp / "reference"
        output.mkdir(parents=True)
        reference.mkdir()
        bbox = '{"x1": 1, "y1": 1, "x2": 3, "y2": 3}'
        (output / "bounding_box.json").write_text(bbox)
        (output / "report.txt").write_text(
            "EXAMINATION\nlogosyllabic\nSOURCE IMAGE\nimage\nTECHNIQUE\n"
            "inspection\nIDENTIFICATION OF TARGET CHARACTER POSITION\nfirst third\n"
            "REFERENCE MATERIALS CONSULTED\n01_source\nTRANSLATION\nwater\n"
            "IMPRESSION\nnoi33\n"
        )
        (reference / "reference_bbox.json").write_text(bbox)
        (reference / "ground_truth.json").write_text(
            '{"accepted_translation_terms": ["water"], "supported_material_terms": ["water"]}'
        )
        (reference / "reference_materials_snapshot.json").write_text(
            '{"text": "water"}'
        )
        mutate(output, reference)
        cfg = SimpleNamespace(
            metadata={
                "output_files": {
                    "bounding_box": str(output / "bounding_box.json"),
                    "report": str(output / "report.txt"),
                },
                "hidden_reference_bbox": str(reference / "reference_bbox.json"),
                "hidden_ground_truth": str(reference / "ground_truth.json"),
                "hidden_reference_materials_snapshot": str(
                    reference / "reference_materials_snapshot.json"
                ),
            }
        )
        try:
            original = ("score", (await namespace["evaluate"](cfg, Session()))[0])
        except ValueError as error:
            original = ("error", type(error).__name__)
        old_env = {
            k: os.environ.get(k) for k in ("ALE_VERIFICATION_PATH", "ALE_VERDICT_PATH")
        }
        try:
            os.environ["ALE_VERIFICATION_PATH"] = str(temp / "verification.json")
            os.environ["ALE_VERDICT_PATH"] = str(temp / "rewards.json")
            verify.ROOT = temp / "base"
            verify.REFERENCE = reference
            try:
                verify.main()
                migrated = (
                    "score",
                    json.loads((temp / "rewards.json").read_text())["rewards"][
                        "overall"
                    ],
                )
            except ValueError as error:
                migrated = ("error", type(error).__name__)
        finally:
            for key, value in old_env.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value
        assert original == migrated == expected_result, (name, original, migrated)
        print(f"{name}: {migrated}")


async def main():
    cases = [
        ("complete", lambda o, r: None, ("score", 1.0)),
        (
            "wrong bounding box",
            lambda o, r: (o / "bounding_box.json").write_text(
                '{"x1": 4, "y1": 4, "x2": 5, "y2": 5}'
            ),
            ("score", 0.5),
        ),
        (
            "invalid bounding box",
            lambda o, r: (o / "bounding_box.json").write_text("{"),
            ("score", 0.0),
        ),
        (
            "invalid report",
            lambda o, r: (o / "report.txt").write_bytes(b"\xff"),
            ("score", 0.0),
        ),
        (
            "missing bounding box",
            lambda o, r: (o / "bounding_box.json").unlink(),
            ("score", 0.0),
        ),
        ("missing report", lambda o, r: (o / "report.txt").unlink(), ("score", 0.0)),
        (
            "missing reference bbox",
            lambda o, r: (r / "reference_bbox.json").unlink(),
            ("score", 0.0),
        ),
        (
            "missing ground truth",
            lambda o, r: (r / "ground_truth.json").unlink(),
            ("score", 0.0),
        ),
        (
            "missing materials snapshot",
            lambda o, r: (r / "reference_materials_snapshot.json").unlink(),
            ("score", 0.0),
        ),
        (
            "invalid reference bbox",
            lambda o, r: (r / "reference_bbox.json").write_text("{"),
            ("error", "ValueError"),
        ),
    ]
    for case in cases:
        await run_case(*case)


asyncio.run(main())
