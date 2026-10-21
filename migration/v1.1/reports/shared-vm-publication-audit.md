# Shared v1.1 VM publication audit

This is a source/document audit on 2026-10-20, not an inspection of a VM disk or
proof of confidentiality. The inventory and Task setup scripts describe what the
candidate images must support; they do not prove that every dependency has been
discovered. Both image references remain `:pending`.

## Minimum retained state

The Linux image needs systemd, a desktop session, ALE guestd, Cua Driver 0.12.6
with the documented `--no-overlay` screenshot workaround, Python 3.10 for
release software and Python 3.12 for ALE verification, and nested Docker. Keep
the original applications, libraries, fonts and paths until each consumer has
been inventoried and exercised. The retained source trees used by setup are:

| Task | Data/runtime required by current setup or verifier |
| --- | --- |
| `business_finance/bpmn_category_governance_restructuring_l3` | `/media/user/data/agenthle/business_finance/bpmn_category_governance_restructuring_l3/base/{input,software}`, Docker/Compose, Flowable, verifier dependencies |
| `business_finance/bpmn_supply_disruption_l3` | `/media/user/data/agenthle/business_finance/bpmn_supply_disruption_l3/base/{input,software}`, Docker/Compose, Flowable |
| `computing_math/k8s_migration_1` | `/media/user/data/agenthle/computing_math/k8s_migration_1/base/{input,software}`, Docker, Minikube, Kubernetes, Helm, Terraform, Trivy, `/opt/helm-3.14.0` and verifier dependencies |
| `engineering/cailian_road_highway_alignment_2` | Task-staged inputs/software, `/opt/cailian-road`, FreeCAD, road plugins, systemd and Xvfb |
| `engineering/gcode` | Task-staged inputs/software, `/opt/ale-cam`, FreeCAD, LinuxCNC and native simulation libraries; namespace isolation |
| `engineering/inner_support_elevation_optimization` | `/media/user/data/agenthle/engineering/inner_support_elevation_optimization/base/input`, task-staged public scripts, `/opt/ale-kratos`, Kratos 10.4.3, systemd and delegated cgroups |
| `engineering/openroad_sky130_ibex_pnr_signoff` | Task-staged input and software, nested Docker and pinned OpenROAD flow image, toolchain and Sky130 data |
| `psychology_neuro/scene2_resample` | `/media/user/data/agenthle/psychology_neuro/scene2_resample/base/{input,software}`, Slicer image, Apptainer/Singularity, desktop and Python 3.10 scoring dependencies |

The Windows image needs its system partition and `E:` task-data partition,
interactive desktop user, `C:\Python312`, original Node runtime, compatible
ALE guestd and Cua Driver. Keep each selected task's `input` and `software`
trees under `E:\agenthle`, subject to file-level audit; selected variant paths
are listed below. `uv_reproduction` only copies its `input` tree. Required
shared programs include Blender 5.0, Godot, KiCad, LTspice, Wireshark,
MicroDicom, LibreOffice, Java, Odoo/PostgreSQL, the installed browsers and
task-specific runtimes. Availability and exact versions still need individual
verification; this list is not an exhaustive allowlist.

| Domain | Selected task directories and variants under `E:\agenthle` |
| --- | --- |
| business_finance | `ar_full_1500/base`, `ar_full_300/base`, `equity_research_summary/tsla_fy2023`, `metabase_bi_dashboard_01/base`, `odoo/odoo_compact`, `saas_onepager_brand_refresh_instance_1/base`, `taxform_4_1/variant_1` |
| computing_math | `ghidra_malware_config_extraction_01/base`, `newyear_keygen2/base`, `pcap_enterprise_triage_01/base`, `tris_crackme/base` |
| education_info | `yi_manuscript_translation_1/base` |
| engineering | `Analog_Active/Analog_Active_v1`, `kicad_navswitch_library_integration_release_002/base`, `pcb_layout_kicad_1/base`, `robotics_blender_tabletop_reconstruction/base` |
| health_medicine | `ecg_rhythm_conduction_ptbxl/ptbxl_2263`, `ecg_superclass_ptbxl/ptbxl_1386`, `microdicom_nih_cxr_reader_adjudication/base`, `sa_aki_phenotyping/base` |
| other | `mota_exploration/mota_24_ez` |
| physical_sciences | `egt710_table1_smiles_extraction/table1`, `ketcher_smiles_reproduction/7yy`, `lenacapavir_sar_table2_extraction/table2`, `qm9_mmff94_forcefield_survey_1/base` |
| psychology_neuro | `reddit_ai_post_codebook_boolean_coding/base` |
| visual_media | `atlas_outpost_graybox_navigation/base`, `blender_character_reconstruction_from_multiview_01/base`, `butterfly_flap_animation/base`, `human_mesh_animation_reproduction/base`, `skeletal_animation_reproduction/skeletal_animation_reproduction_singing_anime_character`, `uv_reproduction/uv_reproduction_anime_singing_girl/input`, `video_storyboard_001/base` |

These are source paths, not authorization to retain every file under them. Setup
usually recursively copies both source trees, so references, old outputs, session
data, embedded credentials, links and private assets inside those trees can leak
into an agent's writable task copy. Inspect content and links before allowlisting;
record intended public task credentials separately from real infrastructure
credentials. Shared source trees from other selected tasks also remain visible to
a privileged solver unless the architecture supplies per-task images or mounts.

## Build and isolation sequence

1. Identify and hash the original and candidate disks and record backing chains,
   OS/app versions, existing services, disk partitions and exact source task
   revision. Work from disposable clones, never the source disk; retain originals
   until full comparisons are complete. The prior partial HDD/PMEM comparison is
   not a completed byte-for-byte check.
2. For every task, inventory all paths and runtime dependencies referenced by
   setup, launcher, verifier, services and application configuration. Separate
   solver inputs from protected references and runtime-only dependencies, and
   preserve metadata, executable bits, user identity, paths and selected variant.
   Generate a reviewed allowlist with hashes and a denylist for each disk layer;
   do not treat a file name or a deleted directory as a complete audit.
3. On the disposable build, retain only reviewed public inputs/software and
   required common software. Remove unrelated task trees, reference archives,
   outputs, verifier/oracle fixtures, histories and credentials after inventory.
   Audit all partitions, application profiles and databases, caches, snapshots,
   alternate streams, symlinks, hard links and container images as applicable.
   An encrypted reference archive is not a safe solver-facing boundary. Preserve
   task-intended public credentials where necessary, while excluding actual
   service or registry secrets. Record precise changes and dependency evidence.
4. Install the pinned guest integration on the clone, rather than running generic
   Windows base cleanup. Verify Windows scheduled tasks and firewall, guestd
   authentication and health, Cua desktop access and repeated cold boots. Verify
   Linux guestd, desktop screenshots, networking including nested Docker NAT,
   systemd/cgroups, native applications and Python selection. Keep install inputs
   and hashes for reproducibility and cleanly shut down before flattening/checking.
5. Prove isolation under the real solver identity and its granted privileges.
   All eight Linux VM drafts and Windows drafts request `sudo: true`; ACLs alone
   cannot protect material from an administrator. Do not embed protected assets
   in any solver-visible image or shared task tree. Assess background processes,
   scheduled tasks and descendants surviving the harness, and the window when a
   shared verifier receives references or Judge credentials. If this cannot be
   ruled out, use a separate verifier or enforce and test a process boundary before
   making confidentiality claims. The current shared flow stages verification
   after harness cleanup; that call alone does not establish that all descendants
   or privileged persistence have stopped.
6. On fresh disposable boots, run each task's setup and application-specific
   open/edit/save workflow, unchanged-output parity checks, untouched/oracle and
   same-model comparisons with pinned task, engine, asset and image identities.
   Check genuine negative cases and confirm expected grader secrecy. Repeat cold
   boots for stability. Only after the audit, `qemu-img check`, clean shutdown and
   full qualification should an immutable private image be published and each
   placeholder replaced with its digest.

## Same-image separate verification: a narrow pilot

In clean ALE `aa6c51df057b425288a545f2478fb67bffeead19`, a separate verifier
can reuse the complete prepared solver VM image. With no verifier Dockerfile,
omit `verify.image` and specify all four verifier resource fields, for example:

```yaml
verify:
  environment_mode: separate
  resources: {cpus: 4, memory_mb: 16384, storage_mb: null, gpus: 0}
```

The values are an initial pilot matching current VM solver capacity, not a
measured minimum. Each QEMU `create` gets a new UUID, copy-on-write overlay and
VM against the read-only prepared base. The verifier request uses the same OS
and image user but `sudo: false`; on Windows this omits the solver's elevation
boot flag. In particular, test verification staging and Python/desktop access
under this actual verifier identity. No `setup` runs in the verifier: ALE only
restores declared artifacts at their original paths, then stages and runs verify.
The verify timeout also covers the second VM's provisioning, so the current
300-second timeout may need adjustment based on measured cold-boot time.

Use host artifact collection, with both solver and verifier retention explicitly
set to `destroy`, for this security pilot. `artifacts.collect = "none"` cannot
transfer outputs. Even with `destroy`, the current QEMU teardown suppresses
errors from `docker rm -f`; confirm the solver container and guest really exited
before staging secrets, and treat an unconfirmed stop as a release blocker. With
solver retention `keep`, `release` can leave the solver alive during verification.
Capture occurs before release, so a solver background process could still race
the snapshot; isolation of secret staging does not establish snapshot integrity.
Do not expose references in the reused base image, and independently audit any
network services, credentials, retention and host access across both guests.

Taxform and ECG superclass are plausible Windows pilots: their current verifier
reads the declared output tree plus verifier-staged reference files. Compare
shared and separate scores and errors for untouched, oracle, partial and missing
outputs, plus staged-asset secrecy with an adversarial solver background process.
On this engine, a missing declared artifact root raises during capture before the
scorer runs; tests must cover this and any newer engine's missing-artifact behavior.
Also verify restored bytes, paths, ownership, ACLs, nested links and modes rather
than assuming the archive preserves them. If a scorer reads setup inputs, system
state or a live service, either transfer exactly the observable state (including
deletions and mutations) or design a task-specific replay; restoring output alone
is not equivalent. Do not switch all VM manifests on this evidence.

Four source-level unit tests passed locally: prepared-image reuse, verification
schema, and the two mocked QEMU overlay size cases. They neither boot a VM nor
prove cross-instance isolation, Windows/Linux artifact fidelity or scoring parity.
Real Linux and Windows QEMU trials on disposable overlays remain required.

## Specific risks and unresolved evidence

- Windows `migration/v1.1/images/windows/prepare.ps1` grants the desktop agent
  Modify on `C:\ProgramData\ALE\verify` and configures interactive scheduled
  tasks. The sandbox must not be considered secret-safe merely because the stage
  is populated after the agent. Prove the privilege/process boundary or use an
  isolated verifier; test that a background solver cannot observe staged assets.
- `-RemoveReferenceArchives` checks the frozen task variant roots, refuses
  pre-existing extracted `reference` entries and relevant reparse points, and
  removes only their direct `reference.7z` files. It does not scan other paths
  or provide a whole-disk content/credential audit, and the updated script has
  not been executed on Windows. The historical removal of 41 archives and Linux
  tree name scan are partial evidence.
- The Windows candidate has intermittent guestd readiness and retained unrelated
  task/demo trees. The Linux candidate still has unaudited software environments;
  four setup probes and name scans are not full per-task dependency coverage.
- `scene2_resample` now creates an independent Slicer image using reflink when
  available. A filesystem without reflink requires a full copy; measure setup
  time and capacity on the final VM. Its GUI, asset revision and 0/1 validation
  must be rerun on that image.
- The K8s, Flowable and OpenROAD tasks require functional nested containers;
  dropping layers or deleting volumes blindly can silently break scoring. The
  original guest also used `python3` 3.10; selecting 3.12 for the verifier must
  not change the solver-visible default. The pending engine changes require real
  QEMU validation.
- Existing task scripts sometimes recursively copy whole `input`/`software`
  directories from the shared tree. Per-task hashes, symlink handling, known
  reference absence, and agent-visible filesystem checks are release gates;
  passing setup alone is not evidence of safe content.
