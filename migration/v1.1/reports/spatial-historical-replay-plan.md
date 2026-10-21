# Spatial transcriptomics: historical replay plan

The archived variant-zero Codex/GPT-6 Astra high VM evaluation scored
`0.9685965370973098`. Its final labels, plot and per-slice evaluation metrics
were not retained. The historical agent's program has been recovered, but it
has **not** been replayed in the migrated image. The fresh Docker agent's
`0.6811495` score used a different analysis; the gap does not by itself identify
a migration bug or establish parity.

## Evidence and recovered files

The private telemetry file inspected locally is currently
`/tmp/ale-spatial-baseline-20261020/telemetry.jsonl`, SHA-256
`41b0d7b2b104a13a9df4fa7db1204e4b2373ccbd7609b7f2d1785119b931ffa9`.
It may contain sensitive information and is not a task asset. The checked-in
`migration/v1.1/runtime/recover_spatial_telemetry.py` verifies that hash,
applies only five allowlisted file patches, and produces the following files in
a caller-supplied private output directory; it does not execute the analysis:

| Recovered file | SHA-256 | Role |
| --- | --- | --- |
| `run_domains_pilot.py` | `2749890c1ae0a4e93dc76bd7a4a3fb6bde2610ee1148ac4dba0dff09f009077f` | Initial single-slice pilot. |
| `run_domains_full.py` | `5683d8f217afc930fa29391d3efcb45009458263d307dbb6ae60c18905bfd210` | Version used for the all-slice run. |
| `run_domains_correction.py` | `28fc1d4a15ffa62995239f88d1028df1810e0ba679e7f6f0d0818155fa1006d2` | Version used to redo slice 151672. |
| `work/validate_outputs.py` | `2be8ff60f74c15c36627ffe06305e93d792b41f5ace8d1dcfb40be1181efc504` | Agent's final validation script. |

`/tmp` is not a durable source of record. Reconstruct the scripts from the
private telemetry before a future test, for example:

```bash
python3 migration/v1.1/runtime/recover_spatial_telemetry.py \
  --telemetry /private/path/to/telemetry.jsonl \
  --output-dir /private/path/to/new-recovered-directory \
  --apply-patch "$(command -v apply_patch)"
```

The output directory must not already exist. The tool checks the hashes above.
Do not execute commands taken wholesale from telemetry or publish the telemetry
or agent-authored analysis as task assets.

## Historical sequence

The relevant command arguments in telemetry, in order, were:

1. With the earlier pilot version, `output/run_domains.py --slices 151673`.
2. With `run_domains_full.py` copied to `output/run_domains.py`, execute
   `output/run_domains.py --workers 2`.
3. Execute `output/validate_outputs.py --recompute-umap`.
4. With `run_domains_correction.py` copied to `output/run_domains.py`, execute
   `output/run_domains.py --slices 151672`.
5. Repeat `output/validate_outputs.py --recompute-umap`.

Each command used `env PYTHONDONTWRITEBYTECODE=1` and
`output/runtime/.venv/bin/python`; the associated command sessions exited zero.
The all-slice command did not use `--resume`, so it recomputed the pilot slice.
The later 151672 command overwrote that slice's results and, because all slice
QC files existed, regenerated the summary and manifest. The correction adds
extra exact-count Leiden seed searches and records each slice's clustering
method in the manifest. The agent's validator checks the scientific artifacts
and recomputes UMAP; it is not the release scorer.

## Required environment and current blockers

The analysis needs the 12 original Visium inputs, their slice configuration,
Python 3.12, Scanpy/AnnData, NumPy/SciPy, pandas, scikit-learn, Leiden/igraph,
UMAP, Matplotlib and BANKSY. The staged `input/runtime_env/uv.lock` pins, among
others, Scanpy 1.11.5, AnnData 0.12.11, NumPy 2.4.4, SciPy 1.16.3,
scikit-learn 1.8.0, Leiden 0.10.2 and UMAP 0.5.12. The agent additionally
installed `pybanksy==1.3.4` with `--no-deps`; that package is **outside the
frozen lock**. Its exact historical distribution, source and hash have not
been verified. Locate and verify them before claiming an identical runtime.
The scripts themselves do not import Squidpy, whose separately observed import
failure under the frozen setuptools version is therefore not, by itself,
evidence that this particular analysis cannot run.

The earlier Docker image `sha256:e7fbdf65fbfcefa0ac6e0282611e1c8cd4dec4ff1f8fc85d65c6d0cfd3b3a87d`
is no longer present in the local Docker daemon, and no spatial-named image
was found there. The inspected local PR-92 Python 3.12 environment lacks SciPy,
Scanpy, AnnData, Leiden, BANKSY, UMAP and scikit-learn. Consequently a replay
cannot currently be executed directly in that environment. The migrated task
image or an equivalent isolated runtime must first be reconstructed. The
historical setup may download Python and dependencies; constrain and measure
that I/O before proceeding.

The verified private asset draft is
[#124](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/124)
at `2fab51efc17a703eb417c62f032c41a6eee023be`: 68 image files, 12 verifier
references and 16 oracle files. The references must stay on the verifier side.
An existing verified local input tree can be bind-mounted read-only to avoid a
second disk copy. The 12 visible input filesets total about 985 MiB; matrix
files for slices 151673 and 151672 are 99,226,694 and 87,541,650 bytes.

## Proposed replay

Use a fresh solver output directory in the task image and its original task
`base/input` layout. Mount recovered code read-only separately, and copy the
chosen script into `base/output/run_domains.py`: the program derives its base
directory from the resolved script path, so executing it directly from the
recovery directory would point it at the wrong inputs. Never mount verifier
references into the solver. The following setup reproduces the relevant
historical environment choices inside the solver, once the task image and
verified BANKSY distribution are available:

```bash
base=/home/user/spatial_transcriptomics_spatial_domain_identification/base
cd "$base"
mkdir -p output/runtime output/cache/uv output/cache/numba \
  output/cache/matplotlib output/tmp output/per_slice \
  output/diagnostics output/artifacts
env UV_PROJECT_ENVIRONMENT="$base/output/runtime/.venv" \
  UV_CACHE_DIR="$base/output/cache/uv" \
  UV_PYTHON_INSTALL_DIR="$base/output/runtime/python" \
  TMPDIR="$base/output/tmp" \
  software/uv sync --frozen --python 3.12 --project input/runtime_env
env UV_CACHE_DIR="$base/output/cache/uv" TMPDIR="$base/output/tmp" \
  software/uv pip install --python output/runtime/.venv/bin/python \
  --no-deps pybanksy==1.3.4
```

The command above describes the recorded installation; an unpinned package
download is not evidence of historical identity. Capture Python and package
versions, the BANKSY artifact hash, and image and asset revisions in the actual
run. Confirm whether the runtime resolves Python from the image or downloads
it before interpreting comparisons.

For a low-I/O first feasibility check, copy `run_domains_full.py` into
`output/run_domains.py` and run just one slice:

```bash
env PYTHONDONTWRITEBYTECODE=1 output/runtime/.venv/bin/python \
  output/run_domains.py --slices 151673
```

This is a probe of the all-slice version, not a replay of the earlier pilot
version. It reads the 151673 matrix, computes its labels and UMAP, and writes
graphs, embeddings, QC and plot outputs. Compare its cluster count, barcode
coverage, QC and UMAP shape with the available historical record. A single
slice cannot produce the original task reward, which requires all 12 slices;
the VM's per-slice ARI/NMI were not retained.

For the complete replay, use a clean output directory and the historical
sequence above, using `--workers 2` without `--resume`, then the correction and
both validator calls. For example, with the verified recovery directory mounted
at `$recovered` and the runtime initialized as above:

```bash
cp "$recovered/work/validate_outputs.py" output/validate_outputs.py
cp "$recovered/run_domains_pilot.py" output/run_domains.py
env PYTHONDONTWRITEBYTECODE=1 output/runtime/.venv/bin/python \
  output/run_domains.py --slices 151673
cp "$recovered/run_domains_full.py" output/run_domains.py
env PYTHONDONTWRITEBYTECODE=1 output/runtime/.venv/bin/python \
  output/run_domains.py --workers 2
env PYTHONDONTWRITEBYTECODE=1 output/runtime/.venv/bin/python \
  output/validate_outputs.py --recompute-umap
cp "$recovered/run_domains_correction.py" output/run_domains.py
env PYTHONDONTWRITEBYTECODE=1 output/runtime/.venv/bin/python \
  output/run_domains.py --slices 151672
env PYTHONDONTWRITEBYTECODE=1 output/runtime/.venv/bin/python \
  output/validate_outputs.py --recompute-umap
```

The scripts set BLAS, OpenMP and Numba thread limits to
two per process, so two workers can use roughly four threads; UMAP validation
is extra computation. Record runtime, peak memory and temporary disk use before
deciding whether to run under current host pressure. The recovered pilot may be
run first for closer sequence reproduction, but the all-slice run recomputes
that slice. Do not assume either approach is equivalent until tested.

Finally, score the resulting same output with the frozen v1.1 scorer and the
current ALE verifier, holding the visual decision fixed for a numerical wrapper
comparison. Separately test the real visual protocols on the same images and
label identities. Record per-slice ARI/NMI, coverage, visual checks and overall
score alongside the archived VM's `0.9685965370973098`. Even a similar score
would not establish byte-for-byte VM equality, since the VM outputs and
per-slice scoring breakdown were not retained. Full current-adapter validation
and an independent same-agent comparison remain outstanding.
