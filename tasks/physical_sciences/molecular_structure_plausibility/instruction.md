The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network access. You are filtering molecular structure files based on physical plausibility.

## Variant
`base`: Molecular structure plausibility filtering

## Input Files
- Structure directory: `/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base/input/xyz_files`
- Task brief: `/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base/input/task_brief.md`
- Python dependency manifest (installed): `/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base/input/runtime_env`

## Python
Python 3.12 (`python`, `python3`) has the packages of the staged runtime manifest (RDKit 2025.9.6, NumPy 2.4.4, SciPy 1.17.1, Pillow 12.2.0) and tblite 0.7.0 (GFN2-xTB), ASE 3.29.0, PySCF 2.14.0 and geomeTRIC 1.1.1. `OMP_NUM_THREADS` is 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

## What You Must Do
1. Read `/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base/input/task_brief.md`.
2. Inspect the `.xyz` molecular structures in `/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base/input/xyz_files`.
3. Identify every structure that is physically implausible under the task brief. Judge the supplied three-dimensional shape, including the relative orientations of bonded groups, regardless of how the coordinates were generated. A higher-energy but chemically plausible conformer is acceptable.
4. Save one text file at `/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base/output/problematic_structures.txt`.

## Output Requirements
- Save the final answer only at `/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base/output/problematic_structures.txt`, as a regular file (links are not collected).
- Use the exact input filenames. The preferred layout is one bare `.xyz` filename per line, without paths or commentary.
- Every distinct `.xyz` filename found anywhere in the text counts as a structure you flag, even in a path, an extra column or a note. Order and duplicates do not matter.
- A missing or non-regular file, a file over 20,000 bytes, or a list with no filenames scores zero. Each distinct filename outside the original input set counts as one false positive. The score is the number of correctly flagged structures divided by the number of structures that are implausible, flagged, or both (set intersection over union).

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
