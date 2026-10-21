# C. elegans recorded points: frozen and ALE scoring comparison

## Evidence and result

For variant 137, a previously recorded ALE Docker run by Codex/Astra high
produced a 1.6 GB `output/137.h5`. To limit disk I/O, the probe extracts only
`/points` and its attributes, plus root attributes, from that file and the
corresponding 1.6 GB input into temporary reduced HDF5 files. Each `/points`
dataset contains 493,272 bytes of float32 data; no other recording dataset is
read or copied. The original scorer reads the reduced output and the real
hash-pinned ground truth. The task manifest pins the protected scorer to
`6585aed179446f30365fa550b066a9ca0e13dffee576a5437cb1aa90ec978b6b`
and GT to `bc917354ee012d18a81a7da6faf4db95a0a879289a92f8fb0d35d973330372af`;
the probe verifies both hashes before execution.

The frozen v1.1 contract script embedded in source commit
`c53bb8d57a8cb456db207377a9901bcefb364ec1` matches the migrated
`verify/contract_check.py` byte for byte after trimming surrounding whitespace.
The contract passes on the reduced files. The frozen `evaluate` function and
current ALE verification wrapper both execute the real contract and protected
scorer and return **0.5688298637320625**. The three components and all
statistics agree with the original run's `verification.json` within absolute
`1e-12`:

| Component | Score |
| --- | ---: |
| S_L1 | 0.4498346759411012 |
| S_P3 | 0.48958482291815625 |
| S_NN | 0.8357305731567088 |

The scientific Python in this local check was 3.10.22, NumPy 2.2.6 and h5py
3.16.0. The task Dockerfile selects Python 3.11.15, so this is not a complete
runtime-version match.

## Reproduction

The probe requires the repository containing `ale_verify` in the interpreter
used to launch the probe. A separate Python executable must have NumPy and
h5py installed. It takes local paths to the reconstructed source and protected
assets; it does not download or add them to the repository. The local run was:

```bash
CACHE=/home/weichen/ale-overall/ale-worktrees/v11-tasks/.ale-cache
ASSETS="$CACHE/v11-celegans-reconstructed/celegans_neuron_tracking"
RUN="$CACHE/v11-celegans-source/agent-runs/celegans-codex-astra-high/celegans-neuron-tracking-137-8d38650c"
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 \
  /home/weichen/ale-overall/ale-worktrees/v11-asset-modes/.venv/bin/python \
  migration/v1.1/tests/celegans_recorded_points_probe.py \
  --input "$ASSETS/image/assets/input/137.h5" \
  --output "$RUN/artifacts/output/137.h5" \
  --gt "$ASSETS/verify/assets/137_gt.h5" \
  --scorer "$ASSETS/verify/assets/evaluate.py" \
  --v11-source /home/weichen/ale-overall/ale-worktrees/pr-92-v1.1-qemu \
  --scientific-python /tmp/ale-celegans-score-20261020/.venv/bin/python \
  --recorded-verification "$RUN/verification.json" \
  --scratch-dir /tmp/ale-celegans-score-20261020
```

The scientific environment above was prepared offline in tmpfs with local
Python 3.10.22 and cached wheels for NumPy 2.2.6 and h5py 3.16.0. The `--help`
option describes the path arguments. The recorded verification argument is
optional; when supplied, the probe checks the component and statistics values.

## Limits

The reduced HDF5 files contain the actual `/points` data but omit every other
recording dataset. Their contract pass therefore does **not** verify that the
full output preserves those datasets. Contract subprocess and scorer are real,
but the probe replaces the framework's `uv` and remote session/container
launchers with direct local subprocess execution; it does not exercise runtime
installation, the container, the full HDF5 contract, agent behavior, or a VM.
It neither issues a model request nor performs a new Docker or VM run. The
historical VM score of 0.4663952929632053 is from a separate trajectory, whose
output is not available here; this comparison does not establish same-model
trajectory equivalence to that VM run.
