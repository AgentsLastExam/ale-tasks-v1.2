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


def scoring_unavailable(*_args, **_kwargs):
    raise RuntimeError("Scoring is outside this prompt comparison")


cases = (
    ("business_finance/ar_full_300", "windows", False),
    ("business_finance/ar_full_1500", "windows", False),
    ("business_finance/digital_marketing_audience_segmentation_1", "linux", False),
    ("business_finance/basel_operational_risk_bia_cn", "linux", False),
    ("business_finance/sse_northbound_programmatic_trading_01", "linux", False),
    ("business_finance/legal_ma_consistency_audit_01", "linux", False),
    ("business_finance/llm_ecosystem_privacy_audit_realdata_1", "linux", False),
    ("computing_math/k8s_payment_api_root_cause_analysis", "linux", False),
    ("computing_math/ranking_node_feature_parity_recovery_instance_1", "linux", False),
    ("health_medicine/simglucose_safe_basal_control_instance_1", "linux", False),
    ("engineering/power_10kv_feeder_reliability_001", "linux", True),
    ("health_medicine/flusight_offline_hosp_forecast_2024_12_14", "linux", False),
    ("physical_sciences/hst_acs_wfc_visit_reduction", "linux", False),
    ("computing_math/dit_pipeline_cfg_alignment_fid_256_001", "linux", False),
    ("life_sciences/tp53_locus_variant_histone_browser_svg", "linux", False),
    ("computing_math/clustered_cyclic_code_circuit_level_simulation", "linux", False),
    ("life_sciences/tms_marrow_cell_type_annotation_instance_1", "linux", False),
    ("engineering/mpc_control_building_v1", "linux", False),
    ("engineering/sumo_urban_am_peak_calibration", "linux", False),
    ("computing_math/paper_reproduction_instance_1", "linux", False),
    ("computing_math/ghidra_malware_config_extraction_01", "windows", False),
    ("computing_math/pcap_enterprise_triage_01", "windows", False),
    ("health_medicine/microdicom_nih_cxr_reader_adjudication", "windows", False),
    ("health_medicine/sa_aki_phenotyping", "windows", False),
    ("business_finance/metabase_bi_dashboard_01", "windows", False),
    ("health_medicine/ct_geometry_calibration_catphan", "linux", False),
    ("computing_math/cp_test_gen_1", "linux", False),
    ("psychology_neuro/celegans_neuron_tracking", "linux", False),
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

        scorer_stub.score_submission = scoring_unavailable
        scorer_stub.validate_reference = scoring_unavailable
        sys.modules[scorer_name] = scorer_stub
    if task_id == "computing_math/dit_pipeline_cfg_alignment_fid_256_001":
        # Loading the prompt does not use the scorer; PyTorch is absent from
        # the frozen framework environment used by this comparison.
        scorer_name = f"tasks.{domain}.{name}.scripts.score_outputs"
        scorer_stub = types.ModuleType(scorer_name)
        scorer_stub.ScoreResult = object

        scorer_stub.score_submission_text = scoring_unavailable
        sys.modules[scorer_name] = scorer_stub
    temporary_modules = {}
    if task_id == "health_medicine/ct_geometry_calibration_catphan":
        # The SSIM scorer is not involved in prompt generation.
        for module_name, attributes in (
            ("skimage", {}),
            ("skimage.metrics", {"structural_similarity": scoring_unavailable}),
        ):
            temporary_modules[module_name] = sys.modules.get(module_name)
            stub = types.ModuleType(module_name)
            stub.__dict__.update(attributes)
            sys.modules[module_name] = stub
    if task_id == "computing_math/clustered_cyclic_code_circuit_level_simulation":
        # Its scorer and circuit check import SciPy and stim, neither of which
        # is needed to construct this task's prompt.
        for module_name, attributes in (
            (
                "score_logical_error_rates",
                {
                    "LogicalErrorRateScoreResult": object,
                    "score_logical_error_rates_bytes": scoring_unavailable,
                },
            ),
            ("circuit_contract", {"circuit_signature": scoring_unavailable}),
        ):
            temporary_modules[module_name] = sys.modules.get(module_name)
            stub = types.ModuleType(module_name)
            stub.__dict__.update(attributes)
            sys.modules[module_name] = stub
    try:
        original = importlib.import_module(f"tasks.{domain}.{name}.main").load()[0]
    finally:
        for module_name, saved in temporary_modules.items():
            if saved is None:
                sys.modules.pop(module_name, None)
            else:
                sys.modules[module_name] = saved
    expected_variant = {
        "health_medicine/ct_geometry_calibration_catphan": "instance_1",
        "computing_math/cp_test_gen_1": "default",
        "psychology_neuro/celegans_neuron_tracking": "137",
    }.get(task_id, "base")
    assert original.metadata["variant_name"] == expected_variant, task_id
    task = load_tasks(repo / "tasks" / task_id)[0]
    target_root = (
        rf"C:\Users\User\{name}\{expected_variant}"
        if operating_system == "windows"
        else f"/home/user/{name}/{expected_variant}"
    )
    expected_prompt = original.description.replace(
        original.metadata["task_dir"], target_root
    )
    actual_prompt = task.spec.instruction
    if task_id == "computing_math/clustered_cyclic_code_circuit_level_simulation":
        # ALE's Codex harness starts in the home directory. The migrated
        # prompt makes this one task-relative command independent of cwd.
        original_command = "`uv sync --project input/runtime_env --locked`"
        relocated_command = (
            f"`uv sync --project {target_root}/input/runtime_env --locked`"
        )
        assert expected_prompt.count(original_command) == 1
        expected_prompt = expected_prompt.replace(original_command, relocated_command)
    if task_id == "health_medicine/ct_geometry_calibration_catphan":
        replacements = {
            "Use `software/python` (the canonical entry point": (
                f"Use `{target_root}/software/python` (the canonical entry point"
            ),
            "`software/python input/reconstruct.py input/sinogram.npy`": (
                f"`cd {target_root} && software/python input/reconstruct.py input/sinogram.npy`"
            ),
        }
        for original_text, relocated_text in replacements.items():
            assert expected_prompt.count(original_text) == 1
            expected_prompt = expected_prompt.replace(original_text, relocated_text)
    if ignore_trailing_newlines:
        expected_prompt = expected_prompt.rstrip("\n")
        actual_prompt = actual_prompt.rstrip("\n")
    assert expected_prompt == actual_prompt, task_id
    print(f"{task_id}: rendered prompt matches after documented normalization")
