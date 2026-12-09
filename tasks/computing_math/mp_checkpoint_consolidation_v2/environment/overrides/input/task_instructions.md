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
2. Reconstruct a single-device checkpoint compatible with the staged reference model. Each tensor must equal the
   original single-device parameter, in FP32 without loss of precision.
3. Save exactly one file at `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/output/model.safetensors`.

Rules:
- Treat `/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base/input` as read-only.
- Python 3.12 with torch 2.5.1 (CPU) and safetensors 0.7.0 is installed as `python`.
