# v1.1 migration

This work-in-progress branch in `AgentsLastExam/ale-tasks-152` carries the
migration snapshots through `ale-tasks-v2` commit `1ba25349a1e50c47640cf9ca33a0dc60005f4ba6`.
The target repository's existing demo Tasks are preserved. Prior validation
and queued runs refer to those original source commits and local assets;
check Task files and asset identities before applying their results to this
branch. Its in-progress entries are not yet qualified for merging.

`inventory.json` records the frozen v1.1 selection, the initially planned execution
substrate, source revisions, and available Codex / GPT-6 Astra high VM baselines.
The Docker list is a candidate list, not proof of equivalence. All three GPU tasks
are deferred. Status `in_progress` does not imply a Task is ready for publication.
Additional completed historical records and incomplete runs are documented in
[`reports/missing-astra-high-baselines-audit.md`](reports/missing-astra-high-baselines-audit.md).

Each migrated Task must preserve its visible problem, initial state, dependencies,
score gates and output semantics. Validate untouched and oracle episodes, compare
deterministic fixtures against the original evaluator, and run the same model and
reasoning level against the historical VM record. Compare critical operations,
artifacts, score, errors and timing; stochastic trajectories need not be identical.
Record task, input, image, harness and endpoint identities, and do not treat a single
matching score as proof of parity. The archived Codex fork and model catalog differ
from the current ALE Codex harness, so a comparison must disclose those differences.
The initial comparisons and their limitations are in
[`reports/initial-codex-astra-high.md`](reports/initial-codex-astra-high.md).
The optional `python3 migration/v1.1/audit_copied_scorers.py --source-repo <v1.1-git-checkout>` compares
same-task, same-name verifier scripts, four explicitly renamed scorers, three
task-local copies of a shared materials scorer, three scorers extracted from
their original task entrypoints, one inline contract check and the competitive
programming judge wrapper against the frozen source commit. On this revision
100 scripts match across 72 Docker Tasks: 99 are byte-identical and one has an
identical Python syntax tree (a trailing blank line differs). In three additional
Tasks, 37 extracted functions and constants match their original syntax trees.
The C. elegans contract check matches its original embedded script's syntax tree;
it is only part of that Task's evaluation. The competitive programming judge
wrapper matches byte-for-byte. The remaining CT geometry Task has no match under
these narrow rules. The audit does not establish equivalence of ALE orchestration
wrappers, extracted-scorer imports, assets, dependencies, other source files, or
runtime behavior.
The artifact contract has been simplified: Tasks declare only absolute paths or globs
in `artifacts`. All 119 active manifests pass schema validation and task-folder loading
against the consolidated engine worktree. This is source compatibility only, not a new
claim of task-score equivalence. Run-level `artifacts.collect` defaults to `"none"`;
use `--set 'artifacts.collect="host"'` for separate verifiers that need copied outputs.
The changes and validation limits are in
[`reports/simple-artifacts.md`](reports/simple-artifacts.md).

The earlier artifact-selection probes and their reports belong to the withdrawn PR
stack. The probes are archived in [`historical-artifact-probes/`](historical-artifact-probes/)
and are not current tests. Existing per-task reports remain revision-specific historical
evidence; their old field names and PR references do not describe today's task contract.

```sh
python migration/v1.1/tests/engine_manifest_compatibility.py \
  --engine-repo /path/to/ale-engine --list-rejected
```

The scope is the first (index 0) variant that ALE executes for each task; other
source-declared variants are out of scope. See
[`reports/variant-coverage.md`](reports/variant-coverage.md) for the release
variants found and the audit needed to confirm each selected variant.
The optional `tests/selected_prompt_probe.py` compares the rendered prompt for
all 119 selected Tasks with the original index-zero prompt using isolated
imports and a compatible local ALE engine. It checks documented path, screenshot
helper and formatting adaptations explicitly. This does not validate Task data,
scoring, images or agent outcomes; source-only scorer stubs never run scoring.
On 2026-10-20, ALE's static lint reported no findings for the 119 selected
Tasks in the asset-free committed snapshot
`00f9459a95cfbebba8ea092df73309ca987ea352`. The check ran in a temporary
memory filesystem with the v1.1 Python environment and local combined engine
snapshot `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`. That snapshot includes
unmerged engine changes; this result does not establish compatibility with ALE
main or validate builds, assets, scoring or episodes. A GitHub-hosted rerun
([run 39409607675](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39409607675))
found no static lint findings for all 119 selected Tasks at source commit
`e5b3f6f3a77f7c5dbb14a06cc785734c3a6730c4` with that same engine snapshot. Its
validation branch changes only CI. The run also repeated the 119 prompt
comparisons and source-scorer audit against release
`c53bb8d57a8cb456db207377a9901bcefb364ec1`. The original framework's lockfile
is not committed, so its hosted prompt environment resolved dependencies from
its project specification rather than a frozen lockfile. Scorer stubs and the
prompt normalization limitations described above still apply.

Twenty-two synthetic reconstruction, cache and migration-helper tests passed
in a separate hosted run
([run 39409920194](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39409920194))
against the same Task and engine commits. They do not download actual release
assets or establish that the real per-Task images build or run.

Five real Docker Tasks also completed untouched/oracle validation 0/1 on hosted
runners: American option pricing, A/B analysis, particle filtering, ranking and
Obermeyer ([run 39411675956](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39411675956)).
The run used Task snapshot `39ae81a6370fcc40684bc1a458e4c26bb818eed5`, engine
`4f646e21a0f71caa35ee4bc0db8faa4b990f8897`, and hash-checked files from the
individual private asset drafts. Each test copy reduced its declared CPU limit
from four to two to fit the runner; the host had 8 GiB of RAM. The workflow was
marked failed because its extra result assertion rejected the additional
`v1_1_score` key even though ALE reported 0/1; a separate uv binary probe also
failed as described below, and CFR had a real verifier failure. These results do
not replace validation with the original resource limits or a same-agent run.

A later real-asset hosted pilot tested the hash-checked uv release layer in cost
optimization, ETL and NHANES ([run 39413698434](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39413698434)).
All three completed untouched/oracle validation 0/1 using Task snapshot `604a083`
and engine `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`. Each test copy replaced
its uv asset with the exact release binary in a reusable Docker layer, and used
2 CPUs on an 8 GiB host. This is a scoring smoke test, not a same-agent episode
or validation at the declared resource limits.

A subsequent hosted uv-layer pilot completed 0/1 validation for Gillespie and
AGORA ([run 39415062042](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39415062042));
the clustered cyclic-code simulation was cancelled at the 90-minute job limit
without a validation report. It used Task snapshot
`ee8ec8f`, the same engine snapshot, and immutable private-draft assets with the
exact uv release built in the image. The test copy reduced CPU limits to two on
an 8 GiB host. A previous local, four-CPU simulation had spent approximately
80 minutes in the oracle phase, so the cancellation does not establish a task
failure. A longer hosted run of the current task image and all 25 files in asset
draft #29 completed untouched/oracle 0/1, including the complete 300,000-shot
simulation
([run 39427098661](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39427098661));
it used two CPUs and an 8 GiB host. Full-resource validation and new
same-agent comparisons remain.

Marketing segmentation, power-feeder reliability and Heisenberg also completed
real-asset Docker 0/1 validation on the hosted runner
([run 39415250261](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39415250261)).
The test used source `ee8ec8f` and engine `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`,
with the same reduced CPU and host memory limitations. Their reference-copying
oracles test the scorers; full-resource and same-agent validation remain.

The committed shared-uv images and replacement asset drafts #50–#55 for ZDOCK,
cost optimization, ETL, NHANES, AGORA and Gillespie each completed real-asset
untouched/oracle validation 0/1
([run 39428338211](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39428338211)).
The checks used Task source `22616a4`, engine `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`,
two CPUs and an 8 GiB host. Full-resource and fresh same-agent comparisons
remain; some oracles use reference-derived outputs and test scoring only.

A further hosted run completed real-asset 0/1 validation for privacy audit,
DiT, Kubernetes incident analysis, CT geometry, FluSight and phonon dispersion
([run 39416057992](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39416057992)).
It used Task source `4e13b57`, engine `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`,
and immutable task-scoped asset drafts. Test-only CPU limits were reduced from
four to two on an 8 GiB host. These checks do not establish full-resource
behavior or replace fresh same-agent comparisons.

A hosted run with Task source `4e13b57` and the same engine snapshot completed
real-asset 0/1 checks for Basel, employee agent, legal M&A and SSE trading
([run 39416869717](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39416869717)).
The historical `cp_test_gen_1` generator scored 0.7, matching its earlier VM
result; ALE marked the workflow failed because its oracle check requires 1.0.
These were 2-CPU checks on an 8-GiB host; repeated time-limited comparisons at
the declared resources and same-agent comparisons remain.

The historical SimGlucose controller scored 0.48634211134211125 across its
72-episode hosted Docker replay, exactly matching its recorded VM score
([run 39419076264](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39419076264)).
Untouched scored 0. The workflow reports failure because this historical
controller receives partial credit rather than the 1.0 required by ALE's oracle
check. The test used Task source `96587f7`, the same engine snapshot, two CPUs
and an 8-GiB host; a fresh same-agent comparison remains.

SUMO passed a real-asset untouched/oracle check of 0/1 using committed Task
source `79f9c93` and private asset draft #26
([run 39421945715](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39421945715)).
The test checked the generator's separately pinned transformed hash, used the
same engine snapshot and reduced the test CPU limit to two on an 8-GiB host.
Full-resource and fresh same-agent comparisons remain.

A TP53 pilot passed real-asset untouched/oracle 0/1 with the exact uv release
binary in a reusable image layer ([run 39423046216](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39423046216)).
It used source `d9d1d9b` with that Dockerfile change applied in the test copy,
100 files from draft #28, engine `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`,
two CPUs and an 8-GiB host. Committed Task source `28285c9` and replacement
asset draft #60 also passed 0/1 on the same class of runner
([run 39424317555](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39424317555)).
Full-resource and same-agent comparisons remain.

A hosted Chrome-layer probe compared 103 files and directories against the
previous staged Chrome tree, including contents, modes, ownership, file links,
xattrs and timestamps; they matched, and both passed an offline headless browser
smoke test ([run 39430841616](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39430841616)).
A TP53 test-only image using that Chrome layer and the six non-Chrome files from
asset draft #60 passed untouched/oracle 0/1 on a 2-CPU, 8-GiB host
([run 39431445423](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39431445423)).
FF5 and TP53 now build the hash-pinned Chrome package in the same reusable
layer; each omits 94 Chrome files, totaling 363,160,873 bytes, from task asset
staging. The committed FF5 image and private draft #63 passed 0/1 on the same
class of runner. The committed TP53 image and private draft #62 initially failed
at Ubuntu snapshot dependency installation, then passed 0/1 when the failed job
was retried ([run 39433545139](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39433545139));
the initial failure's cause is unknown. Full-resource and same-agent validation remain.

The committed CRF/SDTM image and private draft #64 passed real-asset 0/1 on a
2-CPU, 8-GiB hosted runner ([run 39435060508](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39435060508)).
All 11 assets were reconstructed from pinned sources and verified after a clean
pull. This is a scorer check; full-resource and same-agent validation remain.

The experimental arbitration source-built Python image passed a real-asset
untouched/oracle 0/1 check on the same class of runner
([run 39422249275](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39422249275)).
The test used Task snapshot `79f9c93`, engine `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`
and 17 files from draft #25, replacing the default Dockerfile only in the test
copy. Its oracle copies protected answers; the check does not establish Python
runtime or same-agent equivalence. A follow-up built both the default and
source-derived images and compared interpreter behavior
([run 39423510455](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39423510455)).
Both report Python 3.12.13, but the source build exposes `tkinter` where the VM
runtime does not, changes the Python prefix and search paths, and differs in
build options including shared-library support. That parity probe failed; the
default remains the VM-derived runtime and a fresh same-agent comparison remains.

Amber and EnergyPlus/MPC passed real-asset 0/1 Docker checks using Task source
`4cfe7d2`, the same engine snapshot and asset drafts #56 and #23 respectively
([run 39417485246](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39417485246)).
The runner used 2 CPUs and had 8 GiB of RAM. These scorer checks do not establish
full-resource or same-agent equivalence; the Amber oracle copies reference files.
The historical Amber trajectory and the limits of its reconstruction are
documented in [`reports/amber-historical-workflow-audit.md`](reports/amber-historical-workflow-audit.md).

HST and TMS completed real-asset 0/1 validation after including their generated
oracle fixtures ([run 39419368405](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39419368405)).
An earlier hosted batch omitted those fixtures and failed for that test setup
reason; causal inference and molecular plausibility passed in that batch
([run 39419076264](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39419076264)).
The TMS test used the checksum-pinned shared uv release layer; a later pilot
using the same layer completed 0/1 for causal inference and molecular
plausibility ([run 39419617975](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39419617975)).
These tests used Task source `96587f7`, engine `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`,
and 2 CPUs on an 8-GiB host; the uv-layer Dockerfile edits were test-only. The
three task materializers now omit the duplicate uv asset. Replacement private
asset drafts have matching remote Git objects and modes, and each passed 0/1
on the same class of hosted runner using committed Task source `c4c1cf0`
([run 39420592428](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39420592428)).
Full-resource tests and fresh same-agent comparisons remain.

On 2026-10-20, 16 artifact-selection Docker integration cases passed on a
GitHub-hosted runner ([run 39406511975](https://github.com/AgentsLastExam/ale/actions/runs/39406511975)).
The test commit `7d9881a660a885ab1fc129c3946b33908fcef382` contains engine
snapshot `4f646e21a0f71caa35ee4bc0db8faa4b990f8897` with only its CI workflow
changed to use a hosted runner. The cases exercise selected files and directory
trees, links, unreadable files, missing roots, and separate verification using
synthetic scaffolded Tasks. This tests the combined unmerged engine changes, not
the individual PR branches, original Task images, or full Task episodes. No
private Task assets or credentials were used by the hosted workflow.
Seventeen related Docker integration cases also passed against the newer
combined engine snapshot `1d37717cef8bea3409b78607ca4b9892a6e9a5b5`
([run 39454872985](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39454872985)).
These likewise used synthetic Tasks and do not replace local full-resource
validation or same-agent comparisons.

For selected artifacts whose entire root is removed, ALE PR
[#25](https://github.com/AgentsLastExam/ale/pull/25) proposes recording and
restoring the missing root so grading can proceed. Its unit tests and the
combined-snapshot hosted Docker cases pass; branch-specific Docker checks remain
pending. Local Sandbox capture and restore
comparisons with PR #25 matched the v1.1 zero score after deleting the root of
the causal, Gillespie, Heisenberg, limited-angle CT and power-feeder tasks;
the restore also removed a simulated stale verifier directory. The remaining
local task validations described below use earlier engine revisions.

For the six drafts using exclusions, ALE PR
[#27](https://github.com/AgentsLastExam/ale/pull/27) extends missing-root
capture to excluded artifacts, preserving the missing path for the scorer
instead of failing during collection. Its unit tests and the combined-snapshot
hosted shared and separate Docker cases pass; branch-specific integration is
pending. This change alone does not establish any Task's scorer or full runtime
parity.

The Linux VM `bpmn_supply_disruption_l3` draft opts into missing-root capture:
its original evaluator returns zero when the output directory is absent.
ALE PR [#30](https://github.com/AgentsLastExam/ale/pull/30), stacked on #29,
extends that opt-in to Linux VMs. Nine local comparisons using the original
entrypoint and scorer matched the live ALE verifier and captured evidence,
including missing outputs, a linked scored file and malformed outputs. The
local Sandbox substitute approximates QEMU's file enumeration; it does not
exercise the real QEMU provider. Private asset
[draft #104](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/104)
contains the four oracle files, whose hashes match the output retained by the
earlier QEMU 0/1 validation `validate-773dd06b`. An isolated clean pull of
revision `2168b533b23f12907c0cc19821ec590c1297cd80` matched all hashes and
non-executable bits; its test-only manifest omitted `artifact_allow_missing`
because the asset tool's engine did not support that field for VMs. This is an
asset transport check, not validation of the current VM, engine or manifest.
QEMU integration of the current changes and a fresh agent run remain pending.
VM path filtering is not enabled by this change.
The Linux VM `bpmn_category_governance_restructuring_l3` draft uses the same
opt-in. Four local source, verifier and capture comparisons cover missing and
partial output and the missing-scenario error, including their check order;
they do not exercise QEMU or the Flowable suite. The Linux VM OpenROAD draft
also uses this opt-in and checks references before returning zero for a missing
output, matching v1.1. Eight local source, verifier and capture comparisons
cover missing and partial output and reference errors, including their check
order; these use subprocess and Sandbox substitutes and do not run QEMU, the
OpenROAD flow, reseed scoring or a positive solution. The Linux VM Kubernetes
migration draft also opts in: six local comparisons of the pinned original
entrypoint and scorer match the verifier and captured evidence for missing or
invalid output and hard-gate reasons. Those comparisons do not run QEMU, Helm,
Terraform, a live cluster or a positive solution. All four VM Tasks require the
proposed engine change and fresh QEMU validation.

The power-feeder, TCGA-LUAD, yeast and SSE drafts also require ALE PR
[#26](https://github.com/AgentsLastExam/ale/pull/26), which can preserve a
selected file path's directory type without copying that directory's contents.
Its unit tests and the combined-snapshot hosted separate-verifier case pass;
branch-specific Docker integration remains pending.

The published Windows v1.1 qcow2 contains two NTFS data partitions on the
same disk: a 165 GiB system partition and a 12 GiB `E:` partition containing
the original staged task tree (2.8 GiB used). The image does not contain the
ALE guestd installation. A shared ALE-ready derivative therefore needs guestd
and desktop integration while retaining the second partition and required
Windows tools; the original disk is not directly usable by current ALE QEMU.
The derivative must also isolate encrypted evaluator references from the solver.
The first local probe uses an older guestd and cannot authenticate to newer ALE.
A separate candidate now carries the current guestd. It was flattened to a
standalone qcow2, passed `qemu-img check` and completed an Odoo SQL workflow
under QEMU. Some independent boots of this candidate have also exited before
guestd became ready; the intermittent startup problem is unresolved. A full
confidentiality audit, immutable publication and Task qualification remain.

A slim Linux VM candidate was flattened to a standalone qcow2, passed `qemu-img
check` and booted under QEMU. Four retained Tasks' setup stages, desktop capture,
required runtime files and the preloaded OpenROAD container were checked; the
checks also found no retained `reference.7z` archives. A further read-only scan
found precisely the eight intended task directories in its data tree and no
reference archives or ground-truth names there. It still carries some software
environments associated with Docker-migrated tasks; their dependencies on the
retained VM tasks have not been fully audited. The Windows candidate's data disk
retains additional task and demo trees; its user SSH directory is empty, while
other application configuration has not been fully reviewed. These are targeted
checks, not complete confidentiality audits. Immutable publication and full
per-Task qualification remain pending.

For shared-verifier Tasks with large outputs, ALE PR
[#34](https://github.com/AgentsLastExam/ale/pull/34) lets `ale validate` honor
`artifacts.collect = "none"`, as `ale run` already does. This avoids copying
multi-gigabyte annual-report PDFs to the host for score-only validation; the
shared verifier still reads the guest's outputs. GitHub CI lint and unit tests
pass. Two Docker integration cases also passed on a GitHub-hosted runner
([run 39408322025](https://github.com/AgentsLastExam/ale/actions/runs/39408322025))
with both `host` and `none` policies, producing the expected untouched/oracle
scores and retention behavior. The hosted test commit
`452c16b3a91a274778ccb975f7beb89c97e9564f` contains the exact PR code at
`2c85bf02f7ad8ba198081958dee84f73cd2b75e9` with only a temporary hosted CI
workflow changed. The first hosted run failed before scoring because its network
helper image was missing; the passing run built that helper. These checks use a
small synthetic Task, not the finance PDFs. This policy does not retain output
snapshots for comparison and cannot transfer outputs to a separate verifier, so
evidence-preserving parity validation remains outstanding.

The VM drafts use explicit unpublished image references:
`ghcr.io/agentslastexam/ale-v11-windows-shared:pending` and
`ghcr.io/agentslastexam/ale-v11-linux-shared:pending`. Local qualification uses
a separately staged Task with its own candidate disk; these placeholders must be
replaced by published immutable images before Tasks can run from a clean checkout.
The offline, disposable-clone Linux task-tree slimming tool and its limits are
documented in [the Linux slimming audit](reports/linux-task-tree-slimming.md).
Its tests use synthetic directories; it has not qualified a shared image.
An isolated tmpfs Docker experiment and the remaining BuildKit limitations are
recorded in [the temporary storage report](reports/tmpfs-docker-experiment.md).

The original Linux path `/media/user/data/agenthle/...` is rejected by current ALE
instruction validation. The migrated Docker tasks use literal paths in `/home/user/`;
their instructions are intended to preserve the archived prompts. Their Task-local image,
verifier and oracle assets are separately managed by the ALE asset contract. A clean
source checkout alone is not runnable until those assets are published and pulled.

For the Obermeyer, cost-optimization, NHANES, ETL and synthetic-causal Tasks,
the index-zero v1.1 `load()` descriptions match their migrated instructions after
path relocation; Obermeyer also omits one trailing blank line. The synthetic
check stubbed the unavailable v1.1 harness and scorer imports to load its prompt.
These comparisons do not verify the other Tasks or their staged auxiliary prompts.

For 48 earlier Task checks, the rendered
ALE instructions match the original index-zero prompts after task-root
relocation and the following documented adjustments. Amber and power-feeder
differ in trailing newlines; Amber's ALE template parameters are rendered for
comparison. The clustered-cyclic task replaces its relative runtime command with
an absolute task path because ALE's Codex harness starts in the home directory;
this changes the command's behavior when run outside the task root. Its rebuilt
`task_description.txt` also uses the relocated instruction. The CT geometry prompt
similarly uses an absolute Python path and explicitly changes to the task root
in its example command. Same-agent parity for these changes still needs assessment.
The aerospace, DiT, CT geometry and clustered-cyclic prompts load with scorer or
circuit stubs for missing SciPy, PyTorch, scikit-image or stim dependencies; the
stubs are not used for scoring. This does not check image contents or agent
behavior. The probe runs in the v1.1 Python environment with
`ALE_V11_SOURCE_REPO` and `ALE_V11_ENGINE_REPO` pointing to the frozen source
and compatible engine.

All 78 Docker candidates now have a task-local `image/materialize_assets.py` and
an asset source manifest. These include experimental drafts and are not evidence
that every task can be independently built or that its scoring matches the VM.
The GLM task names its release inventory `release-file-sha256.json` and pins its
other sources in the materializer; the remaining tasks use `asset-sources.json`.
The Chisel default Dockerfile reconstructs its pinned public toolchain at build
time. The music project has a draft source-built image and verifier; its default
images still use earlier VM-derived assets. The mask mandate default image builds
its pinned R dependencies from public sources and stages only task-specific input,
verifier and fixture assets; its hosted build and numerical replay passed, while
full-resource validation and a fresh same-agent comparison remain pending.
The yeast colony detection and cell translocation default Dockerfiles build
CellProfiler from pinned public archives and need only their own release and
private verifier assets.
Full-resource and fresh-agent equivalence checks are still pending.
MARC and arbitration fees also have draft `Dockerfile.source` recipes that
compile the official Python 3.12.13 release without the VM-derived runtime
archive. MARC has both solver and verifier source recipes. Their materializers'
`--source-runtime` option stages the other assets. The arbitration source build
passed the limited scoring probe but differed from the original Python runtime,
as described above; the MARC source build remains unqualified. The default
recipes retain the original runtime. MARC and arbitration default images install
it from the hash-pinned archive during image build, avoiding staged duplicate
library trees while preserving the original files and interpreter behavior
checked below.
The reconstruction entry point is:

```bash
uv run --no-project --with py7zr==1.0.0 python \
  tasks/<domain>/<task>/image/materialize_assets.py
```

These scripts require `gcloud` with access to the recorded Google Cloud objects and
network access to any other recorded sources. Some also need
`ALE_REFERENCE_ARCHIVE_PASSWORD` for the release's encrypted references; supply it
through the environment without placing it in source control. Scripts refuse to
overwrite existing asset roots: use a clean checkout for reconstruction. This is a
local reconstruction workflow, not publication; protected verifier and oracle assets
must remain separate from agent-visible image assets. Before release, checkpoint and
publish the resulting task assets to the private ALE assets dataset, and qualify the
source commit paired with an immutable asset revision.
The task-scoped private asset drafts and their immutable revisions are tracked in
[`reports/private-asset-drafts.md`](reports/private-asset-drafts.md); draft
publication does not imply Task qualification.

For large Tasks, put the source staging tree, temporary files, caches and run
records on a filesystem with enough space. Setting `TMPDIR` alone is insufficient:
some materializers create their temporary directories beside the Task. For example,
from a clean committed checkout, set `MIGRATION_DISK` to an existing private working
directory on that filesystem and `TASK_ID` to a migrated Task path, then run:

```bash
set -euo pipefail
umask 077
TASK_SCRATCH=$(mktemp -d "$MIGRATION_DISK/ale-task.XXXXXXXX")
SOURCE_COMMIT=$(git rev-parse HEAD)
mkdir -p "$TASK_SCRATCH"/{src,tmp,runs,cache/uv,cache/pip,cache/hf,cache/ale}
printf '%s\n' "$SOURCE_COMMIT" > "$TASK_SCRATCH/source-commit"
git archive "$SOURCE_COMMIT" | tar -x -C "$TASK_SCRATCH/src"
export TMPDIR="$TASK_SCRATCH/tmp"
export UV_CACHE_DIR="$TASK_SCRATCH/cache/uv" PIP_CACHE_DIR="$TASK_SCRATCH/cache/pip"
export HF_HUB_CACHE="$TASK_SCRATCH/cache/hf" ALE_CACHE_DIR="$TASK_SCRATCH/cache/ale"
cd "$TASK_SCRATCH/src"
uv run --no-project --with py7zr==1.0.0 python \
  "tasks/$TASK_ID/image/materialize_assets.py"
```

This stages tracked files from the recorded commit, not uncommitted edits or
previously materialized assets. Pass `--runs-dir "$TASK_SCRATCH/runs"` to ALE
validation and check `docker info --format '{{.DockerRootDir}}'` separately:
Docker image layers and build cache use the daemon's storage, not `TMPDIR`.
The cache may be shared only where appropriate, and Task-specific options and
credentials still apply. Keep protected references private, retain evidence
needed for qualification, and clean up only Task-owned staging and cache after
they are no longer needed.

The 2D-building solver and verifier, EnergyPlus MPC, and three QE/BerkeleyGW
task Dockerfiles now mount their installation archives during the build rather
than retaining an archive layer in each image. The 2D-building materializer also
hard-links the verified Blender archive between solver and verifier assets when
possible; treat those staged files as immutable. Their install commands are
otherwise unchanged, but clean rebuilds and task-level parity checks of this
revision remain pending; earlier validation results refer to the previous
Dockerfiles. Existing images and build caches do not shrink automatically.

All 78 v1.1 Dockerfiles use `COPY --chown=user:user`; 74 also run a recursive
`chown -R user:user`. The recursive operation can duplicate copied filesystem
data in an image layer and make builds substantially slower. Some Tasks also
create or install files after copying, so this count is an audit lead, not proof
that a blanket removal is safe. For each candidate, compare the resulting file
owners, permissions, links and Task behavior before using a more selective
ownership change. A real-asset WGS comparison matched all 11 task filesystem
paths and file hashes, but both images occupied exactly 2,914,337,504 bytes on
the hosted builder; no WGS change was adopted
([run 39448045002](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39448045002)).
That probe deliberately failed its size-saving assertion and did not run its
subsequent scoring step. Results may differ with another builder. The
paper-reproduction draft now changes only the directories
created outside `COPY` and checks ownership of the resulting tree. Its previous
image build timed out under high host I/O load, and the revised recipe still
needs a clean build and comparison of file metadata and scoring. A synthetic
Docker comparison found that recursive ownership changes broke hard links and
changed directory link counts under the local overlay filesystem. The pulled
paper image assets contain no internal hard-link groups, but the actual images
and scorer still require comparison. A second synthetic comparison on a
GitHub-hosted Docker runner
([job 118583827154](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39409607675/job/118583827154))
reported the same 111,981,300-byte image size for both variants while the
recursive change split a two-link file into separate links and changed a directory
link count. The sample does not establish the space effect on any real Task.
No cross-Task ownership change has yet been validated.

The MERFISH and FDS images mount pinned CPython archives during the build,
and the prostate IMRT draft mounts its checksum-pinned matRad download from a
separate build stage. This avoids copying installer archives into final image
layers. MERFISH still requires clean reconstruction and validation of its current
recipe. FDS now fetches its verified public distribution in an intermediate
stage; its current recipe and private task assets passed the hosted checks below.

Known migration issues under investigation:

- SSE northbound research now captures the scored answer and the solver-side
  document manifest as run evidence. Twelve local comparisons using the v1.1
  entrypoint and ALE's shared-verifier capture match scores or error types for
  full, partial, missing, invalid, directory and linked inputs. Other outputs
  are not retained. This requires ALE PRs #15, #25 and #26. Full container
  validation of this revision is pending; earlier validation and fresh-agent
  comparison used the previous manifest. With `ALE_V11_SOURCE_REPO` set to
  the frozen release checkout, run the probe from the engine checkout:
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/sse_capture_probe.py`.

- Basel operational risk now selects its three scored output files, and its
  wrapper returns zero for a missing reference path as the original evaluator
  does. Ten local comparisons using the original entrypoint and scorer match
  for valid, missing, invalid and linked outputs and references. This Task uses
  a shared verifier; selected artifacts are retained as run evidence and other
  outputs are not retained. File selection requires ALE PR #15 and root
  deletion requires PR #25. Full container validation of this revision is
  pending; the earlier validations and fresh-agent comparison below used the
  previous wrapper and manifest. With `ALE_V11_SOURCE_REPO` set to the frozen
  release checkout, run the probe from the engine checkout:
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/basel_capture_probe.py`.

- Yeast colony detection selects its two scored output files and preserves a
  selected path that is a directory. Its wrapper now reproduces the original
  evaluator's errors when its controlled reference is missing or a selected
  file cannot be read, instead of converting these failures into a zero score.
  It also preserves newline bytes in CSV headers; universal newline conversion
  produced a different score on a synthetic case. Fifteen local source-entrypoint
  comparisons cover successful and incorrect results, missing paths, invalid
  text, directories and symlinks, including separate-verifier restoration. One
  comparison uses the 73-row, hash-checked release reference as an oracle and
  scores 1 in both versions; it is not an independent solution.
  The local comparison used cached NumPy 2.5.4;
  the verifier image pins 2.4.4. Other outputs are not retained. This requires
  ALE PRs #15, #25 and #26. A full container validation of the revised manifest
  and wrapper is pending. Run the probe with the frozen release checkout in
  `ALE_V11_SOURCE_REPO` from an engine environment containing NumPy. Set
  `ALE_YEAST_REFERENCE_CSV` to the release reference to include the oracle case:
  `uv run --with numpy python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/yeast_capture_probe.py`.

- AGORA governance classification now selects its single scored JSON file
  relative to the task root instead of collecting the entire output directory.
  Ten local comparisons of the original entrypoint against ALE capture,
  separate-verifier restoration and scoring matched for valid, partial, missing,
  invalid and linked outputs. Unselected outputs are not retained as artifacts.
  File selection requires ALE PR #15 and root deletion requires PR #25. A full
  container validation of this artifact-selection revision remains pending;
  earlier validations and the fresh agent comparison below used the previous
  manifest. Its materializer now downloads release objects serially to limit
  I/O concurrency; that revision also needs a clean rebuild. Run the probe from
  the engine checkout with `ALE_V11_SOURCE_REPO`
  set to the frozen release checkout: `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/agora_capture_probe.py`.
  The old local oracle file differs from the current scorer-derived probe;
  reconstruct the probe from the pinned references instead of publishing it.

- Molecular structure scoring now copies the submitted output, reference and
  every solver-side `.xyz` input before calling the original scorer, as the
  v1.1 evaluator does. The previous wrapper could score 1 when an extra `.xyz`
  entry was an unreadable directory; v1.1 scores 0. Ten local comparisons of
  the original entrypoint and ALE wrapper match for valid, partial, missing,
  linked and invalid inputs. The Task selects only the scored output relative
  to its root; other output is not saved as artifacts. File selection requires
  ALE PR #15 and root deletion requires PR #25. Full container validation of
  this revision and a fresh agent comparison remain pending. Its materializer
  now downloads release objects serially to limit I/O concurrency; a clean
  reconstruction of that change is also pending. Repeat the local
  probe from the engine checkout with `ALE_V11_SOURCE_REPO` set to the frozen
  release checkout: `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/molecular_capture_probe.py`.

- The 10 kV feeder task now selects its output and the five input files used
  for the original integrity diagnostics from the task root. Eight local
  comparisons matched the v1.1 entrypoint's score or evaluator error and,
  where available, its diagnostic reason and issues. In particular, the
  original scorer reports missing or modified inputs but can still award 1.
  A further local check using PR #26 matched the original evaluator error when
  an input file was replaced by a directory; without that engine change, the
  directory is omitted and the migrated scorer can still award 1.
  These checks used ALE capture and restore with a local Sandbox substitute;
  full separate-container validation is pending. The old engine revisions used
  for the earlier validations need PRs #15, #25 and #26 for the current Task;
  selection omits unselected artifacts and special files.

- Limited-angle CT now selects the reconstruction file from the task root,
  letting a missing output directory reach the separate verifier without
  capturing the agent's runtime environment. Six local comparisons with the
  v1.1 entrypoint matched for identical, near, poor, missing and invalid
  reconstructions and a missing reference. These used ALE capture and restore
  with a local Sandbox substitute and NumPy 2.5.4 / SciPy 1.18.1, rather than
  the verifier image's NumPy 2.2.6 / SciPy 1.15.3. Full container validation of
  this revision remains pending. File selection requires ALE PR #15 and does
  not retain unselected output; a missing selected root requires PR #25.

- Heisenberg exact diagonalization now selects the four scored output files
  from the task root, returns zero for missing references or scorer errors,
  and allows the verification metadata to be absent, as v1.1 does. Nine local
  comparisons against the original entrypoint matched, including a missing
  metadata file scoring 1 and an invalid Tier 3 result scoring 2/3. They used
  ALE capture and restore with a local Sandbox substitute. Full container
  validation of this change is pending; file selection requires ALE PR #15
  and does not retain unselected output. A missing selected root requires
  PR #25.

- Synthetic causality and the Gillespie network task now select their scored
  files from the task root, so deleting the output directory reaches grading
  without capturing runtime caches. Gillespie also returns zero for missing
  hidden references, as its v1.1 entrypoint does. Thirteen local comparisons
  against those entrypoints matched for positive, missing and malformed inputs,
  including a 0.99 Gillespie partial score. These checks used ALE capture and
  restore with a local Sandbox substitute; full container validation of the
  updated Tasks remains pending. File selection requires ALE PR #15 and does
  not retain unselected output. A missing selected root requires PR #25.
  An additional nine-case Gillespie comparison uses pinned reference hashes
  and regenerates its synthetic oracle directly from the current materializer.
  The two unpinned oracle files in the older local staging area differed from
  that generated probe, so they must not be treated as published source assets.

- Particle filtering, CFR equilibrium and the ETL warehouse task now select
  the files used by the scorer from the task root. Particle filtering lets the
  original scorer handle missing references, which produce zero. Sixteen local
  comparisons with the v1.1 entrypoints matched for valid, missing and invalid
  output, including the particle task's 0.5 partial score and missing
  references. ETL comparisons included ALE capture and restore into a local
  Sandbox substitute; the others use shared verification. Full container
  validation of these changes is pending. File selection requires ALE PR #15
  and does not save unselected output; a missing selected root requires PR #25.

- American option pricing, A/B analysis and audience segmentation now select
  their score-relevant files from the task root, allowing a missing output
  directory to reach grading. The American option wrapper also passes missing
  reference files to the original scorer, which returns zero. In 17 local
  comparisons against the original entrypoints, positive, partial, invalid,
  missing-output and missing-reference cases matched; A/B missing or invalid
  individual deliverables retained their 0.8 score. The A/B missing-input
  case also matched. These used a local Sandbox substitute and did not rerun
  full container validation. Selection needs ALE PR #15; a missing selected
  root requires PR #25. Unselected output files are not saved as artifacts;
  the option task additionally saves `option_solver.py` when present.
  Twelve further American option comparisons exercise ALE capture and the
  unchanged scorer with hash-pinned reference outputs: positive, 0.5 partial,
  invalid, missing, linked and directory cases matched the original score or
  evaluator error. Preserving selected directories requires ALE PR #26;
  these checks simulate capture and restore into a local Sandbox. The Task
  currently uses shared verification, which scores the live solver files;
  the probe does not demonstrate an incorrect live Docker score. This revision
  still needs full container validation. The local probe uses
  NumPy 2.5.4, not the image's pinned 1.26.4, and the copied reference tests
  scoring rather than independent solver feasibility. With materialized assets,
  set `ALE_V11_SOURCE_REPO` to the frozen v1.1 source and run
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/american_option_capture_probe.py`
  from an engine checkout with NumPy available.
  Ten additional A/B comparisons run its original evaluator against the live
  output and compare a simulated ALE capture/restore retaining the live inputs.
  With PR #26, scores match for reference, partial, missing, linked, directory,
  and deleted historical-input cases; without it, a directory at a selected output path could
  be lost and the restored score differ. The Task uses shared verification,
  so these checks do not demonstrate a different live Docker score. Its
  reference-copying oracle does not establish independent solver feasibility;
  full container validation remains pending. With materialized assets, set
  `ALE_V11_SOURCE_REPO` and run `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/ab_test_capture_probe.py`
  from the engine checkout.

- Arbitration fees and MARC collect output relative to the task root, so a
  missing output directory reaches grading. MARC checks for a missing submission
  before checking its evaluator, matching the v1.1 entrypoint. Legal selects its
  output file and requires ALE PR #15; five local comparisons matched its
  original evaluator. MARC now selects only `output/submission`,
  whether it is a directory or a regular file, and requires ALE PRs #24, #25,
  #28 and #33. Twelve local comparisons against the original MARC entrypoint
  matched scores or evaluator errors, including 1.0 and 0.9 results, unrelated
  broken links and FIFOs, a linked submission directory, a file submission and
  a missing evaluator. The probe checks 43 pinned asset hashes and used a local
  Sandbox substitute and Python 3.12.15 rather than a VM. It does not retain
  unrelated output. Links or special files inside the submitted directory can
  still fail capture; a clean Docker validation and same-agent comparison of
  this revision remain pending. With `ALE_V11_SOURCE_REPO` and
  `ALE_MARC_ASSET_TASK` set, run `migration/v1.1/historical-artifact-probes/marc_capture_probe.py`
  from the engine checkout.

- Mask mandate analysis now selects the result relative to the task root and
  restores the documented `software/Rscript` link in the default Dockerfile.
  Local capture/restore comparisons matched the v1.1 evaluator for positive,
  one-key-wrong, missing and invalid results (1, 5/6, 0, 0), and for a missing
  reference (0). This is not full container validation. File selection requires
  ALE PR #15, and a missing selected root requires PR #25. An
  experimental task-local source build pins the original R package versions
  and permits reuse of checked source archives without the VM runtime; see
  its `image/README.source.md`. It has not yet been built or compared with the
  original numerical workflow.

- Phonon dispersion selects its five submitted files relative to the task
  root, allowing a missing output directory to reach scoring. Local
  capture/restore comparisons with the v1.1 entrypoint matched on positive,
  missing, invalid and simulated scorer-failure cases (1/0/0/0/0). This is
  not a full container validation; file selection requires ALE PR #15 and a
  missing selected root requires PR #25.

- TCGA BRCA and TCGA LUAD now select their required outputs relative to the
  task root. Local capture/restore comparisons against the v1.1 entrypoints
  matched positive submissions, missing output directories, invalid plots and
  missing references. The BRCA evaluator returns zero for a missing reference;
  LUAD raises an evaluator error when outputs are present, and the wrapper now
  preserves that distinction. In a local environment without Pillow the LUAD
  positive fixture scored 0.9975 because the original scorer lowers its PNG
  quality score; with Pillow 12.3.0 it scored 1.0. The ALE base image declares
  Pillow 11.3.0, but a new full container validation is still pending. File
  selection requires ALE PR #15. With PR #26 and the LUAD opt-in, two local
  comparisons also preserve the original evaluator error for a required output
  replaced by a directory. Root deletion requires PR #25; these engine changes
  still need full container validation.

- SAP and NHANES now capture their output relative to the task root, so
  deleting the output directory reaches the original scoring logic. Local
  capture/restore comparisons with the v1.1 entrypoints matched positive,
  missing and invalid submissions, and missing reference behavior. SAP's
  malformed reference and NHANES' malformed numeric values also preserve the
  original evaluator errors. This used a local Sandbox substitute, not full
  container validation. SAP now selects top-level regular output files with
  [ALE PR #28](https://github.com/AgentsLastExam/ale/pull/28); NHANES selects
  exact files and requires ALE PR #15. Handling removal of the entire task root
  requires ALE PR #25.

- SAP's verifier now reproduces the original evaluator's splitting and
  stripping of output filenames before reading them. Thirteen local comparisons
  using the frozen evaluator and ALE capture/restore matched full, partial,
  missing, linked, invalid and unusual-filename cases, including missing roots
  and references. Unscored nested files, links and special files are not
  collected. These checks use a local Sandbox test double and require ALE
  PRs #25 and #28. An unreadable selected
  regular file still fails capture, while the v1.1 evaluator returns zero.
  With
  `ALE_V11_SOURCE_REPO` set to the frozen release checkout, run
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/sap_capture_probe.py`
  from the engine checkout. Full validation of this revision and a fresh
  same-agent comparison remain pending.

- Kubernetes incident analysis and Obermeyer cohort bias now snapshot only the
  evaluator's required output and solver-side input files from the shared task
  root. A missing selected file reaches the verifier as missing rather than
  failing capture before scoring. Against the original evaluators and local
  positive fixtures, scores matched for normal, missing and modified inputs,
  missing outputs, an optional missing report, and deletion of the entire task
  root; the missing-input evaluator error was also preserved. This exercised
  ALE's capture/restore using a local Sandbox substitute, not full container
  validation. Selected files and missing roots require ALE PRs #15 and #25.

- Recommender, ranking and C. elegans now select evaluator inputs and outputs
  relative to the task root, so deleting an input or output directory
  does not by itself prevent the verifier from returning the original score.
  Local capture/restore comparisons against the v1.1 evaluator matched on the
  recommender's positive, missing and modified input, and missing output cases;
  on ranking's missing candidate and missing input directory; and on synthetic
  C. elegans scoring and missing input, output and runtime-lock cases. These
  are not full container validations. File selection requires ALE PR #15.

- NSCLC radiomics and WSI center-point selection now capture their respective
  output files relative to the task root. Against the v1.1 evaluator, local
  capture/restore comparisons matched for a positive fixture (1.0), a deleted
  output directory (0.0), and invalid output (0.0) for each task. These used a
  local Sandbox substitute; full container revalidation is pending. ALE PR #25
  allows a missing selected root to reach the verifier; file selection also
  requires ALE PR #15.

- Paper reproduction now captures its result relative to the task root and
  returns zero for missing or empty results before reading the hidden reference,
  matching the v1.1 evaluation order. Local capture/restore comparisons matched
  the original evaluator on positive, missing, empty and invalid outputs, and
  on missing-reference cases. Dataset probes were disabled in that comparison;
  this is not a full container validation. ALE PR #25 allows a missing selected
  root to reach the verifier; file selection also requires ALE PR #15.

- WGS artifact selection now starts at the task root so a missing output
  directory reaches the verifier. Local capture/restore and original-evaluator
  comparisons matched for missing output (0), partial QC output (0.3), and
  missing or invalid QC inputs (0.2). These fixtures omit the VCF scoring stage;
  full container revalidation remains pending. ALE PR #25 allows a missing
  selected root to reach the verifier; file selection also requires ALE PR #15.

- Prostate IMRT selection now starts at the task root. Its verifier follows
  the original entrypoint's missing-output, scorer-exit, score-file and
  70-point gate handling, and lets the unchanged scorer handle its reference
  files. Seven local capture/restore comparisons matched the original entrypoint
  using simulated scorer responses. The full DICOM and Octave scorer was not
  rerun after this change; the previous container validation predates it.

- The LTMLE verifier now receives the solver's entire post-agent input tree,
  along with its required output files. The original hidden rerun copies the
  input tree and checks hashes of 92 released inputs; a frozen verifier copy
  would ignore changed inputs and omit files added by the agent. Direct calls
  to both versions of the original contract check agreed before and after an
  ALE capture/restore, and on modified or missing checked inputs. The snapshot
  retained an agent-added input and omitted an unselected output. This needs
  ALE's selected-artifact changes in PRs #15, #24, #25 and #26. The verifier's
  early gates now follow the original order: missing candidate paths return zero
  before parsing the contract, scripts and summary are read before later gates,
  and failed public raw validation stops before summary comparison. Fifteen local
  capture/restore comparisons matched the frozen evaluator on missing roots,
  malformed contracts, missing references, empty or invalid files, directory
  paths and rejected public checks. Public-check responses were stubbed; the
  hidden rerun, Judge, and separate-container validation were not part of that
  probe; the later isolated hidden rerun is described below. Run
  `migration/v1.1/historical-artifact-probes/ltmle_gate_capture_probe.py` from the engine checkout
  with `ALE_V11_SOURCE_REPO` pointing to the frozen release.

- Cell tracking and MERFISH now capture the solver's current `t000.tif` and
  `codebook.json`, respectively, with their required outputs. The original
  evaluators read these solver-side inputs after the agent runs; using immutable
  verifier copies could produce different scores if an agent changed or removed
  them. Direct calls to the original evaluators and the migrated wrappers agreed
  for the existing positive fixtures, modified inputs, and missing inputs (1/0/0
  for each). An ALE artifact capture/restore test covered present and missing
  inputs and excluded unselected files. The MERFISH oracle was regenerated from
  the image-side codebook and all four output hashes matched. These tests use
  local assets; full separate-container validation and fresh agent comparisons
  remain pending. File selection requires ALE PR #15; ALE PR #25 allows a missing
  selected root to reach the verifier.

- `blender_character_reconstruction_from_multiview_01` stages the original
  five input views and uses the original Blender rendering script. Twelve
  numerical scoring functions are AST-identical to the release. Its reference
  Blender scene, OBJ, GLB and report scored 0.9998492667446177 in an ALE/QEMU
  episode and untouched scored 0 (`validate-e81ccec7`). The source task card
  reports 0.9999592870260285 for its reviewed positive fixture; the small
  difference has not been isolated to a rendering/runtime change. ALE's strict
  full-score oracle validation reports failure on 0.999849, as it requires 1.
  A fresh ALE/QEMU Codex/Astra-high run scored 0.2668862019609471, compared
  with the archived VM's 0.2669851185660964. Both agents used Blender 5.0.1,
  generated the four required artifacts, verified exports and inspected five
  rendered views; their reconstructed meshes differ, and only the new final
  artifacts were retained. The archived rendered views are available for
  comparison. This single run used a local unpublished VM candidate and
  test-only provider workarounds, with unsynchronized assets; it is not a
  reportable result or proof of general equivalence. Private asset
  [draft #128](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/128)
  contains the protected reference and a reference-derived diagnostic oracle;
  both archives were checked after a fixed-revision pull. The verifier's Python
  runtime archive is missing from this partial draft, so it is not runnable on
  its own. Candidate [draft #130](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/130)
  adds a Python runtime archive; a fixed-revision ALE pull matched all three
  asset sizes, hashes and executable bits and reported clean. Its files match
  nine hash-checked wheels, but neither the original scorer's package versions
  nor the dirty historical QEMU assets establish that this is the same runtime.
  The oracle copies references. A published shared image and Windows validation
  with this candidate remain pending.

- `skeletal_animation_reproduction` drafts the singing-character variant, the
  only one found in the published v1.1 data and Windows image; four additional
  variants are declared in source but their inputs are not present there. The
  original local metrics, Blender renderer and remote rendering wrapper are
  byte-identical; the verifier expects NumPy, Pillow and Windows FFmpeg 8.1
  runtime assets. An untouched standalone QEMU episode scored 0
  (`skeletal-untouched-2`). A reference-FBX diagnostic imported and saved the
  scene, but the guest became unreachable during Blender verification after ten
  minutes (`skeletal-reference-probe-1`), so it produced no score and is not a
  valid positive oracle. The original visual Judge
  uses three separate binary questions and falls back to the machine-score mean
  if no Judge is configured or its call fails. The migrated verifier now uses
  the same machine-score mean when ALE has no LLM Judge or API key, or when a
  visual Judge call fails. Since a failed ALE Judge makes its record terminal,
  the fallback uses a fresh verification record with a diagnostic indicating the
  fallback. Local tests cover failure on each of the three questions using the
  real ALE verification SDK and a fake provider; they do not test a real model
  or Windows. The visual questions request a YES/NO choice without conflicting
  with ALE's structured JSON response.
  Private asset [draft #123](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/123)
  at `416c47b0633490e4e4df11337715d45ded87a453` is partial: its verifier
  archive's 11 members and diagnostic oracle's two members match the original
  protected reference by size and SHA-256. The draft also contains a Python
  package ZIP rebuilt from hash-pinned Windows wheels and the official FFmpeg
  8.1 archive. All four assets passed a fixed-revision clean-pull hash and
  executable-bit check. The rebuilt runtime is not proven to match the original
  versions and has not been tested in Windows; see the
  [runtime audit](reports/skeletal-runtime-assets-audit.md). A fresh agent
  comparison and a verified positive oracle remain pending. Setup now requires
  the seven recorded input and launcher paths and the Blender executable to be
  files, rather than accepting directories at those paths. The seven paths
  match a historical guest file listing; this static check does not verify the
  final shared image or execute setup on Windows.

- `odoo` is a Windows VM draft for the selected `odoo_compact` variant. The
  original setup and SQL evaluator functions are AST-identical, including the
  25 equally weighted checks. Full QEMU runs scored 0 untouched and 0.92 after
  replaying the historical agent's business scripts, matching its recorded
  0.92 VM score. The replay passes 23/25 checks and is a partial-credit
  diagnostic, not a full-score oracle or a fresh agent episode. The VM lacks
  the stated `AgentService` template, as it did in the historical run, and
  the replay initializes the variant database itself. Optional screenshot
  judgments, which do not affect the original score, are not reproduced in
  the draft report. A modified workflow passed all 25 checks (1.0) on the
  standalone image using normal Odoo operations (`odoo-full-standalone-4`).
  The staged oracle passed end-to-end `ale validate` with untouched/oracle 0/1
  (`validate-133dd144`). Its eight referenced scripts are staged in private
  [draft #98](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/98)
  at `d67b49dd6a1f25e2ff417be46f288285ff9cefb7`; all eight contents and
  executable-bit metadata match the earlier local assets after a clean pull.
  Solver input and Odoo software remain on the shared VM. A fresh agent
  comparison and the final shared image remain pending.
  See `reports/initial-codex-astra-high.md` for the comparison and limitations.

- `mota_exploration` is a Windows VM draft preserving the SWF, original
  template and the three protected reference frames. It matches submitted
  filenames to references, retains the original per-floor question and divides
  by the number of references; its binary judgments use ALE's structured judge
  transport. Eleven local comparisons against the original milestone evaluator
  match synthetic full and partial scores, missing or empty references, missing
  or directory submissions, and a simulated Judge infrastructure failure. These
  use a synthetic Judge and local file operations, not QEMU, real frames, ALE
  artifact transport, or an external vision model. Missing reference directories
  now return zero as in v1.1. The protected original reference archive was
  decrypted and all three frames matched the historical oracle output and both
  staged copies; see [`reports/mota-reference-asset-audit.md`](reports/mota-reference-asset-audit.md). With
  `ALE_V11_SOURCE_REPO` and `ALE_V11_ENGINE_REPO` set, run
  `tests/mota_capture_probe.py` to repeat the local comparisons. QEMU starts the
  installed Ruffle 0.2.0 and displays the game's
  initial screen. The Windows file association prompts for an application. The
  instruction now preserves the original launch guidance; an earlier draft
  additionally gave the direct executable command. The file association and
  current instruction still need validation on the shared image.
  With an earlier local image declaration, ALE/QEMU validation passed: an untouched episode scored 0 and an oracle
  submitting the three original reference frames scored 1 with three passing
  judgments (`validate-40ef7072`). On identical images and
  GPT-6 Astra medium, the original and ALE judge protocols both scored the
  same-floor example 1 and the wrong-floor example 0. A Codex/Astra-high QEMU
  trial using the earlier instruction matched the historical score of 0.6667.
  Its individual captures also
  scored 1, 0, 1 under both judge protocols. A released reference is mislabeled
  and causes a correct capture to fail; it is retained for v1.1 scoring
  fidelity. See `reports/initial-codex-astra-high.md` for timing, provenance
  and validation limitations. The later change to a pending image declaration
  requires a fresh validation. Six verifier and oracle assets were clean-pulled
  from private draft #109 at `5f02bd0cac5f51adffd42edeb6917e0ec941a4e2`; the
  final shared image and validation with this revision remain pending.

- `human_mesh_animation_reproduction` is a Windows VM draft staging the
  original mesh, material and video, plus the release's protected 60-frame
  reference sequence and Blender scene for verification and oracle. Its mesh
  parsing, seeded 100,000-point sampling, Chamfer distance and scoring helpers
  are AST-identical to the release. The verifier packages NumPy 2.5.4 and
  SciPy 1.18.1 from the release lock for Windows Python 3.12. An identical
  single-frame comparison produced zero distance and score 1. Compressed 7z
  reference and dependency assets were extracted and imported in the Windows
  VM; full QEMU validation with the current Task digest scored 0 untouched and
  1 on all 60 reference frames (`validate-e691ac46`). A fresh Codex/Astra-high
  comparison scored 0.72168 versus the historical 0.75792; see
  `reports/initial-codex-astra-high.md` for limitations. The shared image
  remains pending. Three reconstructed assets were published in private draft
  #119 at `c6aa7339acd5bcbf07887e974bce2330897a0839` and clean-pulled with
  matching hashes and executable bits. Task-local materializers reconstruct
  the reference frames and Windows package ZIP from pinned sources; their
  provenance and the untested Windows extraction change are documented in
  [`reports/human-mesh-asset-provenance-audit.md`](reports/human-mesh-asset-provenance-audit.md).
  The verifier now returns zero for unreadable blend size or mesh directory
  enumeration, matching the frozen entrypoint in local two-frame comparisons.
  Five tests also cover matching, shifted, invalid and missing meshes and
  simulated Blender errors. They do not run Windows, PowerShell or Blender; the
  changed verifier still needs revalidation on the shared image.

- `video_storyboard_001` stages the original film, questions and launcher. Its
  document parsing, ten-question prompt and answer normalization/scoring are
  AST-identical to v1.1. It needs ALE's proposed structured LLM Judge and the
  Windows account-name comparison fix. With GPT-6 Astra medium, the original
  evaluator and ALE gave the protected reference document 1.0 with identical
  answers to all ten questions. Full ALE/QEMU untouched/reference-oracle
  validation scored 0/1 (`validate-6d592409`); the test used a local image
  overlay and temporary provider workarounds. The oracle document was later
  clean-pulled and hash-checked from private draft #107; see
  [`reports/video-storyboard-asset-draft.md`](reports/video-storyboard-asset-draft.md).
  Revalidation with this revision and the shared image remains pending. Unlike
  v1.1, an unavailable or malformed Judge is an infrastructure failure rather
  than an automatic zero score.

- `robotics_blender_tabletop_reconstruction` retains the released scene-metrics
  extractor, deterministic scoring functions and visual-judge weighting. On the
  same extracted scene metrics and reference image, the original and migrated
  scoring components agree at 0.9158333333333333. A QEMU diagnostic scored 0
  untouched and 1 for a reference-derived probe (`validate-391f0312`). The probe
  adjusts material and lighting values in the reference scene while reusing its
  original image and exports, so it tests the scorer and is not a complete task
  solution. Private asset [draft #125](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/125)
  contains seven reference-derived files, verified against the original archive
  and clean-pulled at its fixed revision. A full-score independent oracle, final
  asset publication and the shared image remain pending. A fresh Codex/Astra-high
  episode scored 0.787583 versus the historical 0.823; both created the scene,
  render and OBJ exports. This comparison used a
  candidate image overlay and local engine fixes; see
  `reports/initial-codex-astra-high.md` for limitations.

- `atlas_outpost_graybox_navigation` stages the original Blender/Godot project
  and uses the byte-identical v1.1 route, marker and handoff scorer. Its task
  description says GPU, but the released VM configuration and historical
  baseline use a CPU Windows VM. The staged VM has Blender 5.0.1 and Godot
  4.6.2, also reported by the historical agent. QEMU validation gave untouched
  0 and a generated scorer probe 1 (`validate-0a868ff2`). The probe uses the
  starter blend and generated glTF names and scene markers; it is not a
  completed level. A fresh Codex/Astra-high run scored 0, matching the 0 VM
  baseline; the same release scorer raised `unexpected segment: EntryWest <->
  BrigGate` on the new submission. See `reports/initial-codex-astra-high.md`.
  A local frozen-entrypoint and ALE-wrapper comparison also returned 0, 1 and 0
  for the hash-pinned starter, diagnostic scorer probe and missing blend file;
  the session and ALE writer were simulated. See
  `reports/atlas-outpost-scoring-probe.md`.
  A valid full-score oracle, shared image and asset publication remain pending.

- `uv_reproduction` is being migrated for the v1.1-selected anime singing
  girl variant. The staged inputs and protected six-view reference are from
  the original Windows image. Both scoring scripts and the Blender renderer
  are byte-identical to the release, including its texture/color gates and
  30% deterministic / 70% visual weighting. The three binary visual responses
  use ALE's judge transport. QEMU episodes scored 0 untouched and
  0.999559272004648 for the release reference with all three visual checks
  passing (`uv-untouched-smoke-2`, `uv-oracle-smoke-1`). The latter is not a
  passing ALE oracle admission because the unchanged hard scorer does not give
  this reference an exact 1. Private asset
  [draft #127](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/127)
  has been clean-pulled and hash-checked. A local hard-scoring probe using the
  reference images in place of Blender renders scored the fixture 1 and a
  missing OBJ 0; it does not validate actual rendering or the visual judge.
  Equivalence to the original judge protocol, a full-score oracle, final asset
  publication and the shared image remain pending. The prior QEMU run used
  earlier local assets, not this draft.

- `kicad_navswitch_library_integration_release_002` is a Windows VM draft
  preserving the original project, local libraries, datasheets, launcher and
  byte-identical release scorer. The protected reference project and release
  outputs score 1 on the original evaluator; the historical Codex/Astra-high
  result was 0.65. Full ALE/QEMU untouched/oracle validation passed 0/1
  (`validate-40f55541`). A fresh Codex/Astra-high run also scored 0.65;
  its checked deliverables and the limitations of the historical comparison
  are detailed in `reports/initial-codex-astra-high.md`. Its private reference
  assets were pulled from a fixed draft. Revalidation with that revision and a
  published shared image remain pending. The wrapper now treats a missing
  reference archive like the original missing reference directories. Seven
  local comparisons use the original scorer and staged reference, including
  malformed ERC and infrastructure failures; the changed wrapper still needs
  Windows/QEMU revalidation. Setup no longer blocks on a single fixed KiCad CLI
  location, which the release setup and scorer do not require. The prompt and
  seven scoring cases still match; this setup change needs Windows testing.

- `Analog_Active` is a Windows VM draft for the selected variant 1. Its
  copied v1.1 helper is byte-identical, and the scorer retains the original
  checkpoint weights and voltage gate. The prompt retains the original score
  hints; its screenshot instruction names the destination without relying on
  the original helper, which ALE does not expose. The release's staged positive and
  negative examples score 1.0 and 0.3, respectively; missing the positive
  example's raw simulation scores 0.4, and no submission scores 0. Full
  ALE/QEMU untouched/oracle validation passed 0/1 (`validate-320d0878`) with
  an earlier instruction. The current instruction needs fresh validation.
  A QEMU smoke test opened the starter through Windows file association and
  simulated the positive fixture with the installed LTspice 26.0.2 and LTM4648
  model. The unchanged analyzer measured 1.50115 V, 10.96189 mV ripple and
  10.00766 A, passing all three original gates. Setup corrects the copied
  shortcut's nonexistent D: target to the installed application. The
  historical Codex/Astra-high score was 0.9; a fresh
  same-model comparison and shared image remain pending. Four assets in private
  draft #112 at `44ef54cdbd0177e75dc04d260093353a8ee4172e` were checked after
  a clean pull; the rebuilt verifier runtime has not been run in Windows. See
  [`reports/analog-active-asset-audit.md`](reports/analog-active-asset-audit.md).
  Five local frozen/ALE evaluator comparisons used the real positive schematic
  and synthetic or missing waveforms; scores matched, including partial credit
  for a sufficiently long invalid waveform. They did not run LTspice or Windows.
  See `reports/analog-active-scoring-probe.md`.
  The release image only stages this first variant; variants 2–5 do not have
  staged inputs in that image.

- `saas_onepager_brand_refresh_instance_1` is a Windows VM draft retaining
  both byte-identical release scorers, the editable presentation input and
  the 12 original paired visual questions. The ALE adapter is constrained to
  binary choices and retains the original deterministic and visual weights.
  With all 12 visual responses scripted yes or no, the staged reference scores
  0.9695 or 0.5695, matching the original scorer in both cases. The reference
  itself is not a full-score oracle, because it misses a text item and a KPI
  label required by the release scorer. A later comparison using a rebuilt
  candidate and GPT-6 Astra high returned 1.0 with both real judge protocols
  (12 questions each); the input concept image was unavailable, so anti-copy
  was not checked. See the
  [comparison audit](reports/saas-onepager-historical-oracle-audit.md).
  Broader judge equivalence, a full-score oracle, QEMU validation and the shared
  image remain pending. Twelve assets in
  private draft #114 were clean-pulled and verified; the fixture remains partial.
  The original nine reference files and the partial reference-copying fixture
  have been hash-checked; the verifier dependencies were rebuilt from pinned
  public wheels. The rebuilt runtime has not been run in Windows. See
  [`reports/saas-onepager-asset-audit.md`](reports/saas-onepager-asset-audit.md).

- `pcb_layout_kicad_1` is a Windows VM draft using the release's schematic,
  launcher, KiCad 10 CLI DRC and unchanged structural scorer. The release
  reference passes every structural check; a real KiCad 10 DRC in the local
  Windows probe found no violations or unconnected items. Full untouched/oracle
  ALE validation passed 0/1 (`validate-1bbda150`). The oracle asset was later
  clean-pulled and hash-checked from private draft #106; see
  [`reports/pcb-layout-kicad-asset-draft.md`](reports/pcb-layout-kicad-asset-draft.md).
  The verifier now treats a failed second read or DRC-copy operation as a DRC
  failure instead of aborting. Five local comparisons using the frozen scorer
  and the actual reference matched 1, 0, and 0.5 cases with a substituted
  KiCad command and session. Validation of this wrapper with the fixed asset
  revision, final shared image and a fresh same-model comparison remains pending.
  Setup no longer requires KiCad 10 at one fixed path: the release evaluator
  searches multiple KiCad 10/9/8 locations and PATH. The selected prompt still
  matches the release. This setup change has not been tested on Windows.

- `taxform_4_1` is a Windows VM draft for the selected release variant 1,
  with the original HTML/PDF form environment and unchanged field scorer.
  Both the primary and alternate release answers score 1, while an extra
  top-level key triggers score 0. Full ALE/QEMU untouched/oracle validation
  passed 0/1 (`validate-27f7d242`);
  its private reference assets were pulled from a fixed draft. The HTTP form
  workflow, shared image publication, revalidation with that asset revision and
  a same-model comparison remain. The wrapper now preserves v1.1 scorer
  exceptions and treats an alternate-reference directory as an unreadable
  reference. Seven synthetic comparisons using the evaluator and scorer read
  from the frozen commit match for successful, missing, malformed and
  non-object payloads. Repeat with `tests/taxform_scoring_probe.py` and
  `ALE_V11_SOURCE_REPO` / `ALE_V11_ENGINE_REPO` set; this does not exercise
  Windows, the HTTP form or artifact transport.

- `butterfly_flap_animation` is a Windows VM draft retaining the release's
  input, task specification and unchanged video-motion scorer. The release
  reference is 60 fps and scores 0 under the 30 fps timing gate; resampling
  it to 30 fps scores 0.9445. An independently generated fixture achieves all
  five scoring components locally, but scales the source silhouette as one
  object and does not demonstrate separate wing articulation; it is a scorer
  fixture, not proof of task completion. Its unrounded v1.1 score is
  0.9999999999999999. The full QEMU validation completed with untouched 0 and
  oracle 0.9999999999999999, but ALE's exact-1 check rejected it
  (`validate-4c1e3b69`). An engine fix to tolerate floating-point noise without
  changing recorded rewards is proposed in AgentsLastExam/ale#18; a fresh
  end-to-end QEMU validation with that fix passed the unchanged 0 and
  0.9999999999999999 rewards (`validate-6ee5070e`). That run used the original
  single-silhouette scorer fixture. A second local fixture masks the
  central body and both wings separately and animates the wings about their
  joints while following a curved path; it also achieves all five scoring
  components locally. That articulated fixture passed end-to-end QEMU
  untouched/oracle validation at 0/0.9999999999999999 with the engine fix
  (`validate-1158d25d`). The oracle-only private draft #105 is superseded by
  [draft #108](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/108),
  revision `ac1c832c621392ca6817391793abbc0e733dead5`. The latter includes the
  same 801,982-byte reference-derived scorer fixture and two verifier runtime
  archives rebuilt from hash-checked public Windows packages. A clean pull of
  all three files matched their SHA-256 values. The packaging recipe, upstream
  sources and prior candidate audit are in
  [`reports/butterfly-runtime-assets-audit.md`](reports/butterfly-runtime-assets-audit.md).
  The rebuilt runtime has not been run in Windows; image publication, QEMU
  revalidation and same-model comparison remain pending. The fixture tests the
  scorer rather than demonstrating that the animation task was solved.

- `microdicom_nih_cxr_reader_adjudication` is a Windows VM draft with the
  original nine DICOM studies, clinical notes, reader annotations and
  three equally weighted adjudication checks. The reference scores 1 and
  removing one output at a time produces 2/3, 1/3 and 0. Full ALE/QEMU
  untouched/oracle validation passed 0/1 (`validate-a97238f6`), including the
  installed MicroDicom viewer check. Its private references were pulled from a
  fixed draft; the shared image, validation with that revision and same-model
  comparison remain pending. Eleven further local comparisons with the three
  real references match the frozen original and ALE scorers for correct,
  missing, malformed and invalid-encoding submissions. The session substitute
  does not test Windows, the DICOM viewer or ALE artifact transport; see
  `migration/v1.1/tests/microdicom_scoring_probe.py`.

- `ghidra_malware_config_extraction_01` preserves the release's schema gate
  and thirteen-field scorer, but its trusted `output_schema.visible.json` is
  absent from the frozen source revision. With the same omission, the release
  evaluator scores any submission zero; its input-visible schema accepts the
  reference but is not silently substituted for the missing trusted file. The
  released Windows task tree also contains a runtime provisioner but lacks the
  Ghidra/JDK binaries. The draft runs that provisioner in setup; a QEMU empty
  run succeeded with score 0 (`ghidra-empty-1`). Five local comparisons of the
  original and migrated entrypoints matched the zero score and first error gate
  for missing, empty, malformed, object and reference outputs; these use a
  session substitute, not QEMU artifact capture. Its two private assets were
  matched to the release reference archive and pulled from a fixed draft. The
  reference-copying oracle also scores 0 with the missing schema, so default
  0/1 validation cannot pass without changing the original behavior. The shared
  VM image still needs publication and a full Task run. Setup now checks that
  both pinned runtime entry points are files after the provisioner exits; the
  modified setup and the actual provisioned programs need Windows testing.

- `ar_full_300` and `ar_full_1500` are Windows VM drafts retaining their
  respective 300- and 1,500-report lists, frozen manifests and unchanged
  finance evaluation functions. Fourteen synthetic comparisons with the frozen
  entrypoints matched their score composition, check order and exception outcomes;
  they substitute the component scorers and do not exercise PowerShell or QEMU.
  Reference-derived spreadsheets score 50/50 on each original hidden-sample
  evaluator. A full-score oracle requires the original PDFs (about 1.6 and
  7.3 GiB) to pass the original MD5 checks. All 300 reports were recovered
  locally and verified; private draft #121 was clean-pulled with matching
  hashes and modes. The candidate 300-report oracle and packaged PDFs have
  not been tested in Windows or ALE. Recovery of the 1,500 reports is ongoing
  and its oracle deliberately fails until the required files are available.
  Both lists exactly match their manifest entries, and the staged file manifests
  and sample references match the v1.1 encrypted archives byte for byte. The
  local reconstruction aid `runtime/recover_finance_reports.py` queries East
  Money, with two checked alternate sources, and installs only PDF bytes matching
  the original file size and MD5; it supports release names with prefixes and
  prospectuses without stock codes. Bounded in-memory smoke tests recovered two
  annual reports and six prospectuses, four without stock codes; these early
  samples alone did not establish complete recovery. `--help` documents the
  pinned inputs and request, byte and I/O limits; use `--only` for individually
  resumable runs. Keep the
  protected manifests and recovered oracle files out of the agent image and
  source control. Offline recovery tests are in
  `tests/test_finance_report_recovery.py`; pinned input hashes and limitations
  are in [`reports/finance-report-recovery.md`](reports/finance-report-recovery.md).
  A reproducible Windows verifier runtime can be built from eight pinned PyPI
  wheels; its provenance and remaining Windows validation are documented in
  [`reports/finance-windows-runtime-audit.md`](reports/finance-windows-runtime-audit.md).
  Empty QEMU runs scored 0 for both (`ar300-empty-1`, `ar1500-empty-1`);
  complete positive fixtures, shared-image publication and same-model
  comparisons remain pending.

- `metabase_bi_dashboard_01` is a Windows VM draft with the original Metabase
  application, starter database, input and unchanged eleven-component scorer.
  The private metrics reference scores 1; a missing required field scores 0
  and an incorrect total revenue scores 0.9091. The Metabase connection is
  repointed to its relocated SQLite copy during setup. Initial ALE/QEMU
  validation failed because the H2 shell received an empty password incorrectly;
  the next retry exposed a PowerShell escaping mismatch in the path replacement.
  The connection and update passed a standalone H2 check and the corrected setup
  passed untouched/oracle ALE validation 0/1 (`validate-03b79096`). The staged
  requirements also name an obsolete desktop output path; setup now updates that
  path to match the relocated instructions and evaluator. A subsequent Windows
  probe launched Metabase, logged in and queried 3,138 completed orders through
  the relocated database. The historical Codex agent's exported metrics score
  1 on all eleven components, matching its 1.0 VM result; that export is an
  intermediate artifact, not the retained final submission. A dashboard GUI
  workflow, published shared image and a fresh same-model comparison remain
  pending. A local comparison of the frozen evaluator and ALE wrapper on that
  intermediate and two modified/missing cases matched scores 1, 0.9091 and 0;
  it does not run Windows. See `reports/metabase-historical-metrics-probe.md`.
  Its private metrics reference was pulled from a fixed draft and
  needs validation with the final image. The verifier now returns zero on
  invalid UTF-8 as the release evaluator does. Nine synthetic local comparisons
  with the frozen evaluator cover 1, 0.9091, missing files, invalid UTF-8 and
  invalid JSON; run `tests/metabase_scoring_probe.py` with
  `ALE_V11_SOURCE_REPO` and `ALE_V11_ENGINE_REPO` set. This uses a local
  session substitute and does not validate Windows or artifact transport.

- `qm9_mmff94_forcefield_survey_1` is a Windows VM draft staging the full QM9
  archive and exact protocol from the release. Its original five-phase scorer
  and RDKit 2026.03.1 are staged for verification; the frozen reference passes
  every phase and scores 1 in a local scorer run. Full ALE/QEMU untouched/oracle
  validation passed 0/1 (`validate-9d5ef3a6`); solver dependencies, shared image
  publication and same-model comparison still require verification. Its wrapper
  now reads the last valid JSON line and defaults a missing score to zero, like
  the frozen evaluator. A small local probe compares that extraction, diagnostic
  lines, missing score and missing output against the original entrypoint:
  `ALE_V11_SOURCE_REPO=/path/to/v1.1 python migration/v1.1/tests/qm9_payload_probe.py`.
  It does not exercise RDKit, Windows, the shared image or artifact transport;
  the earlier QEMU run used the previous wrapper and local unsynchronized assets.
  Private draft #113 contains 23 reconstructed task assets, all checked after a
  clean pull; the rebuilt Windows runtime still needs QEMU verification. A
  later exact-revision Codex/Astra-high VM record completed with score 0.99;
  a fresh ALE comparison remains pending.

- `sa_aki_phenotyping` is a Windows VM draft preserving all 35 synthetic MIMIC
  tables and the byte-identical original exact-set scorer. The release reference
  scores 1, while an extra patient or invalid header scores 0. Full ALE/QEMU
  untouched/oracle validation passed 0/1 (`validate-1dc4d467`); its private
  references were pulled from a fixed draft. A published shared image,
  revalidation with that revision and a same-model comparison remain pending.
  The verifier now returns zero when the reference is missing or unreadable, as
  in v1.1. Eight synthetic local comparisons match the frozen evaluator for an
  exact set, extra subject, invalid header, missing files, invalid UTF-8 and a
  malformed reference. Run `tests/sa_aki_scoring_probe.py` with
  `ALE_V11_SOURCE_REPO` and `ALE_V11_ENGINE_REPO` set; this uses a local
  session substitute and does not validate Windows or artifact transport.

- `yi_manuscript_translation_1` is a Windows VM draft preserving the original
  image, eight bundled texts, offline instruction and byte-identical scorer.
  Its private reference bounding box and report score 1 with the original
  evaluator. Full ALE/QEMU untouched/oracle validation passed 0/1
  (`validate-d0023432`) before its private assets were pulled from a fixed
  draft. A later verifier change restores the original zero score when a
  reference file is missing; ten local original-versus-migrated scoring and
  error cases agree. The published Windows image, revalidation with the fixed
  revision and current verifier, and same-model comparison remain outstanding.

- `pcap_enterprise_triage_01` is a Windows VM draft staging the original
  52 MB capture and visible schema. Its exact original schema-validation and
  seven-component weighted scoring functions are retained. The private
  reference passes the schema and scores 1; changing the malware-family
  component scores 0.85, and an invalid timestamp fails schema validation.
  Full ALE/QEMU untouched/oracle validation passed 0/1 (`validate-80ae905f`).
  Its private reference assets were pulled from a fixed draft. The verifier now
  returns zero for missing or malformed references, as the release evaluator
  does, and retains its read/parse order. Eleven synthetic local comparisons
  against the frozen evaluator match, including valid 1, partial 0.85, missing
  or malformed inputs, schema rejection and a UTF-8 BOM. Repeat with
  `ALE_V11_SOURCE_REPO` and `ALE_V11_ENGINE_REPO` set by running
  `tests/pcap_scoring_probe.py`; these use a local session substitute and do
  not test Windows or artifact transport. The shared image, revalidation with
  that revision and the updated verifier, and a same-model comparison remain.

- `inner_support_elevation_optimization` is a Linux VM draft preserving the
  original 8-vCPU/30-GiB, 18,000-second solve window and 6,600-second native
  replay budget. The original source-review, five-case replay and delivery
  scorer are copied unchanged; a local adapter uses the release's Kratos
  runtime and protects evaluator snapshots. A QEMU run verified setup but an
  untouched submission caused the original source-review code to raise an
  evaluation error for a missing model (`inner-support-empty-native-1`). This
  preserves the upstream behavior; whether that should instead score zero
  needs a deliberate parity decision. A complete five-case positive fixture,
  parity comparison, isolated assets and a published shared image remain
  pending. The oracle deliberately fails until a real validated fixture exists.

- `openroad_sky130_ibex_pnr_signoff` is a Linux VM draft with the release
  starter, setup transformations, exact scorer and private frozen references.
  The scorer must rebuild the pinned nested-Docker flow and rerun its reseed
  check. A QEMU guest probe confirmed that the pinned image is installed and
  Docker is running; a real positive rebuild/reseed fixture and same-model
  comparison have not been verified. Its local shared VM still needs sanitization and
  publication; the placeholder oracle intentionally fails until a real fixture
  is available. The ALE wrapper now follows the original JSON parsing and score
  type checks and retains valid scores when diagnostics exceed the SDK's limits.
  Sixteen local synthetic-output comparisons with the frozen evaluator match;
  seven also write real ALE verification records. These do not run OpenROAD or a VM. See
  `reports/openroad-score-protocol-probe.md`.

- `ecg_rhythm_conduction_ptbxl` and `ecg_superclass_ptbxl` are Windows VM
  drafts preserving the respective 2,263- and 1,386-record datasets and the
  unchanged original multilabel scorers and thresholds. Public ID lists and
  template ordering match the private release references. Direct scoring
  checks gave 1 for the exact gold tables and 0 for malformed headers. Full
  ALE/QEMU untouched/oracle validations also passed 0/1 for rhythm
  (`validate-3feb0a99`) and superclass (`validate-6af96dbc`). Both tasks'
  private references were pulled from fixed drafts; same-model comparisons,
  publication of the shared Windows image and revalidation with the final
  image and assets are still pending. Both verifiers now return zero
  for missing or unreadable reference and output files, matching the release;
  seven synthetic comparisons with the frozen evaluator cover 1 and zero cases
  including bad headers, missing files and invalid UTF-8. Repeat using
  `tests/ecg_superclass_scoring_probe.py` with `ALE_V11_SOURCE_REPO` and
  `ALE_V11_ENGINE_REPO` set; set `ALE_ECG_TASK=ecg_rhythm_conduction_ptbxl`
  for rhythm. It uses a local session rather than Windows or artifact transport.

- `gcode` is a Linux VM draft for the release-selected `125162_319` CAM
  project. Its original FreeCAD, LinuxCNC, collision and stock replay runtime
  remain on the shared v1.1 VM; the converted geometry and original scorer are
  staged separately. A real ALE/QEMU untouched run loaded the native runtime,
  found all 99 original tools and scored 0 (`gcode-empty-native-2`). A full
  positive machining fixture and same-model comparison remain pending. The
  oracle intentionally fails until a real validated project is available, and
  the VM reference is a local probe that must be sanitized and published.
  The verifier now uses the interpreter and normalized runtime paths selected by
  the original evaluator, and preserves valid scores when diagnostics cannot
  be recorded. Four local worker-receipt comparisons match the frozen path and
  write real ALE records; they do not run CAM or a VM. See
  `reports/gcode-runtime-receipt-probe.md`.

- `equity_research_summary` and `lenacapavir_sar_table2_extraction` are
  Windows VM drafts. They stage the release inputs from the shared data disk
  and retain the original workbook and RDKit scorers and private references.
  Equity untouched/oracle ALE validation passed 0/1 (`validate-cb3b9896`).
  Its wrapper now returns 0 for missing references, unreadable files and
  workbook or JSON scoring errors as the frozen entrypoint does. Six local
  comparisons using the real reference manifest and workbook matched; they
  do not exercise Office, Windows or ALE artifact transport.
  Lenacapavir untouched/oracle ALE validation passed 0/1
  (`validate-280ab9c5`) with a QEMU runner built from current source. Fresh
  same-model comparisons are pending, and the Windows image is a local probe
  rather than a published image. Equity's private reference assets were pulled
  from a fixed draft and need validation with the final image. Lenacapavir's
  authenticated reference and reconstructed verifier runtime were clean-pulled
  from private draft #111 at `88963038dac023cbd19b3eda79607880129ea0b5`. All
  2,003 runtime files match the original protected archive; the rebuilt ZIP
  and final shared image have not yet been tested in QEMU. The scoring wrapper
  now matches the original when outputs or references are missing, or when the
  subprocess returns malformed or valid JSON with a nonzero exit. Eight local
  wrapper cases matched; the unchanged RDKit scorer returned 1 for the real
  reference and 0 for a bad header on Linux. Windows revalidation of this
  wrapper and runtime is pending. See
  [`reports/lenacapavir-runtime-audit.md`](reports/lenacapavir-runtime-audit.md).

- `idp_ensemble_scoring` is a Docker draft staging the original 19,000
  conformers, 19-protein experiments and unchanged UCBShift/X-EISD sources and
  models. Python 3.7.12 and the reference-generation package versions are
  separately installed from hash-locked conda and wheel dependencies, without
  replacing ALE's system Python. The image built successfully; actual PDB
  feature extraction produced 40 residues with 206 features, all model files
  loaded, and all 190 experimentally requested shifts for one conformer were
  finite. The full 95-ensemble calculation remains unverified. The original
  two-decimal CSV scorer is
  unchanged and its reference self-test passes. The shipped reference was
  regenerated under the release's stated contract and is not authenticated
  historical author gold; its provenance is retained. Untouched/oracle ALE
  validation passed 0/1 (`validate-d7ace66b`). A draft materializer pins the
  release's complete input inventory and reconstructs its private references;
  a small end-to-end sample and an authenticated generation-pinned download
  passed. A local reconstruction of all 41,773 input files has completed;
  the staged inputs share hard links with the migration cache and must be treated
  as immutable. Independent destination checksum and source metadata audits are
  queued. Fifteen local comparisons using the frozen evaluator and ALE's
  separate-verifier capture and restore matched full, partial, missing, invalid,
  linked, unreadable and directory submissions, and missing or invalid reference
  errors. The manifest opts into ALE PR #32 so an unreadable selected output
  reaches the scorer as a zero, as in v1.1, instead of failing artifact capture.
  These synthetic CSV cases use a local Sandbox test double and ALE PRs #15,
  #25 and #32, not a full container run. The probe reads both original scorer and
  evaluator directly from the inventory's locked Git commit; all 15 synthetic
  comparisons matched again using a local combined artifact engine. With
  `ALE_V11_SOURCE_REPO` pointing to a repository containing that commit, run
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/idp_capture_probe.py`
  from the engine checkout. Full Docker validation of this revision, image
  publication, and a same-model comparison remain outstanding.

- `project_migration` is a Docker draft for the release-selected Celeste
  project. It stages the original editable source, public scripts, reference
  stems and unchanged native/deterministic evaluator. Ardour 6.9 opened the
  original source and processed its MIDI notes in the solver; the actual
  original evaluator scored an empty ALE submission 0 after inspecting all 20
  reference stems (`project-migration-empty-2`). The scientific package
  versions match the VM but the verifier uses Python 3.12 rather than 3.10.
  Complete plugin execution, a positive fixture, same-model parity and assets
  still need verification. The task now selects its output directory from the
  parent root using ALE PR #24, so regular symlinks to project media are captured
  as their target contents. A local capture/restore comparison using synthetic
  linked project files and WAVs produced the same real evaluator assessment
  before and after transfer; it disabled the native Ardour check. Missing output
  and missing parent root also matched. This used a local Sandbox substitute,
  not Docker. Symlink cycles, dangling links, special files and complete native
  playback remain unqualified. Removing the parent root additionally needs ALE
  PR #25. A task-local scorer test checks ordinary and oversized rejected
  project diagnostics: both retain the original score of 0, and diagnostics
  above ALE's raw-value limit are shortened instead of aborting verification.
  Seven further frozen-entrypoint comparisons cover the native gate, screenshot
  Judge decisions, weighted scores and infrastructure failures; they simulate
  native receipts and the provider while exercising ALE's Judge protocol.
  The oracle placeholder intentionally fails until a real fixture is available.
  An experimental source build reconstructs its native helper inputs without
  the VM runtime. Synthetic asset staging and limited plugin and interposer
  comparisons passed, but the release data, full source image builds, actual
  Ardour export, and fresh same-model parity have not yet been verified.

- `music_transcription` is a Docker draft for `dorico_prelude`. The solver
  contains the release's MuseScore 3.2.3 and original audio; a separate
  verifier uses the release's MuseScore 4.7.5 AppImage and unchanged original
  notation, playback, native-export and document-coverage scoring modules.
  ALE adapts the multimodal judge to a rubric choice and compact JSON evidence;
  the original per-part identity, page, staff and evidence validator still runs.
  This uses the current SDK's private criterion record and its 2,000-character
  reasoning limit: truncated, incomplete or inconsistent evidence is treated
  as infrastructure failure, not as a passing score. An actual 29-part review
  completed within the limit. Untouched/oracle ALE validation scored 0/1
  (`validate-23379f01`). The oracle derives its notes and MIDI from the released
  reference and combines three percussion parts into one multistaff instrument;
  independent playback coverage and precision are both 1.0. It tests scoring,
  not a fresh transcription. The container has a PulseAudio null sink but no
  verified audible output; full audio interaction, same-model comparison,
  asset publication and ALE PR #15 remain open. The historical VM agent scored
  0.126984.

  The task-local materializer reconstructs the original audio and protected score;
  its reference-derived scoring fixture is kept under `oracle/`, separate from
  the agent image. The earlier reconstruction's 12 staged files matched the
  earlier copy. A clean build passed untouched/oracle 0/1
  (`validate-248973fc`) with the configured visual judge and local artifact
  selection patch. This validates scoring, not independent transcription. The
  verifier Dockerfile now downloads and hash-checks the 194,411,000-byte public
  AppImage during the image build, rather than staging it as a task asset. On a
  hosted runner, the extracted old and new runtimes matched in 3,321 paths,
  contents, modes and ownership; the wrappers also matched. In the normal desktop
  container, native MusicXML and MIDI exports matched byte-for-byte and both PDFs
  had ten pages
  ([run 39478559453](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39478559453)).
  This does not replace a scoring run with the visual judge or a fresh agent
  comparison. The current prompt
  restores the absolute output path in its output-file summary; it and the
  screenshot-helper adaptation still need a fresh agent comparison.

- `spatial_transcriptomics_spatial_domain_identification` is a Docker draft
  with all 12 original Visium inputs and the release's frozen Python runtime.
  The original ARI/NMI scoring and trusted plot rendering are unchanged.
  ALE's revised visual adapter retains each original label judgment and four
  boolean checks inside the judge's recorded reasoning, and rejects incomplete
  or contradictory responses. It depends on a private SDK field and the
  SDK's 2,000-character reasoning limit. A synthetic repeated-image transport
  probe with GPT-6 Astra medium returned seven label checks and a negative
  decision accepted by the original validator; this is not a semantic or task
  parity test. Seven distinct 301-character labels are accepted by the frozen
  scorer, but repeating them in its JSON response exceeds the SDK's 2,000-character
  sanitized reasoning limit. The adapter now sends the original label identities
  to the judge unchanged and requests their boolean decisions in order; it then
  reconstructs the original label-to-boolean map for the release validator. A
  synthetic test passed that compact response through the real SDK judge parser
  and sanitizer, with a mocked endpoint, then through the original validator.
  An integration test additionally sends ordered label decisions through the
  adapter and release validator with a simulated judge, covering both positive
  and negative outcomes. In an additional live GPT-6 Astra medium
  probe, three synthetic white images and seven 301-character labels produced
  seven negative label checks and four negative visual checks; the actual ALE
  adapter and original response validator accepted the response. This tests a
  negative transport case, not semantic judgment of real task plots. The reusable
  probe is `tests/spatial_compact_live_probe.py` and requires a configured ALE
  Judge. Full task
  validation with this adapter remains untested. Earlier untouched/oracle validation passed 0/1
  (`validate-c0b619ef`) before this adapter revision; the oracle uses reference
  labels and a synthetic plot, so it verifies scoring, not a scientific pipeline.
  The original frozen lock installs Scanpy, but Squidpy import fails because
  its `xarray_schema` dependency expects `pkg_resources`, which is absent from
  locked setuptools 82.0.1. The input lock is retained without modification;
  the historical VM agent used Scanpy/BANKSY. A blank-image submission scored
  0 (`spatial-blank-visual-2`). A fresh Codex/Astra-high run scored 0.681150
  versus the VM's 0.968597. The Docker run passed its visual check and had a
  median ARI of 0.280252; differing pipelines and harnesses leave the cause of
  the score gap unresolved. The historical agent's full-analysis and final slice-correction
  scripts have now been reconstructed from its recorded telemetry patches;
  replay in the Docker image remains pending. Private asset draft
  [#124](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/124)
  was pulled at its fixed revision; all 96 files match hashes and executable
  bits. This draft has not been tested with the current visual adapter.
  Final asset publication and artifact-selection support remain open.

  Its task-local materializer reconstructs all 68 visible files and 12 protected
  annotations from pinned release objects. It recreates the prior scorer fixture
  from annotations and a checked synthetic coordinate/plot pair; all 96 staged
  image, verifier and oracle files match the previous copy byte-for-byte. A clean
  build passed untouched/oracle 0/1 (`validate-f808e121`) with the previous
  visual adapter and local artifact-selection engine patch. The revised adapter
  needs a new validation. The fixture does not establish scientific or
  judge-protocol equivalence.

  `ALE_V11_SPATIAL_ASSET_SOURCE` can point to an already materialized Task on
  the same filesystem. The materializer verifies the complete input and private
  reference path sets and SHA-256 values, hard-links them into a clean Task, and
  regenerates its oracle locally. Both trees share inodes and must remain
  immutable; software wrappers must already have mode 755. Synthetic reuse,
  corruption, unexpected-file, symlink and mode checks pass; a full local-source
  reconstruction and Docker validation of this path remain pending. This avoids
  another large data copy, but still reads every source file for its checksum.

- `humanoid_wbc_policy_evaluation` is a Docker draft with the original eight
  case records, mjlab source and frozen CPU runtime, motion archives and policy
  checkpoints. The locked environment installed successfully (PyTorch
  2.13.0+cpu, MuJoCo 3.12.0 and Warp 1.16.0) and CPU/EGL playback reached the
  video-recording path in Docker. The byte-identical release scorer retains its
  structural checks, OpenCV video checks, per-case labels, 70/30 weighting and
  three semantic judge votes per case; ALE supplies the structured judge
  transport. On four synthetic paraphrase, contradiction, incomplete-recovery
  and extra-stage cases, the original chat-completions judge and the actual ALE
  Responses/rubric adapter gave the same 12 individual votes and semantic score
  of 0.5 using GPT-6 Astra medium on the same local gateway. The Task's
  historical Judge configuration is unknown. This synthetic probe alone does
  not establish equivalence on real rollout observations. The release maps
  unrecognized binary text to NO; ALE retries malformed structured responses
  and ultimately treats them as Judge infrastructure failures.
  The archived VM agent's report was also recovered from its recorded patch and
  passes the original structure checks. All eight verdict labels match the
  protected reference. On its eight actual observations, the original and ALE
  protocols each returned YES on all 24 votes using GPT-6 Astra medium. With
  the video gate passing, both scoring formulas would give 1; this is not a
  replay of the complete historical submission. The historical Judge settings
  and original submitted video bytes were not retained. Two temporary recordings
  remain in the VM logs: their frame counts, dimensions and frame rates match
  cases 7 and 8, including the 8,400-frame case. Six more recordings were
  generated with the task's actual policy commands on a reduced-resource
  hosted runner ([run 39487418809](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39487418809)).
  All eight pass the original OpenCV video gate, but the new case 5 recording
  shows a fall while the archived report describes a successful rollout. The
  mixed recordings therefore cannot substantiate that report as an oracle.
  Three repeat case 5 playbacks showed two upright outcomes and one fall in
  sampled frames; the environment seed was unset. This demonstrates variation
  within the same Docker setup, not VM/Docker equivalence. Case 3 also differs
  in the timing of the fall. See [the rollout notes](reports/humanoid-rollout-20261020.md).
  An empty ALE episode scored 0 with all 24 vote diagnostics present. A scorer-only fixture with synthetic videos
  scored 1 with mocked YES votes; one wrong verdict scored 0.9125 and a duplicate
  video scored 0. This is a test fixture, not a valid motion-demo oracle. Real
  complete ALE oracle validation, same-model comparison and final asset
  publication remain open. The archived Astra-high VM episode scored 1.0 after
  recording all eight cases, including the full 8,400-frame get-up case.
  A task-local materializer reconstructs the seven input files and protected
  verdicts byte-for-byte from pinned v1.1 objects. Those eight files were
  clean-pulled and hash-checked in incomplete private
  [draft #88](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/88).
  The clean rebuilt image scored 0 for an empty ALE submission
  (`humanoid-reconstructed-untouched`). A candidate positive fixture selects
  an upright repeat of case 5 and corrects the case 3 observation to describe
  sampled frames; all other report fields remain historical. The original and
  ALE Judge protocols accepted the corrected text in three votes each. Its
  17 task, reference and candidate-oracle files were clean-pulled and checked
  from private [draft #94](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/94).
  This mixed fixture is not the historical submission. Video review is sampled,
  and complete ALE oracle validation and same-agent comparison remain pending.

- `prostate_imrt_matrad_reproduction` is a Docker draft with all 105 staged
  input files verified against the release manifest, the original matRad commit,
  and the VM's pinned Octave 6.4.0/Python 3.10 environment plus the documented
  evaluator packages. The original DICOM, dosimetry, gamma and Octave replay
  scorer is unchanged and runs in a separate verifier; its Python 3.10 process
  reports through ALE's Python 3.12 verification protocol. Untouched/oracle
  ALE validation scored 0/1 (`validate-b55a99f0`); the positive fixture scored
  81/98 on the original gates, including 100% gamma and 10/10 independent replay.
  The image also passes matRad's IPOPT availability check and a simple optimizer
  problem. The oracle is a packaged reference fixture, not a fresh planning
  solution. The task-local materializer reconstructs all 108 solver files and
  seven verifier files byte-for-byte from hash-pinned v1.1 objects, the pinned
  micromamba release and checked-in runtime locks. It also reconstructs the
  protected replay state and uses the original reference-package script to
  generate the oracle submission. Clean untouched/oracle validation passed 0/1
  (`validate-3e806cc9`) on engine `f9911a4` with the local selection patch;
  the positive scored 81/98 with 100% gamma and 10/10 independent replay.
  A fresh Codex/Astra-high episode completed with reward 1.0;
  the original scorer recorded 81/98 points, including 10/10 for independent
  dose replay and a 25.2% gamma pass rate, which did not meet the gamma gate.
  The agent ran 1,623 seconds and verification took 904 seconds. A later
  exact-revision Codex/Astra-high VM record also scored 1.0; the available
  trajectory and scoring details are compared in
  [`reports/prostate-imrt-vm-docker-comparison.md`](reports/prostate-imrt-vm-docker-comparison.md).
  Private asset
  [draft #93](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/93)
  was clean-pulled with all 120 files checked against the pinned hashes and
  executable bits. It includes a reference-packaging scoring fixture, not a
  freshly solved plan. Validation with this asset revision, final publication,
  a fresh same-agent comparison and ALE PR #15 remain outstanding.

- `amber_three_stage_mmgbsa_workflow_instance_1` is a Docker draft using
  the release input, AmberTools 23 conda-forge packages, original wrapper and
  unchanged static workflow parser/scorer. The exact package URLs and hashes
  are locked; the VM's AmberTools 23 is a different installation. A complete
  250-frame GB calculation in the Docker image returned DELTA TOTAL -116.3475
  kcal/mol versus -116.3296 in the released reference, a difference of 0.0179.
  This is one numerical probe, not proof of equivalence of every workflow.
  The verifier translates the migrated task-root path to the original path
  before passing scripts to the original path-sensitive parser. Correct staged
  trajectory paths score 1, while a different path, incorrect GB model and extra
  output file score 0. Untouched/oracle ALE validation scored 0/1
  (`validate-a6184a02`); `tleap` loaded ff14SB and all six supported CLI tools
  were invoked. The task-local materializer reconstructs all seven solver files,
  one verifier reference and four oracle fixtures from SHA-256-pinned release
  objects and the official micromamba 2.5.0 binary. All 12 files match the
  previously staged assets byte for byte. A clean reconstruction passed
  untouched/oracle validation 0/1 (`validate-faf2ce5c`) using local engine
  commit `de1f1f4`. The oracle copies release fixtures to test the parser; it
  does not independently run the workflow. The numerical probe predates the
  clean rebuild. The verifier now also follows the original missing-reference
  and file-listing semantics; eleven local original-versus-migrated scoring
  cases match. A replacement private asset draft was pulled with all hashes and
  manifest executable bits checked; the current verifier passed 0/1 with that
  draft on a reduced-resource hosted runner. A later exact-revision v1.1
  Codex/Astra-high VM record scored 1.0; full-resource and fresh same-model
  execution remain open. The task now permits a missing output root during
  artifact collection, so deleting it reaches the scorer and receives the
  original zero score rather than an artifact-transfer error. Four comparisons
  against the frozen evaluator cover missing, empty, partial and reference
  output through ALE capture/restore using a local sandbox substitute. This
  revision requires ALE PR #29 and has not been revalidated in Docker.

- `celegans_neuron_tracking` is a Docker draft for the release-selected 137
  recording. The 1.6 GB HDF5 input, frozen POINTS sources, runtime lock and
  original scoring and non-point dataset checks are retained. The solver uses
  CPython 3.11.15 as in the archived run. Untouched/oracle ALE validation
  scored 0/1 (`validate-1885d9c0`); scoring the untouched input as an actual
  submission reproduced the original seed-only score 0.18047920424271602.
  POINTS launches and its Qt event loop runs under Xvfb after fixing the
  OpenCV/PyQt platform plugin conflict, integer QTimer interval, executable
  wrapper permissions and the launcher's working directory. These are targeted
  runtime repairs; they leave the underlying data and scoring unchanged. The
  original release image lacks the other three advertised variant inputs.
  A fresh Codex/Astra-high run scored 0.568830 versus the VM's 0.466395; it
  produced 27,016 valid points versus 26,441 in the archived run. Both used
  multiple seed images, registration and confidence filtering, but generated
  different tracking implementations. The fresh run took 2,268 agent seconds
  and recorded 101 steps versus the VM's 3,382 seconds and 168 steps; the
  harnesses differ. This is one stochastic comparison, not proof of equivalence.
  A later local probe extracted only `/points` from that actual Docker output
  and input, ran the pinned scorer and contract, and passed their results through
  the frozen and ALE evaluator wrappers: both returned 0.5688298637320625,
  matching the recorded Docker component scores and statistics. It did not
  check other HDF5 datasets or run uv, Docker or a VM, and used Python 3.10
  rather than the image's Python 3.11. See
  `reports/celegans-recorded-points-scoring.md`.
  The task-local materializer rebuilds the selected recording, POINTS sources,
  uv binary and protected scorer; an earlier reconstruction matched all 70
  staged files. It no longer copies the recording into the verifier image.
  A clean build passed untouched/oracle 0/1 (`validate-0a672d55`); the oracle
  inserts the protected points and validates scoring, not neuron tracking.
  The inline HDF5 contract check is AST-identical to the v1.1 source. Seven
  synthetic cases also matched its evaluator after aligning the contract gate
  and JSON extraction. The separate verifier now receives the solver's input
  recording and runtime manifest as artifacts, as well as its output, so it
  checks the input actually present after the agent run. Missing evaluator inputs
  score zero as in v1.1; a small synthetic test exercised ALE artifact capture
  and restore. A further local probe demonstrates a runtime parity gap: with an
  invalid `uv.lock`, the original evaluator's `uv run --frozen` fails and returns
  0, while the migrated verifier ignores the lock contents and can score a valid
  output. The initial experiment used uv 0.13.1 and substituted successful
  HDF5/scorer subprocess results in the migrated verifier. The verifier now
  executes both scripts with `uv run --frozen --project`, using a fresh shared
  scratch environment, and its image installs uv 0.11.3 and Python 3.11.15. The
  uv image tag matches the version pinned by the task materializer; binary identity
  with its hashed release download and the original VM's uv version are unverified.
  The combined ALE engine requests open networking for separate verifiers, and its
  Docker provider uses the default bridge for this mode. Actual registry access,
  the rebuilt image and installation of the full frozen dependency set have not
  been tested.
  A small offline probe using uv 0.13.1 returned 0 for the original and migrated
  invalid-lock cases and 0.72 from a valid empty-dependency project using stub
  contract and scorer scripts. Run it with `ALE_V11_SOURCE_REPO` pointing to a
  repository containing the frozen commit and the ALE verification package
  installed: `python migration/v1.1/tests/celegans_runtime_gap_probe.py`.
  It is not an end-to-end episode. Full parity for modified manifests and
  lockfiles remains to be assessed.
  An empty annotation submission naturally produces a zero score with an
  infinite mean-distance diagnostic in the original scorer. The ALE wrapper
  now retains that score when its bounded JSON diagnostics cannot encode the
  infinity. A tiny HDF5 probe runs the hash-pinned scorer and real contract,
  but simulates the uv subprocess; it does not validate the full task image.
  End-to-end revalidation of these changes remains pending.
  The 69 assets were published to private draft #129 and clean-pulled with ALE
  at `f83b102800c31afec46942fd725f513e7a3de83a`; all paths, sizes, hashes and
  Git executable bits matched. Ordinary read/write bits reflected the pull's
  umask 077. Neither the current image nor the verifier was run with this revision.

- `dit_pipeline_cfg_alignment_fid_256_001` is a Docker draft retaining the
  four VM inputs, the exact five-case scorer and repaired hidden reference.
  The solver has PyTorch 2.11.0 CPU, replacing the VM's 2.11.0 CUDA build;
  the original evaluator uses CPU tensors. Untouched/oracle ALE validation
  scored 0/1 (`validate-fe286e2b`). A submission reconstructed by applying the
  archived agent's recorded diff passes all five cases in Docker, matching the
  VM's 1.0. The checked-in manifest's `task_prompt.md` hash differs from the
  actual VM input, but the Docker file matches the VM trajectory verbatim.
  A fresh Codex/Astra-high Docker run also scored 1.0, passing all five cases;
  it used a local repair and ran its own guidance and scheduler tests. A private
  asset draft has been pulled and checked; final publication remains. The
  updated wrapper preserves the original's missing-file ordering, UTF-8 errors,
  and exact input text, and captures only the scored pipeline file. Eleven
  local wrapper and capture comparisons passed with a scorer spy; they do not
  run the real PyTorch scorer. The hosted run above exercised the updated wrapper
  and real scorer with reduced resources; full-resource validation remains. Its
  artifact handling requires ALE PRs #15, #25 and #26.

- `cailian_road_highway_alignment_2` is a Linux VM draft with the original
  eight task inputs and native FreeCAD/Road scoring code. On the local probe
  and a corrected QEMU runner, untouched scored 0 and a reconstructed route
  scored 1 (`validate-e084e665`), matching the recorded VM's 1.0. The route
  was recreated from trajectory geometry and native operations; its complete
  native verification receipt exactly matches the receipt in the VM trajectory,
  though the original submission files were not retained. A fresh Codex / Astra
  high run scored 1.0 and produced a valid native profile with 23 curves;
  both runs used the Road workflow but their route geometry and agent harnesses
  differ. A separate local probe compared the frozen and ALE evaluator paths on
  four simulated native receipts (scores 1, 0, 0, 0); it did not run FreeCAD
  or a VM. See `reports/cailian-native-receipt-probe.md`. The shared
  image is still an unpublished probe. Published runner 0.1.0 lacks a NAT
  rule required by its nested Docker network and failed the initial boot.

- `2d_drawings_to_3d_building_model` is a Docker draft with the original
  Blender 4.5.1 runtime, drawing inputs, 14 reference views, and unchanged
  native geometry/render scripts. The new judge retains the eight original
  questions and view pairs but uses ALE's structured rubric protocol. The
  archived 0.625-scoring agent build regenerates a model that passes the
  original OBJ/BLEND comparison with 33,656 triangles each and zero deviation;
  all 14 views render with the original settings. On those same renders the
  original and ALE judge protocols each returned 0.625 with identical answers
  in one trial using GPT-6 Astra medium via the local gateway. The original
  GPT-5.4 endpoint returned 503; historical judge configuration is unconfirmed,
  and this cross-protocol trial does not establish historical judge parity.
  On the four-CPU local machine rendering exceeded the original 900-second
  timeout, so the migrated verifier allows 1800 seconds for the same rendering.
  Full ALE verification of that model returned the same eight answers and
  0.625 (`validate-6e254f13`); untouched returned 0. `ale validate` reports
  failure because its oracle requires 1.0. The historical partial-score model
  is not a full-score oracle; one still needs to be authored and validated.
  The materializer independently reconstructs all 11 drawing inputs, 15 protected
  reference files and the historical replay; these match the previous assets
  byte for byte. Blender's official 4.5.1 archive from a pinned mirror contains
  the same 5,650 files as the VM installation. Rebuilt Docker images again
  returned untouched 0 and replay 0.625 (`validate-a32b89a9`, engine `f9911a4`
  plus the local validation patch), with identical per-question results to the
  earlier ALE trial. That run also exposed inconsistent reward names for the
  early-zero and judged paths. The early-zero path now emits the same eight
  criterion names and overall as the judged path; a local protocol probe checked
  missing files, forbidden DWG and a simulated judged submission. This fix has
  not yet been checked in a full ALE run. The task now opts into ALE PR #29
  so a missing output root reaches the scorer instead of failing capture. Four
  frozen-entrypoint comparisons using the combined local engine matched zero
  for a missing or empty directory and for either missing required file; this
  does not test Docker or Blender. PR #29 is still open. The replay remains
  partial credit, so validation still requires a full-score oracle. In the recorded judge trial,
  criteria 1, 7 and 8 failed: the hall massing and elevation silhouettes
  differ, and the workshop-module positions and orientations differ. The
  original Linux task card describes `reference/reference_obj/3D Model.obj` as
  the source of the reference renders, and the original task card describes a
  reference-OBJ positive test; the current protected archive contains only the
  config and 14 images, not that OBJ. If the original model can be obtained,
  importing it into Blender and saving a matching native file is a potential
  reference-derived oracle, subject to native, rendering and judge validation;
  it would not be a historical agent submission. The locked Linux task evaluator
  reads only the config and reference PNGs and supplies no retrieval code for
  the archival OBJ. The recorded agent trajectory contains its own partial
  output and a footprint-only anchor, not the archival geometry. A read-only
  listing of `gs://ale-data-public/v1.1/engineering/2d_drawings_to_3d_building_model/base/`
  found the 11 inputs and `reference.7z` only; the corresponding guessed
  `gs://agenthle/engineering/2d_drawings_to_3d_building_model/base/` prefix had
  no objects. The original VM or another archival source may still contain the
  model; no source has been confirmed. Private
  [draft #96](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/96)
  contains the 11 inputs, 15 protected references and partial-credit replay;
  all 27 files were clean-pulled and hash-checked. The committed default
  materializer also reconstructed and checked the same 27 files. The solver
  and verifier now
  fetch the pinned Blender archive during build and share that image layer.
  If an HTTP response is truncated, both downloaders now remove the partial
  archive and try the next mirror; two small interruption tests pass. This
  has not been tested against a real interrupted download or a new image build.
  A hosted comparison matched the old and new Blender runtime file contents,
  types, modes and ownership, the solver package versions and apt auto/manual
  state, and the solver/verifier shared layers
  ([run 39499415075](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39499415075)).
  This is an image comparison, not a full Judge or same-agent validation.
  The full-score oracle and final asset publication remain open.

- `wsi_tumor_localization_1` is a Docker draft for the release-selected
  `center_point` variant. Its 3.04 GiB slide and navigation helper match the
  VM input; the v1.1 polygon-distance scorer and hidden annotations are isolated
  in the verifier. The image includes the exact OpenSlide, Pillow and NumPy
  versions installed during the historical run, plus the manifest's Shapely
  dependency; the original agent installed those packages at runtime. Metadata
  matches the historical slide dimensions, levels and scale, and thumbnail and
  region reads work. ALE untouched/oracle validation scored 0/1 using the
  historical 1.0-scoring coordinate (`validate-c431da75`). A fresh Codex/Astra-high
  Docker run scored 0.9737 versus the VM's 1.0; its coordinate was 263 pixels
  outside the hidden polygon and received the original distance-based partial
  credit. Both trajectories navigated the same slide using the provided helper.
  Its task-local materializer reconstructs the three solver inputs, two protected
  verifier files, and historical prediction from pinned cloud objects. All six
  files match the earlier local assets byte for byte. ALE validation using the
  reconstructed task again scored untouched 0 and oracle 1 (`validate-dcacf618`,
  engine `f9911a4` plus the local artifact-selection patch). The wrapper was
  subsequently corrected to return 0 on missing or malformed scoring inputs,
  as v1.1 does. Direct comparisons of the two scorers agree on nine valid and
  invalid input cases. Fourteen further comparisons run the original entrypoint
  against local ALE capture and separate-verifier restoration. They match the
  historical prediction, synthetic polygon scores 1/0.5/0, missing or invalid
  inputs and a linked prediction. The local checks use a Sandbox substitute and
  do not load the slide; selected artifacts require PR #15 and missing roots
  require PR #25. The probe
  now reads the original code directly from the
  inventory's locked Git commit, and all 14 cases matched again using a local
  combined artifact engine. Set `ALE_V11_WSI_ASSET_TASK` to a task directory
  containing the small oracle and verifier assets, and `ALE_V11_SOURCE_REPO` to
  a repository containing that commit, then run
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/wsi_center_capture_probe.py`
  from the engine checkout.
  The materializer can also reuse a local input tree, with explicit same-filesystem
  hard-link opt-in to avoid copying the 3.04 GiB slide; see `image/README.source.md`.
  Synthetic transport and cache-corruption checks passed. Private asset
  [draft #122](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/122)
  at `a5e45a9e1ca4ce6759c77d0bd820a46b7cb0d9ea` contains the six pinned
  files; a clean ALE pull matched their hashes and non-executable bits. The
  checkpoint also adds the general `**/assets/**` LFS rule to `.gitattributes`.
  The image now creates its owned directories before copying the slide. This
  avoids a second slide layer caused by recursive `chown`: local image size fell
  from 8,597,761,802 to 5,332,980,099 bytes. All three input file hashes and the
  complete task tree's file types, ownership and modes matched the previous
  image; OpenSlide thumbnail and region reads also passed in both images. With
  private draft #122 and the revised image, ALE validation again
  scored untouched 0 and historical-prediction oracle 1 (`validate-8747af42`).
  The exact task Dockerfiles were built in an isolated tmpfs Docker store;
  because that daemon has no bridge network, the test-only Task Dockerfiles
  referenced those already-built images. The test used two solver CPUs and
  8 GiB, and did not provide network egress. Full-resource validation and a
  fresh same-agent comparison remain pending.

- `tms_marrow_cell_type_annotation_instance_1` is a Docker draft with the
  original 14,517-cell input, frozen runtime manifest, ontology, and unchanged
  macro-F1/accuracy scorer. A CSV reconstructed from the private reference has
  the exact SHA-256 recorded for the VM agent submission, proving byte identity
  without retaining that output directly. ALE validation scored untouched 0 and
  that historical-equivalent output 1 (`validate-163255f7`); both accuracy and
  macro-F1 were 1.0. The archived agent recovered the public reference annotations,
  rather than producing an independent classifier. A fresh Codex/Astra-high Docker
  run scored 0: its valid 14,517-row submission had accuracy 0.7534 and macro-F1
  0.6363, below the respective 0.85 and 0.75 gates. It used a marker-based clustering
  workflow and did not recover the published annotation data. Applying the original
  evaluator to its submission produced the same result as ALE. Replaying the
  historical public-data recovery inside Docker yielded the exact recorded output
  SHA-256 and scored 1.0. A second fresh Codex/Astra-high Docker run independently
  found the public annotations and scored 1.0, producing the exact historical
  submission hash. The two Docker runs followed different strategies and scored
  0 and 1; the discrepancy alone does not establish a container regression.
  The task-local materializer reconstructs all six solver files, verifier truth,
  and reference-derived oracle from pinned release data and the uv archive;
  the reconstructed files match the original bytes. Clean ALE validation scored
  untouched 0 and oracle 1 (`validate-d9dd93bf`, engine `de1f1f4`). The oracle
  checks the scoring path and is not an independent classifier. The frozen runtime
  installed and imported in Docker. The wrapper now follows v1.1's order for
  missing output and reference files and propagates malformed CSV errors as the
  original does; seven direct scorer comparisons agree. Full ALE validation of
  this revision and asset publication remain pending. The Task now captures
  only `output/predictions.csv`: an unrelated symlink previously caused artifact
  collection to fail before grading. Eleven local comparisons of the original
  evaluator with ALE scoring and capture/restore agree, including that case,
  selected symlinks, missing paths and malformed outputs. They use a local
  Sandbox substitute; Docker revalidation is pending. File selection, missing
  roots and preserving a selected directory require ALE PRs #15, #25 and #26.

- `egt710_table1_smiles_extraction` is a Windows VM draft. Its original paper,
  ChemInfo shortcut, RDKit 2025.9.6 packages, reference and verifier have been
  recovered; the reference and packages are restricted to verification. Its
  shared Windows image is still an unpublished local probe. Untouched/oracle
  validation scored 0/1 (`validate-b8b20fc6`), with all nine reference rows
  matching. The wrapper now follows the original entrypoint's handling of
  missing references, invalid JSON and error payloads, including a zero for an
  overlong CSV field. Eight local entrypoint comparisons matched, and the actual
  scorer returned 1 for the nine-row reference and 0 for a bad header on Linux;
  the current wrapper still needs Windows validation. See
  [`reports/egt710-oversized-field-audit.md`](reports/egt710-oversized-field-audit.md).
  A task-local materializer rebuilds the verifier reference and package ZIP
  from the pinned public archive; provenance and the distinction from the
  historical Windows archive are documented in
  [`reports/egt710-asset-provenance-audit.md`](reports/egt710-asset-provenance-audit.md).
  Three assets were clean-pulled from private draft #116 at
  `b5f08a8617a5f898e273443c56329a1efcb76faf`; fresh Windows validation remains.
  Comparison with a fresh agent remains outstanding.

- `WGS_Variant_Calling` restores all five original inputs and the VM's BWA,
  samtools, bcftools, FastQC and MultiQC package versions; the first three
  executable hashes match the VM. The unchanged v1.1 truth-comparison module
  and original checkpoint thresholds run in a separate verifier with four
  evaluator-only files verified against their manifest. ALE validation passed
  0/1 (`validate-39b84bea`); the oracle uses the truth VCF and synthetic QC
  reports, so it tests the scorer rather than performing a sequencing workflow.
  The historical agent's recovered workflow replayed in Docker and reproduced
  its reported 0.9 score, 99.93% mapping, 0.026382 duplication, and 981 SNP / 294
  INDEL calls. Its original final files were not retained. ALE now preserves
  the original binary floating sum, 0.9999999999999999 for a full score, so
  existing exact-1 validation rejects the oracle. AgentsLastExam/ale#18 proposes
  a validation tolerance without changing the recorded reward. The earlier
  `validate-39b84bea` run rounded rewards; its feasibility result remains useful
  The local selection-plus-tolerance engine passed untouched 0 and raw oracle
  0.9999999999999999 (`validate-82aa4a95`); it combines the unmerged selection
  and tolerance changes. A fresh
  Codex/Astra-high run also scored 0.9 with identical mapping, duplication and
  truth-comparison metrics. Its task-local materializer now reconstructs all five
  visible sequencing inputs, four verifier reference files and two oracle files
  from SHA-256-pinned v1.1 objects, with byte-identical results. A clean
  reconstruction passed untouched/oracle validation (`validate-5f255572`), with
  unchanged scores 0 and 0.9999999999999999; the positive fixture tests scoring
  rather than executing the sequencing workflow. The materializer now moves each
  staged payload on its final use instead of making another copy; shared outputs
  remain independent files. A synthetic encrypted-archive test checks bytes,
  permissions, timestamps, independent inodes and cleanup after a bad hash. The
  known unique inputs and reference files total about 213 MiB; the full
  reconstruction's actual peak storage has not yet been measured for this
  revision. All 11 files were reconstructed and clean-pulled from private draft
  #69; the Task then passed untouched/oracle validation within 1e-12 of 0/1
  on a 2-CPU, 8-GiB hosted runner with the combined tolerance fix
  ([run 39445856500](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39445856500)).
  Full-resource validation remains.
  The local selection-plus-tolerance engine includes unmerged ALE PRs #14, #15
  and #18. Final task assets and those engine changes remain unpublished.

- `paper_reproduction_instance_1` restores the original paper, code archive and
  Python 3.10 environment, and retains the original scorer and live dataset
  directory probe. Its task-local materializer restores the 979-file original
  Python environment, three inputs and protected references from SHA-256-pinned
  v1.1 bucket objects; all reconstructed files match the previous staging bytes.
  Untouched/oracle ALE validation passed 0/1 after clean reconstruction
  (`validate-033ceb63`); the oracle uses synthetic image-file fixtures solely
  to exercise the evaluator, not downloaded ImageNet datasets. Replaying the
  historical agent's recovered code scored 0.785. A new Codex/Astra-high run
  also scored 0.785, with all 40 computed values matching the historical code
  replay within 2.3e-16. Both used the cached model statistics and declared no
  downloaded datasets; the published VM score was 0.785. This is one trial,
  and the actual VM output was not retained. That comparison preceded this
  reconstruction and used a different local image identity; requalification
  remains necessary. A task-scoped private asset draft has now been pulled by
  immutable revision and all 986 files checked against the pinned runtime tree,
  inputs, references and oracle, using ALE [#31](https://github.com/AgentsLastExam/ale/pull/31).
  The immutable-asset rebuild timed out during image preparation under high
  host I/O load. A subsequent hosted run downloaded and hash-checked all 986
  files from draft #27, built both ownership recipes and compared 1,147
  task-visible entries ([run 39427918704](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39427918704)).
  Contents, file hardlinks, ownership and modes matched; 151 directories had
  different link counts, whose impact has not been established. Both hosted
  images reported the same size, 2,078,191,797 bytes. The current recipe also
  passed untouched/oracle validation 0/1 with the synthetic dataset fixture.
  This used Task source `22616a4`, engine `4f646e21a0f71caa35ee4bc0db8faa4b990f8897`,
  two CPUs and an 8 GiB host; the earlier model comparison used a different
  image. Full-resource validation, a fresh same-agent comparison and ALE PRs
  #14 and #15 remain outstanding.

- `merfish_image_decoding_segmentation_1` reconstructs the original 17 TIFFs,
  runtime lock and script from SHA-256-pinned v1.1 objects. The official uv
  0.11.3 and CPython 3.11.15+20260325 archives are pinned separately; uv installs
  the matching VM binary and relocates its system configuration. The frozen
  Starfish/Cellpose environment and Cellpose weights are installed on demand,
  as in the VM trajectory. The separately reconstructed verifier retains the
  unchanged v1.1 scoring code and protected benchmark. All 28 input files and
  the runtime script match the original bytes. A clean reconstruction passed
  untouched/oracle ALE validation 0/1 (`validate-3d1da46f`) using the local
  artifact-selection engine containing unmerged PRs #14 and #15 and the local
  PR #18 tolerance patch. The deterministic oracle copies reference transcript
  locations and uses a synthetic 25-region mask to exercise scoring; it is not
  an image-analysis solution. A prior runtime smoke test installed 83 locked
  packages and imported Starfish, Cellpose, NumPy 1.26.4 and PyTorch 2.3.1+cu121,
  matching the recorded VM versions. A fresh Codex/Astra-high Docker run and the
  historical VM both scored 0.825; each completed the requested pipeline and
  reported 28 nuclei, but their transcript counts differed and the original VM
  submission and component scores were not retained. Private asset draft
  [#89](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/89)
  contains 36 task-scoped files, including the separately held scorer reference
  and four synthetic oracle files. A clean pull matched all recorded hashes and
  executable bits. Its committed image and clean-pulled draft passed hosted
  untouched/oracle 0/1 ([run 39487494915](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39487494915))
  using source `dc1cc55`, engine `1d37717`, a 2-CPU/6-GiB solver and a
  2-CPU/4-GiB verifier on an 8-GiB host. The oracle is a scorer probe.
  Full-resource validation of this source and asset revision, a new same-agent
  comparison, required engine changes and final publication remain pending.

- `ltmle_targeted_bootstrap_simulation_study` is a Docker draft. A task-local
  materializer restores the 92 release inputs, 41 hash-locked R package sources,
  and nine encrypted reference files; it hard-links shared inputs and sources
  between solver and verifier stages where possible. Set `ALE_V11_LTMLE_PACKAGE_DIR`
  to an optional cache of the locked archives. The revised image drafts install
  Posit's pinned R 4.3.2 package, those sources, and the task's own `lmtp` source.
  Both images explicitly install C/C++ and Fortran build tools: the locked
  `nnls` source requires compilation and contains Fortran. They also install
  `pkg-config` and zlib headers and check native `data.table` gzip writing at
  build time; the cached original package supports it. Both revised images built
  successfully in an isolated tmpfs Docker store. The solver and verifier images
  report sizes of 2,333,431,673 and 2,449,028,093 bytes respectively; they are
  temporary local images, not published images. Their build checks passed and
  `La_library()` reports the same pthread OpenBLAS 0.3.20 path recorded in the
  historical VM, but this path match does not establish numerical equivalence.
  A build-time check uses the public runtime manifest to check all 41 package
  versions and 18 function fingerprints. The Posit R executable is not byte-identical
  to the VM's, so numerical equivalence still requires explicit testing. The
  materialized inputs and private references pass the original hidden evaluator's
  contract checks, and the runtime check passes against the original VM packages.
  An isolated reinstall of `data.table` 1.18.2.1 from its locked source on the
  original R succeeds, despite the warning in the frozen evaluator; that probe
  did not include the compression development headers used by the image draft.
  The reconstructed historical scripts passed their runtime manifest and
  targeting self-test as an unprivileged user in the solver image. Their full
  200-replication public replay completed in 1,081 seconds using initially two,
  then four CPUs. The frozen public raw contract passed on 800 rows; the eight-row
  summary passed and is byte-identical to the expected summary. The raw CSV is
  not byte-identical to the reference. The hidden rerun initially failed because
  root owned its scratch output directory. The restricted launcher now makes that
  directory agent-owned, and a real isolated hidden rerun passed. ALE validation
  with reconstructed outputs and a test-only stub report judge returned 0 for an
  empty submission and 1 after the numerical checks (`validate-9bd00478`). This
  exercised capture and the separate verifier using two CPUs, 8 GiB and no egress;
  the test-only Dockerfiles referenced the actual prebuilt task images. The stub
  does not establish a real report-judge score. A configured report judge, full
  declared resources and a fresh same-agent evaluation remain to be checked.

  The unchanged numerical scorer and hidden rerun are retained, with submitted R
  code executing as the unprivileged agent in isolated scratch. The report criterion
  is passed to ALE's configured LLM judge; its model/transport must match the
  historical judge for a meaningful comparison, and ALE's rubric protocol differs
  from the original JSON protocol. The criterion now retains the original scientific
  instructions but requests evidence in ALE's `reasoning` field, removing the old
  conflicting JSON schema. Three offline tests compare the criterion to the frozen
  source and exercise ALE's request and pass/fail response parsing with a fake
  endpoint; they do not measure a model's judgment. A second ALE validation ran
  the numerical gates, report extraction and actual ALE Judge protocol with a fake
  provider response (`validate-17ececae`); untouched and oracle returned 0/1, but
  no model was called. A separate live comparison sent the reconstructed report
  to the frozen original report checker and ALE Judge using the same GPT-6 Astra
  high gateway: both passed. This checks one report and does not make the
  earlier fake-provider ALE validation an end-to-end live-Judge run. An earlier
  negative rerun probe using the original
  runtime reached the candidate-failure gate. A historical Codex/Astra-high VM
  run at the exact task revision scored 1.0. Its scripts were reconstructed from
  the archived operations, but the final files and independent hashes were not
  retained. The recovery and its limits are documented in
  [`reports/ltmle-historical-recovery-audit.md`](reports/ltmle-historical-recovery-audit.md).
  The pinned R source packages and remaining build requirements are audited in
  [`reports/ltmle-build-readiness-audit.md`](reports/ltmle-build-readiness-audit.md).
  Full live-Judge ALE validation and fresh model evaluation remain. Private
  [draft #110](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/110)
  now contains the reconstructed candidate alongside solver and verifier assets
  at revision `8c9ced42e162b242ce836cef500c7162378b8d38`. A clean pull matched
  all 284 files and executable bits. The candidate is not yet a fully validated
  oracle; the draft remains incomplete for release. See
  see [`reports/ltmle-partial-asset-draft.md`](reports/ltmle-partial-asset-draft.md).

- `healthcare_tcga_luad_survival_kras` has a Docker image with the original
  R 4.5.3 and task-specific library closure, the unchanged scorer and a separate
  verifier. All eight packages checked by the VM agent load, and untouched/oracle
  validation passed 0/1 (`validate-271bbde1`). The full-score oracle combines
  archived reference outputs with the agent's recovered analysis script; it is
  a scorer fixture, not a new GDC download. A fresh Codex/Astra high run using
  separate verification scored 0.84, matching the VM; final asset publication
  remains pending. The earlier image omitted five R packages present in the VM
  (`MASS`, `boot`, `mgcv`, `nlme`, `nnet`). The revised draft pins all 152 R
  package sources, including these five, and reconstructs release inputs and
  private reference assets. The private oracle uses the release output examples
  and a marked, non-runnable scaffold to exercise scorer gates; it is not an
  independent scientific analysis. This reconstructed fixture scores 1 locally.
  The earlier agent score does not qualify the revised image; a new same-agent
  comparison remains necessary.
  A hosted build of the committed recipe failed when the pinned Ubuntu snapshot
  returned repeated 502/503 responses. A diagnostic first-layer build using the
  signed snapshot indexes, the Ubuntu archive and snapshot fallback for missing
  older packages succeeded ([run 39487205332](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39487205332));
  A full test-only image using that fallback subsequently passed ALE
  untouched/oracle 0/1 with 2 CPUs, a 6-GiB solver and a 2-GiB verifier on an
  8-GiB hosted runner ([run 39488036669](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39488036669)).
  The oracle is the scaffold-based scoring fixture described above. The task's
  Dockerfile now uses the same signed-index approach and restores the snapshot
  source after package installation. The committed recipe at `f1ef31d` and its
  164 hash-checked assets passed the same hosted untouched/oracle check
  ([run 39493169043](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39493169043));
  full-resource validation and a fresh same-agent comparison remain necessary.
  Private [draft #84](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/84)
  now contains the 164 task assets, including all 152 locked R sources. The
  inputs, isolated references and scaffold-based oracle were clean-pulled and
  hash-checked; the scaffold oracle does not independently validate the
  scientific workflow.
  The wrapper now reads required outputs in the original order. Four local
  capture/restore comparisons with ALE PR #26 matched the original evaluator:
  a positive fixture scored 0.9975, a missing output scored 0, and directory
  replacements in the first or last required output raised `IsADirectoryError`.
  These used a local Sandbox substitute; the hosted validation above exercised
  the complete container with the test-only fallback.
  Set `ALE_V11_TCGA_PACKAGE_DIR` to an optional directory of source tarballs to
  reuse local, hash-checked packages; absent entries are downloaded from their
  pinned sources and a present but mismatched cache entry remains an error.

- `nsclc_radiomics_cox_signature_v1` stages the original 422 CT volumes,
  421 masks and clinical split. A whole-tree content digest matches the source
  VM. Its scorer is byte-identical to v1.1 and the held-out labels remain in
  verifier-only assets. The archived agent's final model fit reproduced the
  recorded risk summary and score 0 (C-index 0.549760), and all 3,177 feature
  values for three replayed patients exactly matched the archived feature cache.
  Untouched/oracle ALE validation passed 0/1 (`validate-88e84387`). A fresh
  Codex/Astra high run with web search completed the same broad scientific workflow
  and scored 0.550060, versus the VM's 0 after its replayed C-index 0.549760 fell
  just below the 0.55 threshold. Different models and a hard score threshold explain
  why the displayed scores diverge despite nearly equal C-indices; this one trial
  does not establish full equivalence. The full historical feature extraction and
  asset publication remain outstanding. A draft materializer pins the 847 release
  inputs using SHA-256 values from GCS object metadata and reconstructs the
  verifier label file and reference-derived oracle from the encrypted release
  archive. Synthetic-input, original-reference, tampering and overwrite tests
  passed. A complete 13-GiB local-source reconstruction checked all 847 inputs
  against the pinned release hashes, and reconstructed the private reference and
  oracle. The staging run used the semantically equivalent pre-format script;
  a clean image build and ALE validation remain pending. The migrated wrapper
  also follows the original evaluator's zero score when the scorer command
  fails, such as with a missing or malformed reference. Six synthetic cases
  matched the original evaluator; full ALE revalidation is still pending. A
  read-only replay of the retained 83-patient risk CSV with the byte-identical
  frozen scorer again returns C-index 0.549760 and score 0, consistent with the
  historical result. The wrapper now preserves the numerical score when an
  oversized candidate ID makes its diagnostic exceed ALE's raw-value limit.
  Seven wrapper tests pass locally; they do not exercise
  the scientific runtime, the 13-GiB inputs or a full container. A further
  seven local frozen-entrypoint comparisons use the actual scorer and ALE's
  selected-file capture/restore: the reference-derived oracle, reconstructed
  historical prediction and retained Docker prediction match at 1, 0 and
  0.55006 respectively; four invalid or missing candidates also match. The
  session is a local substitute and the historical CSV is reconstructed, not
  retained from the original VM. See `historical-artifact-probes/nsclc_capture_probe.py` for its
  required locally available assets and predictions.

- `silicon_bse_absorption` and `mose2_bse_absorption_soc` are independent Docker
  drafts. Their instructions and input hashes match the VM after relocating the
  task root, and their task-local wrappers retain the original QE/BerkeleyGW
  tools; MoSe2 also retains the original serial spinor converter. The silicon
  historical workflow scored 0.982574, matching the VM, on an earlier image
  with the same VM Python libraries. The MoSe2 historical replay completed all
  36 dielectric q-points and was paused during GW to reduce host load; its
  retained working directory is approximately 13 GiB.

  Each Dockerfile now reconstructs the hash-pinned public QE/BerkeleyGW runtime
  and the same 3,607 pinned VM Python files during image build. The identical
  runtime layers can be shared; the 1.08 GB QE archive and expanded Python tree
  are no longer staged separately as task assets. The materializers reconstruct
  only task inputs, software and isolated references. Private drafts
  [#85](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/85)
  and [#86](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/86)
  were clean-pulled and checked against all 22 and 16 pinned asset hashes and
  executable bits. On hosted runners, the old and new silicon and MoSe2 images
  matched across 56,778 and 56,784 runtime, Python and task paths, respectively,
  including bytes, modes, ownership and links. Each passed untouched/oracle 0/1
  with test-only limits of 2 CPUs and an 8-GiB host
  ([run 39482998846](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39482998846)).
  The oracles copy reference outputs to check scoring; they do not solve the
  physics. Full-resource validation, MoSe2 replay and fresh same-agent comparisons
  remain. The tasks require ALE's selected-file capture changes.

- `simglucose_safe_basal_control_instance_1` is an in-progress Docker draft. Its
  original hidden simulator, lockfile and scoring function run in a separate
  verifier; its public input and archived instruction remain agent-visible. The
  historical controller was recovered byte-for-byte from VM telemetry; its
  metadata was reconstructed to satisfy the original submission contract. A
  clean Task copy rebuilt all inputs and encrypted references from hash-pinned
  release sources. Its 72-episode ALE replay scored 0.48634211134211125, exactly
  matching the VM; untouched scored 0 (`validate-1d496c70`). ALE correctly
  rejects this partial-credit candidate as a full-score oracle. A valid complete
  oracle, a new same-agent run, final asset publication, and the unmerged
  artifact-exclusion feature remain necessary. The private asset draft has
  been pulled and checked against the original file hashes.
  The manifest now also opts into ALE PR #29 so missing input or output roots
  can reach the verifier while runtime caches stay excluded. Six local
  comparisons matched the original evaluator for missing submissions and a
  complete submission; the hidden simulator was stubbed in the complete case.
  This revision also replayed all 72 episodes on the reduced-resource hosted
  runner with the same 0.48634211134211125 result; full-resource validation
  remains. The verifier now copies the captured runtime project and lock in the
  original order before starting a complete submission, preserving failures
  when either file is missing. Six source-entrypoint and capture comparisons
  passed using synthetic simulations; a real simulator rerun of this change is
  still needed. The verifier still uses its fixed environment rather than
  resolving modified runtime files with `uv run`, so dependency changes and
  corrupt locks can differ from v1.1. Two additional synthetic offline cases
  confirmed that the frozen launcher fails for a corrupt lock or unavailable
  dependency while ALE scores with its fixed environment; the runtime difference
  remains unresolved. See
  [`reports/simglucose-runtime-boundary.md`](reports/simglucose-runtime-boundary.md).
  An initial-state probe using the checksum-pinned SimGlucose 0.2.11 wheel found
  one of 72 hidden episodes starts outside the scored glucose range before the
  controller acts. Given the original time-in-range formula, this bounds a
  conforming controller's score by 0.999971124971125 even with no catastrophic
  episodes. The probe used SciPy 1.18.1, NumPy 2.5.4 and pandas 3.0.6 instead of
  the verifier's locked versions; it must be repeated in the locked runtime.
  Validation must preserve the raw score rather than rescale it to meet an exact
  oracle score of 1.

- `computational_materials_science` uses the original checksum-pinned QE and
  BerkeleyGW runtime and its unchanged shared physics scorer. The `pw.x` and
  `epsilon.cplx.x` binary hashes match the v1.1 VM, and all staged inputs and
  launcher match the mounted image. Untouched/oracle validation passed 0/1
  (`validate-64087114`). The archived Codex workflow was reconstructed and
  replayed through SCF, NSCF, pw2bgw, epsilon, sigma and inteqp. Its DFT gap
  0.514204538 eV, GW gap 1.308397001 eV and 0.988244 score match the recorded
  VM. The original output bytes were not retained. The workflow creates
  arbitrary intermediate symlinks; normal artifact collection rejects them.
  A local engine change selects the three scorer inputs without traversing other
  paths and passed separate-verifier untouched/oracle validation 0/1
  (`validate-ab243695`). [Engine PR #15](https://github.com/AgentsLastExam/ale/pull/15)
  must land before this manifest works. An exploratory fresh Codex/GPT-6 Astra
  high run produced 0.988311 versus the VM's 0.988244 with the same QE-to-GW
  workflow, but used shared verification with artifact collection disabled. A
  fresh comparison using the production separate verifier and asset publication
  remain open.

  The task-local materializer reconstructs the original release inputs, launcher
  and protected references. The earlier 15 staged files matched the prior copy;
  the rebuilt task passed untouched/oracle validation 0/1 (`validate-5d81053d`)
  with the local selected-file engine patch. The image now fetches and verifies
  the public 1,077,852,979-byte runtime archive at build time, before copying
  task-specific inputs, so that layer is reusable and the archive need not be
  staged as an asset. A hosted comparison matched 52,852 runtime and task paths,
  contents, permissions, ownership and symlinks and passed untouched/oracle 0/1
  ([run 39478321832](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39478321832)).
  This used reduced resources; the reference-copy oracle checks scoring only.
  Full-resource and fresh same-agent validation remain.

- `climate_prediction` stages the masked Zarr input and original locked Python
  runtime, with its unchanged scorer running under the VM's Python 3.11.15,
  NumPy 1.26.4 and pandas 2.3.3 in a separate verifier. The original positive
  fixture gives untouched/oracle scores 0/1 (`validate-50128473`); it contains
  the held-out predictions and is available only to the oracle. Replaying the
  archived agent's recovered script reproduces its logged model selection and
  prediction ranges and scores 0.5304, exactly the recorded VM score. Original
  scored outputs and VM verifier diagnostics were not retained. A fresh
  Codex/Astra high run scored 0.5339 with a similar training-only pipeline;
  that trial predates the clean reconstruction and used a different
  image. The task-local materializer reconstructs the 1,160 Zarr objects from
  the v1.1 release, eight other solver files from the original bucket, and three
  verifier and six oracle files from the encrypted v1.1 reference archive. All
  1,177 reconstructed files match the earlier staging byte for byte. The v1.1
  Zarr itself matches the original bucket; the visible prompt differs in wording,
  so the historical VM's original prompt is retained. The oracle copies reference
  predictions and tests scoring, not an independently trained model. Clean
  untouched/oracle validation passed 0/1 (`validate-1947fa28`) with local engine
  `de1f1f4`. A fresh same-agent run against the rebuilt image scored 0.5340,
  again close to the historical VM's 0.5304; both used training-only ridge models,
  with different feature and validation choices. The historical output was not
  retained; its recovered script replays at exactly 0.5304. Both Docker runs
  used local assets before publication. The 1,177 files were subsequently
  published in private draft #120 at `18d944be7e5cc80bafe8144f2b60de2ec8a9c108`;
  a clean ALE pull matched every file's SHA-256 and executable bit. This checks
  the published assets, not a run of this exact revision.

  The current draft captures only the input metadata and the six output paths
  read by the original scorer, preserving directory types and following selected
  file links. Twelve local comparisons using the v1.1 entrypoint, its unchanged
  NumPy 1.26.4 / pandas 2.3.3 scorer, and ALE's separate-verifier capture match
  scores for full, partial, missing, invalid, directory and linked inputs. This
  avoids copying unrelated task files and runtime caches during verification.
  It requires ALE PRs #15, #25 and #26. A full Docker validation and fresh-agent
  comparison of this manifest revision are pending; the runs above used the
  previous artifact manifest. Run the probe from that engine checkout with
  `ALE_V11_SOURCE_REPO` pointing to the frozen release:
  `uv run --with numpy==1.26.4 --with pandas==2.3.3 python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/climate_capture_probe.py`.
  The separate verifier does not reproduce solver-side runtime changes: the
  original executes the solver's wrapper using `uv run --frozen`, whereas this
  draft scores in a separate environment. The offline synthetic
  `climate_runtime_gap_probe.py` uses the fixed source entrypoint and scorer:
  a missing or failing wrapper or missing or invalid lock yields 0 in v1.1 and
  0.95 with the independent scorer; a wrapper printing a score yields that
  score in v1.1. A missing bootstrap alone does not change the score because
  the original ignores its return code. This is a known behavior difference,
  not a Docker validation. Running solver-controlled code alongside private
  reference assets would expose those assets, so no such change is made here.
  With a valid locked wrapper, changing the project specification alone does
  not change the frozen-lock score; a custom wrapper can also return a score
  without a lock. Those cases rule out treating lock checks as a complete fix.
  A separate capture probe shows why a missing staged wrapper does not prove
  it was absent when v1.1 ran: see
  [`reports/climate-runtime-isolation-audit.md`](reports/climate-runtime-isolation-audit.md).
  The ALE verifier now follows the original entrypoint when its scorer fails
  or emits an invalid last line, and keeps a finite score when metrics contain
  NaN, omitting only the non-JSON report. The new cases passed locally, not in
  a complete Docker run.
  The frozen v1.1 scorer also awards 0.55 skill credit to an all-NaN
  prediction: Python's min/max clamp maps the NaN skill to 1. With an accepted
  CSV the result is 0.60. `migration/v1.1/tests/climate_nan_score_probe.py`
  reproduces this with synthetic arrays and a stubbed valid-CSV branch; the
  migrated scorer deliberately retains the source behavior, so the issue is
  unresolved rather than a claimed scoring fix.

- `mpc_control_building_v1` rebuilds EnergyPlus 22.1.0 from a checksum-pinned
  upstream release and restores three VM inputs absent from the older GCS copy:
  the driver, starter controller and canonical baseline. Their bytes match the
  archived VM trajectory. EnergyPlus ran the staged IDF/weather successfully,
  and ALE untouched/oracle validation passed 0/1 (`validate-da6da71e`). The
  oracle uses an artificial full-score fixture produced with the official driver
  and visible validation trace; it tests scorer plumbing, not model quality. The
  task-local materializer reconstructed all image inputs from hash-pinned v1.1
  and upstream sources; a clean reconstruction passed 0/1 (`validate-947bac6d`)
  on engine `f516c42`. The scoring probe is generated during oracle validation.
  The archived controller was recovered byte-for-byte and its original driver
  reproduces the reported metrics and 0.964773 score. A fresh Codex/Astra high
  run scored 0.946702, generated all required files and independently ran
  EnergyPlus and the official driver twice. Both runs share the same baseline
  metrics and RC score; controller decisions differ. Asset publication remains
  necessary.

- `hst_acs_wfc_visit_reduction` runs the captured candidate with the original
  wrapper against the visible visit and both evaluator-only visits, and uses
  the unchanged scorer in a separate verifier. Untouched/oracle validation
  passed 0/1 (`validate-6fb65f42`); the oracle replays the original positive
  fixture rather than implementing a general scientific reducer. Its task-local
  materializer reconstructs all visible inputs and protected hidden visits from
  hash-pinned release sources and generates the reference-replay probe. The clean
  reconstruction passed 0/1 (`validate-1b21aa79`) on engine `f516c42`; all 15
  replayed reference files match the previous probe byte for byte. The materializer
  now generates the probe with fixed ZIP metadata and uncompressed members, so
  the same inputs yield identical bytes across build times and zlib versions.
  Local checks compared the prior and updated probe code and all 15 reference
  members across three visits; fresh container validation is still required.
  The archived
  Codex script reproduces all four logged visible-visit shifts and scores 1.0
  on that visit. Under the same locked dependencies, the migrated evaluator
  returns 0 because the script's fit fails on the first hidden visit; the
  historical VM also scored 0, but did not retain failure diagnostics, so the
  cause there cannot be asserted. The verifier now collects the candidate's
  generated ordinary files with the original `find`/filename processing before
  scoring, without following symbolic links. Twelve local synthetic cases match
  the frozen evaluator, including a linked required output (previously scored
  1 by the migrated scorer instead of 0). A normalized filename containing a
  `..` path component is rejected to prevent writes outside the temporary
  scoring directory; the original does not include this safeguard. The changed
  manifest also opts into ALE PR #29 so missing roots reach the verifier while
  runtime environments remain excluded. Four local capture/restore cases match
  the original zero or error for missing output, input and software directories.
  An unrelated dangling link in an included input still causes capture failure,
  although the original may return zero; this remains unresolved. The changed
  verifier and manifest still need fresh Docker validation and a model run. A
  private asset draft has been pulled and checked; final publication remains.

- `phonon_dispersion_thermodynamics` stages the original problem, optional
  runtime manifest and private numerical reference with the unchanged scorer.
  Untouched/oracle validation passed 0/1 (`validate-22070267`). Replaying the
  archived agent's script with its recorded Python and package versions matches
  its logged numerical results and scores 0, as in the VM; the original scorer
  identifies DOS, thermodynamics and low-temperature heat-capacity mismatches.
  A fresh Codex/Astra high run with web search also scored 0; both runs produced
  all five artifacts and reported normalized DOS and similar high/low-temperature
  behavior, but the scorer rejected the numerical arrays. The exact DOS-bin
  failure differs in the fresh run, so matching scores are not proof of full
  equivalence. Asset publication remains necessary.

  The selected-file manifest now opts into ALE PR #32 to omit unreadable
  outputs: the original evaluator catches a failed read and scores zero,
  whereas artifact capture previously failed before verification. A malformed
  scalar may also produce more than ALE's 64 KiB diagnostic limit; the wrapper
  retains the original score and records a bounded failure sample in that case.
  Eleven local comparisons of the pinned entrypoint, live verifier and restored artifacts
  matched, including unreadable, missing, invalid, linked and numerical
  mismatch cases. This uses a local Sandbox substitute and NumPy 2.5.4; the
  verifier image uses 2.4.4. Selection and missing-root capture require ALE
  PRs #15 and #25. Full container validation of the new manifest and a fresh
  same-agent comparison remain pending. Run
  `migration/v1.1/historical-artifact-probes/phonon_capture_probe.py` from an ALE engine containing
  PR #32 with `ALE_V11_SOURCE_REPO` set to the frozen source and
  `ALE_V11_SCIENTIFIC_SITE_PACKAGES` to a NumPy installation.

- `abm_hangzhou_metro` carries the original AFC, GIS and network inputs and
  public-model scorer. The task-local materializer reconstructs all 12 visible
  inputs and runtime wrappers from hash-pinned v1.1 release objects; their bytes
  match the earlier image. The clean reconstruction passed untouched/oracle
  validation 0/1 (`validate-3047871b`, engine `de1f1f4`). The oracle uses the
  evaluator's seeded public simulation, so it tests scorer plumbing rather than
  an independent simulation. The archived agent's code was rerun with seed 42 in
  the migrated image: all 1,264,325 passenger rows are byte-identical to the
  public model output, the recorded diagnostics and report metrics match, and
  the original scorer returns 1.0, matching the VM. A fresh Codex/Astra-high
  Docker run also scored 1.0; its 1,264,325 parsed passenger records match the
  historical script replay row for row, with only CSV newline bytes differing.
  The historical VM submission was not retained. All 12 task inputs and software
  files have now been clean-pulled and checked for hashes and executable bits at
  private [draft #79](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/79),
  revision `1a8dbea12b2a65ef7189824bfbbeacc0b7098e97`. On a 2-CPU, 8-GiB
  hosted runner, untouched/oracle scored 0/1 and the generated 1,264,325 rows
  and R²/RMSE diagnostics matched the earlier historical replay
  ([run 39473619882](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39473619882)).
  Full-resource and fresh same-agent qualification of this exact asset revision
  remain.

- `ketcher_smiles_reproduction` stages the original RDKit evaluator packages as
  a byte-verified archive to avoid thousands of slow QEMU file transfers.
  Untouched/oracle validation passed 0/1 (`validate-0d311b81`), and replaying
  the archived agent's SMILES with the original verifier scores 1.0, matching
  the VM. The two verifier assets and reference-copying oracle are staged in
  private [draft #97](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/97)
  at `831c77d35ab25ceaab6521bc75ac0bcd37a80945`; all three files and their
  executable-bit metadata match the earlier validated local assets after a
  clean pull. The input and Ketcher shortcut remain in the shared Windows VM.
  The wrapper now checks for the reference before invoking RDKit, matching the
  frozen source in seven local entrypoint cases. The byte-identical RDKit scorer
  also scored the staged reference and invalid SMILES 1 and 0 locally. Windows
  revalidation, a new same-agent run and a sanitized, portable shared Windows
  image remain necessary; the current local image is a probe only.

- `ranking_node_feature_parity_recovery_instance_1` rebuilds the original seeded
  `/workspace`, including its protected sentinel and frozen pytest runtime, and
  uses the original two-run verifier, running the candidate as the same
  non-root user as the original VM. Untouched/oracle validation passed 0/1
  (`validate-75455264`). The archived agent's reconstructed candidate frees the same 314,572,800 bytes in
  two files as its recorded first run; on verifier replay its second run fails
  and the original scorer returns 0, matching the recorded VM score. The precise
  historical verifier diagnostics were not retained. The verifier matches the
  original JSON parsing in four synthetic comparisons and retains the original
  480-second scoring timeout, with additional time for ALE staging. Capture now
  selects the candidate, instruction, runtime environment and workspace seed;
  unrelated top-level input files are not transferred. Thirteen local comparisons
  match the original entrypoint for a synthetic complete workspace, seed archives
  and directories including links, unrelated broken links and FIFOs, and missing
  or invalid inputs. These stub id/uv, candidate execution and tests. A candidate
  directory scores zero without reproducing the original verifier's workspace
  preparation side effects. Selected directory trees can still contain links or
  special files that make capture differ from v1.1. The new selection requires
  combined ALE PRs #24, #25, #26, #28, #32 and #33. The existing private asset
  draft passed revalidation against this manifest on a 2-CPU, 8-GiB hosted
  runner with untouched 0 and oracle 1
  ([run 39459813601](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39459813601)).
  Full-resource validation, a fresh Codex run and final publication remain. To
  repeat the local comparisons with
  `ALE_V11_SOURCE_REPO` set, use the combined engine changes and run
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/ranking_capture_probe.py`.

- The v1.1 published task data and VM contain the selected `base` variant for
  `mp_checkpoint_consolidation_v2` and `obermeyer_bias_reproduction`. Other
  source-declared variants are outside the current migration scope.

- `obermeyer_bias_reproduction` preserves the original cohort, runtime wrapper,
  protected reference metrics and scorer. Untouched/oracle validation passed 0/1
  (`validate-fa700a50`). The recorded Codex script reproduces the historical three
  file sizes, reported cohort metrics and score 0.844908. The wrapper downloads
  its locked packages online as in that VM run; a network-isolated invocation fails.
  Artifact selection requires the unmerged capture change. Its materializer
  reconstructs the inputs and encrypted reference bundle from hash-checked release
  sources. A clean copy passed untouched/reference-copying oracle validation 0/1
  (`validate-f80d5817`); this checks scoring rather than independently producing
  predictions. Its private asset draft was pulled and checked; the pulled assets
  need current-engine container validation and a fresh same-agent run. Fifteen
  local original-evaluator, verifier and capture comparisons match for positive
  and partial scores, missing or invalid files, directory substitutions, check
  order and a linked prediction. Scored cases also match the original diagnostic
  payload. These use pinned release fixtures and a local Sandbox substitute, not
  Docker or an independent solver; they require ALE PRs #15, #25 and #26. With
  `ALE_V11_SOURCE_REPO` and `ALE_V11_ENGINE_REPO` pointing to the frozen source
  and combined engine, run `python migration/v1.1/historical-artifact-probes/obermeyer_capture_probe.py`
  with the staged assets. Candidate-controlled column names and patient IDs can
  make the original diagnostic exceed ALE's 64 KiB limit; the wrapper now
  preserves the score and records a truncation marker in that case. Three local
  frozen-entrypoint comparisons covered ordinary and oversized diagnostics;
  the updated wrapper has not been validated in a container.

- `healthcare_sap_group_sequential_nsclc` uses R 4.5.3, the original task inputs
  and unchanged scorer. Its Dockerfile at `72f6dd1` downloads and verifies 72
  pinned public R sources and a V8 archive during the build; the task-local
  materializer stages only the release inputs and isolated evaluator and oracle
  fixtures. All 12 task files from private draft #72 were verified after a clean
  pull. A hosted 2-CPU, 8-GiB run built the exact Dockerfile, replayed the
  recovered historical analysis without network and matched its JSON/CSV numeric
  results to 1e-8 and VM score 0.35; untouched/reference-fixture oracle validation
  scored 0/1 ([run 39460159783](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39460159783)).
  The reference-derived oracle checks scoring rather than independent statistical
  analysis. Full-resource validation and a fresh same-agent comparison remain.

- `aerospace_low_thrust_trajectory` is a Docker draft with the staged input,
  the v1.1 numerical verifier and the archived reference trajectory. Untouched and
  oracle validation passed 0/1 (`validate-82a87828`). The historical solver found
  the task runtime initially absent and rebuilt it with Python 3.11.15; the Docker
  image was adjusted to preserve that initial state and revalidation passed 0/1
  (`validate-50c324aa`). The task-local materializer now reconstructs seven visible
  inputs and wrappers, six protected verifier files and four oracle files from
  SHA-256-pinned v1.1 objects; all match prior copies byte for byte. A clean
  reconstruction passed untouched/oracle validation 0/1 (`validate-35f186db`)
  using the original numerical checks. The oracle copies reference trajectories;
  it is a scoring check rather than an independent solver. The Task now selects
  the four scored files relative to the task root, preserves missing-reference
  errors and skips the scorer's second reference validation for incomplete output.
  Twelve local comparisons exercised the frozen v1.1 entrypoint and ALE's
  separate-verifier capture with a small synthetic scorer, including reference
  validation order, missing files, links and partial credit; they did not rerun
  the numerical scorer. The materializer now moves each verified temporary
  payload on its final use and makes independent copies for earlier uses. A
  synthetic encrypted-archive test checked shared bytes, independent inodes,
  permissions and cleanup. For the four shared reference files this is expected
  to reduce peak staging by about 181 MiB; actual peak has not been measured.
  All 17 files were reconstructed and clean-pulled from private draft
  [#87](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/87),
  with pinned hashes and executable bits checked. The current image and assets
  passed untouched/oracle 0/1 on a hosted runner with test-only 2-CPU, 6-GiB
  limits ([run 39483894914](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39483894914)).
  This revision requires ALE PRs #15 and #25; full-resource validation and a
  fresh agent comparison remain, and the asset draft is not on dataset main.

- `chisel_verilog_alignment_seq_1` stages the original inputs, scoring logic,
  wrappers and VM toolchain. Untouched/oracle validation passed 0/1
  (`validate-bea696c5`). The historical firtool command produced byte-identical
  output offline, and the recorded answer scores 1.0 as in the VM. Firtool,
  Yosys, Python and jq run offline. The VM's sbt cache lacked resolved Scala
  dependencies; the rebuilt image's separately staged Maven cache permits offline
  compilation of a Scala 2.13.12 / Chisel 6.5.0 project. Revalidation passed 0/1
  (`validate-21003382`). The wrapper now also follows v1.1's missing-file and
  malformed-JSON handling; its selected output file is captured relative to the
  task root. Seventeen local comparisons against the frozen evaluator and ALE's
  separate capture and restore matched on full and partial credit, missing paths,
  JSON errors, BOMs, scorer errors and links. Three use the hash-checked release
  reference as an oracle and match at 1.0, 0.9 and 0.2; this is not an independent
  hardware solution. Set `ALE_CHISEL_REFERENCE_JSON` to that reference to include
  those cases. The extracted scorer has an identical
  syntax tree to the release. This requires ALE PRs #15 and #25. The default
  image now reconstructs the 260 pinned public toolchain and Maven dependencies
  during build instead of staging the 3.15 GB VM-derived toolchain archive.
  It checks the release's firtool, Yosys and sbt binary hashes and compiles the
  supplied Chisel source with networking disabled. The source recipe and 13
  clean-pulled files from private
  [draft #95](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/95)
  passed hosted untouched/oracle 0/1 with test-only two-CPU, 6-GiB solver limits
  ([pilot run 39496569497](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39496569497)
  and [committed-recipe run 39499149650](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39499149650)).
  The default materializer also reconstructed and hash-checked all 13 files
  without staging public runtime archives. The oracle copies the reference
  answer. Full-resource validation, a fresh same-agent comparison and final
  asset publication remain pending.
- `newyear_keygen2` is a Windows draft based on the original crackme and its
  evaluation-time half-hour-slot algorithm. Its shared VM image is an
  unpublished local integration probe; untouched/oracle validation passed
  0/1 (`validate-b2b31676`). The tested oracle's single `solve.py` is now in
  private asset [draft #101](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/101)
  at immutable commit `e19cb7c9cb761e6e475cfc7616aa16b26c6067cc`; a clean
  pull matched its SHA-256 and non-executable mode. The earlier QEMU run predates
  that revision. A fresh agent comparison and sanitized, portable shared image
  remain necessary.

- `tris_crackme` preserves the v1.1 Windows per-user registry gate. The shared
  Windows image is an unpublished local integration probe. Untouched and oracle
  validation passed 0/1 (`validate-4ad40b68`); the historical Codex run scored
  0.0 even though it reported registration in the 32-bit machine registry. A fresh
  agent comparison and a sanitized, portable shared image remain necessary.
  Private draft [#102](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/102)
  contains the same oracle `solve.py` used in that QEMU validation; a clean
  checkout of commit `752a62b3d5b6fb1d48c165dfa39212d2bf8a0153` matched
  SHA-256 `aa3bcc24332990efefcfecc823aec34c1064da72ca598f086b26d765683810cf`
  and Git mode `100644`. The verifier returns 0 for registry read failures and
  preserves numeric zero as `"0"`, matching PowerShell's string conversion for
  DWORD values. Nine frozen-entrypoint comparisons matched for valid and invalid
  credentials, numeric values, missing keys and query errors using a registry
  stub; this does not test the actual Windows registry or GUI. Final publication
  and Windows revalidation of the revised verifier remain pending.

- `ct_geometry_calibration_catphan` stages the original three input files, the
  VM-matched LEAP 1.26 CPU binary and Python dependencies. The nominal
  reconstruction exactly reproduces the historical MSE and SSIM. A reconstruction
  using historical final geometry parameters scores 1.0, matching the VM. Untouched
  and oracle validation passed 0/1 (`validate-40ef3a1e`). The historical submission
  files were not retained. The ALE wrapper was subsequently corrected to score
  empty image bytes as 0 and check missing outputs before missing references, as
  v1.1 does. A direct comparison with the original scorer agrees on missing,
  empty, identical, near-reference, and poor reconstructions; the hosted run above
  validated this wrapper revision with reduced resources. A fresh agent comparison
  and asset publication remain. The revised separate verifier uses a temporary uv
  cache; its full-resource behavior and rebuilt size remain to be qualified. The Task now selects both scored paths
  relative to the instance root and preserves a selected path's directory type.
  Fifteen local comparisons against the frozen v1.1 evaluator and ALE's separate
  capture and restore matched for synthetic SSIM/MSE cases, missing or empty
  files, invalid data, selected directories, and links. They used the verifier's
  pinned NumPy, SciPy and scikit-image versions, with dependencies staged in
  temporary memory. This revision requires ALE PRs #15, #25 and #26; a hosted
  clean build passed 0/1 with reduced resources, while full-resource validation
  remains.

- `limited_angle_ct_dps_reconstruction` stages the original sinogram, model
  checkpoint, runtime wrappers and VM-matched LEAP CPU library. The verifier uses
  the original PSNR/SSIM scorer with protected reference data. Untouched and
  oracle validation passed 0/1 (`validate-eb36e75e`). Its task-local materializer
  reconstructs 14 solver files, the protected reference and oracle fixture from
  hash-pinned v1.1 objects and the original v1.1 source's vendored LEAP files;
  all match the previous staged files byte-for-byte. The clean reconstruction
  passed 0/1 (`validate-72950601`, engine `de1f1f4`) before the later artifact
  selection change described above. The oracle copies the
  reference image and tests the scorer, not a new CT reconstruction. The historical offline
  bootstrap failure and inherited Torch/NumPy/LEAP runtime are reproduced. A
  historical reconstruction replay matches the five initial residuals and its
  first DPS residual exactly; by DPS step 5 it differs slightly and runs much
  slower. The full replay and fresh agent comparison remain outstanding.
  The updated artifact selection needs the engine change, and its assets must be
  published. Private asset draft
  [#91](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/91)
  was clean-pulled and all 16 hashes and executable bits matched; final
  publication remains pending. The committed image and draft passed hosted
  untouched/oracle 0/1 ([run 39489170063](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39489170063))
  using source `dc1cc55`, engine `1d37717`, test-only solver and verifier limits
  of 2 CPUs and 6 GiB, and an 8-GiB host. The oracle copies the reference;
  full-resource behavior and a new same-agent comparison remain pending.

- `flusight_offline_hosp_forecast_2024_12_14` stages the original historical
  snapshot, runtime manifest and wrappers, with the original hidden forecast scorer.
  Untouched/oracle validation passed 0/1 (`validate-9a9d7fed`). Replaying the
  archived agent's forecast reproduces the four reported national forecasts and
  scores 0.6895546319022189, matching the VM. The archived submission itself was
  not retained. A fresh same-agent run and asset publication are still necessary.

- `reddit_ai_post_codebook_boolean_coding` preserves the Windows workbook inputs,
  launcher scripts and original 3,705-cell scorer. Rebuilding the archived agent's
  workbook from its saved coding decisions gives exactly 0.8685560053981106,
  matching the VM score. Untouched/oracle validation passed 0/1 in Windows ALE
  (`validate-72c98ef4`). Private draft #115 contains the verifier workbook and
  reference-copy oracle, both matched to the original release archive and a
  clean pull; see [`reports/reddit-asset-audit.md`](reports/reddit-asset-audit.md).
  A new same-agent run and the shared VM image remain pending.

- `mp_checkpoint_consolidation_v2` stages all eight original shards and the
  original scorer. Replaying the archived agent's reconstruction produces all 135
  expected tensors exactly and scores 1.0, matching the VM. The historical agent
  observed CUDA-enabled Torch 2.11 while the Docker draft uses the CPU build;
  numeric execution and availability can differ. Its task-local materializer
  reconstructs the visible inputs, six verifier files and oracle reference from
  hash-pinned v1.1 objects; all 29 staged files match their previous copies. A
  clean reconstruction passed untouched/oracle validation 0/1
  (`validate-1b9f48c2`) with separate solver and verifier images. The oracle
  copies the protected checkpoint to test scoring; it is not a checkpoint
  reconstruction solver. A fresh Codex/Astra-high Docker episode also scored
  1.0, with all 135 tensors matching the reference exactly and a successful
  re-sharding check against all 246 source tensors. The revised materializer
  moves single-use raw downloads within staging instead of duplicating them;
  the eight local shards total about 312 MiB. A synthetic reconstruction checks
  unique, shared and encrypted assets. The separate verifier now uses temporary
  uv caches; its rebuilt image size and scoring still need validation. Private
  asset draft [#90](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/90)
  was clean-pulled and all 29 asset hashes and executable bits matched. The
  committed image and clean-pulled assets passed hosted untouched/oracle 0/1
  ([run 39488679795](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39488679795))
  using source `dc1cc55`, engine `1d37717`, and test-only solver and verifier
  limits of 2 CPUs and 6 GiB on an 8-GiB host. The oracle copies a reference.
  Full-resource checks, a new same-agent comparison and final asset publication
  remain pending.

- `power_10kv_feeder_reliability_001` retains the v1.1 scientific contract,
  five matching input hashes, reference and unchanged leaf-level scorer. It
  collects the input as well as output so the original input-integrity diagnostics
  can run. Untouched/oracle validation passed 0/1 (`validate-4d3f6d0b`) before
  the later artifact selection change described above. A later exact-revision
  Codex/Astra-high VM record scored 1.0. A private asset draft has been pulled and checked;
  final publication and current-revision revalidation remain.

- `marc_remediation_folio_overlay` uses the VM's Python 3.12.13 and original
  protected evaluator. Untouched/oracle validation passed 0/1 (`validate-1d88a822`).
  The oracle replays the historical Codex agent's solution patch, regenerates the
  public outputs and passes both hidden cases, matching the historical score 1.0.
  Its materializer reconstructs release inputs, isolated references and a pinned
  archive of the original runtime; the solver and verifier contexts share the
  archive via a hard link when possible. The current compact assets reduce the
  earlier 1,383 staged files to 61, and the two archive paths point to one Git/LFS
  object in private draft #77. All files passed a clean pull. On a 2-CPU, 8-GiB
  hosted runner, the exact promoted Dockerfiles matched the previous images'
  runtime binary, 661 library file contents and modes, Python paths and selected
  interpreter configuration, then passed untouched and historical-solution
  oracle 0/1 ([run 39469536643](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39469536643)).
  Timestamps and generated bytecode caches were not compared. Full-resource,
  fresh same-agent comparison and final publication remain.

- `legal_dr_fees_01` rebuilds the release's seven documents, task input,
  protected reference and original Python runtime from hash-pinned sources.
  Private [draft #78](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/78),
  revision `68d2be336c257f6ac50ed5069418c1e4a2447c48`, contains 18 compact files,
  all checked on a clean pull. The promoted Dockerfile matched the prior image's
  binary, all 661 runtime library file contents and modes, paths and selected
  interpreter settings, plus solver-visible task files, ownership and modes.
  On a 2-CPU, 8-GiB runner, untouched and reference-derived scoring fixture
  returned 0 and 1 ([run 39470839895](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39470839895)).
  A submission reconstructed from the historical agent patch scored 1 through
  ALE, matching the VM record ([run 39471412986](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39471412986)).
  Timestamps and generated bytecode caches were not compared. Full-resource and
  fresh same-agent validation remain. The reference-derived oracle checks the
  grader; it does not solve the legal analysis. The original VM Python archive
  is described in [`runtime/python312`](runtime/python312/README.md).

- `sumo_urban_am_peak_calibration` retains the original SUMO 1.26 lock,
  wrapper and protected 12-gate evaluator. Untouched/oracle validation passed
  0/1 (`validate-701af27e`), with all twelve gates passing for the oracle.
  Its task-local materializer reconstructs the visible inputs and protected
  evaluator and oracle sources from SHA-256-pinned v1.1 objects. The isolated
  oracle corrects two paths in the original reference generator and uses the
  locked SUMO runtime to generate the submission with five seeded simulations.
  A clean reconstruction passed untouched/oracle validation 0/1
  (`validate-c9cc4c69`), including all twelve gates and eight scorer simulations;
  the eleven generated files match the previous oracle byte for byte. The
  protected reference sources are not present in the solver image.
  Reconstructing the original Codex/Astra-high run from its recorded patches
  reproduces its four calibration stages and final public metrics exactly. The
  original evaluator scores the regenerated submission 0.0, matching the VM;
  11 of 12 gates pass and the holdout flow RMSE exceeds its threshold. The VM
  did not retain its output or gate breakdown, so exact artifact identity and
  failure cause there cannot be established. A task-scoped private asset draft
  was pulled by immutable revision and its 53 files were checked against the
  pinned sources, including the generated oracle's path corrections, with ALE
  [#31](https://github.com/AgentsLastExam/ale/pull/31). The current task and
  that asset draft passed 0/1 on a reduced-resource hosted runner. Full-resource
  validation and a fresh agent comparison remain; runtime snapshots depend on
  the engine exclusion feature.

- `particle_filter_nonlinear_tracking` and `american_option_pricing_ls` create
  virtual environments with symlinks in their output. Engine commit `2489a52` on
  `feature/v11-artifact-capture` added task-declared snapshot exclusions, under
  which untouched and oracle validation passed with host artifact collection.
  New Codex runs scored 1.0 for American
  option and 0.0 for particle filtering with filtered snapshots. The American
  option Task's assets were independently reconstructed from hash-pinned bucket
  objects in a clean copy and passed Docker validation 0/1 (`validate-f832b3a1`)
  using that engine feature. Both Tasks subsequently changed to selected output
  files as described above and need revalidation. Authorized
  Google Cloud access and private ALE asset publication are still needed; the
  engine feature is not yet merged.
- `bpmn_category_governance_restructuring_l3` preserves the evaluator-owned
  60-scenario Flowable suite. Its local VM probe has copied the original host
  evaluator's Python dependencies to `/opt/ale-v11-verifier-deps`; this is not
  yet an image build or asset contract. The oracle starts Flowable before providing
  the original solution. Full `ale validate` passed with untouched 0.0 and oracle
  1.0 (`validate-7936c037`), including the 60-scenario Flowable suite. The probe
  still needs a reproducible image build, sanitization, and parity assessment.
  Private [draft #103](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/103)
  contains exactly the five oracle outputs used by the task; all five match the
  original reference hashes and non-executable modes after a clean pull of
  `44fb17d83665e6b4066250e5a86f7df1269c7046`. The scenario file is supplied
  by the VM input, so the unused duplicate verifier asset was not included.
  The draft still needs fresh QEMU validation with the current capture revision.
- `gillespie_gene_regulatory_network` now passes untouched/oracle validation
  with the original scorer and fixtures. Its diagnostic Codex run scored 0.89
  against a 0.65 VM baseline. The image selected Python 3.12 for `uv sync`;
  the historical run selected Python 3.11.15. Its output's virtualenv and cache
  required the unmerged artifact-exclusion feature in the earlier configuration.
  One cache symlink was removed during that diagnostic run. The image and
  updated exclusions at that revision passed
  `validate-4072a8f3`, and uv selects 3.11.15/NumPy 2.4.4 as in the VM.
  A prior Codex run failed before agent work because the model gateway returned
  HTTP 503. A clean rerun (`gillespie-astra-high-clean-1`) hit HTTP 404 because
  its test configuration duplicated the gateway version path; it produced no
  score. The corrected clean Docker run scored 0.65, matching the historical
  VM; both ran 195 million-event trajectories. See the comparison report for
  limitations and Docker scoring failures.
  Its task-local materializer reconstructs the inputs and protected Tier 1/2
  references from hash-pinned sources; the Docker build checks the uv release
  archive and binary hashes. A synthetic scoring probe generated
  from these references exercises the Tier 3 gates without a network simulation;
  clean reconstruction passed 0/1 (`validate-bf81cde8`) on engine `f516c42`.
  A subsequent reconstruction at task commit `900ecf1` also passed 0/1
  (`validate-6ebe71e5`) on engine `f9911a4`, using image
  `sha256:449bebfda26b6f6eee87d84827cf089173504824987e020e4810fde520e1c2ac`.
  That oracle is a synthetic scoring probe; the hosted test above covers the
  newer engine with reduced resources. A fresh-agent run on the rebuilt image
  and final asset publication remain pending.
- `molecular_structure_plausibility` preserves the original scorer, inputs, and
  locked Python dependencies. Untouched/oracle validation passed 0/1
  (`validate-698fc1fd`); its original positive fixture scores 1.0. uv selects
  Python 3.11.15, NumPy 2.4.4, SciPy 1.17.1 and RDKit 2025.09.6, matching the
  archived VM trajectory. A clean Task copy reconstructs all 54 molecular inputs,
  original tool binary and encrypted references from hash-pinned sources, and
  passed untouched/oracle validation 0/1 (`validate-5454bdd1`) using the
  unmerged artifact-exclusion feature. The refreshed engine branch also passed
  0/1 (`validate-3ee4324f`). The reference-copying oracle tests the
  scorer rather than independent solver feasibility. A new Codex/Astra-high
  Docker run scored 1.0, matching the VM; both independently reviewed the 54
  structures and reported six problematic files. See the comparison report.
  This local run uses unsynchronized assets and is not reportable.
  A private asset draft has been pulled at its immutable revision; all 62 files
  match the pinned hashes and executable bits. The pulled assets need fresh
  container validation. The Dockerfile now prewarms its locked environment
  explicitly with Python 3.11.15, the interpreter recorded in the VM and Docker
  trajectories. Previously the prewarm command pointed uv's managed-Python
  directory at an empty temporary directory and could select a different
  interpreter; an isolated uv 0.11.3 probe reproduced that choice. The new
  image has not yet been built or run, and this does not establish that the
  previous image failed or produced a different score.
- `synthetic_causal_structure_inference` preserves all 85 original input files,
  the task's uv lock and its original scorer. Positive/negative fixtures score
  1.0/0.14004140380458857, and untouched/oracle validation passed 0/1
  (`validate-2dd17604`). The wrapper selects the same Python, NumPy, SciPy,
  pandas and scikit-learn versions recorded in the VM trajectory. The original
  Codex/Astra-high score is 0.994977847097146. Its materializer reconstructs all 85
  visible input files, the software wrapper, pinned uv, and the original encrypted
  protected reference from hash-checked release sources. On a clean reconstruction,
  untouched/reference-copying oracle validation passed 0/1 (`validate-7774c615`);
  the oracle tests the scorer, not independent solver feasibility. A fresh
  Codex/Astra-high ALE run scored 0.983310354535889 against 0.994977847097146
  on the VM; see the comparison report. Its private asset draft was pulled and
  checked; the pulled assets need current-engine container validation. The
  verifier now bounds diagnostic output when a malformed submission produces
  an oversized schema-error list, while retaining the original score. Five
  local original-versus-ALE cases, including long errors, agree; rerun with
  `tests/synthetic_causal_score_probe.py` and `ALE_V11_SOURCE_REPO` set to the
  frozen v1.1 checkout. These do not exercise the Docker image.
- `clustered_cyclic_code_circuit_level_simulation` retains the original scorer,
  statistical checks, and 60 circuit signatures. Its task-local materializer
  reconstructs the original visible inputs and encrypted
  reference from release data, plus six archived source patches and two original
  source inputs for the simulation oracle. v1.1 setup overwrites the bucket's
  stale task description with the runtime prompt, which the materializer reproduces
  using the path-relocated ALE instruction. A clean reconstruction's complete
  300,000-shot validation passed untouched/oracle 0/1 (`validate-38db2b96`). The public
  historical reference fixture is stale: its grid has 53 rows, while the v1.1 image's protected decoder
  reference and current task have 60. The verifier uses the latter, after checking
  its recorded hash. A local scorer fixture replaying that reference and containing
  independently reconstructed circuits passed untouched/oracle validation 0/1
  (`validate-7083b8cd`); it tested the grader only, not an actual simulation.
  The original and migrated evaluators also agree on seven positive and negative
  gate cases. The historical agent's 60-row, 300,000-shot CSV independently scores
  1.0 against the baked reference, matching the recorded VM score. The oracle runs
  the historical agent's reconstructed simulation source for 300,000 fresh shots;
  untouched/oracle validation passed 0/1 (`validate-8c3e2308`). Sampling, runtime
  variability and a fresh same-agent comparison remain. A private task-scoped
  asset draft has since been pulled at its immutable revision; all 25 input,
  reference and reconstructed oracle files matched their hashes and Git
  executable bits. The current source and that revision then passed the hosted
  full-simulation 0/1 check described above. The image now builds the identical
  hash-pinned uv binary in a shared layer rather than staging it as a task asset.
  Replacement draft #73 omits the duplicate binary and its 24 files matched the
  pinned hashes and executable bits after a clean pull. The current image and
  draft passed untouched/oracle 0/1 with the full 300,000-shot simulation
  ([run 39461851400](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39461851400)),
  using source `a29b1bb`, engine `4f646e21`, and test-only 2-CPU limits on an
  8-GiB host.
  Because Git-backed asset pulls
  preserve executable bits but not other file
  permissions, the solver Dockerfile now restores the materializer's explicit
  modes for its 11 listed image files. A separate full-resource mode comparison
  and scoring validation from a pulled asset revision remain.
  The current manifest selects the scored CSV, simulation manifest, source file
  and 60 circuit paths. Eighteen local comparisons use the original entrypoint,
  the unchanged Stim/SciPy scorer, synthetic circuit signatures and ALE's
  separate-verifier capture; scores and error types match for full, missing,
  invalid, directory and linked inputs. Selected special files are omitted and
  can differ from the original. This revision requires ALE PRs #15, #25 and #26;
  The hosted full-simulation check exercised this revision with reduced
  resources. With `ALE_V11_SOURCE_REPO` pointing to
  the frozen release, run the probe from that engine checkout:
  `uv run --with stim==1.15.0 --with scipy==1.18.1 --with numpy==2.5.4 python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/qec_capture_probe.py`.
  A second offline probe replays the 63 hash-pinned scored files from
  `validate-38db2b96`, including its actual 300,000-shot results and 60 circuits,
  through the original evaluator and ALE's selected capture/restore. Both score
  1.0, and both score 0.0 after corrupting a circuit. The real release signatures
  are checked against the frozen source. This reuses an earlier simulation; it
  does not repeat the simulation or exercise Docker for the current revision.
  With `ALE_QEC_VALIDATION_RUN` pointing to that run's directory, use the same
  engine and dependencies to run `qec_historical_capture_probe.py`.
- `go_game_reconstruction_1` preserves the input image, Sabaki AppImage, original
  SGF scorer, and task-card network restriction. Its evaluator-only reference
  comes from the original encrypted VM archive. The original AppImage bytes are
  retained, made executable, and run in AppImage's extract-and-run mode because
  this Docker provider does not expose `/dev/fuse`. The exact command opened a
  Sabaki window in an offline container and received xdotool input; the smoke test
  did not verify the board state or SGF export. Untouched/oracle validation passed
  0/1 (`validate-0092e053`) with xdotool, the Python environment used in the
  historical trajectory, and the same 1920x1080 desktop resolution.
  Replaying the SGF in the archived VM trajectory with the original scorer yields
  0.125, matching its recorded score. Its materializer reconstructs the board
  image, original Sabaki AppImage and encrypted SGF from hash-checked v1.1
  sources. The Dockerfile builds the pinned uv binary in the same reusable layer
  used by other Tasks, avoiding a separate 59,258,456-byte staged asset. Synthetic
  old/new materializer checks matched the remaining asset bytes and modes. A
  prior clean copy passed untouched/reference-copying oracle validation
  0/1 (`validate-d4169eca`). The initial Codex run failed during harness install
  because the image's `/home/user/.local/bin` was root-owned; after correcting
  ownership, untouched/oracle validation passed again (`validate-fcfea80c`) and
  a fresh Codex/Astra-high Docker run scored 0.125, matching the archived VM.
  Both trajectories describe entering and exporting 168 moves in Sabaki; see the
  comparison report for limitations. This oracle tests scoring, not board
  reconstruction. The earlier clean Task also passed 0/1 on ALE main `aa6c51d`
  (`validate-e8cd3472`). The current draft selects the preferred SGF and other
  top-level SGF candidates rather than copying the whole output directory.
  Twenty-nine local comparisons against the frozen v1.1 evaluator and ALE's
  separate-verifier capture matched on full and partial games, arbitrary names,
  ambiguous and fallback candidates, links, missing or invalid output, and
  unrelated broken links and special files. This revision needs the combined
  engine behavior proposed in ALE PRs #24, #25, #26, #28, #32, #33 and #35; asset
  pulls additionally need #31. Source downloads are serial to reduce I/O.
  The committed shared-uv image and private draft #65 passed untouched/
  reference-copying oracle 0/1 on a 2-CPU, 8-GiB
  hosted runner ([run 39437059288](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39437059288)).
  The snapshot-aware verifier then passed 0/1 with the combined engine on the
  same class of runner ([run 39440085847](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39440085847)).
  Full-resource validation, a fresh same-agent comparison and final asset
  publication remain.
  Capture still enumerates and copies every matching SGF, even when the original
  evaluator would select only one. Two cases involving a link into an inaccessible
  directory previously made capture fail. With the combined engine and #35, the
  verifier uses the recorded unresolved-link metadata: the local comparisons now
  match v1.1's scores of 1 with a valid preferred file and 0 when enumeration is
  required. Both cases also produced those scores and recorded the unresolved
  link in the hosted Docker run above. Other outputs,
  including screenshots, are not retained. To run the 29 comparisons and
  snapshot contract checks, set `ALE_V11_SOURCE_REPO` to the
  frozen source and `ALE_GO_ASSET_TASK` to a materialized copy, then run
  `migration/v1.1/historical-artifact-probes/go_capture_probe.py` with `sgfmill` and the combined
  engine changes. The probe checks the two protected SGF hashes and uses a
  local Sandbox substitute, not Docker.
  The original task also documents that the
  supplied final board need not determine a unique historical move sequence.
- `cp_test_gen_1` retains the original hidden submissions and judge wrapper in a
  separate verifier. The task prompt matches after path relocation and escaping
  ALE's template syntax; both visible inputs match the VM bytes. The original and
  migrated verdict aggregation agree across 1,000 generated cases. A clean Task
  copy reconstructs both visible inputs and the encrypted original judge, and
  extracts the exact historical generator from hash-pinned VM telemetry. Running
  all 50 seeds in ALE produced 0.7, matching the VM (`validate-6e3128ff`) and a
  subsequent reduced-resource hosted check with the private draft. An
  earlier local oracle file contained two additional targeted test cases; it has
  been replaced with the exact historical source, and is not used as baseline
  evidence. The historical solution is partial-credit, so ALE correctly fails the
  full-credit oracle check. The Task now captures only `gen.cpp` relative to the
  task root. Ten local comparisons with the original evaluator, the unchanged
  judge wrapper, a small synthetic judge and ALE separate-verifier restoration
  matched on 0, 0.5 and 1.0 scores, missing paths, invalid generators and links.
  This does not rerun the original time-limited judge and requires ALE PRs #15
  and #25. Full revalidation of this revision, a complete oracle, a same-agent
  comparison, final asset publication and repeated VM/Docker time-limited
  verdict comparisons remain. A private asset draft has been pulled and checked.
  Two separate valid synthetic inputs each produce
  two distinct answers according to the checksum-pinned original reference but
  only one according to the original `c` and `e` submissions, respectively.
  `migration/v1.1/tests/cp_hash_collision_probe.py` compiles and checks those
  original sources; it is neither the historical generator nor a 50-seed oracle.
  An exploratory modified generator scored 0.8 in one local 50-seed run. A
  further `d` case passed the reference and timed out the faulty implementation
  locally, but has not been validated in the target image; no stable `h` case
  or full-score oracle has been established. See the
  [bounded candidate probe](reports/cp-candidate-oracle-probe.md).
  The separate verifier Dockerfile now explicitly installs the compiler used by
  the original judge. A local synthetic wrapper probe confirmed failure without
  `g++` and successful compilation with it; the revised image has not yet been
  built or run through the full judge.
- `glm_lake_calibration` preserves the VM binary, wrappers, input bytes, Python
  3.10 evaluator dependencies and the original evaluator's rerun and integrity
  checks. The separate verifier receives the agent's actual input, binary, wrappers
  and libraries rather than substituting unmodified copies. Untouched/oracle
  validation passed 0/1 (`validate-6139c603`). Output artifacts are retained for
  trajectory comparison as well as the inputs used by scoring. Replaying the archived final
  namelist reproduces the agent's recorded RMSE 1.4852168282217872 exactly; the
  original evaluator's different metric gives 1.480126042214093 and score 1.0.
  Its materializer reconstructs the 5,327 release inputs and software files,
  original libgfortran from the matching Ubuntu package, protected metrics and
  oracle from pinned sources. The earlier 10,648 stage files matched the previous
  assets byte for byte, and clean ALE validation scored untouched 0 and oracle 1
  (`validate-16c5308a`, engine `de1f1f4`). The task no longer stages a duplicate
  uv binary: it builds the same hash-verified version in a reusable image layer.
  The materializer now hard-links the shared software dependencies between
  image and verifier staging where possible, falling back to copies; treat
  these staged files as immutable. A clean image build and validation of this
  revision, including the shared-uv change, remain pending.
  A read-only audit of the earlier reconstructed cache checked all 5,327
  release files against the current SHA-256 manifest with no missing, extra or
  mismatched files. Verifier library and Python-package copies matched the
  solver copies, four runtime entry points were executable, and both libgfortran
  copies, protected metrics and oracle namelist matched their pinned hashes.
  This cache predates hard-link staging and does not validate the new materializer
  or shared-uv image. A small temporary-file probe did exercise both hard-link
  creation and the cross-device copy fallback. The materializer can also reuse
  a local release input tree, with an explicit same-filesystem hard-link option;
  see `image/README.md`. Five synthetic tests covered hashing, copy integrity,
  permissions and hard-link failure.
  The materializer can now also reuse a local, hash-checked libgfortran package
  and encrypted reference archive instead of downloading them. Eight synthetic
  tests cover the offline path, including invalid hashes and symlinks. A real
  offline reconstruction in a private tmpfs checked all 5,327 source hashes
  and modes, verified that executable files were copied independently and that
  shared runtime files were hard-linked, and checked the pinned library and
  protected assets. It read 296,953,724 source bytes at about 4 MiB/s without
  writing a full data copy to SSD. A subsequent native scorer probe used those
  assets in a disposable tmpfs workspace and ran the GLM binary twice: the
  untouched namelist scored 0 (RMSE 8.299831332096531) and the reference
  namelist scored 1 (RMSE 1.4112804217745158, all integrity checks passed).
  A namelist reconstructed from the exact-revision Codex/Astra-high transcript,
  the recorded diff and the final patch also scored 1 with RMSE
  1.480126042214093, matching the previously recorded original-evaluator
  replay. The final file was not retained separately, so the reconstructed
  bytes cannot be independently compared to it. Recover the inferred namelist
  using `migration/v1.1/runtime/recover_glm_namelist.py` and the private
  baseline records; it does not execute trajectory commands. Pass the result
  to the scoring probe with `--historical-namelist`. This replays the old
  agent's solution, not a new agent run.
  The probe used the host's Python 3.10.22 and reconstructed Python packages;
  it is not an ALE, Docker or VM integration run. Reproduce with
  `migration/v1.1/tests/glm_rebuilt_scoring_probe.py --asset-root <reconstructed-task> --python <python3.10> --scratch-dir <tmpfs-directory>`.
  No image build was performed with the reconstructed assets.
  The original and migrated evaluator scripts are byte-identical;
  `validate-16c5308a` records all integrity checks passing and oracle RMSE
  1.4112804217745158.
  The earlier cache occupies about 634 MiB across 10,648 files and includes an
  obsolete 59 MiB staged uv binary. A publication attempt was deferred while
  host I/O pressure was high: `/mnt/data` and this cache are on different
  filesystems, so staging there cannot hard-link the cache. A later private
  [draft #126](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/126)
  was created from the tmpfs reconstruction; its initial LFS push was stopped
  after a prolonged period without confirmable progress. A replacement checkpoint
  stores 9,843 small files as Git blobs and 804 paths as LFS objects; all 10,647
  paths, hashes and executable modes were verified locally. It was pushed to the
  private draft at `c4bdd40634a01da11f4ccf5853094dd540d54d01`. A clean Git/LFS
  pull and ALE asset installation matched all paths, hashes and modes. ALE's
  native snapshot download and a full run with this revision remain unverified,
  so it is not yet a qualified asset release. A prior
  filename scan found no apparent credential files, but is not a content-level
  secret audit. Publication and a new same-agent comparison remain necessary.
  The ALE adapter now follows the original
  outer evaluator's handling of failed subprocesses, unparseable stdout and
  non-finite diagnostic values. Fourteen local comparisons using the frozen
  outer evaluator and simulated scorer processes match both scores and errors;
  they do not execute GLM or the real image. Repeat with
  `tests/glm_evaluator_probe.py` and `ALE_V11_SOURCE_REPO` set to the v1.1 checkout.
  To avoid transferring 10,647 separate files, the current materializer produces
  a deterministic release tar and an isolated verifier-runtime tar. Their members
  and modes are checked against the original manifest during extraction; the
  multistage Dockerfile avoids retaining the release tar in the final image.
  Six assets were published to private candidate
  [draft #131](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/131)
  and natively pulled by ALE at `51e0bc2b8df3d9749826750fc9c85d0f8c903156`;
  all sizes, hashes and executable bits matched and ALE reported clean. Local
  execution of the real ALE verifier wrapper and real scorer with these archives
  reproduced untouched 0 and oracle 1, using host Python 3.10.22. Thirteen
  archive/materializer/runtime tests also passed. Neither the current Docker
  build nor a complete ALE episode has been validated with this revision.
- `tcga_brca_deg_analysis` retains all ten visible source files and the original
  evaluator. Its preinstalled task-local Python 3.14.3 environment resolves the
  exact seven analysis-library versions recorded in the VM trajectory. Untouched/
  oracle validation passed 0/1 (`validate-f9f05013`); the oracle is the original
  gold output. Replaying the recorded analysis and independent validation in Docker
  produced the same 4,231 significant genes, group sizes and benchmark metrics as
  the VM and scored 1.0 with the original evaluator. Its task-local materializer
  reconstructs the visible inputs and protected gold outputs from hash-checked
  release sources; a clean reconstruction with the earlier image passed 0/1
  (`validate-7f551c9b`) on engine `f516c42`. The image now downloads the
  byte-pinned uv release into the same reusable layer used by other Tasks,
  instead of staging a separate 59,258,456-byte uv asset. The 19 remaining
  source manifest entries are unchanged. All 19 files were clean-pulled from
  private draft [#71](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/71);
  this image passed untouched/oracle 0/1 with those assets on a 2-CPU, 8-GiB
  hosted runner ([run 39451232368](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39451232368)).
  The gold-copying oracle tests the scorer rather than independent analysis.
  The verifier now preserves the original score when an oversized candidate gene
  name makes the diagnostic exceed ALE's size limit. Local ordinary and long-name
  synthetic tests exercised the unchanged scorer; this wrapper change needs a
  full container run.
  Full-resource validation, a fresh same-agent comparison and final publication
  remain.
- `zdock_hiv_dimer_interface_scoring_v1` preserves all four input files and the
  original evaluator. The archived solver's source was reconstructed from its
  telemetry and rerun as the oracle: all ten per-pose results and the ordering
  exactly match the VM trajectory, and untouched/oracle validation passed 0/1
  (`validate-cecb1f90`). A clean Task copy reconstructed the input files, the
  byte-identical uv executable and the encrypted reference from hash-pinned
  upstream archives; its validation also passed 0/1 (`validate-201f70ea`).
  Its Dockerfile now rebuilds that same uv binary from the official release,
  checking both archive and executable hashes, rather than staging it as a
  57 MiB Task asset. A hosted synthetic experiment reused this layer between
  two images ([run 39411877428](https://github.com/AgentsLastExam/ale/actions/runs/39411877428));
  the official uv container's binary at the same version has a different hash
  and is not substituted. A real ZDOCK pilot with the new install step and the
  other five assets from draft #32 passed untouched/oracle 0/1
  ([run 39412340298](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39412340298)).
  The pilot used two CPUs and an 8 GiB host rather than the declared four CPUs
  and 16 GiB; validation at the original limits remains necessary. The new
  [private asset draft #50](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/50)
  omits the uv file, and a clean pull matched all five remaining hashes and
  executable bits.
  The historical solver is retained as the oracle. A fresh Codex/Astra-high
  Docker run scored 1.0, matching the VM, and matched the reconstructed historical
  per-pose values and ranks; see `reports/initial-codex-astra-high.md`. This local
  unsynchronized run is exploratory. The current manifest selects only the scored
  CSV: 764 bytes in the previous oracle result, compared with its 1,282,120-byte
  output snapshot. Thirteen local original-evaluator and capture comparisons match
  for the pinned real oracle CSV, malformed or missing inputs, links, and other
  cases; one simulated scorer exception is included. The verifier bounds long
  candidate-controlled failure diagnostics so a 70-KB invalid field scores 0
  as in v1.1 instead of failing ALE record creation. This change has not been
  revalidated in Docker. Selected special files are
  omitted and can differ from the original. The revised manifest requires ALE
  PRs #15 and #25 and needs full Docker revalidation. A private draft containing
  six pinned assets was pulled and checked for hashes and executable bits. Its
  four solver inputs are 0644 after Git pull versus 0600 in the prior local
  staging; Git does not preserve those non-executable permission bits. With
  `ALE_V11_SOURCE_REPO` and `ALE_ZDOCK_VALIDATION_RUN` pointing to
  the frozen source and prior run, use the engine checkout to run
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/zdock_capture_probe.py`.
- `atwood_2022_measles_vaccine_reproduction` retains the original inputs,
  evaluator, PDF/OCR tools and both Python environments. Its oracle reconstructs
  the archived analysis, extracts the replication package, runs OCR and computes
  the estimates from the microdata. All six coefficients and the verdict match
  the VM and untouched/oracle validation passed 0/1 (`validate-12d22583`). The
  input manifest declares no internet, which the Docker network policy enforces;
  whether the original VM technically enforced it remains unverified. The full
  output snapshot is 2.1 GiB. The task-local materializer reconstructs 18
  solver assets and three protected scoring files from pinned sources; their
  bytes match the earlier local assets. The previously staged uv binary is now
  built in the same hash-verified reusable image layer as BRCA. The reconstructed
  analytical oracle scripts are kept with the task source, and clean ALE validation again scored
  untouched 0 and oracle 1 (`validate-272bba91`, engine `de1f1f4`). Asset
  publication and a fresh same-agent run remain. Private
  [draft #82](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/82)
  now contains the 18 pinned release inputs and wrappers and three protected
  reference files; all 21 files and executable bits matched after a clean pull.
  The committed Task and that draft passed untouched/analytical-oracle 0/1 on
  a reduced-resource hosted runner
  ([run 39477509387](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39477509387)).
  The oracle reruns the archived analysis; it is not a fresh agent. ALE captured
  only the six scored output files, totaling 22,934 bytes, instead of the roughly
  2.25 GB full snapshot. Full-resource and fresh same-agent validation and final
  publication remain. Twelve local comparisons
  execute the original evaluator and unchanged scorer against those hash-pinned
  oracle files, including valid, missing, malformed, linked and unrelated output;
  all match ALE capture and verifier scores. The wrapper now returns zero if the
  scoring command would fail, as v1.1 does. A separate replay of four numeric
  output files recovered from the historical VM trajectory, with surrogate
  support files, scores 1.0 through both the frozen and ALE scoring paths; see
  `reports/atwood-historical-output-scoring.md` for its limits. This is not a
  complete historical submission or a fresh agent run. Selected special files are omitted,
  which can differ from the original. This revision requires ALE PRs #15 and #25;
  its full-resource Docker validation is pending. With
  `ALE_V11_SOURCE_REPO` and `ALE_ATWOOD_VALIDATION_RUN` pointing to the frozen source and the earlier run,
  use that engine checkout to run `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/atwood_capture_probe.py`.
- `causal_ihdp_ite_estimation_6a_v1` restores the original offline wheelhouse,
  wrapper, data and scorer. A separate verifier reruns the submitted prediction
  script against the hidden test as the unprivileged agent; gold outcomes stay in
  verifier-only assets. Replaying the archived agent produces exactly
  0.9351794305959445, the VM score. Untouched scores 0, but ALE validation reports
  failure (`validate-d08015a5`) because the replay is partial credit, not a 1.0
  oracle. After tightening verifier permissions, the retained output was rescored
  in an offline container with the same result. Its task-local materializer now
  reconstructed the visible data, offline wheelhouse, pinned uv and protected
  references from SHA-256-checked sources; the rebuilt solver and verifier assets
  matched the prior files byte for byte. The solver and verifier now build the
  same hash-checked uv binary in a shared image layer instead of staging two
  59,258,456-byte copies. Six synthetic materializer tests cover shared references,
  executable modes and malformed sources. The 51 remaining assets were
  reconstructed from pinned inputs and clean-pulled from private draft #68.
  The later image passed untouched/oracle validation within 1e-12 of 0/1 on a
  2-CPU, 8-GiB hosted runner with the combined tolerance fix
  ([run 39444417744](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39444417744));
  full-resource validation and a fresh same-agent comparison remain. An oracle-only
  scoring probe uses the gold outcomes and synthetic diagnostics; it does not
  train a causal estimator.
  The clean run `validate-d51e623b` scored 0/0.9999999999999999 but the exact
  validation gate rejected the oracle. With unmerged engine PRs #14 and #18
  combined locally at `de1f1f4`, clean validation `validate-604e909e` passed with
  the same unchanged raw scores. A fresh Codex/Astra-high run scored 0.9662525,
  compared with the VM's 0.9351794; both used offline training and three-fold
  validation but selected different models. Asset publication and both engine
  changes remain needed. The task readme assumes no internet; whether the original
  VM enforced that is unknown.
  Nine local comparisons now exercise the actual original entrypoint and ALE
  separate-verifier artifact capture/restore, including a deleted output root,
  failed output preparation, generated diagnostic directories, nonzero predictor
  exit and invalid UTF-8. They match the original scores after preserving missing
  roots and treating failed preparation or unreadable directories as zero. This
  uses pinned original hidden-test/gold files and a synthetic oracle scoring
  fixture; it simulates the privilege drop and is not a container isolation test.
  The local comparison used NumPy 2.5.4 and pandas 3.0.6; the verifier image pins
  NumPy 1.26.4 and pandas 2.2.3. Full Docker validation of this revision remains
  pending, and it requires ALE PRs #14 and #29. To reproduce, point
  `ALE_V11_SOURCE_REPO` at the frozen source, `ALE_V11_TASK_ASSET_ROOT` at a
  materialized task, and run `migration/v1.1/historical-artifact-probes/ihdp_capture_probe.py` from
  the ALE engine environment with the scientific dependencies installed.
- `k8s_payment_api_root_cause_analysis` retains the four incident inputs and the
  original scorer. The separate verifier captures the solver's evidence files,
  as the VM scorer did. Untouched/oracle validation passed 0/1
  (`validate-79ea6617`); the oracle is the original reference report. A report
  reconstructed from the archived Codex patches scored 0.697727 against the
  original scorer in Docker, matching the VM, including the component breakdown.
  Its task-local materializer now reconstructs the five original input/software
  objects and the protected reference report from SHA-256-pinned v1.1 sources.
  The rebuilt assets are byte-identical, and clean untouched/oracle validation
  passed 0/1 (`validate-e49591bd`); the reference report remains oracle-only.
  A fresh Codex/Astra-high run scored 0.697727 with the same component breakdown;
  both trajectories describe the same main causes and rollback concern. Node
  24.12.0 is byte-identical to the VM binary, and its official archive has a
  pinned digest. The revised verifier preserves original evidence newline bytes;
  a synthetic source-entrypoint comparison covers 10 cases, including a CRLF
  scoring difference. Its source-built image passed separate-verifier
  untouched/oracle validation 0/1 (`validate-25689d78`, task `4b35776`, engine
  `6a714d3`); the oracle uses the reference report. A later same-agent run on
  the same task files scored 0.697727, equal to the VM baseline; the comparison
  and its limits are in `reports/initial-codex-astra-high.md`. Its six pinned
  assets are staged as private HF draft PR
  [`#1`](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/1)
  at commit `d5f9140f105d98dbb83babfd76a7b5f22b797483`; a clean checkout pulled
  and hash-verified them. A hosted replay with current task source `74737bf`,
  engine `1d37717` and the same five visible asset files captured the report
  reconstructed from the historical agent's patch. It scored 0.697727 with all
  seven scorer components matching the VM record
  ([run 39472965141](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39472965141)).
  Untouched scored 0. Because the historical report is a partial-credit result,
  the hosted check explicitly expects that score instead of ALE's usual 1.0
  oracle requirement. This is a reduced-resource replay, not a fresh agent run;
  final publication and full-resource qualification remain. A subsequent
  full-resource attempt using the fixed asset draft built distinct images but
  stopped at guest health with `env_error` before scoring; see
  [`reports/k8s-payment-fixed-draft-local-validation.md`](reports/k8s-payment-fixed-draft-local-validation.md).
  It also exposed a build-cache permissions gap addressed by ALE
  [PR #37](https://github.com/AgentsLastExam/ale/pull/37), pending real-Docker
  validation.
- `llm_ecosystem_privacy_audit_realdata_1` retains all four inputs, the original
  Python 3.10 entry point and scorer, and separate evaluator-only references.
  Untouched/oracle validation passed 0/1 (`validate-97fda370`); the oracle uses
  the reference outputs. The historical agent's recovered audit script ran in
  Docker, reported the same 544 violations and 137 domains, and scored 0.5 as
  in the VM. It passed the policy gate and failed the exposure gate. The task
  explicitly prohibits network access, which the Docker policy enforces; the
  original VM's enforcement is unverified. Asset publication and a fresh
  same-agent comparison remain.
  Fifteen synthetic local source, verifier and artifact-capture comparisons
  matched for full and partial credit, missing, malformed and linked inputs.
  `historical-artifact-probes/privacy_capture_probe.py` reads the evaluator and scorer directly from
  the frozen source commit; it does not exercise the actual container.
- `scene2_resample` is a Linux VM draft that retains the original scorer,
  staged inputs and Slicer 5.0.3 container. A local QEMU probe starts the Slicer
  window with the three expected volumes; it logs the same MONAILabel extension
  error seen in the archived VM trajectory. Untouched/oracle validation passed
  0/1 (`validate-600122e0`); the oracle is a synthetic nearest-neighbor fixture
  with a generated PNG and tests the scorer, not the full GUI workflow. Its
  6,906 voxels and max match the historical agent; its mean differs by 2.3e-8.
  The VM ref is a local unsanitized probe and must be replaced with a clean,
  reproducibly built shared VM image before release. Asset publication, full
  GUI workflow and fresh same-agent comparison remain. Setup now copies the
  Slicer image as an independent regular file (using a reflink where supported)
  instead of hard-linking it: the old recursive ownership change also made the
  shared source inode writable by the solver. The small-file
  `tests/scene2_setup_isolation_probe.py` checks source bytes and metadata even
  when rerunning over the old hard link; it does not exercise QEMU or Slicer.
  Filesystems without reflink support will require space for a full image copy,
  and setup time and disk capacity still need measurement on the final VM.
  A separate integration-image inspection and small launcher probes found that
  its relative launcher uses the episode bundle; the frozen generator instead
  refers to a historical absolute path. The final slim candidate must be checked
  independently; see
  [`reports/scene2-linux-slim-launcher-audit.md`](reports/scene2-linux-slim-launcher-audit.md).
- `yeast_colony_detection` retains both source images and the original scorer.
  Its default Dockerfile builds CellProfiler 4.2.8 from hash-checked public
  archives, fetching and removing them during the build; the task-specific draft
  contains three solver files and two isolated verifier/oracle references. The
  original
  VM copy lacks execute permission on its task wrapper, although its archived run
  shows that setup made the wrapper executable; the image restores that permission.
  The VM's system Python image-analysis versions are installed alongside its
  separate default Python 3.14 environment. CellProfiler `--version` works in an
  offline container. Replaying the historical segmentation produces the same 57
  candidates and sensitivity counts, and the original scorer gives 0 as in the VM.
  The oracle copies evaluator reference measurements, so it tests scoring rather than
  an independently generated segmentation. Final asset publication, remaining
  dependency hash locking and fresh-agent comparison remain. Untouched/oracle
  validation passed 0/1 (`validate-e2f3c8c3`). A direct-fetch source recipe
  passed the historical replay and untouched/oracle 0/1 on a 2-CPU, 8-GiB
  hosted runner ([run 39454376948](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39454376948)).
  The promoted recipe adds download retries and likewise reproduced the
  historical segmentation and score, then passed untouched/oracle 0/1
  ([run 39457982752](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39457982752)).
  Full-resource testing and fresh-agent comparison remain.
- `data_pipeline_etl_instance_1` keeps the original input files, helper, locked
  runtime, and SQLite scorer. Untouched/oracle validation passed 0/1
  (`validate-7977eaf0`), and the helper also resolved its locked Python 3.11.15
  and pandas 2.2.3 in an offline container. Replaying the archived agent's ETL
  script against the staged data produced 0.8333333333333334, the historical VM
  score. Its materializer reconstructs each input and the original encrypted
  reference files from hash-checked release sources; the Docker build fetches
  the pinned uv release and checks both archive and binary hashes. A clean
  reconstruction passed untouched/reference-copying oracle validation 0/1
  (`validate-8c3648a9`); this oracle tests the scorer, not an independent ETL
  implementation. Thirteen local comparisons against the frozen evaluator,
  including ALE separate-verifier artifact capture and restore, match for full,
  partial, missing, malformed, directory, linked and simulated scorer-failure
  cases. A separate test using the real scorer and reference database showed
  that an active SQLite WAL can change a direct scorer call, but ALE's selected
  capture excludes it and matched the original file-copy behavior (score 1.0).
  See `reports/etl-sqlite-wal-capture-boundary.md`. These tests use ALE PRs #15
  and #25 and a local Sandbox test double, not a
  full container run. With `ALE_V11_SOURCE_REPO` set to the frozen release
  checkout, run `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/etl_capture_probe.py`
  from the engine checkout. The hosted pilot above covered the later artifact
  selection and shared uv layer; full-resource validation and a fresh same-agent
  run remain.
- `public_health_mask_mandate_ratio` builds R 4.5.3 and its 31 locked packages
  from checksum-verified public sources; its task assets contain only five release
  files, the isolated verifier reference and the reference-derived positive fixture.
  The pinned `spatial` 7.3-15 source needs its original legacy C typedefs supplied
  during compilation with the R 4.5 headers. The exact promoted source recipe on a
  2-CPU, 8-GiB hosted runner replayed six VM numerical outputs within 1e-8 and
  matched the recorded score of 1/3, then passed untouched/oracle 0/1
  ([run 39465411699](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39465411699)).
  Task assets were verified after a clean pull from private draft #74. The fixture
  checks scoring; a full-resource run and fresh same-agent comparison remain.
  Five offline source-fetch, installer and synthetic asset-materialization tests
  (plus three subtests) passed against the current source.
  Sixteen local cases
  compare the frozen v1.1 evaluator with the current verifier and ALE selected
  capture/restore using synthetic reference values; full, partial, missing,
  invalid, linked and unreadable outputs agree. This uses a local Sandbox
  substitute, not a container. The unreadable-output case uses separate
  verification and the opt-in proposed by ALE PR #32, recording the omitted
  path and returning the original zero score. Selection needs ALE PR #15 and a
  missing root needs PR #25. The hosted validation above uses the combined engine
  snapshot; those engine changes are not yet on ALE main. To
  repeat, set `ALE_V11_SOURCE_REPO` to the frozen release checkout and run
  `migration/v1.1/historical-artifact-probes/mask_capture_probe.py` from the ALE engine environment.
- `nhanes_confounder_sensitivity_analysis` retains the original input bytes,
  locked Python environment and weighted scorer. Untouched/oracle validation
  passed 0/1 (`validate-c5ae4bc6`). The historical agent's reconstructed analysis
  script ran with the locked Python 3.11.15 environment offline and scored 1.0,
  matching the VM baseline. Its materializer reconstructs the inputs and encrypted
  original reference from hash-checked release sources; the Docker build checks
  the archive and binary hashes of the pinned uv release. A clean
  reconstruction passed untouched/reference-copying oracle validation 0/1
  (`validate-f57d45ce`), which tests the scorer rather than independently solving
  the task. Fourteen local comparisons against the frozen evaluator, including
  ALE separate-verifier capture and restore, matched for full, partial, missing,
  invalid UTF-8, schema, BOM, nonfinite numeric, directory, linked and simulated
  scorer-failure cases. The tests use ALE PRs #15 and #25 and a local Sandbox
  test double, not a full container run. With `ALE_V11_SOURCE_REPO` set to the
  frozen release checkout, run
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/nhanes_capture_probe.py`
  from the engine checkout. The hosted pilot above covered the later artifact
  selection and shared uv layer; full-resource validation and a new same-agent
  run remain.
- `recsys_cold_start_instance_1` retains the original scoring functions and
  input bytes. Its Dockerfile now builds the hash-checked uv 0.11.3 release in a
  shared layer instead of staging the same 59,258,456-byte executable for this
  task. Synthetic materializer checks preserve non-uv assets and modes; the
  revised image and private asset draft need fresh validation. Its 18 scoring
  functions and 12 scoring constants are
  AST-identical to the frozen v1.1 source. Untouched/oracle validation passed
  0/1 (`validate-60e26389`).
  Replaying the archived model script offline reproduced its 0.5 VM score and
  the recorded warm ranking metrics exactly. The warm NDCG (0.0299092) lies just
  below the evaluator's 0.03 gate; it should not be rounded into a pass. The
  separate verifier receives the two input files from the solver filesystem, as
  the original evaluator did. Its materializer reconstructs the inputs, pinned uv
  and encrypted reference outputs from hash-checked v1.1 sources. A clean copy
  passed untouched/reference-copying oracle validation 0/1 (`validate-a4b986c1`);
  the oracle tests the scorer, not an independently trained recommender. Thirteen
  local comparisons against the original evaluator and ALE capture cover synthetic
  full and partial scores, missing and malformed files, directory paths and links;
  the scorer functions and constants are checked against the frozen source. These
  use synthetic data and a local Sandbox substitute, not a Docker run or the real
  input and reference bytes. They require ALE's selected-file artifact support.
  Run `historical-artifact-probes/recsys_capture_probe.py` with `ALE_V11_SOURCE_REPO` and
  `ALE_V11_ENGINE_REPO` pointing to the frozen source and compatible engine.
  The 14 reconstructed non-uv assets were clean-pulled and hash-checked from
  private draft [#61](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/61).
  The committed shared-uv image passed a real-asset 0/1 check on a 2-CPU, 8-GiB
  hosted runner ([run 39432805817](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39432805817)).
  Full-resource validation and a fresh same-agent comparison remain.
- `cost_optimization_1` retains the original inputs and scorer and reconstructs
  the Python 3.10.12/pandas 2.3.3 runtime named by its staged helper. The source
  VM disk did not contain that helper's `.runtime` environment. Untouched/oracle
  validation passed 0/1 (`validate-85430450`), and replaying the historical agent
  script returned 0.855268, the VM baseline. Its materializer reconstructs inputs
  and encrypted original scoring references from hash-checked release sources;
  the Docker build checks the archive and binary hashes of the pinned uv release.
  A clean reconstruction passed untouched/reference-copying oracle
  validation 0/1 (`validate-8d444f96`); the oracle tests the scorer, not an
  independently produced cost report. The current wrapper catches artifact-read
  failures as zero but lets unexpected scorer failures propagate, as in v1.1;
  it selects the two required output files relative to the task root. Thirteen
  local comparisons against the frozen evaluator, including ALE separate-verifier
  capture and restore, matched on valid, missing, malformed, linked, BOM and
  simulated scorer-failure cases. These require ALE PRs #15 and #25 and are not
  a full container validation. Source downloads now run serially to reduce I/O
  pressure. A clean reconstruction at task commit `deb13ab` and ALE commit
  `6a714d3` passed untouched/reference-copying oracle validation 0/1
  (`validate-4d315e46`). This checks scoring rather than independently producing
  the cost report. The hosted pilot above covered the shared uv layer;
  full-resource validation and a fresh agent comparison remain pending.
- `crf_sdtm_mapping_1` currently covers the release-selected `base` variant;
  the source also defines `vs` and `ds`. Its original inputs, contract and scorer
  are retained. Untouched/oracle validation passed 0/1 (`validate-216794fd`), the
  original scorer's six tests pass, and the archived agent's submitted CSV scores
  1.0 as in the VM. Its image provides the historical Poppler tools and the staged
  locked Python environment. Its materializer reconstructs the original source
  documents and encrypted reference mapping from hash-checked release sources.
  The image builds the hash-pinned uv release in a shared layer rather than
  staging a separate 59,258,456-byte copy; synthetic materializer checks preserve
  all non-uv assets and modes. A clean copy passed untouched/reference-copying
  oracle validation 0/1
  (`validate-c2c79d5c`), which checks the scorer rather than independent mapping.
  A later verifier change preserves the original read-error handling while
  allowing scorer errors to propagate. Nine local original-versus-migrated
  scoring and error cases agree; the revised Task needs fresh container
  validation. A fresh same-agent comparison and asset publication remain.
- `agora_governance_classify_instance_1` retains its three staged documents,
  optional Python helper and original scorer. Its image now makes the agent's
  local tool directory writable; after that change untouched/oracle validation
  passed 0/1 (`validate-1819e81e`). The oracle is evaluator-derived and tests
  scoring, not an agent solution. The archived agent's output scores
  0.33111111111111113 against the baked reference, matching the VM. Its task-local
  materializer reconstructs the input and encrypted scoring reference from
  hash-pinned v1.1 sources; the Docker build checks the uv archive and binary
  hashes. A clean reconstruction reproduced 10 image files and
  two verifier files byte for byte and passed untouched/scoring-probe validation
  0/1 (`validate-123d180c`), and current ALE main `aa6c51d` also passed 0/1
  (`validate-e1882cb4`). The synthetic gap in the generated probe exercises
  the original scoring gates and is not a real analysis. A fresh Codex/Astra-high
  Docker run scored 0.33111111111111113, matching the VM. A local replay of the
  VM trajectory's recovered output scored the same through the frozen and ALE
  wrappers; both used the real scorer and its results matched. The recovered VM
  file is not independently authenticated, and its content differs from the
  retained Docker output. See `reports/agora-historical-scoring-comparison.md`.
  A private asset draft has now been
  pulled at its immutable revision; all 13 files matched the pinned inputs and
  generated oracle hashes and executable bits. The hosted pilot above validated
  the pulled asset contents and shared uv layer with reduced resources. With the
  replacement draft #54, a hosted ALE run captured the historical report
  reconstructed from agent telemetry and scored it 0.33111111111111113, matching
  the VM; its scorer diagnostics matched an independent replay of the original
  scorer on that reconstructed report
  ([run 39475929024](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39475929024)).
  This partial-credit report is not an oracle solution. Full-resource validation
  and a fresh agent comparison using the released assets remain.
- `tp53_locus_variant_histone_browser_svg` covers the release-selected `base`
  variant.
  The original input bytes and scorer are preserved; positive/negative fixtures
  score 1/0, and untouched/oracle validation passed 0/1 (`validate-b132a5f7`).
  The image matches the archived Python 3.14.3, NumPy 2.4.4, Pillow 12.2.0, uv,
  and Chrome versions relevant to the recorded run. The Python environment is
  reconstructed rather than a complete copy of the VM's hundreds of packages.
  After making the agent's local tool directory writable, untouched/oracle
  validation passed 0/1 (`validate-8d82699d`). A task-local materializer now
  reconstructs the release inputs and encrypted reference; the image builds the
  pinned uv and Chrome packages in reusable layers.
  Input checksums match the local release assets, and the extracted Chrome tree
  matches the release VM. The release has no positive SVG in its reference
  archive, so the materializer derives a private scorer fixture from its hidden
  signal profile; that fixture scores 1 and an empty output scores 0. The newly
  reconstructed task passed ALE untouched/oracle validation 0/1
  (`validate-13acb767`) with a 600-second verifier timeout on the low-priority
  storage provider. An attempted replay of the archived agent found that the
  image lacks the zlib headers needed to build pyBigWig, unlike the VM. The
  Dockerfile now includes the original class of zlib/curl build dependencies
  and the historical `/media` path. With those headers temporarily mounted on
  the prior image, the unmodified archived agent script built its historical
  Python dependencies, produced its SVG, and scored 1.0, matching the VM's
  recorded score. This is a script replay rather than a fresh agent run; the
  revised Dockerfile later passed reduced-resource hosted validation. A
  task-scoped private asset draft has now been pulled by immutable revision and
  all 101 files and executable bits checked with ALE
  [#31](https://github.com/AgentsLastExam/ale/pull/31). A fresh same-agent
  comparison and desktop/browser parity checks remain outstanding.
  The Task now selects `output/output.svg` relative to its task root, so missing
  output paths reach the scorer and unrelated output is not captured. Thirteen
  local comparisons against the frozen v1.1 evaluator matched for positive,
  missing, malformed, linked and directory outputs, unselected special files,
  missing or invalid references, and an unreadable selected SVG. They exercised
  the verifier directly and a simulated capture/restore, using the pinned
  reference. The Task now uses a separate verifier and the unreadable-file
  opt-in proposed by ALE PR #32; the unreadable path is recorded and scores
  zero. Selection requires ALE PR #15 and a missing task root requires PR #25.
  Full-resource Docker revalidation is pending. To
  repeat the local probe, set `ALE_V11_SOURCE_REPO` to the frozen release
  checkout and `ALE_V11_TP53_REFERENCE` to the pinned `expected_view.json`,
  then run `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/tp53_capture_probe.py`
  from the engine checkout.
- `ff5_public_reconstruction` passed untouched/oracle validation before the
  latest image change. Its diagnostic Codex run and historical run both scored 0
  after SSRN blocked the required paper; that matching zero does not establish
  equivalence. The historical agent's Python wrapper resolved to the VM's Python
  3.14 environment and found Playwright, requests and pandas. The updated image
  reconstructs that interpreter and the observed packages at their VM versions.
  A container smoke test confirmed Python 3.14.3, pandas 3.0.2, NumPy 2.4.4,
  requests 2.33.1, Playwright 1.58.0 and headless Chrome. ALE untouched/oracle
  validation of the updated image passed 0/1 (`validate-d91410ac`); the verify
  timeout was extended to 600 seconds under high host I/O pressure. A fresh
  same-agent run timed out in the engine's 120-second image check before an
  episode started, so a completed agent comparison remains pending.
  The revised verifier passes original input bytes to the scorer, preserving
  BOM handling and contract errors. A synthetic source-entrypoint comparison
  covers 12 cases and selected artifact capture; it used pandas 2.3.3 rather
  than the image's pandas 3.0.2. The new revision requires container validation
  and ALE's selected-file and missing-root support.
  Optional trace paths passed through the original host environment are not
  automatically forwarded to the ALE verifier. Its task-local asset materializer
  reconstructs the pinned release inputs and protected references with one download
  worker. The image builds the exact pinned uv release and Chrome package in
  shared layers rather than staging separate copies.
  Before this change, all 107 reconstructed files and symlinks matched local
  assets. Synthetic materializer checks found the remaining files, permissions
  and symlinks unchanged. Protected files were tightened to owner-only
  permissions. The 12 non-uv, non-Chrome files were published and clean-pulled
  from private draft [#63](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/63),
  and the committed image passed the reduced-resource hosted check above.
- `sec_10k_financial_parsing` has the original 100-filing corpus, locked task
  environment, and unchanged evaluator. Untouched/oracle validation passed with
  scores 0 and 1 (`validate-7e7752f3`). A same-model diagnostic using an earlier
  image without the VM's Poppler and ripgrep commands ended in a model gateway 503
  before scoring. Those tools were added to the current image; a retry also failed
  with 503 before producing a score. A fresh agent comparison is required.
  Its task-local materializer reconstructs the release corpus, pinned uv binary,
  protected references and scorer fixture. All 527 staged files match the previous
  copy byte-for-byte. The clean build passed untouched/oracle 0/1
  (`validate-0382d28e`); its oracle copies reference answers and tests scoring,
  not independent document extraction. The current manifest captures only the
  answer file and the three scored output directories. Thirteen local comparisons
  using the original entrypoint, unchanged scorer and restored ALE snapshots match
  scores for full, partial, missing, invalid, directory and linked inputs. This
  Task uses shared verification; snapshot collection still rejects dangling
  links, cycles or special files within selected directories. The new manifest
  requires ALE PRs #15, #24 and #25. Full-resource validation, final asset
  publication and a fresh agent comparison remain open. With `ALE_V11_SOURCE_REPO`
  pointing to the frozen release, run the local probe from the engine checkout:
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/sec_capture_probe.py`.
  Its Dockerfile now creates and owns the task directories before copying the
  corpus, avoiding a recursive ownership change over approximately 1 GB of
  already owned files. The staged image assets have no symlinks, hard-link groups
  or special permission bits. Earlier Docker validations used the previous
  recipe; a complete old/new image metadata comparison remains pending. Private asset draft
  [#92](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/92)
  contains 527 task-scoped files; a clean pull matched the pinned input,
  verifier and oracle hashes and executable bits. The reference-derived oracle
  checks scoring rather than independently parsing filings. A hosted build of
  the committed recipe failed in the Ubuntu snapshot package step
  ([run 39490093473](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39490093473)).
  A test-only fallback using the snapshot-signed package indexes and an Ubuntu
  package mirror installed the same pinned package versions
  ([run 39490970691](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39490970691));
  its full-image test still failed in the snapshot step
  ([run 39491625114](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39491625114)).
  The Dockerfile now fetches four Ubuntu debs by signed-metadata SHA-256 from
  the archive, security mirror or snapshot. A hosted dependency-layer check
  matched the complete installed package/version list, apt auto/manual state,
  and package files and symlinks against apt
  ([run 39493861660](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39493861660));
  [provenance](reports/sec-ubuntu-packages-20261020.md) is recorded separately.
  The committed recipe at `8af0b19` then built with all 527 hash-checked assets
  and passed untouched/oracle 0/1 on a two-CPU, 6-GiB hosted test
  ([run 39494761518](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39494761518)).
  The oracle is reference-derived, and full-resource checks, a fresh same-agent
  comparison and final publication remain pending.
- `k8s_migration_1` is a VM draft using the original live-cluster scorer. Its
  local VM probe also carries the v1.1 evaluator PyYAML 6.0.3 package. Task
  wrappers retain the installed tools but point their working state at the
  relocated task root. The oracle attempts to start
  Minikube and deploy the archived positive chart. Minikube started and both app
  images built, but the first oracle Helm deployment timed out before verification
  (`validate-d75734c3`). The original chart uses `latest` for local images; with an
  oracle-only `IfNotPresent` change the rerun deployed successfully, but the
  original live verifier returned 0.955 (`validate-e6ac5ecb`). With actual service
  endpoint waits and explicit port names, the frontend later lost its ready
  endpoints during verification (`validate-ad1094e4`). The frontend config refers
  to `backend`, while the archived chart names the Service `backend-service`.
  After adding an oracle-only DNS alias, untouched/oracle validation passed 0/1
  (`validate-426c2b58`), including all original live-cluster checks. The VM is
  still a local, unsanitized probe; a reproducible shared VM image and same-agent
  comparison are required before accepting the task. Private asset draft
  [#100](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/100)
  contains the 19 oracle files used by that probe; their contents and executable
  bits matched after a clean pull at its fixed revision. The final VM, including
  its selected evaluator Python environment, has not yet been validated.
- The original `cfr_game_theory_equilibrium` reference result scores 0.67 with its
  current evaluator. The local oracle is a separately regenerated full-credit solution
  from the historical agent's recorded patches, checked with the unchanged scorer.
- The original M&A consistency audit's reference report scores 0.2 with its current
  evaluator; its draft oracle instead derives a full-credit report from the archived
  structured findings. Its historical agent report can be replayed from the trajectory.
- `fds_single_compartment_detector_reconstruction` uses the original FDS/Smokeview
  installation and the unchanged safe evaluator. A positive reconstruction script
  scores 1, and the historical agent's reconstructed script scores 0.78457, matching
  the VM. After adding a missing OpenGL library, FDS and Smokeview both report 6.10.1.
  The task's image build extracts the SHA-256-pinned official FDS/Smokeview
  release and restores the five original installation-generated metadata files.
  All 1,231 distribution files match the VM installation, as do all 15 task inputs
  and 43 protected verifier files. A generated bytecode cache was excluded. Python
  3.14.3 is rebuilt from the exact pinned upstream distribution; the interpreter
  and relocated sysconfig bytes match the earlier Docker image. The independently
  constructed oracle script exercises the scenario scorer and does not run FDS.
  Clean untouched/oracle validation passed 0/1 (`validate-b6446399`) on local engine
  commit `de1f1f4`. A fresh Codex/Astra-high run scored 0.74539 versus 0.78457
  on the VM. Both agents identified the nonplanar input vent and used deterministic
  reconstruction calculations; the two submissions have overlapping format and
  grid-sensitivity errors. The historical script replays at the exact VM score,
  while the new script also has different detector-quantity and boolean formatting
  errors. This is one stochastic comparison, not proof of parity. The fresh run
  used unsynchronized local assets and is not reportable. Private draft #75 contains
  58 task assets verified in a clean pull. The current committed recipe built from
  these assets on a 2-CPU, 8-GiB hosted runner, then matched all seven outputs from
  the historical reconstructed program on hash-checked visible inputs, reproduced
  score 0.78457, and passed untouched/oracle 0/1
  ([run 39467084670](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39467084670)).
  Full-resource and fresh same-agent validation against the published draft remain.
- `cell_tracking_instance_1` stages the original 30 microscopy frames, dependency
  lock and unchanged SEG/TRA scorer. Tracking-only reference masks yield 0.51316
  because they do not match segmentation annotations. The archived positive fixture
  passes untouched/oracle validation 0/1 (`validate-720143e9`). The VM agent scored
  0.676857; its full multi-stage trajectory has not been replayed. Its task-local
  materializer reconstructs 33 solver files, 39 verifier files and 31 archived
  oracle files from SHA-256-pinned v1.1 and original bucket objects. An obsolete
  verifier copy of the first frame was omitted after confirming it was identical;
  the verifier now reads the captured solver input. The references and positive
  masks are kept outside the solver image. Clean untouched/oracle validation
  passed 0/1 (`validate-3ad6b1b1`). All 103 assets have been clean-pulled and
  checked for hashes and executable bits from private
  [draft #80](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/80),
  revision `11e59ee19769d9e7e48390ec3a69968991fe0e9b`. The current source and
  draft scored untouched/oracle 0/1 on a 2-CPU, 8-GiB hosted runner, capturing
  the original first input frame and all 30 positive fixture masks
  ([run 39474410486](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39474410486)).
  The archived fixture tests scoring, not a fresh tracking analysis. Full-resource
  validation, final publication and a fresh same-agent comparison remain.
- `cell_translocation_analysis` stages all 26 paired microscopy wells, the original
  frozen Python project and CellProfiler 4.2.8. The historical analysis script
  produces identical per-well logs and score 0 in Docker. Untouched/oracle ALE
  validation passed 0/1 (`validate-722f0144`) on an earlier manifest. The current
  draft captures only `answer.json` and the three scored CSVs, and preserves the
  original reference checks and file-read order. Fourteen local comparisons using
  the original entrypoint, unchanged scorer and ALE separate-verifier capture
  match scores or error types for full, partial, missing, invalid, directory and
  linked inputs. Selected special files are omitted rather than reproduced, so
  their behavior can differ from the original. This requires ALE PRs #15, #25 and
  #26. The direct-fetch recipe now used by the task built from the 65 private
  release and scorer files and reproduced the historical 26-well summaries,
  final answer and score 0. It also passed untouched/oracle 0/1 on a 2-CPU,
  8-GiB hosted runner
  ([run 39458163661](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39458163661)).
  The revised image recipe locks two additional CUA transitive dependencies to
  existing verified wheels. All five CUA package versions installed and passed
  a dependency check with Python 3.14.3 and uv 0.11.3 outside a container; the
  revised image has not been rebuilt or replayed. The other three package wheels
  and the Python download are not hash locked.
  Full-resource validation, final asset publication and a fresh same-agent
  comparison remain. With `ALE_V11_SOURCE_REPO` pointing to the
  frozen release, run the local probe from the engine checkout:
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/cell_translocation_capture_probe.py`.
- `aerobics_wc2026_portugal_trio_difficulty_scoring` uses its original video,
  rulebook, workbook scorer and reference, with VM-matched FFmpeg, VLC and Calc
  versions. Its task-local materializer restores all four solver files and the
  protected reference from hash-pinned v1.1 objects; all six files match the
  earlier staged bytes. The clean reconstruction passed untouched/oracle ALE
  validation 0/1 (`validate-c610f885`, engine `de1f1f4`). The oracle copies
  the protected reference workbook and tests scoring, not a new video analysis.
  The archived workbook-generation script replays at score 0, matching the VM.
  A fresh Codex/Astra-high run on the reconstructed Docker image also scored 0;
  both agents inspected the video and rulebook and produced eight credited rows,
  but chose different elements and values. The Docker scorer rejected its third
  row. Poppler is 22.02.0-2ubuntu0.12 in Docker versus 22.02.0-2ubuntu0.14 on
  the original VM; final asset publication and broader parity checks remain. The
  source's only task is named `variant_1` even though it is list index 0.
  Its updated verifier preserves the missing-reference error and selects the
  scored workbook. Nine local wrapper/capture comparisons passed with a scorer
  spy. The six hash-checked assets have been clean-pulled from private draft #66;
  the updated Task and real workbook passed untouched/reference-copying oracle
  0/1 on a 2-CPU, 8-GiB hosted runner
  ([run 39441425059](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39441425059)).
  Full-resource validation and a fresh same-agent comparison remain. Its
  artifact handling requires ALE PRs #15, #25 and #26.
- Asset publication requires authorized access to the private `agents-last-exam`
  Hugging Face asset dataset and Git LFS. Local materialized assets are not committed.
- The A/B analysis agent scored 0.8 versus the historical VM's 1.0 because its
  recommendation paragraph included both “ship” and “hold”. The unchanged v1.1
  parser rejects that wording. A second Docker trial scored 1.0 after enabling
  web search using a local harness fix. Agent runtimes and harnesses still differ;
  see the comparison report before drawing conclusions about Docker parity. A
  clean Task copy reconstructed all solver, verifier and oracle assets from
  hash-pinned original bucket objects and passed Docker `ale validate` 0/1
  (`validate-b3f50b83`) before the later artifact change. Revalidation is needed.
  Rebuilding requires authorized Google Cloud access;
  these assets still require ALE private publication for reportable runs.
- `digital_marketing_audience_segmentation_1` has byte-identical v1.1 scoring
  logic. A clean Task copy reconstructed its image inputs, verifier references,
  and oracle outputs from individually hash-pinned original bucket objects, and
  Docker validation passed with untouched 0 and oracle 1 (`validate-e96e3c96`)
  before the later artifact change; the hosted run above also covered that change
  with reduced resources.
  Its earlier VM and Docker Codex/Astra-high trials both scored 0.6912, with
  similar observable segmentation decisions; the VM output and scoring details
  were not retained. The copied-reference oracle tests scoring, not independent
  solver feasibility. A private asset draft is available; final publication and
  full-resource validation remain required.
  Thirteen local cases compare the original entrypoint, the verifier and a
  simulated capture/restore, including a partial roster (0.8254), PII, missing,
  malformed, directory, linked and unreadable files. Scores agree in these cases.
  The Task now uses separate verification and ALE PR #32's opt-in to omit an
  unreadable selected file, preserving the original zero score. This uses a local
  Sandbox substitute; the hosted 0/1 check is not a fresh agent run. With
  `ALE_V11_SOURCE_REPO` set to the frozen source and the pinned Task assets
  pulled, run `migration/v1.1/historical-artifact-probes/audience_capture_probe.py` from the ALE
  environment. `ALE_V11_AUDIENCE_ASSETS` can point to a separate asset directory.
- `sse_northbound_programmatic_trading_01` reconstructs its document corpus
  and protected evaluator inputs from hash-pinned original bucket objects. A
  clean Task copy derives the oracle from the original answer-key fixtures and
  passed Docker validation with untouched 0 and oracle 1 (`validate-e3457a31`).
  The original and Docker Codex/Astra-high trials both scored 1, but the VM's
  output and question-level results were not retained. The fixture-derived
  oracle tests scoring rather than independent solver feasibility. Private draft
  #3 contains all 28 task assets at `10a2b150a9fc01dcc341b272f89bfdc665265766`;
  their hashes were checked against the original manifest and derived oracle.
  Final asset publication remains necessary.
- `basel_operational_risk_bia_cn` reconstructs its original spreadsheets,
  supplied programs and protected references from hash-pinned bucket objects.
  A clean Task copy passed Docker validation with untouched 0 and oracle 1
  (`validate-fda7f24d`). The oracle copies the gold outputs and adds a log,
  so it tests scoring but not independent solver feasibility. VM and Docker
  Codex/Astra-high trials both scored 0; the historical VM output and detailed
  diagnostics are unavailable, so the failure causes cannot be compared.
  A private asset draft has been pulled and checked, including the log generated
  by the materializer. Final publication and revalidation of the current artifact
  selection remain necessary.
- `legal_ma_consistency_audit_01` reconstructs its documents, software and
  protected structured findings from hash-pinned original bucket objects. A
  clean Task copy derives the diagnostic oracle from the structured findings
  and passed Docker validation with untouched 0 and oracle 1 (`validate-7b72990d`).
  The original prose reference scores 0.2 under the unchanged scorer; it is
  not used as a full-score oracle. The historical and Docker Codex/Astra-high
  trials each scored 0 and both missed target A, but the VM's full report was not
  retained. The selected report artifact now requires ALE's selected-file and
  missing-root support; a synthetic source-entrypoint comparison covers 13 scoring
  and artifact cases, but the updated configuration needs container revalidation.
  A separate local test shows that if a report changes after artifact capture,
  shared verification can score different bytes from the stored snapshot; the
  frozen and ALE evaluators agree when reading the same changed bytes. Actual
  surviving agent processes were not tested. See
  `reports/legal-ma-shared-capture-boundary.md`.
  Authorized Google Cloud access and private ALE asset publication remain necessary.
- `internal_employee_agent_instance_1` reconstructs the original visible inputs
  and protected shell suite from hash-pinned source objects. It also extracts
  the original Codex/Astra-high solution patch from the hash-pinned archived VM
  telemetry and verifies the recovered output digest. A clean Task copy passed
  Docker validation with untouched 0 and historical-agent oracle 1
  (`validate-aaed1b56`). The original and new Codex/Astra-high trials each
  scored 1, with 45 of 54 turn-level tool lists matching; see the comparison
  report for differences. The revised verifier returns zero on scoring subprocess
  failure like the original, and the selected results artifact requires ALE's
  selected-file and missing-root support. A synthetic source-entrypoint comparison
  covers scoring, failure and artifact cases, but the revised configuration needs
  container revalidation. A further local comparison runs the real protected
  suite on the reconstructed historical output and three derived cases through
  both scoring paths; scores and retained metrics match. The recovered output
  is not an independently authenticated VM artifact, and the comparison does
  not run a container; see `reports/employee-historical-suite-comparison.md`.
  A private asset draft is available; final publication remains necessary.
- `llm_ecosystem_privacy_audit_realdata_1` reconstructs all visible inputs,
  supplied software and separate verifier references from hash-pinned original
  bucket objects. A clean Task copy passed Docker validation with untouched 0
  and oracle 1 (`validate-9d2c7140`). The reference-copying oracle tests scoring,
  not independent solver feasibility. Replaying the historical agent script
  scored 0.5 as on the VM; network enforcement in that VM was not verified.
  The revised separate verifier preserves the original byte-to-UTF-8 decoding,
  including BOM and embedded newline behavior, and selects the two scored files.
  A synthetic source-entrypoint comparison covers 15 scoring and artifact cases;
  the hosted run above revalidated this revision with reduced resources. It requires
  ALE's selected-file and missing-root support. A private asset draft has been pulled and checked; final
  publication and a fresh same-agent comparison remain necessary.
- `cfr_game_theory_equilibrium` reconstructs its original inputs, software and
  reference from hash-pinned bucket objects. Its original reference scores
  0.67, so a clean Task copy instead extracts the historical Codex solver's two
  patches, runs the recovered solver with pinned NumPy, and checks the reproduced
  output digest. Docker validation scored 0 untouched and 1 for the historical
  solver (`validate-322358a2`) before the later artifact change; revalidation is
  needed. The archived and fresh Docker Codex trials both
  scored 1, but bootstrapped their Python runtimes differently. The current
  Dockerfile removes the Python 3.12 NumPy copy absent from the historical VM
  import, while retaining the Python 3.10 installation. Its shared verifier
  consequently failed to import NumPy in a hosted test. The separate verifier
  now installs NumPy 1.26.4 without changing the solver environment; a hosted
  pilot reproduced the import failure and then passed untouched/oracle 0/1 with
  that verifier ([run 39412340298](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39412340298)).
  The pilot reduced solver CPUs to two and ran on an 8 GiB host. Validation at
  the declared resources and checking the offline runtime remain pending. Authorized
  Google Cloud access is needed for reconstruction. Its private asset draft
  was pulled and checked; current-revision Docker validation remains necessary.
  Fifteen local comparisons of the original evaluator and ALE capture match
  full, partial and gated scores, invalid JSON and encoding, missing or linked
  files and a missing root. They use the pinned historical solver reproduction
  and original reference as scoring fixtures, NumPy 1.26.4 and a local Sandbox
  substitute, not Docker. Selected-file and
  missing-root capture require ALE PRs #15 and #25. With `ALE_V11_SOURCE_REPO`
  and `ALE_V11_ENGINE_REPO` pointing to the frozen source and combined engine,
  run `python migration/v1.1/historical-artifact-probes/cfr_capture_probe.py` with staged assets.
- `exact_diag_heisenberg_j1j2` reconstructs its specification and protected
  reference datasets from hash-pinned original bucket objects. A clean Task copy
  passed Docker validation with untouched 0 and reference-copying oracle 1
  (`validate-cc31e041`) before the later artifact and verifier changes described
  above. Earlier VM and Docker Codex/Astra-high trials both scored 1, but the
  historical VM output and detailed Docker trajectory were not retained for
  direct comparison. See [`reports/heisenberg-vm-docker-audit.md`](reports/heisenberg-vm-docker-audit.md).
  The copied reference only tests scoring. A private asset
  draft is available. Eleven local source-entrypoint, live-verifier and captured
  evidence comparisons matched, including the partial score 2/3, missing inputs,
  malformed outputs and a linked output. They used host NumPy 2.5.4 rather than
  the Docker image's NumPy 2.2.6. The hosted run above covered the later Task
  revision with reduced resources; final publication and full-resource validation
  remain.
- `particle_filter_nonlinear_tracking` reconstructs its original inputs,
  supplied software and protected reference outputs from hash-pinned bucket
  objects. A clean Task copy passed Docker validation with untouched 0 and
  reference-copying oracle 1 (`validate-8c9da307`) using the unmerged artifact
  exclusions feature, before the later artifact and verifier changes. The
  historical VM and three Docker Codex/Astra-high
  trials scored 0, but their available per-tier failure details differ and
  the historical scored outputs were not retained. Thirteen local comparisons
  using the original evaluator, the ALE verifier and selected-artifact capture
  match for full and partial credit, missing or invalid files, directory
  substitutions, read order and a linked file. The directory cases require ALE
  PR #26; missing-root capture also requires PR #25. The test uses pinned release
  references as scoring fixtures and a local Sandbox substitute, not Docker or
  an independent solver. With `ALE_V11_SOURCE_REPO` and `ALE_V11_ENGINE_REPO`
  pointing to the frozen source and combined engine, respectively, run
  `python migration/v1.1/historical-artifact-probes/particle_filter_capture_probe.py` with the staged
  assets. Revalidation, authorized Google Cloud access and private ALE asset
  publication remain necessary.
- `phonon_dispersion_thermodynamics` reconstructs its problem specification,
  optional runtime and protected numerical references from hash-pinned original
  bucket objects. A clean Task copy passed Docker validation with untouched 0
  and reference-copying oracle 1 (`validate-58f82c90`), using a separate verifier
  image. The historical VM and fresh Docker Codex/Astra-high trials both scored
  0, but numerical failure details differed and the historical scored artifacts
  were not retained. The reference-copying oracle only tests scoring. Nine local
  original-entrypoint, verifier and captured-evidence comparisons matched,
  including numerical mismatches, invalid files and linked output. They used
  host NumPy 2.5.4 instead of the verifier image's 2.4.4. A private asset draft
  has been pulled and checked; the hosted run above validated the current
  container with reduced resources. Final publication and full-resource validation
  remain necessary.
- `power_10kv_feeder_reliability_001` reconstructs its inputs and software from
  hash-pinned v1.1 bucket objects and decrypts its hash-pinned v1.1 reference
  archive. A clean Task copy passed Docker validation with untouched 0 and
  reference-copying oracle 1 (`validate-04b02096`), using a separate verifier
  and the unmerged artifact-exclusion feature, before the later artifact
  selection change. The previous bucket's reference
  differs and is not a valid substitute. The reference-copying oracle only tests
  scoring; a later exact-revision Codex/Astra-high VM run scored 1.0. The materializer
  requires Google Cloud access and the archive password. A private asset draft has
  been pulled and checked; the hosted run above covered the later Task revision
  with reduced resources. Final publication and full-resource validation remain.
  Eleven local original-entrypoint and ALE capture comparisons now match for
  full, partial and gated scores; missing, invalid, directory and linked outputs;
  changed or missing inputs; and missing or invalid references. Input integrity
  failures remain diagnostic only, matching v1.1. The test uses the pinned release
  reference as a scoring fixture and a local Sandbox substitute on the combined
  engine; it does not run Docker or an independent agent submission.
- `dit_pipeline_cfg_alignment_fid_256_001` reconstructs its four inputs and
  software note from hash-pinned v1.1 bucket objects. It reconstructs the
  verifier reference by applying the repair recorded in the v1.1 reference
  manifest to the hash-pinned earlier reference, then checks the resulting hash
  against the decrypted v1.1 reference. A clean Task copy passed Docker
  validation with untouched 0 and reference-copying oracle 1 (`validate-836cc19f`)
  using separate solver and verifier images. The historical VM and fresh Docker
  Codex/Astra-high trials both scored 1. A private asset draft has been pulled
  and checked; the hosted run above covered the current revision with reduced
  resources. Final publication and full-resource validation remain.
- `flusight_offline_hosp_forecast_2024_12_14` reconstructs the historical
  snapshot, runtime manifests, wrappers and protected forecast scorer from
  hash-pinned original bucket objects. A clean Task copy passed Docker
  validation with untouched 0 and reference-copying oracle 1 (`validate-a67aa871`)
  using a separate verifier. Its shell entrypoints now retain executable mode
  in Git. The historical-agent replay reproduced the VM score 0.6895546319022189;
  a fresh agent comparison remains. The copied reference only tests scoring.
  The current manifest selects only `submission.csv`. Twelve local comparisons
  run the original evaluator and ALE capture against a hash-pinned real oracle
  result, the historical partial forecast and invalid, missing or linked files;
  the original and migrated scores match, including the exact historical partial
  score. Selected special files are omitted and can differ from the original.
  This revision requires ALE PRs #15 and #25; the hosted run above validated it
  with reduced resources. Full-resource validation remains pending.
  With `ALE_V11_SOURCE_REPO`, `ALE_FLUSIGHT_VALIDATION_RUN` and
  `ALE_FLUSIGHT_HISTORICAL_OUTPUT` pointing to the frozen source and prior
  fixtures, use the engine checkout to run
  `uv run python /path/to/ale-tasks-152/migration/v1.1/historical-artifact-probes/flusight_capture_probe.py`.
  A private asset draft has been pulled and checked; final publication and a
  fresh agent comparison remain necessary.
- `ct_geometry_calibration_catphan` reconstructs its original inputs and
  protected reference from hash-pinned bucket objects. The LEAP CPU library and
  Python wrappers are fetched from the pinned v1.1 source commit and checked
  against the original image. Its oracle reconstructs the geometry recorded in
  the historical trajectory. A clean Task copy passed Docker validation with
  untouched 0 and reconstructed-geometry oracle 1 (`validate-de3af8dc`); the
  historical VM also scored 1. A private asset draft has been pulled and checked;
  final publication, full-resource revalidation and a fresh agent comparison
  remain necessary.
- `ranking_node_feature_parity_recovery_instance_1` reconstructs its seeded
  workspace, runtime manifest and original reference solution from hash-pinned
  bucket objects. A clean Task copy passed Docker validation with untouched 0
  and reference-solution oracle 1 (`validate-6279085f`), with the candidate run
  as the same non-root user as on the VM. Replaying the historical agent's
  script scored 0 as on the VM, though the VM's detailed diagnostics were not
  retained. The private asset draft passed current-revision 0/1 validation on
  a reduced-resource hosted runner. Full-resource validation, a fresh agent
  comparison and final publication remain.

## Shared VM compatibility probe

The original Linux VM boots with its systemd services, desktop, and nested Docker.
A disposable copy with ALE guestd and Cua Driver 0.12.6 enabled can execute guest
commands and nested containers and accept GUI input. Driver 0.12.6's default
Linux cursor overlay made screenshots completely black in this VM; starting it
with `--no-overlay` restored correct screenshots. This is a preliminary manually
booted probe and QEMU-provider smoke test. With a locally built current QEMU runner,
the untouched and oracle runs both booted and the oracle ran nested Docker, but both
failed at verification because the guest resolves `python3` to Python 3.10; ALE
requires Python 3.12. An exploratory QEMU sandbox with `python3` redirected to the
already-installed Python 3.12 passed the same untouched and nested-Docker oracle
verifiers with 0.0 and 1.0. A standalone version of the same probe then passed the
full `ale validate` flow with host artifact collection: untouched 0.0, nested-Docker
oracle 1.0 (`validate-a61d6421`). It changes the solver-visible `python3` command and
needs parity assessment against actual v1.1 VM Tasks. A later engine change in
[ALE PR #36](https://github.com/AgentsLastExam/ale/pull/36) selects the installed
Python 3.12 for verification without changing the solver default. The eight
Linux VM verifier entries now use its `ALE_VERIFY_PYTHON` value; their shell
entries passed the local interpreter-selection probe and development-engine lint.
The new engine change and current entries have not yet been validated together
on the actual VM. They require PR #36 and the applicable artifact-handling
changes; current ALE main cannot lint every Linux VM task manifest.

The published runner 0.1.0 also lacks a network masquerade rule present in current
source, breaking connections to this VM with its nested Docker network. The standalone
probe disk and the locally built runner are for validation only. The probe contains
private original references and must not be published or used as a production image;
cleanup and task parity still need validation.

A local ALE harness fix for Codex web-search option placement is published on
engine branch `feature/v11-artifact-capture` (commit `8534068`).

The original Windows VM lacked ALE guestd and its data partition included encrypted
reference archives. A local derivative with guestd and Cua Driver 0.12.6 booted and
passed a Windows Task's untouched/oracle validation. The 41 `reference.7z` files
were removed from its data tree. This integration probe is not publishable: it has
not been fully sanitized or slimmed and contains the remaining original task trees.
The guest was forcibly stopped during preparation, so a clean image build and shutdown
must be verified. Neither original disk has been modified.

All eight Linux VM drafts now declare the same pending Linux image reference,
and the 33 non-GPU Windows drafts declare the same pending Windows image
reference. These are placeholders, not published images: release requires
sanitizing the shared images and replacing the references with immutable registry
digests. Local validation can use a separate, untracked copy of a Task with its
image reference set to the appropriate local probe. The Python 3.12 probe
passed full ALE validation with untouched 0.0 and oracle 1.0 (`validate-773dd06b`);
that validated the original `bpmn_supply_disruption_l3` static scorer, but was
not an actual-agent parity run.

The [shared VM publication audit](reports/shared-vm-publication-audit.md) records
the task-specific data and service inventory, remaining image-cleanup work, and
an untested same-image separate-verifier pilot. No current VM draft has been
qualified by that pilot.
