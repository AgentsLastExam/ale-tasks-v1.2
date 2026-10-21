# Additional Codex/Astra-high VM records

The migration inventory previously omitted ten selected tasks from the
`astra-high.json` manifest. Each has a variant-0 directory under
`gs://ale-unified-logs-1-1/codex/gpt-6-astra_reasoning-high/`, with task slashes
replaced by `__` and suffix `/v0/20261017_013258/`. The following fields were
read from each `run.json` and `eval_result.json`: task revision and variant,
agent identity, model, reasoning effort, run status, termination phase, score,
evaluation status and evaluation score. All ten match the inventory's task
revision and specify Codex, GPT-6 Astra high, and variant index 0. The run and
evaluation scores agree in every row.

| Task | Run status | Evaluation status | Score |
| --- | --- | --- | ---: |
| `business_finance/saas_onepager_brand_refresh_instance_1` | timeout | success | 0.975 |
| `engineering/inner_support_elevation_optimization` | failed | success | 0.0 |
| `engineering/power_10kv_feeder_reliability_001` | completed | success | 1.0 |
| `health_medicine/prostate_imrt_matrad_reproduction` | completed | success | 1.0 |
| `life_sciences/amber_three_stage_mmgbsa_workflow_instance_1` | completed | success | 1.0 |
| `life_sciences/idp_ensemble_scoring` | failed | success | 0.0 |
| `physical_sciences/qm9_mmff94_forcefield_survey_1` | completed | success | 0.99 |
| `visual_media/project_migration` | timeout | success | 0.0 |
| `visual_media/skeletal_animation_reproduction` | failed | success | 0.0 |
| `visual_media/uv_reproduction` | failed | success | 0.0 |

The four completed records were added to `inventory.json`. The other six
records terminate during evaluation as failed or timed out and are not added as
completed baselines, even though their separate evaluation records contain
scores. In particular, the SaaS 0.975 result may be useful as a qualified
observation, but it is not a completed-agent baseline. These metadata checks
do not compare trajectories, establish a final image digest, or validate
current ALE task images and assets. A later same-agent comparison must record
those limitations and the evaluator and harness differences.
