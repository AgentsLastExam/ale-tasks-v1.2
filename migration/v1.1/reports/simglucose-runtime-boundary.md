# SimGlucose verifier runtime boundary

The v1.1 variant 0 launcher at commit `c53bb8d57a8cb456db207377a9901bcefb364ec1` copies the agent-writable `input/runtime_env/pyproject.toml` and `uv.lock` into its evaluation runtime and invokes `uv run --project` on the hidden evaluator. It does not use `--frozen`. The ALE separate verifier instead runs the evaluator using its image's prebuilt `/opt/simglucose-eval/.venv`; it builds that environment with `uv sync --frozen`. After a complete submission, ALE now attempts the two copies in the same order, so absent runtime files cause an infrastructure failure before the simulator runs. The copied files are not used to select dependencies.

The source manifest identifies both the initial agent files and verifier build files with the same SHA-256: `1f8647e9184e141a13a0c7426eabc63467c81f787e3eda9f143eabec534fc240` for the project and `a58bdb4485293d62cbc80223c0fa8a780ac4a5d6ea39fcc31cd37f8114c1101c` for the lock. The existing local asset copy matches these hashes. The historical 72-episode controller replay through the ALE verifier scored `0.48634211134211125`, matching the archived VM score; its solver and verifier image digests and validation ID are in `initial-codex-astra-high.md`. That is evidence for this unmodified run, not every runtime state. The ALE Dockerfiles pin uv 0.11.3 and install Python 3.11.15; the VM's actual uv and Python patch versions have not been independently established.

`verify/tests/test_runtime_boundary.py` runs the frozen original launcher and ALE artifact capture/restore and verifier entry point against synthetic inputs. For both a stub launcher and local real uv 0.13.1 with an offline, dependency-free project, all six cases passed: with both files present both entry points returned 0.5; deleting either file made both fail before scoring. Before the copy check, ALE instead returned 0.5 in both missing-file cases. The simulator and summary are synthetic, and this probe does not run the full locked simulator or establish behavior under uv 0.11.3. Previously completed real 72-episode replay provides the normal-runtime evidence above.

The copy check does not reproduce invalid or changed locks, resolution failures, interpreter selection, installed packages, launcher side effects or the original evaluation runtime state. Running a solver-controlled project, build backend or launcher in the verifier with the private reference mounted would also expose that reference. A faithful general solution requires a separate restricted execution boundary and explicit treatment of captured runtime state; its feasibility and behavior have not been established. A future runtime fix should compare the actual launcher and ALE under valid, changed, corrupt and absent manifests and locks while preserving reference isolation.

The same test now also invokes real local uv 0.13.1 offline through the frozen
launcher for a malformed lock and for a changed project requiring an unavailable
synthetic dependency. Both files are present and copy successfully in each
case; the original launch fails while the current ALE entry point uses its fixed
environment and the synthetic evaluator scores 0.5. These cases deliberately
mount no actual private data and do not establish behavior for a valid changed
project, available dependencies, a real simulation, or uv 0.11.3. The offline
dependency failure is conditional on the package being unavailable, so it cannot
justify rejecting every changed project or lock. There is no scoring modification
for these cases.
