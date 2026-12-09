You are working on a Linux checkpoint-consolidation task.

## Task Directory
`/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base`

## Visible Inputs
- Checkpoint shards: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/checkpoints`
- Framework source: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/framework`
- Reference model code: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/reference_model/model.py`
- Reference model config: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/reference_model/config.json`
- Expected checkpoint key names: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/reference_output/expected_keys.json`
- Detailed instructions: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/task_instructions.md`

## Variant Facts
- Variant: `base` (Base)
- Visible shard count: `8`
- Submission-stated parallel layout: `2-way Tensor Parallel x 2-way Pipeline Parallel x 2-way Expert Parallel`

## Your Task
1. Inspect the visible framework code and shard filenames to infer the checkpoint layout.
2. Reconstruct a single-device checkpoint compatible with the staged reference model. Each tensor must equal the
   original single-device parameter, in FP32 without loss of precision.
3. Save exactly one file at `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/output/model.safetensors`.

## Rules
- Treat `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input` as read-only.
- Python 3.12 with torch 2.5.1 (CPU) and safetensors 0.7.0 is installed as `python`.
- Write your final artifact only under `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.