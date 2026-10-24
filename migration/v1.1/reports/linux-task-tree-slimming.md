# Linux shared VM task-tree slimming

The eight `linux-vm` tasks in the pinned inventory match the eight shared-image
task manifests. A text audit of their migrated small scripts, configurations
and scorers, plus their frozen v1.1 source files, found no direct reference to
any inventory task marked `docker`. The k8s setup rewrites a historical
`software_development/k8s_migration_1/base` launcher path to its own episode;
that path is not an inventory Docker task ID.

This does not prove dynamic dependencies are absent. In particular, the final
scene2 image's actual launcher has not been established; an older launcher can
use `/home/user/brain_science`, whereas a separately inspected integration image
used relative paths. Preserve that dependency until the candidate is checked.
In frozen commit `c53bb8d57a8cb456db207377a9901bcefb364ec1`,
`tasks/psychology_neuro/_shared/cognitive_science/neuro_common.py` defines the
raw bundle under `/home/user/brain_science/computer_use_benchmark_bundle` and
generates a launcher that executes its `run_scene.sh` directly. That path is
outside the `/media/user/data/agenthle` task tree and is not an inventory
Docker task directory, so this tree tool does not remove it. The frozen sync
also copies raw bundle outputs into references and positive fixtures: retaining
the entire raw bundle without content review could expose protected data.

The migrated `tasks/psychology_neuro/scene2_resample/setup/run.sh` instead
copies the scene2 task's own launcher and bundle to the episode, so its source
tree must be retained. `tests/scene2_frozen_launcher_probe.py` demonstrates
that a launcher with the frozen absolute path fails without the raw bundle;
`tests/scene2_relative_launcher_probe.py` demonstrates relative behavior with
controlled stubs. Both passed, but neither establishes the final candidate's
launcher bytes or a working GUI. Read the candidate's two small launcher files
and links before removing or relocating the raw bundle; use a reviewed minimal
bundle or verify a semantically equivalent relocation as appropriate.
The tasks also require shared runtimes outside the task tree, including
`/opt/ale-v11-verifier-deps`, `/opt/helm-3.14.0`, `/opt/cailian-road`,
`/opt/ale-cam`, `/opt/ale-kratos` and task-specific container images. See
[shared-vm-publication-audit.md](shared-vm-publication-audit.md).

The original candidate's slimming script has not been located, so its safety
and repeatability cannot be established from the recorded counts alone. The
replacement [`slim_linux_task_tree.py`](../runtime/slim_linux_task_tree.py)
is a conservative tool for a static, offline, disposable clone with no
concurrent changes to mounts or directories. It plans removal only for task
directories marked `docker` in the SHA-pinned inventory; unknown, Windows and
other tasks are retained. It lists any missing Linux VM task roots and refuses
to apply if any are missing. It also checks eight setup source directories used
by four retained tasks, and refuses to apply if one is missing or if any
checked `base`, `input`, or `software` component is a symbolic link. Such links
need manual review before pruning because their targets may be removed. This
checks only those directory paths, not their contents or dynamic dependencies.
The tool does not clean references, credentials, software or files elsewhere
in the image. Inner-support's setup now stages its twelve original input files
through ALE; the planner no longer requires its old image input directory, but
still conservatively retains the entire Linux VM task directory. The staged
setup has not yet been exercised on the final VM.

```sh
python3 migration/v1.1/runtime/slim_linux_task_tree.py \
  --inventory migration/v1.1/inventory.json --tree "$DISPOSABLE_TASK_TREE"
python3 migration/v1.1/tests/test_slim_linux_task_tree.py
```

The first command only prints a plan. For an inspected disposable clone, add
`--apply-disposable-tree "$DISPOSABLE_TASK_TREE"` with the exact absolute path
to apply. Domain and task-root symlinks, mount boundaries from Linux mountinfo,
special files and unavailable symlink-safe deletion cause refusal. Internal
symlinks in a removed task are removed as links, without following targets.
The tool checks mount boundaries before each deletion but cannot defend against
concurrent privileged changes. Tests use synthetic directories and mock mounts;
all nine synthetic cases passed, and no candidate image was modified. An apply
result is not evidence that dynamic dependencies, reference assets or credentials
are safe, and does not make the image ready for publication.
