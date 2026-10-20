"""Compare selected rendered ALE instructions with v1.1 index-zero prompts.

Run in the frozen v1.1 Python environment with ALE_V11_SOURCE_REPO and
ALE_V11_ENGINE_REPO set to the source and compatible ALE engine checkouts.
"""

import importlib
import json
import os
import subprocess
import sys
import types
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
    ("business_finance/ar_full_300", "windows", False),
    ("business_finance/ar_full_1500", "windows", False),
    ("education_info/yi_manuscript_translation_1", "windows", False),
    ("engineering/kicad_navswitch_library_integration_release_002", "windows", False),
    ("health_medicine/crf_sdtm_mapping_1", "linux", False),
    ("life_sciences/amber_three_stage_mmgbsa_workflow_instance_1", "linux", True),
    ("computing_math/cfr_game_theory_equilibrium", "linux", False),
    ("business_finance/american_option_pricing_ls", "linux", False),
    ("physical_sciences/gillespie_gene_regulatory_network", "linux", False),
    ("engineering/aerospace_low_thrust_trajectory", "linux", False),
    ("physical_sciences/molecular_structure_plausibility", "linux", False),
    ("life_sciences/zdock_hiv_dimer_interface_scoring_v1", "linux", False),
    ("legal/agora_governance_classify_instance_1", "linux", False),
    ("physical_sciences/exact_diag_heisenberg_j1j2", "linux", False),
    ("computing_math/recsys_cold_start_instance_1", "linux", False),
    ("life_sciences/cell_tracking_instance_1", "linux", False),
    ("social_sciences/atwood_2022_measles_vaccine_reproduction", "linux", False),
    ("legal/legal_dr_fees_01", "linux", False),
    ("computing_math/particle_filter_nonlinear_tracking", "linux", False),
    ("physical_sciences/phonon_dispersion_thermodynamics", "linux", False),
    ("business_finance/digital_marketing_ab_test_analysis_1", "linux", False),
    ("business_finance/internal_employee_agent_instance_1", "linux", False),
)
for task_id, operating_system, ignore_trailing_newlines in cases:
    domain, name = task_id.split("/")
    if task_id == "engineering/aerospace_low_thrust_trajectory":
        # Loading this prompt does not call the scorer; SciPy is not installed
        # in the original framework environment used by this probe.
        scorer_name = f"tasks.{domain}.{name}.scripts.score_outputs"
        scorer_stub = types.ModuleType(scorer_name)
        scorer_stub.EvaluatorReferenceError = RuntimeError
        scorer_stub.ScoreReport = object

        def unavailable(*_args, **_kwargs):
            raise RuntimeError("Scoring is outside this prompt comparison")

        scorer_stub.score_submission = unavailable
        scorer_stub.validate_reference = unavailable
        sys.modules[scorer_name] = scorer_stub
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
