# Tasks that use an LLM judge

[Configure the judge](../README.md#configure-the-llm-judge) before running or calibrating any of the [33 tasks below](#task-list).

## Observed usage

The four examples below each cover all 119 tasks in the [27 December 2026 leaderboard snapshot](../README.md#leaderboard). The judge was GPT-6 Astra at high reasoning effort. These totals cover grading only. Cached input is part of the input total.

| Agent evaluated | Judge calls | Input tokens | Cached input tokens | Output tokens |
|:---|---:|---:|---:|---:|
| Codex 0.146.0 · GPT-6 Astra | 185 | 2,182,766 | 712,704 | 87,547 |
| Claude Code 2.1.326 · Claude Sonnet 5.5 | 188 | 2,141,818 | 737,920 | 94,147 |
| Kimi Code 2.3.2 · Kimi K3.1 Pro | 177 | 2,137,711 | 682,752 | 95,796 |
| ZCode 0.17.0 · GLM-5.3 | 178 | 2,280,542 | 702,848 | 74,627 |
| Mean | 182 | 2,185,709 | 709,056 | 88,029 |

A task can request several judgments. For example, [humanoid control](../tasks/engineering/humanoid_wbc_policy_evaluation/) used 48 calls per run across these four evaluations. A grader can also skip the judge when a required file is missing. Budget separately for calibration, additional attempts or regrading.

To reproduce the totals, use each agent’s entries in the [run index](../results/runs.csv). Use `regrade/trace.transport.jsonl` for regraded episodes and the original `trace.transport.jsonl` for the rest. In each file, count records where `kind` is `call` and `purpose` is `judge`. Sum `input_tokens`, `cache_read_tokens` and `output_tokens` across those records. The [main leaderboard](../README.md#leaderboard) excludes these calls from the agent totals.

## Task list

Each link opens the grading code that calls the judge.

* [`business_finance/basel_operational_risk_bia_cn`](../tasks/business_finance/basel_operational_risk_bia_cn/tests/test_scoring.py)
* [`business_finance/bpmn_category_governance_restructuring_l3`](../tasks/business_finance/bpmn_category_governance_restructuring_l3/tests/verify.py)
* [`business_finance/digital_marketing_ab_test_analysis_1`](../tasks/business_finance/digital_marketing_ab_test_analysis_1/tests/report_judge.py)
* [`business_finance/internal_employee_agent_instance_1`](../tasks/business_finance/internal_employee_agent_instance_1/tests/verify.py)
* [`business_finance/legal_ma_consistency_audit_01`](../tasks/business_finance/legal_ma_consistency_audit_01/tests/verify.py)
* [`business_finance/saas_onepager_brand_refresh_instance_1`](../tasks/business_finance/saas_onepager_brand_refresh_instance_1/tests/verify.py)
* [`business_finance/sse_northbound_programmatic_trading_01`](../tasks/business_finance/sse_northbound_programmatic_trading_01/tests/verify.py)
* [`computing_math/cfr_game_theory_equilibrium`](../tasks/computing_math/cfr_game_theory_equilibrium/tests/verify.py)
* [`computing_math/cost_optimization_1`](../tasks/computing_math/cost_optimization_1/tests/semantic_judge.py)
* [`computing_math/go_game_reconstruction_1`](../tasks/computing_math/go_game_reconstruction_1/tests/sabaki_entry.py)
* [`computing_math/k8s_payment_api_root_cause_analysis`](../tasks/computing_math/k8s_payment_api_root_cause_analysis/tests/verify.py)
* [`computing_math/ranking_node_feature_parity_recovery_instance_1`](../tasks/computing_math/ranking_node_feature_parity_recovery_instance_1/tests/verify.py)
* [`computing_math/recsys_cold_start_instance_1`](../tasks/computing_math/recsys_cold_start_instance_1/tests/model_audit.py)
* [`engineering/2d_drawings_to_3d_building_model`](../tasks/engineering/2d_drawings_to_3d_building_model/tests/verify.py)
* [`engineering/humanoid_wbc_policy_evaluation`](../tasks/engineering/humanoid_wbc_policy_evaluation/tests/verify.py)
* [`engineering/inner_support_elevation_optimization`](../tasks/engineering/inner_support_elevation_optimization/tests/verify.py)
* [`engineering/mpc_control_building_v1`](../tasks/engineering/mpc_control_building_v1/tests/reporting.py)
* [`health_medicine/crf_sdtm_mapping_1`](../tasks/health_medicine/crf_sdtm_mapping_1/tests/verify.py)
* [`health_medicine/healthcare_sap_group_sequential_nsclc`](../tasks/health_medicine/healthcare_sap_group_sequential_nsclc/tests/verify.py)
* [`health_medicine/healthcare_tcga_luad_survival_kras`](../tasks/health_medicine/healthcare_tcga_luad_survival_kras/tests/verify.py)
* [`health_medicine/ltmle_targeted_bootstrap_simulation_study`](../tasks/health_medicine/ltmle_targeted_bootstrap_simulation_study/tests/report_judge.py)
* [`health_medicine/obermeyer_bias_reproduction`](../tasks/health_medicine/obermeyer_bias_reproduction/tests/report_judge.py)
* [`health_medicine/prostate_imrt_matrad_reproduction`](../tasks/health_medicine/prostate_imrt_matrad_reproduction/tests/verify.py)
* [`legal/agora_governance_classify_instance_1`](../tasks/legal/agora_governance_classify_instance_1/tests/verify.py)
* [`life_sciences/spatial_transcriptomics_spatial_domain_identification`](../tasks/life_sciences/spatial_transcriptomics_spatial_domain_identification/tests/verify.py)
* [`life_sciences/tcga_brca_deg_analysis`](../tasks/life_sciences/tcga_brca_deg_analysis/tests/verify.py)
* [`physical_sciences/qm9_mmff94_forcefield_survey_1`](../tasks/physical_sciences/qm9_mmff94_forcefield_survey_1/tests/verify.py)
* [`psychology_neuro/scene2_resample`](../tasks/psychology_neuro/scene2_resample/tests/png_gate.py)
* [`visual_media/music_transcription`](../tasks/visual_media/music_transcription/tests/verify.py)
* [`visual_media/project_migration`](../tasks/visual_media/project_migration/tests/verify.py)
* [`visual_media/skeletal_animation_reproduction`](../tasks/visual_media/skeletal_animation_reproduction/tests/verify.py)
* [`visual_media/uv_reproduction`](../tasks/visual_media/uv_reproduction/tests/verify.py)
* [`visual_media/video_storyboard_001`](../tasks/visual_media/video_storyboard_001/tests/verify.py)
