# README — Prostate IMRT Plan Reproduction

## Goal
Reproduce a fixed-field 7-beam coplanar 6 MV prostate IMRT plan from the
provided DICOM-RT bundle. This is a research replanning benchmark, NOT
treatment authorization.

## Six phases
1. Structure QA — load the RTSTRUCT in Python (pydicom). Three defects are
   planted. Fix them per repair_recipes.md. Hint: the "PTV_placeholder" ROI
   is actually a CTV. Every other structure is carried over unchanged.
2. Import into matRad — use the shipped pln_template.mat and
   machine/benchmark_6MV.mat.
3. Optimize fluence (IPOPT) and sequence it into step-and-shoot apertures.
   Seven-level Engel is the template default. Other methods and level counts
   are equally acceptable; DAO is optional. The final apertures must reproduce
   the replay weights with at most 25 delivering intervals per beam. Check the
   final plan against institutional_constraints.md.
4. Dose calc — matRad pencil-beam (SVDPB) at 3 mm.
5. Export — DICOM RTPLAN, RTDOSE, RTSTRUCT with consistent FrameOfReference
   UID across CT/RTSTRUCT/RTDOSE/RTPLAN. Export 39 fractions and explicit
   first-control-point energy (NominalBeamEnergy), angles and isocenter.
6. Independent QA — recompute DVH in Python via pydicom + pymedphys;
   render axial/sagittal/coronal isodose PNGs; produce report.md +
   plan_metrics.json + beam_summary.csv. Check the separate External maximum
   in institutional_constraints.md, not just the ten CSV metrics. Report
   actual findings, Bowel non-applicability and numeric planning decisions.

## Required outputs in output/
- RTPLAN.dcm, RTDOSE.dcm, RTSTRUCT_corrected.dcm
- replay_state.mat (numeric-only matRad state — save w, dij.physicalDose{1},
  dij.doseGrid.dimensions, pln.numOfFractions and the beams' gantry angles,
  ray counts and ray positions as -v7 .mat; the task prompt names the variables)
- dvh_metrics.csv, plan_metrics.json, beam_summary.csv
- figures/{axial,sagittal,coronal}.png (>=800x800)
- report.md, decisions.md (<=500 words)

## Environment (pinned)
- GNU Octave 6.4.0 (conda-forge) — matRad ships a pre-built IPOPT MEX that
  works natively with this version. No compile needed.
- matRad public GitHub commit c014dc82d620bace0836eb8cc420fe33c19cdb87,
  installed read-only at /opt/matrad-c014dc82
- Python 3.10 with pydicom 3.0.1, pymedphys 0.41.0, numba 0.65.0 (`python3`)

## Expected effort
2-4 senior medical physicist days.

## What's in the box (input/)
- dicom/CT/*.dcm — 90 anonymized axial CT slices (synthesized, no PHI)
- dicom/RTSTRUCT.dcm — corrupted RTSTRUCT with 3 planted defects
- prescription.json, beam_geometry.json
- institutional_constraints.md, repair_recipes.md
- machine/benchmark_6MV.mat — frozen benchmark 6 MV beam model (+SHA256)
- beam_model_notes.md — provenance and usage notes for the benchmark beam model
- pln_template.mat — planning settings, including overridable sequencing defaults
- submission_template/ — blank output stubs for report, metrics, and decisions files
- manifest.json — SHA256 for every other shipped file
- README_AGENT.md

## Bundle note
The CT is a low-resolution synthesized phantom (183x183 matrix, 90 slices).
input/ holds 106 files (the 105 that manifest.json lists, and manifest.json
itself), about 9.3 MB.
