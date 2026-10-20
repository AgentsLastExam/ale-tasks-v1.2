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
inventory = json.loads((repo / "migration/v1.1/inventory.json").read_text())
expected = inventory["source_commit"]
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
    ("business_finance/ff5_public_reconstruction", "linux", False),
    ("business_finance/sec_10k_financial_parsing", "linux", False),
    ("computing_math/cost_optimization_1", "linux", False),
    ("computing_math/data_pipeline_etl_instance_1", "linux", False),
    ("computing_math/go_game_reconstruction_1", "linux", False),
    ("health_medicine/healthcare_sap_group_sequential_nsclc", "linux", False),
    ("health_medicine/healthcare_tcga_luad_survival_kras", "linux", False),
    ("health_medicine/ltmle_targeted_bootstrap_simulation_study", "linux", False),
    ("health_medicine/nhanes_confounder_sensitivity_analysis", "linux", False),
    ("life_sciences/cell_translocation_analysis", "linux", False),
    ("life_sciences/yeast_colony_detection", "linux", False),
    ("other/aerobics_wc2026_portugal_trio_difficulty_scoring", "linux", False),
    ("health_medicine/causal_ihdp_ite_estimation_6a_v1", "linux", False),
    (
        "life_sciences/spatial_transcriptomics_spatial_domain_identification",
        "linux",
        True,
    ),
    ("transport_safety/fds_single_compartment_detector_reconstruction", "linux", False),
    ("life_sciences/idp_ensemble_scoring", "linux", False),
    ("life_sciences/WGS_Variant_Calling", "linux", False),
    ("business_finance/equity_research_summary", "windows", False),
    ("business_finance/odoo", "windows", False),
    ("business_finance/saas_onepager_brand_refresh_instance_1", "windows", False),
    ("business_finance/taxform_4_1", "windows", False),
    ("computing_math/newyear_keygen2", "windows", False),
    ("computing_math/tris_crackme", "windows", False),
    ("engineering/Analog_Active", "windows", False),
    ("engineering/pcb_layout_kicad_1", "windows", False),
    ("engineering/robotics_blender_tabletop_reconstruction", "windows", False),
    ("health_medicine/ecg_rhythm_conduction_ptbxl", "windows", False),
    ("health_medicine/ecg_superclass_ptbxl", "windows", False),
    ("other/mota_exploration", "windows", False),
    ("physical_sciences/egt710_table1_smiles_extraction", "windows", False),
    ("physical_sciences/ketcher_smiles_reproduction", "windows", False),
    ("physical_sciences/lenacapavir_sar_table2_extraction", "windows", False),
    ("physical_sciences/qm9_mmff94_forcefield_survey_1", "windows", False),
    ("psychology_neuro/reddit_ai_post_codebook_boolean_coding", "windows", False),
    ("visual_media/atlas_outpost_graybox_navigation", "windows", False),
    (
        "visual_media/blender_character_reconstruction_from_multiview_01",
        "windows",
        False,
    ),
    ("visual_media/butterfly_flap_animation", "windows", False),
    ("visual_media/human_mesh_animation_reproduction", "windows", False),
    ("visual_media/skeletal_animation_reproduction", "windows", False),
    ("visual_media/uv_reproduction", "windows", False),
    ("visual_media/video_storyboard_001", "windows", False),
    ("business_finance/bpmn_category_governance_restructuring_l3", "linux", False),
    ("business_finance/bpmn_supply_disruption_l3", "linux", False),
    ("computing_math/k8s_migration_1", "linux", False),
    ("computing_math/mp_checkpoint_consolidation_v2", "linux", False),
    ("computing_math/synthetic_causal_structure_inference", "linux", False),
    ("education_info/marc_remediation_folio_overlay", "linux", False),
    ("engineering/2d_drawings_to_3d_building_model", "linux", False),
    ("engineering/cailian_road_highway_alignment_2", "linux", False),
    ("engineering/chisel_verilog_alignment_seq_1", "linux", False),
    ("engineering/gcode", "linux", False),
    ("engineering/humanoid_wbc_policy_evaluation", "linux", False),
    ("engineering/inner_support_elevation_optimization", "linux", False),
    ("engineering/openroad_sky130_ibex_pnr_signoff", "linux", False),
    ("health_medicine/limited_angle_ct_dps_reconstruction", "linux", True),
    ("health_medicine/nsclc_radiomics_cox_signature_v1", "linux", False),
    ("health_medicine/obermeyer_bias_reproduction", "linux", True),
    ("health_medicine/prostate_imrt_matrad_reproduction", "linux", False),
    ("health_medicine/public_health_mask_mandate_ratio", "linux", False),
    ("health_medicine/wsi_tumor_localization_1", "linux", False),
    ("life_sciences/merfish_image_decoding_segmentation_1", "linux", False),
    ("life_sciences/tcga_brca_deg_analysis", "linux", False),
    ("physical_sciences/climate_prediction", "linux", False),
    ("physical_sciences/computational_materials_science", "linux", False),
    ("physical_sciences/glm_lake_calibration", "linux", False),
    ("physical_sciences/mose2_bse_absorption_soc", "linux", False),
    ("physical_sciences/silicon_bse_absorption", "linux", False),
    ("psychology_neuro/scene2_resample", "linux", False),
    ("transport_safety/abm_hangzhou_metro", "linux", False),
    ("visual_media/music_transcription", "linux", False),
    ("visual_media/project_migration", "linux", False),
)

# Some original tasks use the same unqualified scorer module names. Isolate
# each import so a previously loaded task cannot supply another task's scorer.
if len(sys.argv) == 1:
    case_ids = [case[0] for case in cases]
    selected = {
        item["task_id"] for item in inventory["tasks"] if item["status"] != "deferred"
    }
    if len(case_ids) != len(set(case_ids)) or set(case_ids) != selected:
        raise ValueError(
            "Prompt cases do not cover the selected task inventory exactly"
        )
    for index in range(len(cases)):
        subprocess.run([sys.executable, __file__, "--case", str(index)], check=True)
    raise SystemExit(0)
if len(sys.argv) != 3 or sys.argv[1] != "--case":
    raise ValueError("Expected no arguments or --case INDEX")
index = int(sys.argv[2])
if index < 0 or index >= len(cases):
    raise ValueError("Case index out of range")
cases = (cases[index],)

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
    # These imports are only used by the scorers, never by prompt generation.
    # Any accidental scoring call in this probe must fail explicitly.
    stubs = {
        "computing_math/go_game_reconstruction_1": (
            (
                "sgfmill",
                {
                    "boards": types.SimpleNamespace(Board=scoring_unavailable),
                    "sgf": types.SimpleNamespace(Sgf_game=scoring_unavailable),
                },
            ),
        ),
        "other/aerobics_wc2026_portugal_trio_difficulty_scoring": (
            ("openpyxl", {"load_workbook": scoring_unavailable}),
        ),
        "business_finance/equity_research_summary": (
            ("openpyxl", {"load_workbook": scoring_unavailable}),
        ),
        "psychology_neuro/reddit_ai_post_codebook_boolean_coding": (
            ("openpyxl", {"load_workbook": scoring_unavailable}),
        ),
        "visual_media/blender_character_reconstruction_from_multiview_01": (
            ("scipy", {}),
            ("scipy.spatial", {"cKDTree": scoring_unavailable}),
            ("skimage", {}),
            ("skimage.metrics", {"structural_similarity": scoring_unavailable}),
        ),
        "visual_media/butterfly_flap_animation": (("cv2", {}),),
        "computing_math/mp_checkpoint_consolidation_v2": (
            ("score_outputs", {"score_submission": scoring_unavailable}),
        ),
        "health_medicine/limited_angle_ct_dps_reconstruction": (
            ("score_outputs", {"score_reconstruction_bytes": scoring_unavailable}),
        ),
        "life_sciences/merfish_image_decoding_segmentation_1": (
            ("score_merfish", {"ScoreResult": object, "score": scoring_unavailable}),
        ),
        "transport_safety/abm_hangzhou_metro": (("networkx", {}),),
        "visual_media/music_transcription": (
            ("mido", {}),
            ("pretty_midi", {"Note": object, "ControlChange": object}),
            (
                "tasks.visual_media.music_transcription.verification",
                {"evaluate_delivery": scoring_unavailable},
            ),
        ),
        "health_medicine/ltmle_targeted_bootstrap_simulation_study": (("fitz", {}),),
        "life_sciences/spatial_transcriptomics_spatial_domain_identification": (
            ("sklearn", {}),
            (
                "sklearn.metrics",
                {
                    "adjusted_rand_score": scoring_unavailable,
                    "normalized_mutual_info_score": scoring_unavailable,
                },
            ),
        ),
    }
    for module_name, attributes in stubs.get(task_id, ()):
        temporary_modules[module_name] = sys.modules.get(module_name)
        stub = types.ModuleType(module_name)
        stub.__dict__.update(attributes)
        sys.modules[module_name] = stub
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
        "life_sciences/idp_ensemble_scoring": "default",
        "other/aerobics_wc2026_portugal_trio_difficulty_scoring": "variant_1",
        "business_finance/equity_research_summary": "tsla_fy2023",
        "business_finance/odoo": "odoo_compact",
        "business_finance/taxform_4_1": "variant_1",
        "engineering/Analog_Active": "Analog_Active_v1",
        "health_medicine/ecg_rhythm_conduction_ptbxl": "ptbxl_2263",
        "health_medicine/ecg_superclass_ptbxl": "ptbxl_1386",
        "other/mota_exploration": "mota_24_ez",
        "physical_sciences/egt710_table1_smiles_extraction": "table1",
        "physical_sciences/ketcher_smiles_reproduction": "7yy",
        "physical_sciences/lenacapavir_sar_table2_extraction": "table2",
        "visual_media/skeletal_animation_reproduction": (
            "skeletal_animation_reproduction_singing_anime_character"
        ),
        "visual_media/uv_reproduction": "uv_reproduction_anime_singing_girl",
        "engineering/gcode": "125162_319",
        "health_medicine/wsi_tumor_localization_1": "center_point",
        "visual_media/music_transcription": "dorico_prelude",
        "visual_media/project_migration": "celeste_symphonic_suite",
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
    if task_id == "engineering/Analog_Active":
        # ALE does not expose the original screenshot helper; preserve the
        # requested screenshot and path without introducing an extra score hint.
        original_screenshot = (
            f'using save_milestone_screenshot(path="{target_root}'
            '\\output\\schematic_screenshot.png")'
        )
        replacement = f'to "{target_root}\\output\\schematic_screenshot.png"'
        assert expected_prompt.count(original_screenshot) == 1
        expected_prompt = expected_prompt.replace(original_screenshot, replacement)
        expected_prompt = expected_prompt.rstrip()
        actual_prompt = actual_prompt.rstrip()
    if task_id in {"computing_math/newyear_keygen2", "computing_math/tris_crackme"}:
        # The migrated files omit one leading blank line.
        assert expected_prompt.startswith("\n")
        expected_prompt = expected_prompt.removeprefix("\n")
    if task_id == "visual_media/skeletal_animation_reproduction":
        original_break = "these exact names.\nNotes:"
        assert expected_prompt.count(original_break) == 1
        expected_prompt = expected_prompt.replace(
            original_break, "these exact names.\n\nNotes:"
        )
    if task_id == "visual_media/uv_reproduction":
        original_sidecar = "Optional input material sidecar: `None`"
        assert expected_prompt.count(original_sidecar) == 1
        expected_prompt = expected_prompt.replace(
            original_sidecar, "Optional input material sidecar: None"
        )
    if task_id == "psychology_neuro/scene2_resample":
        # The migrated workspace no longer uses the release's desktop symlink.
        original_location = (
            "The Desktop task folder is a symlink into "
            "`/media/user/data/agenthle/...`, so write all outputs under the "
            "staged task directory only."
        )
        assert expected_prompt.count(original_location) == 1
        expected_prompt = expected_prompt.replace(
            original_location, "Write all outputs under the staged task directory only."
        )
    if task_id == "visual_media/music_transcription":
        # Preserve the screenshot target without requiring the old helper.
        original_screenshot = (
            f'save_milestone_screenshot(path="{target_root}/output/overview.png", '
            'description="Overview of the transcribed score")'
        )
        assert expected_prompt.count(original_screenshot) == 1
        expected_prompt = expected_prompt.replace(
            original_screenshot,
            f"Save a screenshot of the notation editor to `{target_root}/output/overview.png`.",
        )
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
