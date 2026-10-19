You are repairing a standalone Diffusers-based DiT pipeline on a Linux VM.

Task directory:
- `/home/user/dit_pipeline_cfg_alignment_fid_256_001/base`

Visible files:
- Buggy starter pipeline: `/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/input/pipeline_dit.py`
- Raw sampling harness context: `/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/input/sample.py`
- Raw run script context: `/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/input/run_sample.sh`
- Benchmark-owned prompt: `/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/input/task_prompt.md`

Your task:
1. Read `/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/input/task_prompt.md` first.
2. Repair the standalone starter file at `/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/input/pipeline_dit.py`.
3. Keep the fix localized to the pipeline file.
4. Save exactly one final file to:
   `/home/user/dit_pipeline_cfg_alignment_fid_256_001/base/output/pipeline_dit.py`

Required pipeline behavior:
- `DiTPipeline.__call__` must expose `cfg_on_3_channels: bool = False`.
- With classifier-free guidance active, `True` applies guidance only to the first three predicted channels; `False` applies it to all latent channels. Preserve all remaining predicted channels.
- Support schedulers with or without `scale_model_input`.
- Preserve learned/learned-range variance outputs, and pass only the denoising half when a fixed-variance scheduler receives a prediction with twice the latent-channel count.
- Keep the submitted module standalone; it must import successfully outside the original Diffusers package tree.

Do not modify files under `input/`.
