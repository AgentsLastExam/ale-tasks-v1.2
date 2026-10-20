"""Compare selected rendered ALE instructions with v1.1 index-zero prompts.

Run in the frozen v1.1 Python environment with ALE_V11_SOURCE_REPO and
ALE_V11_ENGINE_REPO set to the source and compatible ALE engine checkouts.
"""

import importlib
import json
import os
import subprocess
import sys
from pathlib import Path

repo = Path(__file__).resolve().parents[3]
source = Path(os.environ["ALE_V11_SOURCE_REPO"]).resolve(strict=True)
engine = Path(os.environ["ALE_V11_ENGINE_REPO"]).resolve(strict=True)
expected = json.loads((repo / "migration/v1.1/inventory.json").read_text())[
    "source_commit"
]
actual = subprocess.check_output(
    ["git", "-C", str(source), "rev-parse", "HEAD"], text=True
).strip()
if actual != expected:
    raise ValueError("Source checkout does not match the frozen v1.1 commit")
os.environ.pop("REMOTE_ROOT_DIR", None)
os.environ.pop("REMOTE_OUTPUT_DIR", None)
for package in ("ale-core", "ale-run", "ale-verify"):
    sys.path.insert(0, str(engine / "packages" / package / "src"))
sys.path.insert(0, str(source))
from ale.run.tasksets.manifest import load_tasks

cases = (
    ("education_info/yi_manuscript_translation_1", "windows", False),
    ("engineering/kicad_navswitch_library_integration_release_002", "windows", False),
    ("health_medicine/crf_sdtm_mapping_1", "linux", False),
    ("life_sciences/amber_three_stage_mmgbsa_workflow_instance_1", "linux", True),
)
for task_id, operating_system, ignore_trailing_newlines in cases:
    domain, name = task_id.split("/")
    original = importlib.import_module(f"tasks.{domain}.{name}.main").load()[0]
    assert original.metadata["variant_name"] == "base", task_id
    task = load_tasks(repo / "tasks" / task_id)[0]
    target_root = (
        rf"C:\Users\User\{name}\base"
        if operating_system == "windows"
        else f"/home/user/{name}/base"
    )
    expected_prompt = original.description.replace(
        original.metadata["task_dir"], target_root
    )
    actual_prompt = task.spec.instruction
    if ignore_trailing_newlines:
        expected_prompt = expected_prompt.rstrip("\n")
        actual_prompt = actual_prompt.rstrip("\n")
    assert expected_prompt == actual_prompt, task_id
    print(f"{task_id}: rendered prompt matches after task-root relocation")
