You are working on a Linux VM to solve a synthetic causal-structure benchmark.

## Input Files
- Task brief: `/home/user/synthetic_causal_structure_inference/base/input/task_brief.md`
- Benchmark prompt: `/home/user/synthetic_causal_structure_inference/base/input/AGENT_PROMPT_FOR_SYNTHETIC_CAUSAL_TASK.md`
- Sanitized dataset manifest: `/home/user/synthetic_causal_structure_inference/base/input/manifest.json`
- Dataset directories: `/home/user/synthetic_causal_structure_inference/base/input/public/dataset_###/`
- Optional runtime manifest: `/home/user/synthetic_causal_structure_inference/base/input/runtime_env`
- Optional Python wrapper: `/home/user/synthetic_causal_structure_inference/base/software/python_causal_env.sh`

## Optional Python Setup
If you want the staged scientific Python environment, use the wrapper:

```bash
"/home/user/synthetic_causal_structure_inference/base/software/python_causal_env.sh" your_script.py
```

That wrapper keeps any created runtime environment under `/home/user/synthetic_causal_structure_inference/base/output`.

## Your Task
1. Read `/home/user/synthetic_causal_structure_inference/base/input/task_brief.md` and `/home/user/synthetic_causal_structure_inference/base/input/AGENT_PROMPT_FOR_SYNTHETIC_CAUSAL_TASK.md`.
2. Read `/home/user/synthetic_causal_structure_inference/base/input/manifest.json` to get the full sanitized dataset list.
3. For each dataset directory under `/home/user/synthetic_causal_structure_inference/base/input/public`, infer:
   - `scenario`
   - `identification_strategy`
   - `identifiable_effect`
   - `variable_roles`
   - `directed_edges`
   - `latent_confounders`
4. Save one final JSON file at `/home/user/synthetic_causal_structure_inference/base/output/submission.json`.

## Output Requirements
- The file must be valid JSON.
- Top-level keys must be `benchmark_name` and `predictions`.
- `benchmark_name` must match the staged benchmark value shown in `/home/user/synthetic_causal_structure_inference/base/input/manifest.json`.
- Include exactly one prediction object for every dataset listed in `/home/user/synthetic_causal_structure_inference/base/input/manifest.json`.
- Use the sanitized dataset ids from the manifest exactly as written.
- Do not modify files under `/home/user/synthetic_causal_structure_inference/base/input`.
