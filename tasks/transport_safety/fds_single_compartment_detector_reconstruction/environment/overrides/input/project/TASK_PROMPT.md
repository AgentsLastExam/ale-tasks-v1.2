# FDS Single-Compartment Detector Reconstruction

You are acting as a senior fire protection engineer reconstructing a synthetic single-compartment detector-response incident.

## Goal

Complete the FDS reconstruction package and produce deterministic analysis outputs for every scenario input directory passed to your CLI.

Run contract:

```bash
python reconstruct_fire_case.py --input-dir <scenario_input_dir> --output-dir <output_dir>
```

Your code must work for the visible scenario in `input/visible/` and for additional same-schema scenario directories. Use the specified arguments, filenames and output directory. Do not hard-code case IDs or output values.

## Software

- The submitted CLI uses the Python 3.12 standard library only.
- NIST Fire Dynamics Simulator (FDS) 6.10.1 and Smokeview 6.10.1 are installed in `/opt/fds-smv-6.10.1` for checking your work; using them is optional, but the deck you write must be accepted by FDS 6.10.1.

The evaluator does not run a CFD solve. It runs FDS set-up on the deck and checks that the submitted package builds a coherent FDS case and reproduces the documented FDS-style reconstruction calculations from the supplied synthetic traces.

## Inputs

Each scenario input directory contains:

- `incident_brief.json`: case metadata, ambient/simulation parameters, detector transport parameters, and tenability thresholds. HRR anchors must be inferred from `field_sensor_traces.csv`.
- `room_geometry.json`: room dimensions, vents (wall openings), obstructions, fire origin, and mesh candidates.
- `detector_datasheets.csv`: detector IDs, types, locations, RTI/activation parameters, and soot thresholds.
- `field_sensor_traces.csv`: sparse field observations used to infer the HRR ramp and detector/tenability timing.
- `partial_fds/compartment_template.fds`: the scenario skeleton to complete. Fill a copy or generate an equivalent deck from the scenario data. Work outside the read-only input tree.
- `docs/FDS_RECONSTRUCTION_CONTRACT.md`: formulas, schemas, rounding rules, labels, and scoring tolerances.
- `docs/file_manifest.md`: file map for the package.

The starter project already contains every visible input file listed above under `input/visible/`, plus this prompt, the starter CLI, and README. You create the required output files and implementation logic; you do not need to invent missing incident data or fetch external datasets.

## Required Outputs

Write all seven files in the output directory. After the CLI, file-safety and deck checks pass, a missing or empty companion file loses its own points and any dependent memo citation, not independent work:

- `completed_case.fds`
- `device_manifest.json`
- `hrr_reconstruction.csv`
- `detector_activation.csv`
- `tenability_summary.csv`
- `grid_sensitivity.csv`
- `engineering_memo.md`

The FDS deck must include `HEAD`, `TIME`, `MESH`, `REAC`, `SURF`, `RAMP`, `VENT`, `OBST`, `DEVC`, `PROP`, and `SLCF` records and model the scenario as the task instruction's "FDS Deck" section describes. It must not contain unresolved placeholders such as `TODO`, `TBD`, `__`, or `PLACEHOLDER`. Device IDs in the deck, manifest, and CSV rows must agree.

## Quality Expectations

A successful solution produces an FDS-valid deck and numerically consistent reconstruction artifacts for every same-schema scenario input directory.

See `docs/FDS_RECONSTRUCTION_CONTRACT.md` for the formulas, tolerances, schemas and memo requirements, including the ramp rationale, limitations and labelled findings tied to the submitted tables.
