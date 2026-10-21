# Initial Codex / GPT-6 Astra high comparisons

These are exploratory comparisons, not reportable results or proof of equivalence.
They use the v1.1 selected variant and the exact source revision recorded in
`../inventory.json`. The VM baselines are the corresponding `astra_high_baseline.uri`
records. Unless noted otherwise, ALE runs use engine commit
`517a8079578b6cf148cc718d4ea4008f604d3453`.
Both use the same model identifier, reasoning level, and model gateway. The baseline
uses a patched Codex build (`0.0.0-agenthle-20260614`) with a model catalog and web
search enabled. The ALE runs use stock `@openai/codex@0.114.0`; web search is off
except in the explicitly labeled later trials and the Basel, audience-segmentation,
SSE research, arbitration-fee, M&A audit, and employee-conversation trials.
The baseline image did not record an immutable disk digest. ALE source and assets
are still local and assets are dirty, so these runs cannot be published as final.

| Task | VM | Docker | Agent steps VM / Docker | Agent time VM / Docker |
| --- | --- | --- | --- | --- |
| `physical_sciences/exact_diag_heisenberg_j1j2` | 1.0 | 1.0 | 39 / 21 | 496.9 s / 185.5 s |
| `computing_math/particle_filter_nonlinear_tracking` | 0.0 | 0.0, 0.0, 0.0 | 71 / 31, 27, 33 | 1188.9 s / 425.3 s, 671.4 s, 523.7 s |
| `computing_math/cfr_game_theory_equilibrium` | 1.0 | 1.0 | 46 / 18 | 469.7 s / 221.2 s |
| `business_finance/digital_marketing_ab_test_analysis_1` | 1.0 | 0.8, 1.0 | 34 / 9, 8 | not yet compared / 92.7 s, 96.6 s |
| `business_finance/american_option_pricing_ls` | 1.0 | 1.0 | 40 / 13 | 293.1 s / 115.2 s |
| `business_finance/basel_operational_risk_bia_cn` | 0.0 | 0.0 | 31 / 22 | 368.7 s / 183.2 s |
| `business_finance/digital_marketing_audience_segmentation_1` | 0.6912 | 0.6912 | 23 / 12 | 231.3 s / 96.2 s |
| `business_finance/sse_northbound_programmatic_trading_01` | 1.0 | 1.0 | 25 / 9 | 115.5 s / 61.2 s |
| `legal/legal_dr_fees_01` | 1.0 | 1.0 | 38 / 15 | 185.9 s / 88.6 s |
| `business_finance/legal_ma_consistency_audit_01` | 0.0 | 0.0 | 50 / 36 | 347.6 s / 254.6 s |
| `business_finance/internal_employee_agent_instance_1` | 1.0 | 1.0 | 22 / 11 | 383.3 s / 194.2 s |
| `physical_sciences/phonon_dispersion_thermodynamics` | 0.0 | 0.0 | 26 / 16 | not yet compared / 196.4 s |
| `physical_sciences/gillespie_gene_regulatory_network` | 0.65 | 0.65 | 60 / 45 | 1159.72 s / 991.377 s |
| `computing_math/k8s_payment_api_root_cause_analysis` | 0.697727 | 0.697727 | 19 / 12 | 271.483 s / 182.183 s |
| `health_medicine/causal_ihdp_ite_estimation_6a_v1` | 0.9351794305959445 | 0.9662525417186241 | 41 / 31 | 588.037 s / 599.270 s |
| `engineering/mpc_control_building_v1` | 0.964773 | 0.946702 | 69 / 32 | 742.8 s / 565.6 s |
| `physical_sciences/climate_prediction` | 0.5304 | 0.5339, 0.5340 | 39 / 21, 22 | 458.5 s / 290.6 s, 259.7 s |
| `transport_safety/abm_hangzhou_metro` | 1.0 | 1.0 | 77 / 22 | 946.0 s / 277.4 s |
| `other/aerobics_wc2026_portugal_trio_difficulty_scoring` | 0.0 | 0.0 | 129 / 70 | 1872.4 s / 715.6 s |
| `transport_safety/fds_single_compartment_detector_reconstruction` | 0.78457 | 0.74539 | 97 / 19 | 896.8 s / 364.4 s |
| `life_sciences/zdock_hiv_dimer_interface_scoring_v1` | 1.0 | 1.0 | 21 / 14 | 134.4 s / see below |
| `physical_sciences/molecular_structure_plausibility` | 1.0 | 1.0 | 41 / 18 | 385.9 s / see below |
| `computing_math/synthetic_causal_structure_inference` | 0.994978 | 0.983310 | 117 / 53 | 1744.95 s / see below |
| `computing_math/go_game_reconstruction_1` | 0.125 | 0.125 | 123 / 69 | 1774.19 s / see below |
| `legal/agora_governance_classify_instance_1` | 0.331111 | 0.331111 | 36 / 30 | 579.33 s / see below |

## IHDP causal inference: Docker

The archived VM Codex/GPT-6 Astra high run scored 0.9351794305959445; a fresh
Docker run scored 0.9662525417186241. Both trained on the same 100 replications,
used offline pinned dependencies, selected models by three-fold factual-outcome
validation, and generated 7,500 predictions and the required diagnostic artifacts.
The VM selected a nonnegative shared exponential/linear model; Docker considered
five alternatives and selected a discrete-prior posterior average. Both reports
describe checking prediction consistency, row ordering and repeatability. The
different chosen models make equal scores or identical trajectories inappropriate
expectations for a single run. Replaying the recovered VM submission against the
Docker scorer previously reproduced the published VM score exactly.

The VM trajectory has 41 entries and a reported duration of 588.037 seconds;
Docker has 31 steps and a 599.270-second agent phase. Schemas and timing boundaries
differ. The VM used the patched v1.1 Codex harness; Docker used stock Codex
0.146.0, the same model and high reasoning, and web search. Docker used local
engine `de1f1f4`, which combines unmerged PRs #14 and #18, and image
`sha256:d3cd196f561a53a03f337c35e42b911f8ed3837d6b6c904c085dce76f66450c4`.
Clean validation `validate-604e909e` used an oracle-only reference-based scoring
probe with synthetic diagnostics. The agent run used unsynchronized local assets
and is not reportable.

## Kubernetes payment API incident: Docker

The archived VM and fresh Docker Codex/GPT-6 Astra high runs both scored
0.697727. Both read all four incident inputs, identified OOM kills, liveness
failures and disabled application metrics, flagged the reported HPA percentage
discrepancy and declined to declare rollback safe without inspecting the previous
revision. The VM reported checking 34 verbatim evidence excerpts; Docker checked
30. Replaying the VM's recovered output against the original scorer reproduced
its published score; the fresh Docker output also matched the recovered VM
component breakdown. The submissions differ, so this is one parity observation,
not proof of identical behavior across runs.

The VM trajectory has 19 entries and a reported duration of 271.483 seconds;
Docker has 12 steps and a 182.183-second agent phase. Their schemas and timing
boundaries differ. The VM used the patched v1.1 Codex harness; Docker used stock
Codex 0.146.0, the same model and high reasoning, and web search. Docker used
engine `f516c42` and image
`sha256:1c7df157c264f02b5cd154e84b0760ac99f63085629acd7848916765a3f784d4`.
A clean reconstruction passed untouched/oracle validation 0/1
(`validate-e49591bd`). The run used local unsynchronized assets and is not
reportable.

## Hangzhou metro simulation

The historical Codex/GPT-6 Astra high VM episode and a fresh Codex CLI 0.146.0 /
GPT-6 Astra high Docker episode both scored 1.0. Each agent read the public
simulation contract, implemented a seeded discrete-event model using the frozen
NetworkX environment, and produced all three required outputs. Both report
1,264,325 completed trips, R² 0.7808423572 and RMSE 7.1911691 minutes. The
original VM submission was not retained; rerunning its recovered agent script
with seed 42 produces the same scorer diagnostics as the new Docker run. All
1,264,325 passenger rows and the header match between the replay and new
submission when parsed as CSV. Their bytes differ because the new agent writes
CRLF line endings and the replay writes LF.

The historical trajectory records 77 entries and 946.0 seconds of agent time;
the new run records 22 steps and a 277.4-second agent phase. These use different
recording boundaries. All 12 input and software files were reconstructed from
hash-pinned v1.1 objects; the rebuilt task passed untouched/oracle validation 0/1.
The oracle reuses the scorer's seeded public model and tests scoring plumbing,
not independent solver capability. The new run used image
`sha256:91cdbbeaaed320ffb6ab186a8f835f42fb1c08814231fe53247644d5577c13b9`
and local engine `de1f1f4`. Assets remain unpublished; ALE marked the run not
reportable. One matching episode does not establish parity for every agent.

## Aerobics difficulty scoring

The historical VM Codex/GPT-6 Astra high episode and a fresh Codex CLI 0.146.0 /
GPT-6 Astra high Docker episode both scored 0. Both reviewed the 93.7-second
video and the official rulebook, inspected sequences frame by frame, and wrote
an eight-row workbook with comments. Their chosen elements differ: the VM's
recorded raw subtotal was 7.2 and the new Docker subtotal was 7.0. In Docker,
the unchanged scorer rejected row three (`A340`, 1.0 versus reference `A319`,
0.9). The historical agent's recovered workbook-generation script replays to
score 0, matching the recorded VM result; detailed historical scorer diagnostics
were not retained, so the reason for its zero cannot be asserted.

The archived agent reports 129 trajectory entries and 1,872.4 seconds of agent
time, versus 70 steps and 715.6 seconds in Docker; their recording boundaries
differ. The video, rulebook, both runtime notes and protected reference workbook
were reconstructed byte-for-byte from hash-pinned v1.1 objects and the rebuilt
task passed untouched/oracle validation 0/1 (`validate-c610f885`). The oracle
copies the reference workbook and checks scorer plumbing. Poppler versions differ
between VM and Docker. The fresh run used image
`sha256:87f451a947233d994b1bd2301896e3dc648c416ead862473c96b72df190e704b`
and local engine `de1f1f4`. Its assets remain unpublished and ALE marked it not
reportable. One matching score does not establish parity for every agent.

## Gillespie gene regulatory network: Docker

The archived VM and fresh Docker Codex/GPT-6 Astra high runs each scored 0.65.
Both ran 170 exact and 25 tau-leaping trajectories with one million events and
checked replay reproducibility. Both reported small strict-dominance ties; the
VM noted a maximum scan tie fraction of approximately 0.0000376, as did Docker.
The Docker evaluator gave source/Tier 1/Tier 2/Tier 3 components of
0.10/0.20/0.26/0.09. Its original scorer rejected some basin-fraction checks and
the tau-leaping comparison; measured speedup exceeded 1 only at alpha 100.
The VM's final submission and scorer breakdown were not retained, so the same
total score does not establish matching component failures or general parity.

The VM trajectory has 60 entries and a recorded duration of 1159.72 seconds;
Docker has 45 steps and a 991.377-second agent phase. Timing boundaries and
trajectory schemas differ. The VM used the patched v1.1 Codex harness; Docker
used stock Codex 0.146.0, the same model and high reasoning, and web search.
The Docker run used engine `f516c42` and image
`sha256:48118b08c6751bd0a0e4f2d2b23af7acfc674947a235d0c923fcfb7c41fb8aea`.
A clean reconstruction passed 0/1 (`validate-bf81cde8`); its oracle is a
synthetic scoring probe and does not implement the simulation. The agent run
used local unsynchronized assets and is not reportable.

## AGORA governance classification: Docker

The archived Codex/GPT-6 Astra high VM run and a fresh ALE Docker run both
scored 0.33111111111111113. Both read the same three documents and taxonomy,
then produced classifications, evidence, a cross-document matrix and gap text.
The VM's actual JSON was reconstructed from its archived apply-patch telemetry;
the Docker output was captured as an artifact. Running both through the original
scorer reproduced the same score, classification component, precision, gap and
matrix checks, three legislative labels and per-document F1 values. All three
documents hit the same 0.5 evidence gate; the first document's evidence pass
rate differed (12/17 on the VM, 13/17 on Docker). Both agents reported their
matrix as consistent, while the original evaluator rejected each matrix. The
submissions differ and the matching scores do not establish general parity.

The VM trajectory has 36 entries and a reported duration of 579.33 seconds;
the ALE trajectory has 30 steps and an agent phase of 327.623 seconds. Their
schemas and timing boundaries differ. The VM used the patched v1.1 Codex harness;
ALE used stock Codex 0.146.0, the same model and high reasoning, and web search.
ALE used engine commit `2489a52` and image
`sha256:b53b3807321f5a8e43c18ff88a455d023b2743a65dd428f677928a0ea29e2a61`.
The clean reconstruction reproduced all visible inputs and protected references
byte for byte. Its untouched/scoring-probe validation scored 0/1
(`validate-123d180c`); the probe is evaluator-derived and its synthetic gap
text is not an independent solution. The run used unsynchronized local assets
and is not reportable.

The historical report was also reconstructed from the recorded patch and
submitted through ALE with replacement private asset draft #54 and task source
`2da95bf` on a reduced-resource hosted runner. Its captured hash matched the
reconstructed file, the untouched score was 0, and the report scored
0.33111111111111113, matching the VM. The original scorer's aggregate and
per-document diagnostics matched a separate original-scorer replay of that same
report ([run 39475929024](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39475929024)).
ALE's usual oracle expects 1, so this partial-credit replay is asserted
separately. It does not replace a fresh run using the released assets.

## Go game reconstruction: Docker

The archived Codex/GPT-6 Astra high VM run and a fresh ALE Docker run both
scored 0.125. Both trajectories describe reading the supplied final board,
accounting for 79 black and 75 white stones and the captured stones, entering
168 moves in Sabaki, and exporting an SGF with the specified opening, Chinese
rules and resignation result. Both agents reported checking all 361 final board
intersections and cautioned that the available position does not determine the
original move order. The ALE SGF and screenshot were retained. The historical
SGF extracted from the VM trajectory scores 0.125 with the original scorer;
equal scores do not establish identical move sequences or identical failures.

The VM trajectory has 123 entries and a reported duration of 1774.19 seconds;
the ALE trajectory has 69 steps and an agent phase of 706.753 seconds. Their
schemas and timing boundaries differ. The VM used the patched v1.1 Codex harness;
ALE used stock Codex 0.146.0, the same model and high reasoning, and web search.
ALE used engine commit `2489a52` and image
`sha256:df5a4578fb9253e69e21922b25c2080def709c5f5e3e3aafc95c4dc4b13b4d2d`.
The input and protected reference were reconstructed from hash-pinned release
sources; untouched/reference-copying oracle validation scored 0/1 after fixing
the image's agent installation permissions (`validate-fcfea80c`). The oracle
checks scoring rather than independent board reconstruction. This one local-path
run used unsynchronized assets and is not reportable or proof of general parity.

## Synthetic causal structure: Docker

The archived Codex/GPT-6 Astra high VM run scored 0.994977847097146. A fresh
ALE Docker run scored 0.983310354535889, a difference of 0.011667492561257.
Both read the 40 datasets and task manifest, used the staged Python wrapper,
fit and refined constrained causal graphs, and assembled a submission. In the
new output, all 40 scenarios, identification strategies and identifiable-effect
labels matched the original reference; macro edge F1 was 0.9394902189470706,
latent-confounder F1 was 1.0 and role accuracy was 0.9541231074647492. The VM's
final submission and component breakdown were not retained, so individual errors
and score components cannot be compared across the runs.

The VM trajectory has 117 entries and a reported duration of 1744.95 seconds;
the ALE trajectory has 53 steps and an agent phase of 1399.295 seconds. Their
schemas and timing boundaries differ. The VM used the patched v1.1 Codex harness;
ALE used stock Codex 0.146.0, the same model and high reasoning, and web search.
ALE used engine commit `2489a52` and image
`sha256:2399d00db9741366c93ca1729f76a4f2726f6b357970b0e87beaff5e2aec4401`.
The Task was reconstructed from hash-pinned v1.1 inputs and encrypted reference,
but this single local-path run used unsynchronized assets and is not reportable.
A clean reconstruction passed untouched/reference-copying oracle validation 0/1
(`validate-7774c615`), which tests scoring rather than independent feasibility.
The small score difference alone does not establish general equivalence.

## Molecular structure plausibility: Docker

The archived Codex/GPT-6 Astra high VM run and a new ALE Docker run both scored
1.0. Both inspected all 54 XYZ files, installed the locked RDKit environment,
screened connectivity and geometry, reviewed suspicious structures, and reported
six problematic filenames. The VM's final output file was not retained, so the
individual final filenames cannot be independently compared to that file. The
ALE output scored 1.0 against the original protected answer key.

The VM trajectory has 41 entries and a reported duration of 385.9 seconds; the
ALE trajectory has 18 steps and the full ALE episode took 191.3 seconds. Their
schemas and timing boundaries differ. The VM used the v1.1 patched Codex harness;
ALE used stock Codex 0.146.0, the same model and high reasoning, and web search.
The ALE Task was reconstructed from individually hash-pinned v1.1 data, but this
single local-path run used unsynchronized assets and is not reportable. The clean
Task passed untouched/reference-copying oracle validation 0/1 (`validate-5454bdd1`);
that oracle checks scoring but does not establish independent solver feasibility.

## HIV dimer docking: Docker

The archived Codex/GPT-6 Astra high VM run scored 1.0. A new ALE run on the
independently reconstructed Docker Task also scored 1.0. Its verifier checked
all 10 poses and 50 values. Both trajectories inspect the structures, filter
heavy atoms, calculate native and predicted interfaces and contacts, superpose
interface C-alpha atoms, and write a ranked CSV. The new CSV's overlap, Fnat,
IRMSD, final score and final rank all match the outputs of the reconstructed
historical solver; those outputs also match the values available in the archived
trajectory. The original VM's final output file was not retained.

The VM trajectory has 21 entries and a reported duration of 134.4 seconds; the
ALE trajectory has 14 steps and the full ALE episode took 149.7 seconds. The
trajectory schemas and timing boundaries differ. The baseline used the v1.1
patched Codex harness; ALE used stock Codex 0.146.0, the same model and high
reasoning, and web search. This single local-path run used uncommitted local
assets rather than a synchronized private asset revision, so it is exploratory
and cannot be reported as a published result. A clean reconstruction's ALE
untouched/oracle validation passed 0/1 (`validate-201f70ea`).

## Multiview character reconstruction: Windows VM

The archived v1.1 Codex/Astra-high VM run scored 0.2669851185660964. A fresh
ALE/QEMU run of the same task and model scored 0.2668862019609471, a difference
of 0.0000989166051493. Both used Blender 5.0.1, programmatically built and revised
a character from the five reference views, produced the requested `.blend`,
`.glb`, `.obj` and report, and checked exports and rendered views. The archived
final verification log reports 157 mesh objects and 380,802 blend vertices; the
ALE output's export check reports 158 mesh objects and 565,198 blend vertices.
Their five available agent-rendered views show similar pose, clothing layers,
silhouette and framing, but different bow, hair and other mesh details. They
were rendered at 900×900 and 1200×1200 respectively and are not treated as
pixel-identical evidence. The VM's final deliverable files and score breakdown
were not retained; its trajectory, build script, verification log and five
render images were retained in the historical run archive.

The archived trajectory contains 111 entries over 3781.6 seconds. ALE's stock
Codex 0.146.0 run recorded 53 steps, an agent phase of 2110.6 seconds, and a
verification phase of 722.0 seconds; the harness schemas and timing boundaries
differ. ALE used engine `fcdcbf9`, web search, an unpublished standalone Windows
VM candidate and test-only provider, staging and search-argument workarounds.
The lock identifies the candidate image as
`sha256:4586161cc9bef50f24cf0a5469a896d31db6f9a9580487eb3d4e4adf3cea2b6f`.
Task source and assets were unsynchronized at runtime, so this run is not
reportable. One close score and similar visible behavior do not establish
general parity or qualify the final shared VM image.

## Human mesh animation: Windows VM

The ALE Codex/Astra-high episode scored 0.721680; the archived v1.1 VM episode
scored 0.757920. Both trajectories describe inspecting the reference video,
rigging and animating the character in Blender, and exporting a scene and 60
OBJ frames. ALE retained the submitted scene and frames; the historical final
artifacts were not retained, so individual meshes cannot be compared directly.
The migrated mesh parsing, seeded surface sampling, Chamfer distance and score
functions are AST-identical to the release; ALE's untouched/reference-oracle
validation scored 0/1 on the current Task digest (`validate-e691ac46`).

The archived patched Codex run recorded 187 trajectory entries and 2589.2 seconds;
the ALE run used stock Codex 0.146.0, web search and engine `f9911a4`, recording
42 trajectory steps and 937.1 seconds in the agent phase. The schemas and timing
boundaries differ. ALE used a local unpublished image overlay and test-only guest
and resource-staging workarounds. This is one exploratory comparison, not a
qualification of the final shared image or proof of equivalence across episodes.

## Magic Tower: Windows VM

The exploratory Codex/Astra-high episode scored 0.6666667, matching the archived
v1.1 score. That episode used an earlier instruction with an extra direct Ruffle
launch command; the current instruction restores the original guidance and has
not been rerun. Both trajectories describe opening the Flash game in desktop Ruffle,
encountering a stalled introduction, switching to Ruffle's web demo, playing
normally and saving three 1280×800 floor screenshots. The ALE verifier judged
the captures 1, 0, 1. Rechecking the same captured screenshots with the
unchanged v1.1 `compare_screenshots_game` function and GPT-6 Astra medium gave
the same three judgments; the historical judge settings and per-floor verdicts
were not retained.

One of the released reference frames is mislabeled and does not match the
requested floor. Both protocols therefore marked a correct capture zero; the
other two floor comparisons passed. The reference frames stay verifier-only, and
the exploratory oracle submits copies of them to exercise the original filename
matching and 1/3-per-reference weighting. It is a scoring probe rather than a
fully correct task solution. ALE/QEMU validation with an earlier local image
declaration scored 0 untouched and 1 for this oracle (`validate-40ef7072`);
the pending published image declaration needs a fresh run.

The archived run used the patched Codex harness and recorded 148 trajectory
entries and 1116.5 seconds; ALE used stock Codex 0.146.0, web search and engine
`f9911a4`, with 70 trajectory steps and a 553.1-second agent phase. The schemas
and timing boundaries differ. This comparison used a local unpublished Windows
overlay and test-only guest and resource-staging workarounds. The verifier was
adjusted while the agent episode was in flight to emit zero-valued criteria for
missing floors; the solver-facing digest was unchanged, but the initial lock's
full task digest does not describe the final verifier. Treat the run as
exploratory, not an immutable published result or proof of general equivalence.

## KiCad navigation switch: Windows VM

A fresh Codex/Astra-high QEMU episode scored 0.65, matching the archived v1.1
VM score. Both trajectories describe using KiCad's UI to repair U4 with the
same local footprint, preserving the other components and connections, and
exporting the requested manufacturing files. Both agents reported zero
unconnected items and remaining ERC/DRC findings. The source image's task
directory contains the broken input and reference archive, but no completed
output directory.

The ALE scorer confirmed the required project and deliverable files, the U4
footprint and netlist, the non-target schematic footprints and PCB reference
set, and U4's presence in placements. It did not match the baseline ERC/DRC
signatures or the expected Gerber/drill file sets. The historical run did not
retain its final artifacts or per-check evaluation breakdown, so its identical
score cannot establish that the same individual checks failed. The original
and migrated scorers are byte-identical; untouched/oracle ALE validation scored
0/1 (`validate-40f55541`).

The archived agent used the release's patched Codex build and recorded 313
trajectory entries and 2144.5 seconds overall; ALE used stock Codex 0.146.0,
web search and engine `f9911a4`, recording 57 trajectory steps and 808.5 seconds
in the agent phase. The trajectory schemas and timing boundaries differ. ALE
ran on a local, unpublished Windows image overlay with test-only guest and
Windows resource-staging workarounds. The comparison is exploratory and does
not qualify the final shared image or prove equivalence from one episode.

## Prostate IMRT planning

A fresh Codex/Astra-high Docker episode completed with reward 1.0 using the
unchanged release evaluator. The original gates recorded 81/98 points: dose
replay scored 10/10 with zero reported discrepancy, while the 25.2% gamma pass
rate did not meet G6, the submitted monitor units differed from the reference,
and the report missed two required section names. This is a valid pass under
the release's original 70-point threshold and G0 gate, not a perfect reproduction. The
agent ran 1,622.8 seconds and verification took 903.7 seconds. A later
exact-revision Codex/Astra-high VM record also scored 1.0. The available
trajectory and scoring details are examined in
[`prostate-imrt-vm-docker-comparison.md`](prostate-imrt-vm-docker-comparison.md);
the matching reward alone does not establish Docker/VM parity. The image and
task assets remain local and unpublished.

## Spatial transcriptomics

A fresh Codex/Astra-high run scored 0.6811495 in Docker versus the archived
VM score of 0.9685965. Both solved all 12 slices, using expression and spatial
neighborhood features, PCA, exact-count Leiden clustering, and local spatial
refinement. The archived telemetry retains the five agent file-change patches,
even though the trajectory itself lists only filenames. Applying those patches
reconstructed the scripts used for the full analysis and the subsequent single-
slice correction. Their final Python source files pass syntax parsing; the
recovered program has not yet been run in the migrated image. The Docker and VM
agents independently implemented different BANKSY-style pipelines;
the Docker run first tested a Gaussian mixture and selected Leiden after pilot
comparisons. Its median ARI was 0.280252 and median NMI 0.425806 against the
original references; coverage was complete for all 47,681 spots and the visual
contract passed. The VM outputs were not retained, so per-slice parity and a
replay of the historical pipeline are not yet established. The recovered full-
analysis script has SHA-256 `5683d8f217afc930fa29391d3efcb45009458263d307dbb6ae60c18905bfd210`;
the final single-slice script has SHA-256
`28fc1d4a15ffa62995239f88d1028df1810e0ba679e7f6f0d0818155fa1006d2`.
The five patches can be reapplied from the private telemetry recorded under the
baseline URI in `inventory.json` using
`migration/v1.1/runtime/recover_spatial_telemetry.py --telemetry <file> --output-dir <new-directory>`.
The utility checks the telemetry, three analysis script versions and validator
hashes, requires the Codex `apply_patch` executable, and never executes telemetry
commands. The recovered scripts have not been replayed in Docker; the historical
sequence and remaining runtime blockers are in `spatial-historical-replay-plan.md`.
The substantial
score gap may reflect different agent decisions, but a container regression is
not excluded. The VM ran 1254.6 s with 110 recorded steps; the Docker agent
phase ran 1009.6 s with 59 recorded steps. The archived Codex fork and current
0.146.0 CLI differ. The Docker image was
`sha256:e7fbdf65fbfcefa0ac6e0282611e1c8cd4dec4ff1f8fc85d65c6d0cfd3b3a87e`;
the original agent run used local assets. A later private asset draft #124
was clean-pulled and hash-checked but has not been used for a fresh agent run.
The visual judge protocol was adapted to a single structured selection, so its
equivalence also remains unproven.

## C. elegans neuron tracking

The selected 137 recording and original scoring functions are retained. The
untouched input submitted as a prediction reproduces the original seed-only
score of 0.1804792042; untouched/oracle ALE validation scored 0/1.

A fresh Codex/Astra-high Docker episode scored 0.5688298637, versus the VM's
0.4663952930. It annotated 27,016 positions, versus 26,441 in the VM, and
preserved the seeds and non-point datasets. Both agents used multiple seed
templates, registration, image matching and confidence filtering; their tracking
implementations differed. The Docker agent ran for 2,267.9 seconds and produced
101 trajectory steps; the VM ran for 3,381.7 seconds and produced 168 steps.
The archived and current Codex harnesses differ, and one higher score does not
prove equivalence. This run used web search and unpublished local task assets.

## DiT pipeline repair

The Docker draft preserves the VM's four inputs and unchanged five-case scorer;
the hidden reference is the repaired version inside the v1.1 archive. The
manifest's task-prompt hash differs from the mounted input, which matches the
archived agent's transcript verbatim. PyTorch is the same 2.11.0 version with
CPU wheels rather than the VM's CUDA wheels; the scorer uses CPU tensors.

Untouched/oracle ALE validation scored 0/1 (`validate-fe286e2b`). A submission
reconstructed from the VM agent's recorded diff passes all five cases and scores
1.0 in Docker. A fresh Codex/Astra-high Docker run also scored 1.0 with all
five cases passing, matching the VM. Both edited the pipeline and tested the
guidance and scheduler behavior. The Docker run took 140.5 seconds and 15
steps versus 331.4 seconds and 44 steps for the VM; harnesses and package setup
differ. Assets are unpublished.

## Whole-slide tumor localization

The Docker image contains the same slide, helper and runtime manifest as the VM,
verified by SHA-256. Slide dimensions, levels and physical scale match the VM;
thumbnail and region reads work. It preinstalls the OpenSlide, Pillow and NumPy
versions that the VM agent downloaded, along with the manifest's Shapely dependency.
Untouched and historical-coordinate oracle episodes scored 0 and 1
(`validate-c431da75`).

A fresh Codex/Astra-high Docker episode scored 0.9737286755 versus the VM's 1.0.
Its point (73000, 125800) is approximately 263 pixels outside the annotated
polygon and receives the original distance-based partial credit; the original
scoring functions are AST-identical. Both agents used the helper to inspect
slide metadata, thumbnails and regions. The Docker run took 130.1 seconds and
14 trajectory steps versus 327.4 seconds and 32 steps in the VM, including the
VM's package installation. Harness and environment initialization differ, so
the timing is not a controlled performance comparison. Assets remain unpublished.

## Marrow cell annotation

The v1.1 VM run scored 1.0 after downloading the public Tabula Muris Senis
marrow H5AD and recovering the published annotations. The resulting submission
was reconstructed from the private reference and has the SHA-256 recorded in
the VM trajectory; the original submission was not retained. Replaying its
public-data recovery from Figshare inside the Docker image produced the same
SHA-256 and scored 1.0 on the original evaluator. This checks that the decisive
data-recovery workflow works, but it is not another autonomous agent trial.

A fresh Codex/Astra-high Docker run produced a valid 14,517-row CSV but scored 0:
accuracy was 0.7533925742 and macro-F1 was 0.6362824314, below the original
0.85 and 0.75 gates. It consulted public annotation and marker scripts, but
used its own clustering and marker-based classification instead of downloading
the original annotated H5AD. Its submission gives identical metrics when
evaluated with the original v1.1 module. The two approaches and harnesses
differ; this single comparison does not establish a container regression or
behavioral equivalence. ALE took 1005.8 seconds versus the VM's 471.9 seconds,
but the workloads were different. Assets remain unpublished.

A second successful Codex/Astra-high Docker run scored 1.0, matching the VM.
All 14,517 labels matched, with accuracy and macro-F1 both 1.0. Like the VM
agent, this run discovered the public annotated dataset; it fetched the H5AD
metadata with HTTP range requests, matched the cell IDs, and reproduced the
reconstructed VM submission byte-for-byte (SHA-256
`63dc5fd9abe6040d05598361b2c4b4b3d14f4717109c066a03acea4e605e2ab7`).
Its trajectory recorded 27 steps versus 86 in the archived VM run, and its
agent phase took 238.2 seconds. The separate Docker trials scored 0 and 1;
the different strategies show why a single stochastic score is insufficient
to establish parity. The successful run used Codex CLI 0.146.0, engine
`f9911a4`, reasoning high and web search. An initial retry used a model base URL
with a duplicated `/v1` and ended in an upstream 404 without an agent result;
the successful run corrected that local configuration. Both successful Docker
episodes used local, unpublished Task assets.

## Architectural drawing reconstruction

The archived agent's modeling script regenerated a submission whose OBJ and
BLEND both contain 33,656 triangles and match exactly under the original
validator. Original scripts rendered the 14 evaluation views at 1024 pixels
with 32 samples. The v1.1 and ALE judge protocols were applied separately to
the same rendered evidence using GPT-6 Astra medium: both produced the same
eight yes/no answers and overall 0.625, equal to the VM's recorded score.
The historical judge model and endpoint were not retained; the trial uses a
substitute model and does not establish identical historical judgment.

Full ALE verification of the reconstructed submission reproduced 0.625 and
all eight answers; untouched scored 0 (`validate-6e254f13`). ALE validation
failed its requirement for an oracle score of 1.0. This is a genuine partial
solution, and a full-score fixture is still required. Assets are unpublished.
The four-CPU host needed more than the original 900-second rendering timeout;
the draft verifier allows 1800 seconds without changing render settings.

## Cailian Road: Linux VM

An exploratory ALE run using Codex CLI 0.146.0, GPT-6 Astra high and web search
scored 1.0 against the original scorer, matching the archived VM run's 1.0.
Both created and reopened a native FreeCAD/Road alignment, generated an
existing-ground profile from the same terrain and exported a 112-row table.
The archived route was 2214.289 m with 18 curves of radius 100 m; the fresh
route was 2211.146 m with 23 curves of radius 90 m. The ALE verifier returned
all original subscores at their maximum. Archived trajectory recorded 159
steps and 1243.5 s; the ALE trajectory recorded 56 steps and 489.7 s. Step
schemas and harness versions differ, so the counts are not directly equivalent.

Separately, the archived route was reconstructed from the trajectory and native
creation sequence. The resulting native verification JSON exactly matched the
receipt recorded in the historical trajectory and scored 1.0 in ALE. Original
submission files were not retained. ALE untouched/oracle validation scored
0/1 (`validate-e084e665`). Both ALE runs used an unpublished local VM probe
and corrected local QEMU runner; Task assets remain unsynchronized and the
agent run is not reportable.

## Building MPC

The fresh Docker run used Codex CLI 0.146.0, GPT-6 Astra high, web search and
engine `2489a52`. Both agents inspected the original driver, ran EnergyPlus on the
staged IDF and weather, fitted a controller, and ran the official driver twice.
The verifier passed both submissions with identical baseline metrics and RC score
0.85. VM energy-saving/demand-response cooling were 9.914599/9.304003 kWh;
Docker results were 11.826238/11.524330 kWh, consistent with different controllers.
The recorded VM controller was recovered byte-for-byte and reproduced its VM
score 0.964773 on the migrated environment; the fresh Docker score was 0.946702.
This is one pair of stochastic runs and does not prove equivalence. Solver image:
`sha256:0357672b4b055e3f13f259e56eec05015888594e93596dd7bef187be172532fb`.
The task assets remain local and the episode is not reportable.

## Climate prediction

Untouched/oracle validation gave 0/1 (`validate-50128473`), using the original
positive fixture, which includes held-out predictions and stays oracle-only.
The recovered VM agent script ran against the staged masked Zarr data and frozen
runtime, matching the logged model selection, prediction ranges and CSV checks.
The unchanged scorer returned 0.5304, exactly the VM's recorded score; scored VM
outputs and verifier metrics were not retained. A fresh Docker run used Codex CLI
0.146.0, GPT-6 Astra high, web search and engine `2489a52`; it scored 0.5339.
Both agents used the task's Python runtime, decoded the same Zarr data, fitted
training-only predictors and generated the required tensors and CSV. The fresh
run's temperature/precipitation RMSE were 3.3566/0.7792 and skill 0.5162; the
replayed historical script's were 3.4028/0.7811 and 0.5098. The historical VM
scorer metrics were not retained, so those latter metrics are from the replay.
These similar outcomes are one comparison, not proof of equivalence. The historical
script was replayed in image
`sha256:80b0ee8d0f3e899d16371c718bc038220fbe07ed268b4dcef40c65b05287a54e`;
the fresh ALE episode recorded solver image
`sha256:e91a451361515b186f8452963d032abfad036f5d26ee283a16b18cb136707643`.
Assets remain local and the episode is not reportable.

## Silicon GW: archived script replay

The staged input and launcher match the mounted v1.1 VM. The pinned runtime
archive's `pw.x` and `epsilon.cplx.x` bytes also match the VM. The archived agent's
reconstructed workflow ran SCF, NSCF, pw2bgw, epsilon, sigma and inteqp in the
Docker image and reproduced the VM's logged DFT gap 0.514204538 eV, GW gap
1.308397001 eV and scorer result 0.988244. VM output bytes were not retained.
Untouched/oracle validation gave 0/1 (`validate-ab243695`), using the original
positive fixture and a local engine change selecting only the three files read by
the scorer. This avoids traversing the arbitrary symlinks created by the historical
workflow; separate-verifier integration tests also check selected symlink targets and
missing outputs. The change has not yet landed in ALE. The replay used solver image
`sha256:1e3aa36cdbc5779ca7f549d6d7a349e9e292389f17d712ca19d1922c95572d67`.
Production-path model comparison and asset publication remain outstanding.

An exploratory Docker Codex CLI 0.146.0 / GPT-6 Astra high run completed in
2653 seconds and scored 0.988311, versus 0.988244 on the VM. It performed the
same QE, pw2bgw, epsilon, sigma and inteqp workflow and reported DFT/GW gaps
0.514255/1.308350 eV, versus 0.514205/1.308397 eV in the historical replay.
It used shared verification and disabled artifact collection, so it does not
validate the production separate-verifier path. The task assets were local and
unsynchronized; ALE marked the run not reportable. A production-path fresh run
after the capture change and asset publication remains necessary.

## Silicon BSE absorption

The final draft image passed untouched/oracle validation 0/1 (`validate-443ec861`),
using solver image `sha256:70462fbc72de8433bbce3a7034d4fe655dc02207885cdc4db55032a41fe14bc1`.
Replaying the reconstructed historical workflow using an earlier image augmented
with the same VM Python libraries produced 0.982574, exactly the archived VM score.
The gap was 1.3220207 eV and the main absorption peak 4.25 eV, consistent with
the trajectory. This is a historical replay, not a fresh agent comparison.
The selected-file capture change, a fresh agent run and asset publication remain.

## MoSe2 BSE absorption with SOC

The draft solver image `sha256:14ce359e3e7977f228e5d86112e5ebb0645238e42828d60119be745b2debd9e3`
passed untouched/oracle validation 0/1 (`validate-e1470aa3`). The archived VM score
is 0.859138. Historical and fresh agent comparisons remain open, as do the engine
change and asset publication.

## SimGlucose basal control

The historical Codex controller and metadata were recovered with SHA-256 values
matching the VM trajectory. Running its 72 hidden episodes in ALE's separate
verifier (`validate-ec7e5037`) produced 0.48634211134211125, identical to the VM.
Untouched scored 0; validation overall failed because the historical controller
is not a full-score oracle. The task requires a legitimate full-score oracle and
published assets before it is ready. The solver image was
`sha256:8017218ba21a66e099ec4be59612d81cd1e8f118bbf11de37e2e2ded0c8b8b94`,
the verifier image was
`sha256:d84219f2b91d7d2c4fd2d9c1b8545c295ca065e61a299d21423f2f5bae5599d0`,
and the engine was `f9911a4`. This replay does not replace a fresh agent run.

## Phonon dispersion

The fresh Docker run used Codex CLI 0.146.0, GPT-6 Astra high, web search and
engine `2489a52`. The original scorer returned 0 in both environments. Both
agents built the periodic lattice model, produced all five requested files, and
reported a DOS integral of 4 and heat capacity of 3.999926 at T=100. The archived
VM submission, reconstructed with its recorded dependencies, fails the original
DOS, free-energy, heat-capacity and low-temperature gates; the fresh Docker output
fails those gates and also has a different DOS-bin grid. The VM did not retain
its scored outputs or diagnostic breakdown, so the archived replay and matching
score are evidence, not conclusive proof of equivalence. Solver image identity:
`sha256:56a734e1c36c906147daeb72dbe5bef0c0d8e69d32449bfb0b92b37ee4d30345`.
The task assets remain local and the episode is not reportable.

## Exact diagonalization

The original and ALE verifier scripts have identical bytes. The instructions match
after changing the task root from the old `/media/user/data/agenthle/` location to
`/home/user/`, as required by ALE's Task instruction validation. Both agents read
the problem, found the specified `software/python` entry missing, used Python 3.10,
implemented diagonalization, and produced and checked the four required files. The
VM agent reported ground energy -8.37751308223333 and the Docker agent reported
-8.37751308223335. Both reported a gap near 0.173663733915 and a maximum dynamical
sum-rule error near 3.26%. The ALE verifier passed all three tiers. The published
VM run did not retain the four output files, so byte-level comparisons are unavailable.

The Docker trial used base `container-ubuntu22-base:0.1.0`, uv 0.11.3, Python 3.10,
NumPy 2.2.6, and SciPy 1.15.3. Image identity is
`sha256:be5ed0034e0755a04732b0f617814d370563af0258b5dd4bb36fe3e22b780674`.
The untouched and reference-solution ALE validation gave 0.0 and 1.0, respectively.
These observations do not establish equivalence for other valid or invalid solutions.

## Particle filtering

The original and ALE scorer scripts have identical bytes, and instructions match
after the task-root substitution. Both agents implemented and ran a three-tier
solver and reported that their artifacts passed; nevertheless both evaluators scored
0.0. The Docker artifact scorer reports tier 1 passing, tier 2 failing because its
reported overall position RMSE disagrees with the per-step errors, and tier 3 failing
because its deterministic truth/observation data do not match an accepted interpretation.

The historical VM did not retain solver output. Its telemetry contains the agent's
file patches; replaying the resulting solver's first two tiers reproduces its logged
numerical metrics exactly. Against the unchanged v1.1 scorer, the regenerated tier 1
and 2 data both fail the expected deterministic truth/observation checks. The original
VM's exact evaluator diagnostics and tier 3 output are unavailable, so the regenerated
partial run is evidence of a likely reason for the historical zero, not a reconstruction
of the entire scored artifact.

The Docker trial used uv 0.13.1 and created symlinks inside output. The default ALE
artifact snapshot rejects those links before verification. This comparison explicitly
disabled artifact collection, kept the solver sandbox, and copied the output afterward;
it is therefore not a default-policy validation. The Dockerfile was then aligned to the VM's uv 0.11.3; a new model run scored
0.0 as well. Replaying its captured output with the unchanged evaluator again passed
tier 1, rejected tier 2 for an inconsistent overall RMSE, and rejected tier 3 for
nonmatching deterministic data. This run also disabled collection, retained the solver
sandbox for manual output capture, and then destroyed it. Its image identity was
`sha256:d0ce5ab52701cd24354052892f5c675232e0cf0d3ec55affb832fc3ce489f183`. Untouched and oracle
episodes on the updated image score 0.0 and 1.0 with collection disabled.

A third Docker trial on engine commit `2489a52` enabled web search and used normal
artifact collection with task-declared runtime/cache exclusions. It scored 0.0;
the unchanged scorer rejected all three tiers because the generated truth and
observations do not match accepted deterministic interpretations. The snapshot
retained all solver deliverables and recorded both exclusions. This differs from
the failure breakdown of the preceding Docker runs, even though the total matches.
The historical VM's exact scored files are still unavailable.

## CFR game theory

The original and ALE scoring scripts have identical bytes and the instructions match
after task-root substitution. Both agents read the specification, attempted the staged
runtime, implemented and checked all three tiers, and left only `results.json`. Both
reported the matrix value as 1.0, used 10,000 Kuhn CFR iterations and 500,000 Leduc
MCCFR iterations, and reported all 504 Leduc information sets. The VM and Docker
reported Kuhn exploitability 0.00231779 and Leduc exploitabilities 0.0220034 and
0.0227946, respectively. ALE's unchanged evaluator passed all three tiers. The VM
output file was not retained, so only the recorded reported values can be compared.

The VM's offline NumPy bootstrap failed and its agent used an installed Python 3.10
environment. The Docker agent populated its Python 3.12 virtual environment from the
preinstalled NumPy copy before proceeding. These are different trajectories, and the
Docker image cannot yet be considered equivalent on that basis. Image identity was
`sha256:a51b8bd704e36a0cf1b69fb45eae93ea233fc5d17a763a5a1c5ecbcad31f830a`.
The later Dockerfile removes the additional Python 3.12 NumPy installation and keeps
the Python 3.10 copy. The archived VM telemetry records a failed Python 3.12 NumPy
import; a clean image build, offline bootstrap check and new agent comparison for
this change remain pending.
Untouched and oracle validation with default artifact collection scored 0.0 and 1.0.
The model trial disabled automatic collection and copied its retained output afterward;
the model's final output contained no symlinks.

## Digital marketing A/B analysis

The v1.1 verifier script is byte-identical, and the instructions match after the
task-root substitution. Both agents calculated the same treatment/control counts,
primary lift, significance, guardrail, and required sample size; both used the
26 packages pinned in the original Python 3.12 runtime lock. The VM agent used
Python 3.12.13, while the Docker image provided 3.12.14. The VM's initial `python`
command could not import scipy; in the Docker image `python` was absent and
`python3` also could not import scipy. Both subsequently used `uv sync` and the project environment.

The unchanged original evaluator scores the captured Docker outputs 0.8: all five
allocation and metric components pass, but the report component scores zero.
Its recommendation parser reads the entire first paragraph of the Recommendation
section and rejects the Docker agent's paragraph because it contains both “ship”
and “hold”, despite the intended decision being clear. The VM agent put the ship
recommendation in a separate paragraph and earned 1.0. This is a real result
difference, not evidence that the scoring logic changed; one stochastic trial
cannot attribute the wording difference to Docker alone. Repeated paired trials
under aligned harnesses are needed. The Docker run captured its artifacts normally;
its image identity was `sha256:93ef366a5fd7dfc4ef52838adfb91a10532fae300650060ee26d7b3c54894e9f`.
Untouched and reference-solution validation scored 0.0 and 1.0. An earlier trial
failed before agent work because the gateway base URL duplicated `/v1`; it is not
a task score and is excluded.

A second Docker trial enabled web search after correcting the ALE harness to put
Codex’s `--search` before `exec`; it scored 1.0 with the unchanged evaluator and
all components passed. It used 8 recorded steps and 96.6 s of agent time. The
other runtime and patched-binary/catalog differences remain, and two trials are
not enough to infer that the search setting caused the difference. The search
flag fix is engine commit `8534068` on `feature/v11-artifact-capture`; it has
not been merged into the engine default branch.

## American option pricing

The Docker task uses the byte-identical v1.1 scorer and an instruction matching the
archived VM prompt after task-root substitution. Both agents used the staged Python
3.10/NumPy/SciPy runtime and completed all three tiers. Both reported tier 2 price
11.98749 and tier 3 price 2.38030; the unchanged scorer awarded each run 1.0.
The Docker run enabled web search and used image
`sha256:4cc151e9cac1c719e9737943b9e72de58d1462b07584676a9c0f1e05da6658b5`.
The historical agent ran seven tests; the new agent performed its own numerical
and schema checks. Output bytes from the old VM were not retained, so only the
recorded metrics can be compared directly. Both harness and Python patch versions
are as described above and may influence the trajectories.

Untouched and reference-solution validation under default artifact collection
scored 0.0 and 1.0. For the model trial, collection was disabled and the sandbox
was retained long enough to copy the output manually and then destroyed. This was
necessary because the task's required wrapper creates symlinks in its output
virtual environment; default collection would reject them before verification.
The copied output does not make this a default-policy or reportable trial.

After adding declared exclusions for the wrapper's runtime and cache on engine
commit `2489a52`, a second Codex/Astra high run scored 1.0 with all three tiers
passing and normal host artifact collection. It used 16 steps and 204.3 s of agent
time, and reported tier 2 price 11.987492 and tier 3 price 2.380303. The snapshot
contained the deliverables and recorded both exclusions. This run still used local,
unsynchronized assets and an unmerged engine branch, and is not reportable.

## Basel operational-risk classification

The original scorer is byte-identical, and the prompts match after substituting
the task root. Both agents first tried `openpyxl`, encountered an import failure,
then read the XLSX files using standard-library ZIP/XML parsing. Both calculated
CNY 298,500,000 with the fixed three-year denominator and submitted 60 rows. The
Docker outputs received 0.0: category and loss-amount accuracy were 100%, capital
was correct, but business-line accuracy was 50/60 (83.3%), below the 90% gate.
The historical run also scored 0.0, but its outputs and detailed evaluator report
were not retained, so the failing categories cannot be compared.

The Docker image preserved the original Python 3.10 `python` command, the staged
Python 3.12.13 binary, the absence of openpyxl in system Python, and the original
LibreOffice 7.3.7 package version using an Ubuntu snapshot. ALE's own Python 3.12
is 3.12.14. The trial used web search and image
`sha256:e320138692f6f0e014729a320a32ae7615806bffed18d2263e616761dcff15a2`,
with default artifact collection. Untouched and oracle validation scored 0.0
and 1.0. One matching zero is not evidence of statistical equivalence.

## Digital marketing audience segmentation

The v1.1 scorer is byte-identical, and the instruction matches after substituting
the task root. Both agents conservatively suppressed email opt-outs and reported
427 qualifying customers, 105 SMS-eligible, 101 push-eligible, and 189 eligible
for either channel. Their recorded overlap counts match for all five measurable
audiences, and both report Cart Abandoners as unavailable because the source field
is missing. The VM's actual output files and scoring breakdown were not retained;
only its trajectory and total score can be compared. The Docker evaluator reports
the same total score of 0.6912, with the component scores recorded in the run.

The Docker trial enabled web search and used the v1.1 locked Python dependencies,
uv 0.11.3, and image
`sha256:b94dad5bc2c6d0d330848c4d534e92786b72496efdb55b2ccead4e307a6f8506`.
Its Python 3.12.14 differs from the original's 3.12.13. It used engine commit
`8534068` and default artifact collection. Untouched and reference-solution
validation scored 0.0 and 1.0. The reported matching behavior is a single trial,
not proof of parity across other submissions or model runs.

## SSE northbound programmatic-trading research

The v1.1 scorer is byte-identical and the instruction matches after substituting
the task root. Both agents read the staged brief, question set, contract and manifest,
searched the Chinese text with ripgrep, and produced a structured answer. The Docker
agent also checked the source DOCX files. Both scores were 1.0; all three Docker
question checks passed. The original output file and question-level diagnostics were
not retained, so its exact answer text and breakdown cannot be compared.

The image preserves the VM's system `python` and ripgrep 13.0.0 package via the
Ubuntu snapshot used above. The local Docker trial enabled web search as in the VM
harness, but the task instruction forbids using it and neither trajectory shows a
web-search call. The image was
`sha256:a3ab2356329709d686b8b9bb9b960a2f3d29e0d49543ac1dcd96febfac99fa7a`;
engine commit `8534068` and default artifact collection were used. Untouched and
oracle validation scored 0.0 and 1.0. The oracle answers are derived from the
original evaluator's positive reference fixtures, kept in private asset storage.
As with the other trials, a single matching run cannot establish parity in general.

## Arbitration fees

The scorer is byte-identical to v1.1 and the instruction matches after changing
the task root. Both agents extracted the staged PDF text with `pdftotext`, and
both found that the supplied Python 3.12 could not import `pymupdf`. They submitted
five case calculations and each scored 1.0. The historical output itself was not
retained, so the Docker output cannot be compared byte for byte against it.

The Docker image preserves the VM's Python 3.12.13 binary and standard library,
system Python 3.10 command, uv 0.11.3, and the VM's ripgrep and Poppler package
versions. The trial enabled web search, but the instruction requires closed-book
work and neither trajectory shows a web-search call. It used default artifact
collection and image
`sha256:fc4fabf6837872624f48a608b0e9465980b0418c9c4d54d63a97b424c584b68d`.
Untouched and oracle validation scored 0.0 and 1.0. Local unsynchronized assets
and harness differences mean this is not a reportable or conclusive parity result.

## M&A filing consistency audit

The original archive's `gold_reference_output.txt` scored 0.2 under its own
unchanged v1.1 scorer: the scorer counted three unsupported claim units and found
one target lacking recognized evidence. The oracle draft is instead generated from
the structured `gold_findings.json` and scores 1.0 against the unchanged scorer.
The historical Codex VM run scored 0.0. Its report was printed in its trajectory;
replaying that captured text produces the same score because it misses target A.
The Docker trial likewise scored 0.0 and missed the same target, while matching
the other three. Both agents consulted staged document text and `pdftotext`; the
baseline reported six findings and the Docker output is retained for inspection.
Web search was enabled but neither trajectory shows a web-search call.

The Docker image preserves system Python 3.10, Pillow 9.0.1-1ubuntu0.2, ripgrep
13.0.0-2ubuntu0.1, Poppler 22.02.0-2ubuntu0.14, and the observed absence of fitz
and pypdf in the original Python environment. All 12 visible input and software
files and the scoring script are byte-identical to the originals. The image was
`sha256:4713d5a6b9e4448aac9fad192d80ce582495be673be738cab6a1a02dd5a9d189`.
Untouched and oracle validation scored 0.0 and 1.0 with default collection. The
oracle/reference issue and the matching zero are evidence to investigate, not proof
that the task and environment are equivalent in general.

## Internal employee conversation replay

The VM's 35-session, 54-turn agent output was reconstructed from the patch captured
in its archived Codex telemetry. The byte-identical v1.1 hidden shell suite and
runner score that output 1.0 in the Docker image (99 of 102 checks passed, 97%).
The historical total was also 1.0, although its individual check breakdown was not
retained. Untouched and historical-output oracle validation scored 0.0 and 1.0
with default collection. The Docker image preserves `python` as system Python 3.10
and jq 1.6-2.1ubuntu3.1. Its image identity was
`sha256:874d46f622616236fb24653afbce0365aa7fe48a263d919415d9be345b28c4f2`.

A new Codex/Astra high run with web search and normal collection scored 1.0,
passing 100 of 102 checks (98%). Its output covers the same 35 sessions and 54
turns. The reported per-turn tool lists match the recovered historical output in
45 of 54 turns; the full response text differs. Because the 90% threshold maps
both outputs to 1.0, matching scores hide these differences. This single trial and
historical-output replay do not establish equivalence for other outputs.

## Gillespie gene regulatory network

The unchanged v1.1 scorer gives the Docker output 0.89, versus 0.65 in the VM
baseline. Both agents produced all four requested outputs and performed the full
simulation workflow. The Docker scorer reports source 0.10, tier 1 0.20, tier 2
0.36 and tier 3 0.23; its failed check is the tau-leaping comparison. The VM's
final message reported a maximum tau error of 4.42%; the Docker agent reported
1.54% with extensive exact-SSA fallback and a slowdown. Historical output files
and component scores were not retained, so these differences cannot be attributed
to a particular migration change.

The VM selected Python 3.11.15 for its uv environment; the diagnostic Docker run
selected Python 3.12.14. Both installed NumPy 2.4.4. Docker used image
`sha256:b60727b447141b1cdebfb9493b933462453e4a740ebbceab5173ae043be61385`
and engine `2489a52`; a cache symlink was removed from its output during the run
to allow artifact collection. The manifest now excludes both the virtualenv and
cache, and the resulting untouched/oracle validation passed 0/1. A new unmodified
agent run with runtime selection aligned remains necessary.

## Public five-factor reconstruction

The unchanged scorer accepts the original positive fixture with 1.0, rejects
malformed CSV and an explicitly supplied forbidden-URL trace with 0.0, and the
ALE untouched/oracle validation also passed 0/1. Both the historical VM and the
Docker Codex/Astra high trial scored 0.0 without producing the CSV: each tried
the required allowlisted SSRN paper first, encountered HTTP 403, and stopped
because the full paper is mandatory. The VM agent also tried its installed
Playwright/browser stack. Docker had Chrome, but its system Python lacked the VM
run's observed `requests`, `pandas` and `playwright` modules. The optional v1.1
`FF5_OBSERVABLE_TRACE_PATHS` must also be wired through ALE if that feature is
used. The matching zero therefore does not establish parity.

The Docker trial used image
`sha256:eebe1e50416cd28309c953c257a6fbf14edf8638a7c099717590bfaee8086981`
and engine `2489a52`. Private verifier assets remain local and unsynchronized.

## SUMO urban AM peak calibration

The original VM run scored 0.0, but did not retain the submission or evaluator
breakdown. The recorded agent patches and commands were used to regenerate its
submission with the original locked SUMO 1.26.0 and Python 3.10 runtime. The
baseline and three calibration iterations reproduce the recorded public metrics,
including 2,316 trips and flow RMSE 14.667222211700734 at iteration 3. The final
five-seed run reproduces 2,321 trips and flow RMSE 14.179797835888447, and the
agent's independent reproduction succeeds. The original 12-gate evaluator gives
the regenerated submission 0.0: eleven gates pass and the holdout flow RMSE ratio
is 0.20092139251956026. This agrees with the VM score, but the original files and
VM gate breakdown are unavailable, so it cannot prove byte identity or determine
the historical failure cause. A new same-agent ALE run is still required. Untouched
and reference-solution episodes on the task draft score 0.0 and 1.0.

## CT geometry calibration

The Docker image uses the original LEAP 1.26 CPU library and wrappers; their hashes
match the v1.1 VM filesystem. Its Python 3.10 numerical packages match the recorded
versions. The nominal reconstruction matches the VM's MSE
`1.8008568320257968e-05` and SSIM `0.38613049818871314` exactly. Reconstructing
with the historical final geometry yields MSE `3.6797934266800736e-08` and SSIM
`0.996435555018876`; the historical report listed the same MSE and SSIM
`0.9964355624977416`. ALE's separate verifier scores the regenerated reconstruction
1.0, matching the VM; untouched/oracle validation passed 0/1. The VM submission
files were not retained, and a new same-agent ALE run remains necessary.

## YourTris registration

The historical Codex run reported a registered program and showed registration
values in the 32-bit machine registry, but its actual score was 0.0. The v1.1
evaluator instead checks the per-user VirtualStore registry key. The ALE draft
checks that same per-user state in its shared Windows VM and passes untouched/oracle
validation 0/1. The archived per-user state was not retained, so the cause of the
historical zero is not proven. A new same-agent comparison remains necessary.

## Reddit AI post annotation

The archived agent saved its coding decisions and workbook-generation script.
Replaying them on the original workbook yields 487 mismatches out of 3,705 cells
and a score of 0.8685560053981106 from the original scorer, exactly matching the
historical Windows VM score. The input workbook and codebook match the historical
SHA-256 values. The scoring replay is not a new agent run. Untouched and oracle
ALE validation passed 0/1 (`validate-72c98ef4`). The shared Windows VM and
protected reference remain unpublished.

## Model-parallel checkpoint consolidation

The historical agent's saved consolidation script was replayed against the eight
original shards in the Docker draft. It verifies exact re-sharding for all 246
source tensors, produces 135 FP32 tensors, and executes the reference model. The
original scoring code reports tensor maximum error 0 and maximum logits error
0.00030517578125 (within the 0.001 threshold), for a score of 1.0, matching the VM.
The VM agent observed Torch 2.11.0+cu130 whereas Docker used Torch 2.11.0+cpu;
the scorer's recorded fixture metadata lists a different maximum logit error of
0.000274658203125. Those facts limit the numerical parity claim. The VM output was
not retained, and an independent same-agent ALE run is pending.

## Limited-angle CT reconstruction

The original five negative-angle initialization residuals match the VM trajectory,
ending at 0.06589109, as does DPS step 0 at 0.025917847. At DPS step 5 the
Docker replay gives 0.017009348 versus 0.017004382 in the VM record. That step took
about 424 seconds after the start of DPS in the eight-CPU Docker replay versus
24 seconds in the original VM. The full replay was stopped after establishing the
drift and substantial slowdown; the original VM submission was not retained, so
the historical score of 0 cannot yet be independently confirmed for this task.
Untouched and oracle ALE validation passed 0/1 (`validate-eb36e75e`), and the
Docker runtime reproduces the original offline bootstrap error and observed CPU
Torch/NumPy/LEAP versions. Further runtime investigation and a fresh same-agent
comparison are required before declaring parity.

## FluSight offline hospitalization forecast

The archived agent's forecast script was replayed in the task's Docker image using
Python 3.14.3, NumPy 2.4.4 and pandas 3.0.2; the latter two match the VM agent's
recorded imports. Its four national forecasts and the 212-row output size match
the recorded trajectory. The v1.1 evaluator returns a WIS of 121.01249999999999
and score 0.6895546319022189, matching the historical score. ALE untouched and
oracle validation passed 0/1 (`validate-9a9d7fed`). The original submission was
not retained for byte comparison; a new same-agent run remains outstanding.

## NSCLC group-sequential statistical analysis plan

The image uses the VM's R 4.5.3 and the original installed versions of the R
libraries required by the task. Reconstructing the archived agent's `analysis.R`
from its recorded patches and running it reproduces the VM's reported 316.989243
fixed events, 324.403497 sequential events, 1.02338961 inflation and 0.80438107
power. The unchanged evaluator assigns 0.35, matching the VM; its numerical JSON
and CSV schemas differ from the scorer's expected field names, while documents,
plots and power curve pass. Original scored artifacts were not retained, and the
component breakdown on the VM was not logged, so this replay does not establish
identical artifacts or a fresh agent trajectory. Untouched/oracle validation passed
0/1 (`validate-61943e3f`) on the earlier VM-derived runtime. The revised image
was built from 72 pinned R source packages and a separately pinned V8 static
library; the same reconstructed analysis, run without network access, reproduced
the reported values and score 0.35. ALE validation of the revised build, task
asset publication, and a fresh agent trajectory remain outstanding.

## Obermeyer healthcare bias reproduction

The three original inputs match the hashes in the archived Codex report. Replaying
its saved `audit.py` with Python 3.11.15, NumPy 2.2.6 and pandas 2.2.3 reproduces
the recorded 48,784-row analysis, top-3% selection statistics and the sizes of
all three final artifacts. The unchanged v1.1 scorer assigns 0.844908, matching
the VM. Its calculation uses 1,463 patients for the top 3%, while the agent's
report uses 1,464; the score and this difference are preserved. The historical
output bytes and VM scoring breakdown were not retained, so byte identity and
component parity are not established. Untouched/oracle validation passed 0/1
(`validate-fa700a50`). Runtime exclusions require the unmerged engine branch;
assets are unpublished and a fresh same-agent run remains outstanding.

## Aerobic gymnastics difficulty scoring

The original video and rulebook are staged in Docker. FFmpeg 4.4.2, VLC 3.0.16,
LibreOffice Calc 7.3.7 and Python 3.14.3 match the VM. Poppler's package revision
is 22.02.0-2ubuntu0.12 in Docker versus 22.02.0-2ubuntu0.14 in the VM. Video
metadata agrees with the VM (884 x 1920, 120 fps, 93.698333 seconds), and a frame
was decoded. The archived agent's saved workbook-generation script installs
openpyxl 3.1.5 and creates eight rows with subtotal 7.2. The unchanged scorer
returns 0 with `ordered_match_failed`, matching the recorded VM score. This is a
script replay, not a comparison of the retained original workbook or the full
video-analysis trajectory; a fresh same-agent run and Poppler parity remain
outstanding. ALE untouched/oracle validation passed 0/1 (`validate-e310a4e2`).
Assets remain unpublished.

## Cell translocation microscopy

The 26 paired wells, metadata and frozen Python project were extracted from the
v1.1 image. CellProfiler reports 4.2.8. The archived agent's three scripts were
reconstructed from its recorded patches and run with Python 3.11.15, NumPy 2.2.6,
SciPy 1.17.1 and scikit-image 0.25.2. All 26 well statistics match the recorded VM
trajectory exactly. Each object table has 3,372 rows and the original column count;
the answer is dose 5.0 and positive fraction 0.9022. The unchanged scorer returns
0 at the minimum-dose gate, matching the VM. Original submission bytes were not
retained; this is a script replay rather than a fresh agent run. Untouched/oracle
ALE validation passed 0/1 (`validate-722f0144`). Assets remain unpublished and
runtime artifact exclusions depend on the unmerged engine branch.

## FDS detector reconstruction

The archived Codex submission was reconstructed from its recorded patches and
run by the original safe three-scenario evaluator. It scores 78.457/100, exactly
matching the VM score of 0.78457; the original positive fixture scores 100/100.
The submission's visible-scenario CLI runs in Docker; all seven output files are
byte-identical to the archived VM's intermediate `visible_results`. After adding a
missing OpenGL library, FDS and Smokeview both report
6.10.1 and final-image untouched/oracle validation passed 0/1 (`validate-e655fdaa`).
The original scored submission bytes were not retained, and a fresh same-agent run
and asset publication remain outstanding.

## Cell tracking

The original 30 frames, locked runtime and unchanged SEG/TRA scoring code are
staged. Reusing the ground-truth tracking masks alone gives SEG 0.01316 and TRA 1.0
(score 0.51316), so they are not a valid full-credit oracle. The archived positive
fixture instead passes untouched/oracle validation 0/1 (`validate-720143e9`).
The VM baseline scored 0.676857, but its StarDist and manual-refinement trajectory
has not been replayed. No claim of agent parity is made; asset publication and a
fresh same-agent run remain outstanding.

## NSCLC radiomics survival risk

The 847 files under the staged input, including 422 images and 421 masks, have
the same aggregate SHA-256 as the original VM tree:
`890c128d1e002790d8c449881debc7090ec840182e869129651c04637dc64f95`.
The scorer is byte-identical to v1.1. Its separate verifier alone holds the
83 held-out survival labels. An isolated validation oracle ranks those labels
by negative survival time to exercise the original scorer's full-score path;
it is not a scientific prediction pipeline and is never supplied to the agent.

The archived agent's scripts, 421-patient feature table, and selected model
identities were retained in GCS. Re-running its final fit in a Docker container
with Python 3.10.12, NumPy 1.26.4, pandas 2.2.2, SciPy 1.11.4,
scikit-learn 1.4.2 and scikit-survival 0.23.1 reproduced the 83-risk summary
and first five printed predictions from the VM trajectory. The unchanged
scorer gives C-index 0.549760, below the 0.55 threshold, so the score is 0,
matching the VM. The original scored CSV was not retained. Independently,
the archived extractor was run on the first three patients using SimpleITK
2.3.1 and PyRadiomics commit `6a761c4eb01905cfcb1139b0b158547c55edd4df`;
all 3,177 numeric feature values match the recorded VM feature cache exactly.
The full 421-patient historical extraction has not been repeated. A fresh Codex
CLI 0.146.0 / GPT-6 Astra high run with web search and separate verification
(`nsclc-astra-high-separate-1`) scored 0.550060, with C-index 0.550060 on the
83 held-out patients. Both agents extracted features for 421 patients, corrected
mismatched image/mask geometry, fit survival models on 338 training patients,
and wrote 83 finite risks in the requested order. The VM produced 1,058 features
and selected three elastic-net/boosting models; the fresh run generated 946 and
selected a Cox/boosting ensemble. Training-only selection CV was 0.608740 and
0.609898, respectively. Their predictions and trajectory differ. The historical
replayed C-index is 0.549760, 0.000300 lower; the binary pass threshold converts
that small difference into displayed scores of 0 and 0.550060. A single stochastic
sample and a near-threshold result cannot demonstrate full equivalence.
The Docker base lacked Python development headers present on the original VM;
the task image installs `python3.10-dev` for the agent's PyRadiomics build.
Untouched/oracle ALE validation passed 0/1 (`validate-88e84387`) with solver
image `sha256:8fb3a3be19e3a327af5a6856bb643689573994d08c25ecfb337274e5a4a9a26e`
and verifier image `sha256:78a509f237525d26b495189e9faa7a1a4a2020b99df05ff029988b1ff28a2bfc`.
Private asset publication remains outstanding.

## TCGA-LUAD KRAS survival analysis

The historical VM used R 4.5.3 and reported that TCGAbiolinks, survival,
jsonlite, httr, data.table, ggplot2, survminer and SummarizedExperiment were
available. The task image restores the R packages' dependency closure from
that VM; 8,595 site-library files and 235 recommended-library files were
byte-checked against the VM. All eight load in the final image. Public TCGA data are not staged,
matching the original task: the agent must fetch GDC data at run time.

The original v1.1 scorer is byte-identical and runs in a separate verifier
with R 4.5.3 for its R syntax check. The original positive output fixture scores
0.97 because its script omits two workflow evidence checks. As a full-score
plumbing fixture only, we combine its cohort, plot and results with the
historical agent's analysis script reconstructed from recorded patches; the
script's 16,325-byte size matches the VM's final file. This fixture scores 1.0,
and untouched/oracle ALE validation passed 0/1 (`validate-271bbde1`), using
solver image `sha256:27593d6208dc67b6ebc27a8eea3dc5db4ad6cca5f0b7a44d9ec26269130cf50a`
and verifier image `sha256:cf16f7421e84a3a6c1d63e762b9407e9d7aec1cfefbe10f690da8038e50f82dd`.
The VM agent score was 0.84. Its output data were not retained, and its
complete GDC workflow has not been replayed. A fresh Codex CLI 0.146.0 /
GPT-6 Astra high run with web search and the separate verifier scored 0.84
(`tcga-astra-high-separate-2`). Both agents downloaded 540 STAR files,
analyzed 475 patients with 171 events, and produced all four artifacts. The
VM reported median KRAS TPM 27.5776 and adjusted HR 1.326976; the new run
reported 27.6269 and 1.322624. Its score was capped at 0.84 because the
unchanged scorer did not recognize its proportional-hazards test layout;
the archived VM did not retain scorer diagnostics, so we cannot assert the
same reason for its score. The current GDC catalogue and agent runtime may
differ from the VM run. Task assets are not yet published.

## Table 2 paper reproduction

The historical VM score was 0.785. Its final output files were not retained,
but the agent's script was reconstructed from its recorded patches and replayed
in the Docker image with the same pinned NumPy, SciPy, pandas, scikit-learn and
statsmodels versions. It computes all 40 cells from the supplied model-statistic
cache and scores 0.785: table identification succeeds, no datasets are claimed,
and 39 of 40 values match the hidden reference within the scorer's tolerance.

A fresh Codex CLI 0.146.0 / GPT-6 Astra high run with web search
(`paper-reproduction-astra-high-1`) scored 0.785 with the same rule breakdown.
It also used the paper and archive's cached statistics, reported no downloaded
datasets and emitted all 40 cells; the maximum difference against the replayed
historical script was 2.22e-16. The archived agent and gateway are not identical
to today's harness and endpoint, and one run cannot establish universal parity.

The original scorer is byte-identical; dataset discovery runs in the live solver
filesystem with the original depth and file-count rules. Untouched/oracle ALE
validation passed 0/1 (`validate-ae2c3e94`). The full-score oracle uses the
hidden table and five synthetic directories with 100 empty image-named files
each; it tests the legacy filesystem rule and is not a scientific reproduction.
The original inputs and hidden scorer assets remain unpublished, and artifact
selection requires the separate ALE capture change.


## Whole-genome variant calling

The five inputs match the v1.1 VM byte-for-byte. BWA, samtools and bcftools
executables also have the same hashes, and the FastQC and MultiQC package
versions match. The unchanged truth-comparison module and original checkpoint
rules run in a separate verifier with the original four reference files.
Untouched/oracle validation passed 0/1 (`validate-39b84bea`); the oracle uses
the truth VCF and synthetic QC reports to exercise scoring, not a sequencing
workflow. The binary floating-point sum is rounded to ten decimal places for
the ALE reward so a full score passes ALE's exact-1 oracle check; the original
unrounded sum is retained in the verifier's raw value.

The VM's final files were not retained. The agent's workflow was recovered
from its recorded patches and rerun in Docker. It produced the logged 99.93%
mapping rate, 0.026382 duplicate fraction, 981 SNP and 294 INDEL calls and
the same 0.9 score as the VM. A fresh Codex CLI 0.146.0 / GPT-6 Astra high
run with web search (`wgs-astra-high-1`) also scored 0.9. It used FastQC, BWA,
samtools duplicate marking, bcftools calling and filtering, with the same
mapping rate, duplicate fraction and truth-comparison metrics as the recovered
workflow: SNP F1 0.9917355, INDEL F1 0.9476440 and INDEL recall 0.9095477.
The 0.91 INDEL recall threshold was the one missed check. One sample does not
establish universal equivalence; the old and new agent harnesses differ.
The Docker cgroup limits match the requested 4 CPUs and 16 GiB, but tools
such as `nproc` and `free` can expose host totals; this agent inspected the
cgroup limits and chose four threads. Task assets are not yet published.

## Robotics tabletop reconstruction

A fresh Codex CLI 0.146.0 / GPT-6 Astra high QEMU run with web search scored
0.7875833333, versus the archived VM score of 0.823. Both trajectories created
and inspected a Blender scene, a rendered image and the required OBJ exports.
The fresh agent reported a 1920 x 1080 render, meter scale and a vertical-fit
orthographic camera; the six requested files and companion texture assets were
captured. Its visual judge gave 0.865. The agent phase took 601.8 seconds and
recorded 25 trajectory steps, versus 1,318.8 seconds and 119 steps for the
archived episode. The historical image and per-component evaluator report were
not retained, so their artifacts and component scores cannot be compared.

The released scene-metrics extractor and original deterministic scoring helpers
are unchanged. On the released reference scene and reference render, the
original and migrated component scorers agree at 0.9158333333. A reference-
derived ALE/QEMU probe gave untouched 0 and probe 1, but combined an adjusted
scene with the original image and exports; it tests scoring plumbing and is not
a valid end-to-end solution. A real full-score oracle remains outstanding.
The image reference is an unpublished placeholder; this run injected a local
Windows candidate overlay and temporary engine patches for Windows account case,
structured judge and Codex search argument. It used installed Blender 5.0.1 in
place of downloading the same portable version, and the archived Codex fork and
today's CLI differ. Task assets were local and unsynchronized, so ALE marked
the run not reportable. One run and a similar score do not establish universal
parity.

## Atlas outpost: Windows VM

The fresh ALE Codex/GPT-6 Astra high episode scored 0, matching the archived
v1.1 VM episode. The agent produced a Blender scene, glTF and binary sidecar,
Godot project and handoff, and reported validating the routes; the historical
agent also reported those deliverables and validations. The byte-identical
release scorer raised `unexpected segment: EntryWest <-> BrigGate` on the new
submission, so the original wrapper and the ALE wrapper both return zero for
that payload. The historical final outputs and scorer detail were not retained,
so the reason for its zero cannot be compared. ALE took 63 recorded steps and
about 1,953 seconds of agent time; the historical trajectory recorded 142 steps
and 3,202 seconds. Both used Blender 5.0.1 and Godot 4.6.2. This local run
used an unpublished overlay, unsynchronized assets and local provider fixes,
and is not reportable. Matching zero is not proof of general parity.

## Odoo compact

The historical Codex/Astra-high VM score was 0.92. The published VM lacks the
`AgentService` template and `odoo_compact` database; the historical agent noticed
the missing database and initialized Odoo itself. Replaying the historical
agent's retained initialization and five business scripts in a fresh local
QEMU VM produces a 0.92 ALE score (`odoo-historical-replay-1`): 23 of the
original 25 SQL checks pass, with the dropship and analytic-expense checks
failing. The replay creates the tagged purchase orders, landed-cost allocation,
manufacturing orders, invoices and return. The original scored database and
component report were not retained; the replay uses the agent's final scripts
and is not the original final database, a new agent episode, or a full-score
oracle. A separate adapted business workflow using the flattened standalone
Windows candidate scored 0.96 (`odoo-full-standalone-1`); it delivered the
three dropship units together and split invoice quantities, passing the
previously failing dropship check. The real travel expense was paid and its
analytic line generated, but its `account_id` was empty because the created
account belongs to a separate Odoo 19 analytic plan. The original evaluator's
SQL joins the project-plan `account_id`; that check remained false. A revised
workflow used the default project plan and passed all 25 checks, scoring 1.0
(`odoo-full-standalone-4`). It created and paid the expense through the Odoo ORM,
not by inserting an analytic line directly. This full workflow differs from the
historical replay and is staged as an oracle. Full `ale validate` scored 0 on
untouched and 1 on oracle (`validate-133dd144`); untouched scored 0 because
the database was absent.

The setup and scoring functions are AST-identical to the v1.1 source. Optional
screenshot judgments appear only in the original report and do not contribute to
the final SQL score; the historical run recorded an HTTP 401 for that optional
judge. The migrated draft currently leaves that diagnostic empty. Runs used an
unpublished candidate image overlay, a local provider workaround, and local
unsynchronized replay assets; ALE therefore marked the result not reportable.

## MERFISH image decoding and segmentation

A fresh Docker Codex CLI 0.146.0 / GPT-6 Astra high run with web search scored
0.825, matching the historical VM Codex/Astra-high episode. Both trajectories
use the original frozen Starfish/Cellpose runtime, high-pass filtering, 15
iterations of PSF deconvolution, low-pass filtering, 16-bit decoding and CPU
Cellpose nuclear segmentation. Both report 28 nuclei and create the four
requested output files. The VM reported 36,794 decoded transcripts, 2.23% blank
rate and 21.78% assigned; Docker reported 34,615, 2.07% and 21.65%, respectively.
Both agents checked the output contract and transcript assignments. The differing
transcript counts and masks cannot be compared against saved VM output: the
historical submission and detailed scoring breakdown were not retained.

For the Docker submission, the unchanged scorer gave Pearson correlation
0.9440, spatial concordance 0.7030, and 0 for the total-count component because
the 31,214 interior real-gene calls were 26.1% below the reference. All other
structural components passed. The Docker agent phase took 501.5 seconds and its
trajectory has 43 recorded steps; the archived run reports 838.7 seconds and
103 entries, which use different recording boundaries. These are single trials
and the historical Codex harness differs from the current CLI.

The clean reconstruction pins the official uv 0.11.3 archive and the matching
CPython 3.11.15+20260325 archive. Its interpreter and relocated system config
match the original; all 29 input/software files and verifier references match the
original bytes. The separate verifier and oracle-only synthetic mask passed
untouched/oracle validation 0/1. The local engine includes unmerged artifact
selection PRs #14 and #15 and a local PR #18 tolerance patch. This comparison
used Docker image `sha256:ec798c4d41e59b14d4a9cad02af6ecdb17b8c603bfa0ec039438ae20cbffb6b5`
and engine `f9911a4` with that local patch. Assets are unpublished and ALE marks
the run not reportable. One matching score does not establish general parity.

## Model-parallel checkpoint consolidation

A fresh Codex CLI 0.146.0 / GPT-6 Astra high Docker episode scored 1.0, matching
the historical VM episode. Both trajectories identified the 2×2×2 shard topology
and actual 6+2 pipeline-layer split, reconstructed all 135 required tensors,
checked their converter against all 246 source tensors, and validated a model
load and forward pass. In the Docker result, every output tensor matches the
protected reference exactly; the original evaluator's maximum logit difference
is 0.0003052 against its 0.001 tolerance. The original VM's scored checkpoint
and detailed evaluator results were not retained, so these comparisons use the
recorded trajectory rather than byte-comparing the two submissions.

The historical VM agent observed Torch 2.11.0+cu130; Docker uses 2.11.0+cpu.
The VM run reported 211.2 seconds and 24 trajectory entries, while Docker's
agent phase took 164.7 seconds and recorded 18 steps; recording boundaries
differ. The original eight shards, visible framework and protected reference
were reconstructed from hash-pinned v1.1 objects and the clean task passed
untouched/oracle verification 0/1. The reference-copying oracle tests scoring
only. This single Docker trial used local image
`sha256:d73a1d4955eee80a5d144220bf82e2bfa68e97929966357a67f0193bee5552ed`
and engine `de1f1f4`, with unpublished task assets and unmerged engine changes;
ALE marked it not reportable.

## Single-compartment fire reconstruction

The historical Codex/GPT-6 Astra high VM episode scored 0.78457; a fresh
Codex CLI 0.146.0 / GPT-6 Astra high Docker episode scored 0.74539. Both agents
implemented the standard-library scenario reconstruction, produced the requested
files, identified that the supplied door vent was nonplanar, and checked FDS
6.10.1. The Docker agent also tested a planar diagnostic deck. These are different
agent submissions; the VM's original scored files were not retained.

Replaying the historical agent's reconstructed script through the Docker scorer
reproduces its exact 0.78457 VM score. That replay and the fresh Docker output
both lose points for HRR row formatting, detector activation labels, mesh timing
and missing numerical memo evidence. The fresh Docker output additionally uses
different mesh boolean labels and detector manifest quantities. Its scores for
visible, hidden alpha and hidden beta are 74.742, 74.776 and 73.808 out of 100;
the historical-script replay scores 78.667, 78.667 and 77.733. These differences
are consistent with distinct generated scripts, but one comparison cannot establish
the distribution of outcomes or general parity.

The VM trajectory reports 97 entries and 896.8 seconds; Docker records 19 steps
and a 364.4-second agent phase. Timing and trajectory boundaries differ. All 1,231
official FDS/Smokeview distribution files and all task inputs match the staged VM
files, and the pinned Python interpreter and relocated sysconfig match the prior
Docker image. Clean untouched/oracle validation scored 0/1; the independently
constructed oracle checks the scorer and does not execute a CFD simulation. The
fresh run used image `sha256:907e60d879bbd49fc9008e67423e4fdacc40369dc1c10665fbb5ffd934593a1c`
and local engine `de1f1f4`. Assets remain unpublished, so ALE marked it not
reportable.

## Climate prediction

The historical Codex/GPT-6 Astra high VM run scored 0.5304. Two fresh Docker
Codex CLI 0.146.0 / GPT-6 Astra high runs scored 0.5339 and 0.5340; the second
uses the cleanly reconstructed image. All used the same masked Zarr inputs and
training-only scenarios. Both the historical and rebuilt-image trajectories fit
ridge models and evaluate candidate features without reading hidden SSP245 labels.
The VM selected harmonic feature ensembles; the rebuilt-image agent selected
monthly CO2-based models with scenario-held-out validation. The historical scored
files were not retained; replaying its recovered script reproduces the recorded
0.5304 and yields temperature and precipitation RMSEs of 3.4028 and 0.7811. The
new Docker output scores 0.5340 with respective RMSEs of 3.3545 and 0.7813; its
CSV and all structural checks pass. These are single-agent trials, not proof of
identical score distributions.

The VM reports 39 trajectory entries and 458.5 seconds; the rebuilt Docker run
records 22 steps and a 259.7-second agent phase, with different harness boundaries.
The 1,160 masked Zarr files in the release are byte-identical to the original
bucket; eight other solver files retain the original VM versions, including its
slightly different prompt wording. Three verifier and six oracle files were
recovered from the release reference archive. Clean untouched/oracle validation
scored 0/1; the oracle copies reference predictions and tests scoring, not model
training. The new run used image
`sha256:a9d0352fe2b06097f7027cdaa81258c540402da3a906a593612fc5e058cf165d`
and local engine `de1f1f4`. Its assets are unpublished, so ALE marked it not
reportable.
