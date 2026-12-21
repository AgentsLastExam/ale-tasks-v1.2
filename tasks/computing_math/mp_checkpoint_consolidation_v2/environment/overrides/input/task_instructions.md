You are working on a Linux checkpoint-consolidation task.

Task directory:
- `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base`

Visible inputs:
- Raw checkpoint shards: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/checkpoints`
- Framework source: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/framework`
- Reference model config: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/reference_model/config.json`
- Reference model code: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/reference_model/model.py`
- Expected checkpoint key names: `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input/reference_output/expected_keys.json`

Variant facts:
- Variant name: `base`
- Visible shard count: `8`
- Parallel layout described by the submission: `2-way Tensor Parallel x 2-way Pipeline Parallel x 2-way Expert Parallel`

Your job:
1. Inspect the staged framework code and shard filenames to infer the sharding and serialization rules.
2. Reconstruct the original FP32 parameters of the staged single-device model. Match the expected keys and
   tensor shapes. You may store the values in FP32 or widen them losslessly (for example, to float64).
   Verification checks numerical agreement, not the storage dtype: the maximum absolute error must be at
   most `1e-6` across all parameters and, separately, at most `1e-3` across the model's logits.
   All parameter values and logits must be finite.
3. Save exactly one file at `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/output/model.safetensors`.

Rules:
- Treat `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input` as read-only.
- Python 3.12 with torch 2.5.1 (CPU) and safetensors 0.7.0 is installed as `python`.
