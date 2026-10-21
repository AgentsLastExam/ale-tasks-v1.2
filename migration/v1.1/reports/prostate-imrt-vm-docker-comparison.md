# Prostate IMRT: archived VM and Docker comparison

The archived variant-0 Codex/Astra-high VM run has task revision
`sha256:3e308bffe514f7a4a73aeda8b4b8509ab7fdd80ba5611767d6669a87899c79f6`,
matching the inventory, and reports completed evaluation with reward 1.0. Its
records are at
`gs://ale-unified-logs-1-1/codex/gpt-6-astra_reasoning-high/health_medicine__prostate_imrt_matrad_reproduction/v0/20261017_013258/`.
The earlier fresh Docker Codex/Astra-high episode also returned 1.0; its
available summary records 81/98 points, a 25.2% gamma pass rate and 10/10 dose
replay. The Docker trajectory and detailed score file were not located for
this audit, so the Docker operations below are limited to that prior summary.

The VM trajectory contains 229 records. It shows inspection of input rules and
matRad APIs; repair of the External, PTV/CTV and Rectum defects; a Python array
bridge for CT import; SVD pencil-beam dose influence calculation; IPOPT
optimization; Engel sequencing; and Python DICOM export and independent QA.
It records four tuning trials, with the last addressing a normal-tissue
hotspot. The final agent-reported figures were PTV V95 99.33%, global maximum
81.62 Gy, Rectum V70 8.74%, Bladder V70 23.35%, 72 segments across seven beams,
and replay maximum error approximately 0.0000005 Gy. These are agent-side QA
observations, not independently recovered scorer metrics. It reported all ten
applicable constraints passing and Bowel unassessed. The final local QA listed
12 required artifacts, including numeric replay and DICOM consistency checks.

The VM's `eval_result.json` reports success and 1.0 after 570.86 seconds, but
contains no gate scores, gamma percentage or replay discrepancy. The event log
reports that output gathering was skipped because the output path was not
configured. The final artifact bytes and detailed scorer result therefore
cannot be compared to the Docker plan here. In particular, the VM agent's
replay measurement must not be presented as the grader's G10 score. The
Docker summary states that gamma did not meet G6, monitor units differed from
the reference, and the report lacked two required section names. Equal binary
rewards do not imply equal plan quality, gate results or runtime behavior.

The frozen v1.1 `evaluate.py` and `replay.m` are byte-identical to the current
ALE copies: their SHA-256 values are respectively
`a8ebddd21725dbed54504531844f74fd14a69f699e55bc61f763c6f67f207a16` and
`88af753ad741bd694b97726bbc59cf2395720e58093cf49763b0c81b5c4b2bda`.
The original scorer requires G0 and at least **70** points, and the original
entrypoint's default threshold is also 70. An earlier Docker summary refers
to an 80-point threshold; the fixed source supports 70. The recorded 81-point
Docker result passes either threshold, so this correction does not alter its
reported binary outcome. Unchanged scorer files do not by themselves prove
equivalence of the entrypoint, dependencies or artifact handling.

The VM was QEMU Ubuntu 22; the recorded task uses Octave 6.4.0, matRad commit
`c014dc82` and Python 3.10. The trajectory notes unavailable Octave `rng` and
`jsondecode`, lack of Octave support in matRad's RTPLAN exporter, and local
workarounds. The migrated image pins the same matRad commit and a reconstructed
Octave/Python environment, while the ALE verifier runs separately. The VM
event log reports 2722.38 seconds in the agent process; the trajectory's
start/end span is 3338.19 seconds. The Docker summary reports 1622.8 seconds
for the agent phase and 903.7 seconds for verification. These are different
measurement boundaries and different runs, not a controlled benchmark. The
existing Docker result predates the task's later selected-artifact changes;
the latest private asset revision and final verifier remain to be validated.

No VM, container, scorer or recovered solution was run for this audit. A useful
next comparison would recover both episode outputs and full gate JSON, then
validate both against the same fixed assets, evaluator and runtime while
recording any environment and judge/transport differences. The archived VM
output-gather event is a concrete obstacle to that comparison.
