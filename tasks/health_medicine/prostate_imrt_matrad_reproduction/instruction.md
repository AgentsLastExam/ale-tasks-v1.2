You are a senior medical physicist performing an independent research replanning benchmark on a fixed-field prostate IMRT reference plan using matRad (open-source treatment planning) and GNU Octave on Linux. The machine has 4 CPUs, 15 GB of memory and 40 GB of disk.

Task directory:
- `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base`

Visible inputs (do not modify):
- CT DICOM series: `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/dicom/CT`
- Corrupted RTSTRUCT (contains 3 planted defects): `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/dicom/RTSTRUCT.dcm`
- Prescription: `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/prescription.json`
- Institutional DVH constraints and margin recipe: `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/institutional_constraints.md`
- Beam geometry (7 gantry angles): `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/beam_geometry.json`
- matRad beam model: `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/machine/benchmark_6MV.mat`
- matRad plan template: `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/pln_template.mat`
- Agent-facing README: `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/README_AGENT.md`
- Repair recipe notes: `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/repair_recipes.md`
- Submission output template: `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/submission_template`
- File hashes: `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/manifest.json`
- matRad/Octave launcher (preinstalled): `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/software/run_matrad.sh`

Your task (six phases):
1. Structure QA: identify and fix three defects planted in the supplied RTSTRUCT (clinical-rule corrections described in `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/repair_recipes.md`). Carry every other structure over unchanged (same ROI name and contours).
2. Import into matRad using the shipped `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/pln_template.mat` and `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/input/machine/benchmark_6MV.mat` (7 coplanar 6 MV beams, Engel sequencing 7 levels, RNG seed 42).
3. Fluence optimization with Engel leaf sequencing. Naive objective weights may violate the institutional constraints, often only after sequencing; expect several weight-tuning iterations.
4. Deterministic pencil-beam (SVDPB) dose calculation at 3 mm grid.
5. DICOM-RT export of RTPLAN.dcm, RTDOSE.dcm, and corrected RTSTRUCT, all sharing the CT's FrameOfReferenceUID.
6. Independent QA in Python: recompute DVH from the submitted RTDOSE + RTSTRUCT, render axial/sagittal/coronal isodose PNGs (the dose as isodose lines or colour-wash levels over the CT slice), and produce `report.md`, `plan_metrics.json`, `beam_summary.csv`, `decisions.md`.

Required outputs, written only under `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/output`:
- `RTPLAN.dcm`, `RTDOSE.dcm`, `RTSTRUCT_corrected.dcm`
- `replay_state.mat` (numeric-only matRad state for independent replay)
- `dvh_metrics.csv`, `plan_metrics.json`, `beam_summary.csv`
- `figures/axial.png`, `figures/sagittal.png`, `figures/coronal.png` (each >= 800x800)
- `report.md`, `decisions.md`

Replay file contract:
- Save `replay_state.mat` in MATLAB v7 format with these top-level numeric variables: `w_replay = w`, `dij_physicalDose = dij.physicalDose{1}`, `dij_dimensions = dij.doseGrid.dimensions`, and `nFractions = pln.numOfFractions`, and the beams those weights belong to: `stf_gantryAngles = [stf.gantryAngle]`, `stf_numOfRays = [stf.numOfRays]` and `stf_rayPos_bev`, every ray's `rayPos_bev` stacked beam by beam (one row per bixel, in the order of `w_replay`). Sparse numeric dose matrices are accepted; do not save class objects in this replay file.
- These names specify the independent replay interface. Replayed total dose is `reshape(dij_physicalDose * w_replay, dij_dimensions) * nFractions`; use the same weights, grid, and fraction count as your submitted RTDOSE.

How the plan is checked:
- The verifier recomputes your plan's dose in this environment's matRad (SVDPB, the shipped beam model, 5 mm bixels, the 3 mm CT grid, dose-influence sampling switched off) from the CT, the RTPLAN `IsocenterPosition` (the plan isocenter in the CT's DICOM patient coordinates, mm), `stf_gantryAngles`, `stf_rayPos_bev` and `w_replay`, computing dose in the voxels of the structures in your RTSTRUCT_corrected.dcm. matRad computes dose only in the voxels of the cst structures and treats every other CT voxel as vacuum, so calculate your dose with all of your structures, the External included, in the cst. RTDOSE.dcm must agree with this recomputation at every voxel more than 9 mm inside the External: within 2 Gy everywhere, within 1 Gy at 99.9% of those voxels, and within 0.5% in median over the voxels above half the maximum dose, which leaves room for the noise of matRad's default dose-influence sampling. The replayed dose must equal RTDOSE.dcm within 0.01 Gy at those voxels.
- RTPLAN.dcm must deliver `w_replay`: in every beam, the step-and-shoot MLC segments (each segment's meterset, from its CumulativeMetersetWeight and the beam's BeamMeterset, times the open fraction of each 5 mm bixel) must reproduce that beam's weights, with one scale factor for all beams, to within 1% (relative L2 error). Any MU calibration is accepted. Three encodings of the segments are accepted: control-point pairs with the same leaves; each control point's leaves applying to the segment that starts there (as matRad's own DICOM exporter writes it); or each control point's leaves applying to the segment that ends there. The verifier takes whichever encoding reproduces `w_replay`. The plan comes from 7-level Engel sequencing, optionally followed by direct aperture optimisation (DAO), and has at most 25 segments per beam.
- The verifier rasterises your RTSTRUCT_corrected.dcm on the CT grid (voxels whose centres lie inside a contour, even-odd across a slice's contours) and computes the DVH metrics from its own recomputation of your plan's dose (above), not from RTDOSE.dcm; RTDOSE.dcm must lie on the CT's 3 mm voxels and cover the body. Every applicable constraint must hold on these values to within 0.5 percentage points for volumes and 0.5 Gy for doses, and every value in dvh_metrics.csv must lie within 0.5 (percentage points or Gy) of the verifier's.
- The verifier also applies the margin recipe to the CTV itself, as a three-dimensional margin on the CT voxels: a voxel belongs to the PTV when a CTV voxel lies within 7 mm of it, where an offset towards posterior (the voxel behind the CTV voxel) is measured against an ellipsoid with a 5 mm posterior semi-axis. Your PTV must overlap this result with a Dice coefficient of at least 0.92, contain all of it but its outermost voxel layer, extend beyond it by at most one voxel (up to 2% of your PTV's voxels may lie further out), include at most 60% of the voxels a uniform 7 mm margin would add behind its 5 mm posterior margin, and miss at most 10% of the voxels it adds anteriorly beyond 5 mm. The repaired External (named External or BODY, RTROIInterpretedType EXTERNAL) must contain at least 95% of the patient's body.
- QA files: the three PNGs at least 800x800 pixels, each showing the dose as isodose lines or levels over the CT slice (a reviewer model checks this leniently; style is free); beam_summary.csv with one row per beam (7 rows under the header) whose gantry angle, meter set and segment count match RTPLAN.dcm; report.md with a beam summary section, a DVH section and a constraint-compliance section (any headings that name beams, DVH and constraints); decisions.md at most 500 words; plan_metrics.json a non-empty JSON object.

Fixed-phantom applicability and DVH CSV contract:
- This input has no Bowel/Bowel bag contour, and the supplied repair recipes do not define one. The Bowel Dmax criterion is unassessed for this fixed phantom, superseding the Bowel row in the staged institutional constraints. All other structures and dose limits remain required.
- Document the unavailable Bowel metric in report.md. In dvh_metrics.csv either omit Bowel or use `Bowel,Dmax,NA,Gy,NA` (case-insensitive NA or N/A; units Gy or NA).
- Use the five template columns `structure,metric_type,metric_value,units,constraint_pass`, once each. Include one row for each of these metrics: PTV_7800 V95%, V107%, Dmax; Rectum V70Gy, V50Gy; Bladder V70Gy, V50Gy; each femoral head V50Gy; PenileBulb mean dose. Use finite numeric metric_value, `%` for volume percentages and `Gy` for doses.
- Structure aliases include PTV/PTV_68/PTV_Prostate_7800, FemHead_L/Lt femoral head/Left femoral head, FemHead_R/Rt femoral head/Right femoral head, Penile_bulb/Penile bulb, BowelBag/Bowel_bag and External/BODY. Case and spaces/underscores/hyphens are equivalent in CSV structure names and in RTSTRUCT ROI names. Metric aliases include V95/V95%, V107/V107%, V70/V70Gy, V50/V50Gy, Dmax/MaximumDose, and mean/Dmean/MeanDose/Mean dose. An optional parenthesized constraint must agree with the institutional limit, e.g. `V95% (>=95%)` or `Dmax (<=83Gy)`.
- Standard CSV quoting, UTF-8 BOM, reordered rows/columns, and equivalent numeric notation are accepted. Supplemental numeric metrics may be included and cannot replace required metrics; rows that are not one of the required metrics are ignored. Each required semantic metric must appear exactly once with valid units and finite values, except for the stated Bowel exception.

Runtime guidance:
- Invoke matRad / Octave via `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/software/run_matrad.sh`; the wrapper uses the pinned `rtplan-matrad` environment (GNU Octave 6.4.0, matRad commit `c014dc82` at `/opt/matrad-c014dc82`, Python 3.10 with pydicom / pymedphys / numba / numpy / scipy / matplotlib / scikit-image), and `python3` is that Python. The wrapper runs Octave without its window system (figures go through gnuplot and print to files), since this Octave build aborts when a Qt window opens on the desktop's display.
- No network access is available; everything the task needs is installed.
- Do not modify files under `input/`. Write the final bundle only under `/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/output`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
