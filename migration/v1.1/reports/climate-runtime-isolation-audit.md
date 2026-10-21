# Climate prediction: runtime and verifier isolation

The frozen v1.1 entrypoint (`c53bb8d57a8cb456db207377a9901bcefb364ec1`,
`tasks/physical_sciences/climate_prediction/main.py`, lines 124–168) first
changes to the solver's task directory and runs
`bash software/bootstrap_runtime.sh`, ignoring its exit status. It writes the
scorer, then runs `bash software/python_with_task_deps.sh` from that directory
with the scorer and private reference paths as arguments. A nonzero exit or an
unparseable final output line returns 0; otherwise its `score` is returned.
The original bundled scripts invoke `uv sync --frozen` and `uv run --frozen`,
respectively, against `input/runtime_env`; both scripts and runtime state are
solver-writable.

The ALE task captures the scorer's selected metadata and outputs, then runs the
unchanged scorer with trusted Python and dependencies in a separate verifier.
That preserves the private reference boundary, but does not reproduce the
solver's runtime, `uv` failures, or arbitrary launcher output. The existing
`climate_runtime_gap_probe.py` demonstrates, with synthetic data, 0 versus
0.95 for missing/failing wrappers and missing/invalid locks, and an arbitrary
score from a custom wrapper. A missing bootstrap alone is ignored; a custom
wrapper can ignore the lock. A frozen valid lock can also remain usable after
the project manifest changes. These cases preclude treating lock validation as
equivalent to the original invocation.

## Additional boundary probe

`migration/v1.1/tests/climate_runtime_boundary_probe.py` executes the frozen
entrypoint with controlled shell fixtures and extracts the actual selected-file
staging program from ALE engine revision `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`.
The local synthetic results were:

| Case | Original score | Bootstrap, wrapper captured as regular files |
| --- | ---: | --- |
| Both scripts absent | 0 | no, no |
| Bootstrap creates absent wrapper | 1 | yes, no |
| Wrapper is a FIFO with a controlled writer | 1 | no, no |
| Wrapper is a relative symlink to a regular file | 0.625 | no, yes |

The scorer body is a dummy in this probe because the controlled wrappers return
scores directly; it demonstrates launcher and capture behavior, not climate
accuracy. The relative symlink is dereferenced into file bytes. The capture
stage skips special files, so an absent staged wrapper cannot distinguish a
missing wrapper from a FIFO that the original bash invocation can read. Also,
checking wrapper existence before the original bootstrap would miss a wrapper
created by that bootstrap. The current task does not select either script at
all; simply adding them would not fix these ambiguities. This probe exercises
the engine's staging code directly, not a complete container restore.

Run the probe with Python 3 and local source and engine checkouts:

```sh
python migration/v1.1/tests/climate_runtime_boundary_probe.py \
  --source-repo /path/to/v1.1-source-repository \
  --engine-repo /path/to/ale-engine
```

## Feasible next steps and limits

No scoring change is made. Exact behavior for arbitrary solver-controlled bash,
including reference-dependent output, is incompatible with keeping the
reference inaccessible to that code. Running `uv sync --frozen --dry-run` on
staged lock/project files can identify some malformed locks but does not
establish that the original command would install successfully or that a
custom wrapper will use `uv`; it should not be used as an unconditional score
gate. `uv run --frozen --no-sync` also does not supply the same lock check.

A narrower future compatibility mode could capture authenticated evidence
about source file types and availability, apply only to precisely identified
original launcher and runtime conditions, and test genuine `uv` behavior in a
separate process without reference access. It would still need to account for
solver-controlled bootstrap effects, environment, executable selection,
dependencies, symlinks, and the version of `uv`, and explicitly identify its
non-equivalent cases. End-to-end artifact collection and restore, plus original
and ALE positive/negative controls, are required before adopting such a gate.
