You are analyzing a yeast colony plate image on a Linux machine with 4 CPUs and no network access.

## Your Task
Detect the red yeast colonies growing on the agar plate while excluding white dots and other visual noise.

## Visible Inputs
- Plate image: `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/input/6-1.jpg`
- Plate-region mask: `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/input/PlateTemplate.png` (1112 x 1116 px like the image; white marks the plate region; use it as given, without realigning it)

## Software
- CellProfiler 4.2.8, headless (no GUI): `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/software/cellprofiler`, also `cellprofiler` on the PATH, runs pipelines with `cellprofiler -c -r -p <pipeline.cppipe> -i <input dir> -o <output dir>`. Its own Python 3.10, `/opt/cellprofiler-4.2.8/bin/python`, imports `cellprofiler_core`.
- `python` (Python 3.12) has NumPy, SciPy, scikit-image, scikit-learn, pandas, Matplotlib and Pillow installed.
- ImageMagick (`identify`, `convert`).

## What You Must Do
1. Use the plate image and mask to identify red yeast colonies inside the plate region.
2. Build your detection with CellProfiler 4.2.8 or another image-analysis workflow available in this environment.
3. Count the detected red colonies.
4. Save all required outputs under `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output`.

## What Counts as a Red Colony
- A colony with plainly visible pink-to-red pigment, including salmon pink, counts even if it is small, light in colour or unevenly pigmented. Judge the appearance of the colony, not whether it reaches a particular shade of deep red. Cream, yellowish and white colonies and white dots are not red.
- Very pale pink colonies, pale peach or beige colonies with only a faint warm tint, and colonies whose faint pigment is visually ambiguous are borderline. Reporting one row for such a colony or leaving it out are both accepted. There is no prescribed numerical colour threshold.
- Use the colony's centroid, not its outline, to decide whether it lies in the mask. Include red colonies that cross the edge if their centres are inside. Exclude colonies centred outside. Where the centre is effectively on the boundary and reasonable segmentations put it on opposite sides, either decision is accepted. This does not make all edge-crossing colonies optional.
- Report one row per colony: two touching colonies are two rows, and one colony must not be reported twice.

## Required Outputs
- JSON count file: `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output/answer.json`
  - use `{"colony_count": <integer>}`; extra keys are ignored
- Measurement CSV: `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output/measurements/RedColonies.csv`
  - include one row per detected red colony
  - include finite numeric centroid columns named `Location_Center_X` and `Location_Center_Y` (pixel coordinates in `6-1.jpg`: X is the column, Y the row, measured from the top left); column order and extra columns do not affect grading
  - include `ObjectNumber` if your workflow can provide it
- Optionally, keep your pipeline or scripts under `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output/workflow/`; they are not scored.

## Evaluation
The two files are scored together, with no target count or partial credit. Rows and annotated colonies are matched one to one within 8 px (Euclidean distance, inclusive). Where match regions overlap, the assignment maximizes the number of matches, then minimizes their total distance. Mask membership is decided for the annotated object: a small error in a reported centre across the edge does not by itself invalidate a match. The result passes when:
- the CSV has at least one data row and `colony_count` equals the number of data rows, including any borderline colonies you report;
- at most 2 red colonies have no matching row;
- at most 2 rows are wrong: rows not matched to a red or borderline colony, including duplicates. The two limits are separate. Omitting a borderline colony is not a miss.

Recall and average localization error on matched red colonies are reported for analysis only; they do not change the pass criteria.

## Constraints
- Do not modify files under `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/input`.
- Base your result on the two input files; the installed software and its documentation may be read freely.
- Keep task-produced files inside `/media/user/data/agenthle/life_sciences/yeast_colony_detection/base/output` (or a temporary directory).

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
