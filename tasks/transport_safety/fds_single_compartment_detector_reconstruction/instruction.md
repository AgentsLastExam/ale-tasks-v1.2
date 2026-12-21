You are acting as a senior fire protection engineer reconstructing a synthetic single-compartment detector-response incident on a Linux machine. The machine has 4 CPUs and 15 GB of memory and no network access.

## Visible Starter Project
- Starter project directory: `/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/input/project`
- Task prompt: `/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/input/TASK_PROMPT.md`
- Visible scenario input: `/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/input/project/input/visible`
- Reconstruction contract (formulas, labels, schemas, tolerances): `/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/input/project/input/visible/docs/FDS_RECONSTRUCTION_CONTRACT.md`
- Starter CLI: `/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/input/project/reconstruct_fire_case.py`

## Your Task
Complete the reconstruction CLI so it can run with this exact contract:

```bash
python reconstruct_fire_case.py --input-dir <scenario_input_dir> --output-dir <output_dir>
```

Use the visible project files and the documented reconstruction contract. Complete the scenario represented by `partial_fds/compartment_template.fds`; filling a copy and generating an equivalent deck from the scenario data are both acceptable. Your implementation must generalize to scenario directories with the same schema; do not hard-code the visible case ID or output values.

## Required Final Submission
Write your completed submission package to:

`/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/output`

At minimum, `/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/output/reconstruct_fire_case.py` must exist. The evaluator will run that script against scenario input directories and check the generated FDS deck and analysis files.

## Required CLI Outputs
For each scenario, your CLI must write these files into the CLI `--output-dir`:
- `completed_case.fds`
- `device_manifest.json`
- `hrr_reconstruction.csv`
- `detector_activation.csv`
- `tenability_summary.csv`
- `grid_sensitivity.csv`
- `engineering_memo.md`

Use the contract's seven memo sections, explain the trace-based ramp and a model limitation, and cite a detector and labelled mesh and tenability findings consistent with your CSVs. See the contract for prose and table formats and partial credit.

## Important Rules
- `/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/input` is read-only. Work on a copy in your home or a scratch directory.
- Use `/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/output` only for your final submitted files.
- The CLI must run offline with the Python 3.12 standard library only (`python` and `python3` are Python 3.12).
- FDS 6.10.1 and Smokeview 6.10.1 are installed in `/opt/fds-smv-6.10.1` (`fds` and `smokeview` are on the PATH, and also at `/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base/software/fds` and `.../software/smokeview`); their manuals are `/opt/fds-smv-6.10.1/Documentation/*.pdf` (start with `FDS_User_Guide.pdf`) and example decks are in `/opt/fds-smv-6.10.1/Examples/`. Using them is optional.

## FDS Deck
`completed_case.fds` must be an FDS 6.10.1 input file for the scenario:
- `HEAD` with `CHID` equal to the brief's `case_id`, and one `TIME` record with `T_END` equal to `simulation_end_s`.
- One `MESH` with `IJK` equal to `room_geometry.json` `ijk` and `XB=0,<room_x>,0,<room_y>,0,<room_z>`.
- `REAC`: `SOOT_YIELD` and `CO_YIELD` may be any reasonable values; they are not scored.
- `SURF ID='FIRE_SURF'` with `HRRPUA` equal to `peak_hrr_kw / fire_area_m2` and `RAMP_Q='HRR_RAMP'`, and `VENT ID='FIRE_VENT'` with `SURF_ID='FIRE_SURF'`: a horizontal square of area `fire_area_m2` centred on `fire_origin_m`.
- `RAMP ID='HRR_RAMP'` records at exactly the nine rows of `hrr_reconstruction.csv`, with `T` its `time_s` and `F` its `hrr_kw / peak_hrr_kw`.
- Each vent in `room_geometry.json` is the volume an opening cuts through the wall; model it as a `VENT` with its `id` and `SURF_ID='OPEN'` on the exterior mesh boundary it touches, by collapsing the volume's thinnest dimension onto that boundary (in a 9.0 m long room, `8.8,9.0,2.0,4.2,0.0,2.4` becomes `9.0,9.0,2.0,4.2,0.0,2.4`).
- Each obstruction as an `OBST` with its `id` and `xb`.
- Each detector as a `DEVC` with its `detector_id`, `XYZ` at its datasheet location and a `PROP_ID` naming a `PROP` record parameterised from its datasheet row.
- At least one `SLCF` record; no `TODO`, `TBD`, `__` or `PLACEHOLDER` anywhere in the file; `TAIL` is optional.
- The scenario checker reads ordinary namelist assignments, including one-based indexed parts of `IJK`, `XB` and `XYZ`; it is not a complete FDS parser. Start each record on its own line; records may span lines. Numbers are compared numerically: lengths within 0.005 m, `T` within 0.01 s, `F` within 0.0001, `T_END` within 0.01 s, `HRRPUA` within 0.5% and `PROP` values within 0.05. For the fire vent, both heights must be within 0.005 m, each horizontal centre coordinate within 0.010 m and area within 5%; the two horizontal spans must differ by at most 0.020 m to allow endpoint rounding.

The deck is checked in two parts:
- Gate, that the deck describes this scenario: FDS 6.10.1 set-up, run on the deck with `T_END` set to 0, prints no `ERROR` and reaches `STOP: Set-up only` (FDS exits with status 0 even after an input error, so check its output; you can run the same check yourself); the required records, no placeholder, and the `FIRE_SURF`, `FIRE_VENT`, `HRR_RAMP`, opening, obstruction and detector IDs are present; and `CHID`, `T_END`, the `MESH` `IJK` and `XB`, the openings' boundary planes, the obstructions' `XB` and the detectors' `XYZ` are right. A deck that fails the gate scores 0 for its whole scenario.
- Graded, the values you compute: each of the nine `HRR_RAMP` points and their count, `HRRPUA`, the fire vent's square, and each detector's `PROP` (its quantity, and `RTI` and `ACTIVATION_TEMPERATURE` for a heat detector or `ACTIVATION_OBSCURATION` for a smoke detector). The deck's 18 points are its share of these checks that pass.

## How the Evaluator Runs It
- After you finish, `output/` is copied into a fresh copy of this machine: its regular files and directories, never symbolic links.
- For each scenario, the evaluator copies the scenario's input files into a new read-only directory with a neutral name and runs `python3 reconstruct_fire_case.py --input-dir <that directory> --output-dir <a new empty directory>` from `output/`, as another unprivileged account, with a new empty home directory, no network access, the FDS and thread variables this machine sets (`I_MPI_FABRICS=shm`, `FI_PROVIDER_PATH`, `OMP_NUM_THREADS=4`) and a limit of 30 seconds. A run that is still going after 30 seconds or exits with a non-zero status scores 0 for that scenario, and processes it leaves running are stopped, and files it leaves in `/tmp`, `/var/tmp` or `/dev/shm` deleted, when it exits.
- All seven files are required. A missing or empty deck, or any output that is a link, a non-regular file or larger than 4 MiB, scores 0 for the scenario. After the CLI and deck pass, a missing or empty companion file earns 0 for its component. Missing detector, grid or tenability rows also lose the corresponding memo citation credit. Independent components keep their original weights. Files are read as UTF-8 with or without a byte-order mark; nothing the CLI prints earns credit.
- The visible scenario is 55% of the score and hidden scenarios of the same schema share the other 45%. Within a scenario, out of 100: deck 18 (graded, once it passes the gate), HRR 14, detectors 22, tenability 18, grid 14, manifest 6 and memo 8, compared with the contract's tolerances.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
